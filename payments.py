"""Payment contour for Telegram Stars (XTR).

  receive()          durable receipt FIRST (payment_inbox; local WAL file only if the DB is down)
  process()          classify + idempotent RPC process_stars_payment_v2 (inline retries) -> deliver_payment()
  deliver_payment()  user message + admin note; each part is flagged in `payments`, claimed atomically (no duplicates,
                     no silent loss: a crash between "recorded" and "delivered" is repaired by redeliver())
  retry_pending() / redeliver() / reconcile()   background safety nets, run by workers.py
  refund()           admin-confirmed refund: Telegram refundStarPayment + DB (revokes access, voids commission)

Rule: money is already taken when successful_payment arrives, so nothing here may raise into the handler.
"""
import asyncio, html, logging
from datetime import timedelta, timezone
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, LabeledPrice
import catalog, config, flows, storage, wal
from flows import esc, pname
from strings import t, detect_lang

log = logging.getLogger("payments")
MAX_INBOX_ATTEMPTS = 10
_reconcile_warned = False


# ---------------- boost invoice (shared by the user flow and the admin's /adminstart sandbox) ----------------
async def send_boost_invoice(bot: Bot, uid: int, lang: str, days: int, ref: str | None = None) -> bool:
    """Opens the Stars invoice for the boost tier of `days`. The price comes only from BOOST_TIERS. False = nothing was sent."""
    ends = await storage.active_boost(uid)
    if ends:
        await bot.send_message(uid, t(lang, "boost_active", date=flows.date_str(ends)))
        return False
    amount = catalog.boost_stars(days)
    if not amount:
        await bot.send_message(uid, t(lang, "err_unavailable"))
        return False
    if await storage.count_invoices(uid, storage.now() - timedelta(hours=1)) >= config.INVOICES_PER_HOUR:
        await bot.send_message(uid, t(lang, "err_rate"))
        return False
    title, desc = t(lang, "invoice_boost_title"), t(lang, "invoice_boost_desc", days=days)
    inv = await storage.create_invoice(uid, "boost", 0, amount)         # what was offered is now recorded server-side
    await storage.track(uid, "invoice", ref=ref, plan="boost")
    await bot.send_invoice(chat_id=uid, title=title[:32], description=desc[:255], payload=catalog.build_payload(inv),
                           currency="XTR", prices=[LabeledPrice(label=title[:32], amount=amount)])
    return True


# ---------------- receipt ----------------
def receipt_from(sp, user) -> dict:
    try:
        raw = sp.model_dump(mode="json")
    except Exception:
        raw = None
    return {"charge": sp.telegram_payment_charge_id, "uid": user.id, "username": user.username, "name": user.first_name,
            "lang_code": user.language_code, "payload": sp.invoice_payload, "amount": sp.total_amount,
            "currency": sp.currency, "recurring": bool(getattr(sp, "is_recurring", False)), "raw": raw}


async def receive(r: dict) -> bool:
    """True = stored in the DB. False = DB unreachable: receipt went to the local WAL file (best effort)."""
    try:
        await storage.inbox_put(r)
        return True
    except Exception:
        log.exception("payment_inbox write failed, charge=%s", r["charge"])
        wal.append(r)
        return False


# ---------------- admin helpers ----------------
async def alert_admin(bot: Bot, text: str, kb: Kb | None = None) -> bool:
    try:
        await bot.send_message(config.ADMIN_ID, text, reply_markup=kb)
        return True
    except Exception:
        log.exception("could not notify admin")
        return False


def admin_pay_kb(uid: int, payment_id: int, refundable: bool) -> Kb:
    rows = [[Btn(text="⏸ Pause", callback_data=f"adm:pause:{uid}"), Btn(text="▶️ Resume", callback_data=f"adm:resume:{uid}")]]
    if refundable:
        rows.append([Btn(text=f"↩️ Refund #{payment_id}", callback_data=f"adm:rf:{payment_id}")])
    return Kb(inline_keyboard=rows)


def _info(r: dict) -> str:
    return (f"user <code>{r['uid']}</code> @{html.escape(r.get('username') or '-')} | {r['amount']} {r['currency']} | "
            f"charge <code>{html.escape(r['charge'])}</code>")


async def alert_unrecorded(bot: Bot, r: dict, stored: bool):
    where = ("kept in payment_inbox and retried automatically" if stored
             else "kept ONLY in a local file (lost on restart): record it manually if it does not show up in /user")
    await alert_admin(bot, f"❗ <b>Payment received by Telegram but NOT recorded yet</b> (DB error)\n{_info(r)}\n"
                           f"payload: <code>{html.escape(r['payload'])}</code>\nReceipt {where}.")


# ---------------- classify + record ----------------
async def _classify(r: dict) -> dict:
    """Decides whether this payment matches something we really offered. May raise on DB errors (caller retries)."""
    def bad(reason: str) -> dict:
        return {"valid": False, "kind": "unknown", "ref": 0, "invoice": None, "reason": reason}

    if r["currency"] != "XTR":
        return bad("currency")
    if r.get("recurring"):
        return bad("recurring_not_supported")
    inv_hex = catalog.parse_invoice_payload(r["payload"])
    if inv_hex:
        inv = await storage.get_invoice(inv_hex)
        if not inv or inv["user_id"] != r["uid"]:
            return bad("invoice_missing")
        if inv["stars"] != r["amount"]:
            return bad("amount_mismatch")
        if inv["kind"] == "boost" and catalog.boost_days(r["amount"]) is None:
            return bad("boost_tier_unknown")                          # BOOST_TIERS changed after the invoice was issued: a human decides
        return {"valid": True, "kind": inv["kind"], "ref": inv.get("profile_id") or 0, "invoice": inv_hex, "reason": None}
    old = catalog.parse_legacy_payload(r["payload"])                  # invoices issued before Step 2
    if not old or old.uid != r["uid"] or not (r["amount"] == old.stars and catalog.valid_stars(old.kind, r["amount"])):
        return bad("legacy_payload")
    return {"valid": True, "kind": old.kind, "ref": old.ref if old.kind == "unlock" else 0, "invoice": None, "reason": None}


async def _fulfil_once(r: dict) -> dict:
    cls = await _classify(r)
    days = catalog.boost_days(r["amount"]) or 1                      # boost length = the tier with exactly this price (a non-tier amount is never classified as a boost)
    res = await storage.process_payment_v2(r, cls, days)
    if res.get("status") == "user_missing":                          # a payment must never be dropped for a missing row
        await storage.upsert_user(r["uid"], r.get("username"), r.get("name"), detect_lang(r.get("lang_code")))
        res = await storage.process_payment_v2(r, cls, days)
    if res.get("status") not in ("ok", "review", "duplicate"):
        raise RuntimeError(f"unexpected process_stars_payment_v2 result: {res}")
    return res


async def _quiet(fn, *a, **k):
    try:
        await fn(*a, **k)
    except Exception:
        log.exception("non-critical step failed: %s", getattr(fn, "__name__", fn))


async def process(bot: Bot, r: dict, attempts_before: int = 0, inline_retries: int = 3) -> bool:
    """True = recorded in `payments` (delivery attempted). False = still pending in payment_inbox (worker retries)."""
    res, err = None, None
    for i in range(inline_retries):
        try:
            res = await _fulfil_once(r)
            break
        except Exception as e:
            err = f"{type(e).__name__}: {e}"[:500]
            log.exception("process_payment failed (attempt %s) charge=%s", i + 1, r["charge"])
            if i < inline_retries - 1:
                await asyncio.sleep(1 + 2 * i)
    if res is None:
        await _quiet(storage.inbox_mark, r["charge"], "failed", err, attempts_before + 1)
        return False
    await _quiet(storage.inbox_mark, r["charge"], "processed", None, attempts_before + 1)
    if res.get("status") == "ok":
        await _quiet(storage.cancel_pending_jobs, r["uid"])           # no reminders to someone who just paid
    await _quiet(storage.track, r["uid"], "paid", amount=r["amount"], plan=res.get("plan"), status=res.get("status"))
    try:
        p = await storage.get_payment(res["payment_id"]) if res.get("payment_id") else None
        if p:
            await deliver_payment(bot, p)
    except Exception:
        log.exception("delivery step failed, redeliver() will pick it up, charge=%s", r["charge"])
    return True


# ---------------- delivery ----------------
async def _tell_user(bot: Bot, uid: int, lang: str, p: dict) -> bool:
    """True = handled (sent, or the user is unreachable for good). False = transient failure, retry later."""
    status, plan = p["status"], p["plan"]
    kb = None
    if status == "ok" and plan == "unlock":
        pid = await storage.unlock_profile_id(p["id"])
        prof = await storage.get_profile_any(pid) if pid else None
        L = flows.screen_lang(prof, lang)                              # one language for the whole message
        text = t(L, "unlocked_ok" if flows.chat_url(prof) else "unlocked_nolink", name=esc(pname(prof, L)))
        kb = flows.open_chat_kb(lang, prof, upsell=True)
    elif status == "ok" and plan == "boost":
        ends = storage.parse_ts(p.get("entitlement_until")) or await storage.active_boost(uid)
        prof = await storage.last_match_profile(uid) or await storage.anchor_profile()     # the boost is not tied to a profile: open the chat of the last match
        L = flows.screen_lang(prof, lang)                              # one language for the whole message
        text = t(L, "boost_ok", date=flows.date_str(ends) if ends else "")
        ob = flows._open_btn(L, prof) if prof else None
        if not ob:                                                     # nowhere to send the user yet: say so instead of leaving a silent dead end
            text += "\n\n" + t(L, "boost_nolink")
        kb = flows.Kb(inline_keyboard=([[ob]] if ob else []) + [[flows.report_btn(L, "b", 0)]])
    elif status == "review":
        text = t(lang, "pay_review")
    else:
        return True                                                   # refunded: nothing to say
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return True
    except TelegramBadRequest:
        log.warning("cannot message user %s (bad request), giving up on the user message", uid)
        return True
    except Exception:
        log.exception("send to user failed (will retry) user=%s payment=%s", uid, p["id"])
        return False
    return True


async def _auto_ticket(uid: int, payment_id: int, kind: str) -> dict | None:
    try:
        return await storage.create_ticket(uid, kind, payment_id)
    except Exception as e:
        if not storage.is_duplicate_error(e):
            log.exception("auto ticket failed")
        return None


async def _admin_note(bot: Bot, p: dict, u: dict) -> bool:
    uid = p["user_id"]
    head = (f"user <code>{uid}</code> @{html.escape(u.get('username') or '-')} | {p['amount']} {p['currency']} | "
            f"{html.escape(str(p['plan']))} | payment #{p['id']} | charge <code>{html.escape(p['telegram_charge_id'])}</code> | "
            f"ref: {html.escape(str(u.get('ref') or '-'))}")
    if p["status"] == "ok":
        note = f"💰 <b>Paid</b>: {head}"
        try:
            c = await storage.user_context(uid)
            since = f"{c['started'].strftime('%Y-%m-%d')} ({c['days']} d ago)" if c.get("started") else "?"
            note += (f"\n🧭 context: lang {html.escape(str(c['lang']))} · ref {html.escape(str(c['ref'] or '-'))} · "
                     f"intro pick: {html.escape(str(c['opener'] or 'none'))} · cards opened: {c['cards']} · "
                     f"boost info viewed: {c['boost_info']}× · likes: {c['likes']} · messages left: {c['messages']} · started {since}")
        except Exception:
            log.exception("user_context failed")
        if p["plan"] == "unlock":
            pid = await storage.unlock_profile_id(p["id"])
            prof = await storage.get_profile_any(pid) if pid else None
            to = flows.chat_url(prof)
            note += (f"\n🔴 <b>MAX PRIORITY</b>: DM unlocked"
                     f"\n💬 <b>Chat unlock</b>: {html.escape((prof or {}).get('slug', '?'))} → {html.escape(to) if to else '⚠️ NO LINK (set chatter_username or OPERATOR_DM_USERNAME)'}")
            if not to:
                tk = await _auto_ticket(uid, p["id"], "auto_nolink")
                note += f"\n🎫 ticket #{tk['id']}" if tk else ""
        else:
            note += f"\n🚀 <b>BOOST</b> until {html.escape(str(p.get('entitlement_until') or '?')[:10])}: likes and messages of this user go first"
            try:
                mp = await storage.last_match_profile(uid) or await storage.anchor_profile()
                to = flows.chat_url(mp)
                note += (f"\n💬 Chat access with ANY matched profile; the 'Open chat' button points to "
                         f"{html.escape((mp or {}).get('slug', '?'))} → {html.escape(to) if to else '⚠️ NO LINK (set chatter_username or OPERATOR_DM_USERNAME)'}")
                if not to:                                             # the buyer got "we are preparing your link": make sure somebody follows up
                    tk = await _auto_ticket(uid, p["id"], "auto_nolink")
                    note += f"\n🎫 ticket #{tk['id']}" if tk else ""
            except Exception:
                log.exception("boost chat lookup failed")
        try:
            com = await storage.commission_for_payment(p["id"])
            if com and not com.get("voided_at"):
                note += f"\n🤝 Partner <b>{html.escape(com['code'])}</b>: +{com['commission_stars']} ⭐ ({com['commission_pct']}%)"
        except Exception:
            log.exception("commission lookup failed")
    else:
        tk = await _auto_ticket(uid, p["id"], "auto_review")
        tk_part = f", ticket #{tk['id']}" if tk else ""
        note = (f"⚠️ <b>NEEDS MANUAL REVIEW</b> ({html.escape(str(p.get('review_reason') or '?'))}): {head}\n"
                f"Recorded, NOT delivered{tk_part}. If the user was charged twice or for something undeliverable, use Refund.")
    return await alert_admin(bot, note, admin_pay_kb(uid, p["id"], p["status"] in ("ok", "review")))


async def deliver_payment(bot: Bot, p: dict) -> None:
    """Idempotent: user message and admin note are tracked separately (delivered_at / admin_notified_at)."""
    if p.get("status") == "refunded":
        return
    if p.get("delivered_at") and p.get("admin_notified_at"):
        return
    if not await storage.claim_delivery(p["id"]):
        return                                                        # someone else is on it (2 min lease)
    uid = p["user_id"]
    u = await storage.get_user(uid) or {}
    lang = u.get("lang") or "en"
    if not p.get("delivered_at"):
        if not await _tell_user(bot, uid, lang, p):
            return
        await storage.mark_delivered(p["id"])
    if not p.get("admin_notified_at") and await _admin_note(bot, p, u):
        await storage.mark_admin_notified(p["id"])


# ---------------- background safety nets (called from workers.py) ----------------
async def retry_pending(bot: Bot):
    recs, tokens = wal.take()                                         # 1) receipts parked in the local file
    failed = []
    for rec in recs:
        try:
            await storage.inbox_put(rec, "wal")
        except Exception:
            failed.append(rec)
    wal.done(tokens, failed)
    for row in await storage.inbox_pending(older_sec=30, max_attempts=MAX_INBOX_ATTEMPTS):   # 2) receipts not processed yet
        r = {"charge": row["telegram_charge_id"], "uid": row["user_id"], "payload": row["payload"], "amount": row["amount"],
             "currency": row["currency"], "recurring": row.get("is_recurring"), "raw": row.get("raw")}
        attempts = row.get("attempts") or 0
        if not await process(bot, r, attempts_before=attempts, inline_retries=1) and attempts + 1 >= MAX_INBOX_ATTEMPTS:
            await alert_admin(bot, f"❗ <b>Gave up recording a payment</b> after {MAX_INBOX_ATTEMPTS} attempts: record it manually.\n"
                                   f"{_info(r)}\npayload: <code>{html.escape(r['payload'])}</code>")


async def redeliver(bot: Bot):
    for p in await storage.undelivered(older_sec=45, newer_hours=72):
        try:
            await deliver_payment(bot, p)
        except Exception:
            log.exception("redeliver failed for payment %s", p.get("id"))


async def reconcile(bot: Bot):
    """Compare Telegram's own Stars ledger (getStarTransactions) with our tables: a payment Telegram took but we never
    heard about (crash/restart during on_paid) is recorded and delivered now."""
    global _reconcile_warned
    if not hasattr(bot, "get_star_transactions"):
        if not _reconcile_warned:
            _reconcile_warned = True
            log.warning("reconcile disabled: this aiogram version has no get_star_transactions (upgrade aiogram)")
        return
    cutoff = storage.now() - timedelta(hours=config.RECONCILE_LOOKBACK_HOURS)
    found: list[dict] = []
    offset, stop = 0, False
    for _ in range(5):
        res = await bot.get_star_transactions(offset=offset, limit=100)
        txs = list(getattr(res, "transactions", None) or [])
        if not txs:
            break
        for tx in txs:
            date = getattr(tx, "date", None)
            if date is not None:
                if date.tzinfo is None:
                    date = date.replace(tzinfo=timezone.utc)
                if date < cutoff:
                    stop = True
                    continue
            src = getattr(tx, "source", None)
            user = getattr(src, "user", None)
            payload = getattr(src, "invoice_payload", None)
            if src is None or getattr(src, "type", None) != "user" or user is None or not payload:
                continue                                              # refunds, withdrawals, gifts, ads...
            found.append({"charge": tx.id, "uid": user.id, "username": user.username, "name": user.first_name,
                          "lang_code": getattr(user, "language_code", None), "payload": payload,
                          "amount": tx.amount, "currency": "XTR", "recurring": False, "raw": {"source": "reconcile"}})
        if stop or len(txs) < 100:
            break
        offset += len(txs)
    known = await storage.known_charges([x["charge"] for x in found])
    for r in found:
        if r["charge"] in known:
            continue
        log.warning("reconcile: payment %s of user %s is in Telegram's ledger but not in our DB", r["charge"], r["uid"])
        await storage.inbox_put(r, "reconcile")
        await alert_admin(bot, f"🔎 <b>Reconcile recovered a payment</b> that was missing in the DB\n{_info(r)}")
        await process(bot, r)


# ---------------- refund ----------------
async def refund(bot: Bot, payment_id: int, note: str) -> str:
    """Admin-confirmed. Telegram first, DB second; safe to repeat (an already refunded charge is tolerated)."""
    p = await storage.get_payment(payment_id)
    if not p:
        return f"Payment #{payment_id} not found."
    if p["status"] == "refunded":
        return f"Payment #{payment_id} is already refunded."
    try:
        await bot.refund_star_payment(user_id=p["user_id"], telegram_payment_charge_id=p["telegram_charge_id"])
    except Exception as e:
        if "CHARGE_ALREADY_REFUNDED" not in str(e).upper():
            log.exception("refund_star_payment failed")
            return f"❌ Telegram refused the refund: {html.escape(str(e))[:300]}"
    try:
        res = await storage.refund_db(payment_id, note)
    except Exception:
        log.exception("refund_db failed after the Telegram refund")
        return (f"⚠️ Telegram refunded {p['amount']} ⭐ but the DB update failed. Run the refund again: "
                f"it is safe to repeat.")
    return f"✅ Payment #{payment_id} refunded ({p['amount']} ⭐). Access revoked: {'yes' if res.get('was') == 'ok' else 'nothing to revoke'}."
