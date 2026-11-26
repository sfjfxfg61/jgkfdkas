import asyncio, html, logging, re
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")   # before config import: its warnings must be visible

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
import catalog, config, flows, inbox, stats, storage, workers
from flows import esc, pname
from strings import t, detect_lang, UI_LANGS

log = logging.getLogger("main")
router = Router()
GATE = ("new", "opted_out")             # users who still have to confirm 18+


def clean_ref(arg: str | None) -> str | None:
    s = re.sub(r"[^A-Za-z0-9_\-]", "", (arg or "").strip())[:64]
    return s or None


async def _drop(cb: CallbackQuery):
    """Remove the tapped card (so the chat stays clean); if Telegram refuses (message too old), just drop its keyboard."""
    try:
        await cb.message.delete()
    except Exception:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass


async def _touch(uid: int, u: dict, anchor: str):
    """The user did something: restart the single reminder chain (browsing users only, never for chatting ones)."""
    if u.get("sales_stage") != "browsing":
        return
    await storage.cancel_pending_jobs(uid)
    if u.get("reminder_stage"):
        await storage.update_user(uid, reminder_stage=0)
    await storage.schedule_followup(uid, 0, anchor)


async def _show(bot: Bot, u: dict, lang: str, p: dict, anchor: str) -> bool:
    uid = u["user_id"]
    multi = len(await storage.list_profiles()) > 1
    ok = await flows.send_card(bot, uid, lang, p, await storage.has_unlock(uid, p["id"]), multi)
    if ok:
        await _touch(uid, u, anchor)
    return ok


async def _home(bot: Bot, u: dict, lang: str, anchor: str):
    """Main screen: the anchor profile (Vika) with her like."""
    uid = u["user_id"]
    p = await storage.anchor_profile()
    if not p:
        log.error("no active profiles in the database: run migrations/001_vika_unlock_boost.sql")
        return await bot.send_message(uid, t(lang, "err_busy"))
    await storage.track(uid, "viewed", ref=u.get("ref"))
    await _show(bot, u, lang, p, anchor)


async def _gate(bot: Bot, uid: int, lang: str, first_name: str | None):
    await flows.say(bot, uid, t(lang, "greet", name=esc(first_name)), flows.age_kb(lang))


# ---------------- funnel ----------------
@router.message(CommandStart())
async def on_start(m: Message, command: CommandObject, bot: Bot):
    uid = m.from_user.id
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name,
                                      detect_lang(m.from_user.language_code), clean_ref(command.args))
        if storage.is_human_active(u):
            return
        lang = u.get("lang") or "en"
        await storage.track(uid, "start", ref=u.get("ref"))
        if (u.get("sales_stage") or "new") in GATE:
            return await _gate(bot, uid, lang, m.from_user.first_name)
        await _home(bot, u, lang, f"s{m.message_id}")


@router.callback_query(F.data.in_({"age:yes", "age:no"}))
async def on_age(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    await _drop(cb)
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u):
            return
        lang = u.get("lang") or "en"
        if cb.data == "age:no":
            await storage.update_user(uid, sales_stage="opted_out")
            await storage.track(uid, "age_no")
            return await flows.say(bot, uid, t(lang, "underage"), delay=0.3)
        if (u.get("sales_stage") or "new") not in GATE:
            return                                      # double tap
        await storage.update_user(uid, sales_stage="browsing")
        u["sales_stage"] = "browsing"
        await storage.track(uid, "age_ok", ref=u.get("ref"))
        await storage.schedule_promo(uid)               # at most one stories-channel promo per user, ever
        await _home(bot, u, lang, f"cb{cb.id}")


@router.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in GATE:
            return
        await _drop(cb)
        await _home(bot, u, u.get("lang") or "en", f"cb{cb.id}")


@router.callback_query(F.data.regexp(r"^pn:\d+$"))
async def cb_next(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in GATE:
            return
        profs = await storage.list_profiles()
        if not profs:
            return
        cur = int(cb.data[3:])
        idx = next((i for i, p in enumerate(profs) if p["id"] == cur), -1)
        nxt = profs[(idx + 1) % len(profs)]            # cycles through all active profiles
        await _drop(cb)
        await _show(bot, u, u.get("lang") or "en", nxt, f"cb{cb.id}")


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(m: Message, bot: Bot):
    uid = m.from_user.id
    if not flows.allow_message(uid):                    # flood guard: silently drop, zero DB writes
        return
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, detect_lang(m.from_user.language_code))
        lang = u.get("lang") or "en"
        n = await storage.bump_daily(u)
        if n > config.DAILY_LIMIT:                      # hard daily cap: not stored, not processed
            if n == config.DAILY_LIMIT + 1:
                await flows.say(bot, uid, t(lang, "rate_limited"), delay=0.3)
            return
        await storage.log_message(uid, "user", m.text)
        if storage.is_human_active(u):
            return
        stage = u.get("sales_stage") or "new"
        if stage in GATE:
            return await _gate(bot, uid, lang, m.from_user.first_name)
        if stage == "chatting":                         # chat is handled by the chatter outside the bot: point the way
            pid = await storage.last_unlock_profile(uid)
            p = await storage.get_profile_any(pid) if pid else None
            if p:
                return await flows.say(bot, uid, t(lang, "chat_open_hint", name=esc(pname(p, lang))), flows.open_chat_kb(lang, p))
        await _home(bot, u, lang, f"m{m.message_id}")


@router.message(Command("stop"))
async def on_stop(m: Message):
    uid = m.from_user.id
    u = await storage.get_user(uid)
    if not u:
        return
    await storage.cancel_pending_jobs(uid)
    fields = {"stories_promo_at": storage.iso(storage.now())}      # also silences the one-off stories promo
    if u.get("sales_stage") != "chatting":
        fields["sales_stage"] = "opted_out"
    await storage.update_user(uid, **fields)
    await m.answer(t(u.get("lang") or "en", "stopped"))


@router.message(Command("lang"))
async def on_lang(m: Message, command: CommandObject):
    u = await storage.get_user(m.from_user.id)
    lang = (u or {}).get("lang") or detect_lang(m.from_user.language_code)
    await m.answer(t(lang, "lang_pick"), reply_markup=flows.lang_kb())


@router.callback_query(F.data.regexp(r"^lang:[a-z]{2}$"))
async def cb_lang(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    code = cb.data[5:]
    uid = cb.from_user.id
    if code not in UI_LANGS:
        return
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u:
            return
        await storage.set_lang(uid, code)
        await _drop(cb)
        await bot.send_message(uid, t(code, "lang_set"))
        if (u.get("sales_stage") or "new") not in GATE and not storage.is_human_active(u):
            await _home(bot, {**u, "lang": code}, code, f"cb{cb.id}")


# ---------------- payments (Telegram Stars) ----------------
@router.callback_query(F.data.regexp(r"^buy:(unlock:\d+|boost)$"))
async def cb_buy(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or (u.get("sales_stage") or "new") in GATE:
            return
        lang = u.get("lang") or "en"
        parts = cb.data.split(":")
        if parts[1] == "boost":
            ends = await storage.active_boost(uid)
            if ends:
                return await bot.send_message(uid, t(lang, "boost_active", date=flows.date_str(ends)))
            title = t(lang, "invoice_boost_title")
            desc = t(lang, "invoice_boost_desc", days=config.BOOST_DAYS)
            payload, amount, plan = catalog.build_payload("boost", 0, uid), config.BOOST_PRICE, "boost"
        else:
            p = await storage.get_profile(int(parts[2]))
            if not p:
                return await bot.send_message(uid, t(lang, "err_unavailable"))
            if await storage.has_unlock(uid, p["id"]):
                return await bot.send_message(uid, t(lang, "already_unlocked", name=esc(pname(p, lang))),
                                              reply_markup=flows.open_chat_kb(lang, p))
            name = pname(p, lang)                       # invoice text is plain (no HTML)
            title = t(lang, "invoice_unlock_title", name=name)
            desc = t(lang, "invoice_unlock_desc", name=name)
            payload, amount, plan = catalog.build_payload("unlock", p["id"], uid), config.UNLOCK_PRICE, "unlock"
        await storage.track(uid, "invoice", ref=u.get("ref"), plan=plan)
        await bot.send_invoice(chat_id=uid, title=title[:32], description=desc[:255], payload=payload, currency="XTR",
                               prices=[LabeledPrice(label=title[:32], amount=amount)])


async def _validate_checkout(q: PreCheckoutQuery) -> str | None:
    """Returns a strings.py key describing the problem, or None when the order is valid."""
    parsed = catalog.parse_payload(q.invoice_payload)
    if not parsed or q.currency != "XTR" or parsed.uid != q.from_user.id:
        return "err_invalid"
    if q.total_amount != catalog.price(parsed.kind) or parsed.stars != q.total_amount:
        return "err_price"
    uid = q.from_user.id
    if parsed.kind == "unlock":
        if not await storage.get_profile(parsed.ref):
            return "err_unavailable"
        if await storage.has_unlock(uid, parsed.ref):
            return "err_already"
    elif await storage.active_boost(uid):
        return "err_already"
    return None


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    """Last gate before Telegram takes the Stars (must answer within 10s)."""
    lang = detect_lang(q.from_user.language_code)
    try:
        u = await storage.get_user(q.from_user.id)
        lang = (u or {}).get("lang") or lang
        key = await _validate_checkout(q)
    except Exception:
        log.exception("pre_checkout failed for %s", q.from_user.id)
        key = "err_busy"
    if key:
        log.warning("pre_checkout rejected: user=%s payload=%r amount=%s %s -> %s",
                    q.from_user.id, q.invoice_payload, q.total_amount, q.currency, key)
    await q.answer(ok=key is None, error_message=t(lang, key) if key else None)


async def _alert_admin(bot: Bot, text: str, uid: int | None = None):
    try:
        await bot.send_message(config.ADMIN_ID, text, reply_markup=inbox.admin_kb(uid) if uid else None)
    except Exception:
        log.exception("could not notify admin")


async def _deliver(bot: Bot, uid: int, lang: str, kind: str, ref: int, res: dict):
    if kind == "unlock":
        p = await storage.get_profile_any(ref)
        name = esc(pname(p, lang))
        text = t(lang, "unlocked_ok" if flows.chat_url(p) else "unlocked_nolink", name=name)
        await bot.send_message(uid, text, reply_markup=flows.open_chat_kb(lang, p))
    else:
        ends = storage.parse_ts(res.get("ends_at")) or await storage.active_boost(uid)
        text = t(lang, "boost_ok", date=flows.date_str(ends) if ends else "")
        await bot.send_message(uid, text, reply_markup=flows.Kb(inline_keyboard=[[flows.report_btn(lang, "b", 0)]]))
    await storage.log_message(uid, "assistant", text)


@router.message(F.successful_payment)
async def on_paid(m: Message, bot: Bot):
    """Money is already taken at this point: NEVER drop the payment. The DB write is one atomic, idempotent RPC."""
    sp, uid = m.successful_payment, m.from_user.id
    charge = sp.telegram_payment_charge_id
    parsed = catalog.parse_payload(sp.invoice_payload)
    valid = bool(parsed and sp.currency == "XTR" and parsed.uid == uid
                 and sp.total_amount == parsed.stars == catalog.price(parsed.kind))
    kind = parsed.kind if valid else "unknown"            # unknown => recorded, NOT granted, admin reviews manually
    ref = parsed.ref if valid and kind == "unlock" else 0
    u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, detect_lang(m.from_user.language_code))
    lang = u.get("lang") or "en"
    res, retried = None, False
    for attempt in range(3):
        try:
            res = await storage.process_payment(uid, charge, sp.invoice_payload, sp.total_amount, sp.currency,
                                                kind, ref, config.BOOST_DAYS)
            break
        except Exception:
            retried = True
            log.exception("process_payment failed (attempt %s) user=%s charge=%s", attempt + 1, uid, charge)
            await asyncio.sleep(1 + attempt * 2)
    info = (f"user <code>{uid}</code> @{html.escape(m.from_user.username or '-')} | {sp.total_amount} {sp.currency} | "
            f"kind: {kind} | charge: <code>{html.escape(charge)}</code>")
    if res is None:                                       # DB unreachable: nothing recorded, tell the admin everything needed
        await _alert_admin(bot, f"❗ <b>Payment NOT recorded</b> (DB error)\n{info}\npayload: <code>{html.escape(sp.invoice_payload)}</code>", uid)
        return await m.answer(t(lang, "pay_review"))
    status = res.get("status")
    if status == "duplicate":
        if not retried:
            return                                        # Telegram re-delivered an already processed payment
        status = "ok"                                     # our own earlier attempt committed but its reply was lost: just deliver
    await storage.cancel_pending_jobs(uid)
    await storage.track(uid, "paid", amount=sp.total_amount, ref=u.get("ref"), plan=kind)
    note = f"💰 Paid: {info} | ref: {html.escape(str(u.get('ref') or '-'))}"
    if status == "ok" and kind in ("unlock", "boost"):
        try:
            await _deliver(bot, uid, lang, kind, ref, res)
        except Exception:
            log.exception("delivery failed for %s charge=%s", uid, charge)
            note += "\n❗ Payment recorded but the confirmation message failed: contact the user."
        if kind == "unlock":
            p = await storage.get_profile_any(ref)
            to = flows.chat_url(p)
            note += (f"\n💬 <b>Chat unlock</b>: {html.escape((p or {}).get('slug', '?'))} → chatter: {html.escape(to) if to else '⚠️ NONE (set chatter_username or OPERATOR_DM_USERNAME)'}")
        else:
            note += f"\n🚀 <b>Boost</b> until {html.escape(str(res.get('ends_at') or '?')[:10])}"
    else:
        note += f"\n⚠️ <b>NEEDS MANUAL REVIEW</b>: {html.escape(str(status))}. Payment is recorded, nothing was delivered."
        try:
            await m.answer(t(lang, "pay_review"))
        except Exception:
            log.exception("pay_review message failed")
    if res.get("partner_code"):
        note += f"\n🤝 Partner <b>{html.escape(res['partner_code'])}</b>: +{res.get('commission_stars')} ⭐ ({res.get('commission_pct')}%)"
    await _alert_admin(bot, note, uid)


# ---------------- infra ----------------
async def health(_):
    return web.Response(text="ok")


async def main():
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_routers(inbox.router, stats.router, router)
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
    worker = asyncio.create_task(workers.worker_loop(bot))
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
