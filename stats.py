"""Admin analytics (admin only): /stats [days], /sources [days], /partners, /payout, /user <id>.
(/audience, /profiles, /reports, /refund live in inbox.py.) All numbers come from analytics.py (unit-tested, pure).
History is never reset: every report reads the full tables; statuses (refunded / review) change how a payment is counted,
nothing is deleted."""
import html
from datetime import timedelta
from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import analytics as an
import config, storage

router = Router()
MSG_LIMIT = 3900


def _days(c: CommandObject, default: int = 30) -> int:
    try:
        return max(1, min(365, int((c.args or "").split()[0])))
    except Exception:
        return default


async def _send(m: Message, text: str):
    """Telegram caps a message at 4096 characters: split on line breaks."""
    chunk = ""
    for line in text.split("\n"):
        if len(chunk) + len(line) + 1 > MSG_LIMIT:
            await m.answer(chunk)
            chunk = ""
        chunk += line + "\n"
    if chunk.strip():
        await m.answer(chunk)


async def load(days: int) -> dict:
    """Cohort = users who started in the last `days` days; money = payments of the period (any user)."""
    since_dt = storage.now() - timedelta(days=days)
    since = storage.iso(since_dt)
    users = await storage.fetch_all("users", "user_id,ref,lang,opener,created_at", "user_id", ("created_at", since))
    ids = {u["user_id"] for u in users}
    fp = await storage.fetch_all("funnel_progress", "user_id,event", "user_id,event", ("first_at", since))
    reached: dict[str, set] = {}
    for r in fp:
        if r["user_id"] in ids:
            reached.setdefault(r["event"], set()).add(r["user_id"])
    pays = await storage.fetch_all("payments", "id,user_id,amount,currency,plan,status,created_at", "id", ("created_at", since))
    comm = await storage.fetch_all("traffic_commissions", "payment_id,partner_id,user_id,gross_stars,commission_stars,voided_at",
                                   "payment_id", ("created_at", since))
    inv = await storage.fetch_all("invoices", "id,user_id,kind,profile_id,status,created_at", "id", ("created_at", since))
    unlocks = await storage.fetch_all("chat_unlocks", "id,payment_id,profile_id", "id", ("created_at", since))
    profiles = await storage.fetch_all("profiles", "id,slug", "id")
    views = await storage.profile_card_views(since_dt)
    return {"since": since_dt, "users": users, "ids": ids, "reached": reached, "pays": pays, "comm": comm, "inv": inv,
            "unlock_profile": {u["payment_id"]: u["profile_id"] for u in unlocks}, "profiles": profiles, "views": views}


def _n(reached: dict, event: str) -> int:
    return len(reached.get(event, ()))


def _gate_line(reached: dict) -> str:
    shown, checked = _n(reached, "gate_shown"), _n(reached, "gate_check")
    return f"Entry gate: welcome shown {shown} → pressed Check {checked} ({an.pct(checked, shown)}) · welcome texts: /gatestats"


def _crush_line(reached: dict) -> str:
    c, lk, mt, inv, paid = (_n(reached, e) for e in ("crush", "like", "match", "invoice", "paid"))
    return (f"Crush message: sent {c} → like {lk} ({an.pct(lk, c)}) → approved {mt} → invoice {inv} → paid {paid} "
            f"(like and later steps count users from the period, not only those who got the crush)")


@router.message(Command("stats"))
async def stats(m: Message, command: CommandObject):
    if m.from_user.id != config.ADMIN_ID:
        return
    days = _days(command)
    d = await load(days)
    aud = await storage.audience_snapshot(config.ACTIVE_DAYS)
    f = an.funnel(d["users"], d["reached"], d["pays"])
    rev = an.revenue(d["pays"], d["comm"])
    coh = an.revenue([p for p in d["pays"] if p["user_id"] in d["ids"]], d["comm"])
    inv = an.invoices_summary(d["inv"], config.INVOICE_TTL_HOURS, storage.now(), storage.parse_ts)
    prod, langs, openers = an.by_product(d["pays"]), an.by_lang(d["users"], d["pays"]), an.by_opener(d["users"], d["pays"])
    profs = an.by_profile(d["profiles"], d["views"], d["pays"], d["unlock_profile"])

    L = [f"📊 <b>Stats · last {days} d</b>", "",
         "👥 <b>Audience</b> (all time, history kept)",
         f"Total <b>{aud.get('total', 0)}</b> · active ≤{config.ACTIVE_DAYS} d <b>{aud.get('active', 0)}</b> · "
         f"inactive <b>{aud.get('inactive', 0)}</b> · blocked the bot <b>{aud.get('blocked', 0)}</b>", "",
         f"🔻 <b>Funnel</b> (users who started in the period: {f['users']})",
         f"Started {f['started']} → 18+ {f['age_ok']} ({an.pct(f['age_ok'], f['started'])}) → first screen {f['viewed']} "
         f"({an.pct(f['viewed'], f['age_ok'])}) → invoice {f['invoice']} ({an.pct(f['invoice'], f['viewed'])}) → "
         f"paid {f['paid']} ({an.pct(f['paid'], f['invoice'])})",
         f"Said “No” to 18+: {f['age_no']} · intro: picked {f['picked']}, skipped {f['skipped']}",
         _gate_line(d["reached"]), _crush_line(d["reached"]), "",
         "💰 <b>Revenue, Stars</b> (payments in the period)",
         f"Gross received <b>{rev['gross']}</b> = valid {rev['valid']} + refunded {rev['refunded']} + on hold {rev['on_hold']}",
         f"Partner commissions −{rev['commission']} → <b>net {rev['net']}</b>",
         f"Valid payments {rev['n_ok']} · avg check {rev['avg_check']} · refunded {rev['n_refunded']} · on hold {rev['n_hold']}",
         f"Cohort: ARPU {an.avg(coh['valid'], f['users'])} · ARPPU {an.avg(coh['valid'], coh['payers'])} "
         f"({coh['payers']} paying of {f['users']})", "",
         "🧾 <b>Invoices</b> (created in the period)"]
    for key in ("all", "unlock", "boost"):
        b = inv[key]
        L.append(f"{key}: {b['created']} created · {b['paid']} paid · {b['pending']} still payable · {b['lapsed']} lapsed → "
                 f"unpaid {b['unpaid_share']} (of settled: {b['settled_unpaid_share']})")
    L += ["", "🧩 <b>By product</b>"]
    for plan in ("unlock", "boost"):
        x = prod.get(plan, {"ok": 0, "valid": 0, "refunded": 0, "refunded_stars": 0, "hold": 0})
        L.append(f"{plan}: {x['ok']} valid · {x['valid']} ⭐ · refunded {x['refunded']} ({x['refunded_stars']} ⭐) · on hold {x['hold']}")
    L += ["", "🌍 <b>By language</b> (cohort)"]
    for x in langs[:10]:
        L.append(f"{html.escape(x['lang'])}: {x['n']} users · {x['payers']} paid · {x['rev']} ⭐ · ARPU {an.avg(x['rev'], x['n'])}")
    L += ["", "👋 <b>Intro pick → payment</b> (cohort)"]
    for x in openers:
        L.append(f"{x['opener'] or 'no answer'}: {x['n']} users · {x['payers']} paid ({an.pct(x['payers'], x['n'])}) · {x['rev']} ⭐")
    L += ["", "👤 <b>By profile</b>"]
    for x in profs[:10]:
        L.append(f"{html.escape(x['slug'])}: {x['viewers']} viewers · {x['unlocks']} unlocks ({an.pct(x['unlocks'], x['viewers'])}) · "
                 f"{x['rev']} ⭐ · refunded {x['refunded']}")
    L += ["", "<i>Stars as recorded in the bot; Telegram's own fee / payout rate is not included. /sources · /partners · /audience</i>"]
    await _send(m, "\n".join(L))


@router.message(Command("sources"))
async def sources(m: Message, command: CommandObject):
    if m.from_user.id != config.ADMIN_ID:
        return
    days = _days(command)
    d = await load(days)
    rows = an.by_ref(d["users"], d["reached"], d["pays"], d["comm"])
    if not rows:
        return await m.answer("No data in this period.")
    L = [f"🔗 <b>Sources · last {days} d</b> (users who started in the period; valid payments only)", ""]
    for r in rows[:20]:
        L.append(f"<b>{html.escape(r['ref'])}</b>: {r['n']} users · 18+ {an.pct(r['age'], r['n'])} · invoice {r['inv']} · "
                 f"paid {r['payers']} ({an.pct(r['payers'], r['n'])}) · {r['rev']} ⭐ − comm {r['comm']} = <b>{r['net']}</b>")
    await _send(m, "\n".join(L))


async def _ledger() -> list[dict]:
    partners = await storage.fetch_all("traffic_partners", "*", "id")
    comm = await storage.fetch_all("traffic_commissions", "payment_id,partner_id,user_id,gross_stars,commission_stars,voided_at", "payment_id")
    status: dict[int, str] = {}
    ids = [c["payment_id"] for c in comm]
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        rows = await storage.run(lambda c=chunk: storage.sb().table("payments").select("id,status").in_("id", c).execute().data)
        status.update({r["id"]: r.get("status") for r in rows})
    payouts = await storage.fetch_all("partner_payouts", "id,partner_id,amount_stars,created_at", "id")
    return an.partner_ledger(partners, comm, status, payouts)


@router.message(Command("partners"))
async def partners(m: Message):
    if m.from_user.id != config.ADMIN_ID:
        return
    led = await _ledger()
    if not led:
        return await m.answer("No partners yet.")
    L = ["🤝 <b>Partners</b> (all time; commission counts only valid payments: no review, no refunds)", ""]
    for d in sorted(led, key=lambda x: -x["owed"]):
        p = d["partner"]
        owed = d["owed"]
        owed_txt = f"<b>{owed}</b> ⭐ to pay" if owed >= 0 else f"<b>{owed}</b> ⭐ (overpaid: a refund came after a payout)"
        last = f" (last {str(d['last_payout'])[:10]})" if d["last_payout"] else ""
        L.append(f"<b>{html.escape(p['code'])}</b> · {html.escape(p['display_name'])} · {p['commission_pct']}%{'' if p.get('active') else ' · inactive'}\n"
                 f"  sales {d['sales']} · gross {d['gross']} · earned {d['earned']} · voided {d['voided']} ({d['voided_n']}) · "
                 f"paid out {d['paid_out']}{last}\n  → {owed_txt}")
    L += ["", "Record a payout you made: /payout &lt;code&gt; &lt;stars&gt; [note]"]
    await _send(m, "\n".join(L))


@router.message(Command("payout"))
async def payout(m: Message, command: CommandObject):
    """/payout <code> <stars> [note]: records a payout in the ledger (the Stars themselves are sent by you, outside the bot)."""
    if m.from_user.id != config.ADMIN_ID:
        return
    parts = (command.args or "").split(None, 2)
    if len(parts) < 2 or not parts[1].isdigit() or int(parts[1]) <= 0:
        return await m.answer("Usage: /payout &lt;code&gt; &lt;stars&gt; [note]")
    partner = await storage.get_partner(parts[0])
    if not partner:
        return await m.answer("Partner not found.")
    amount = int(parts[1])
    earned, paid = await storage.partner_owed(partner["id"])
    owed = earned - paid
    if amount > owed:
        return await m.answer(f"❌ {html.escape(partner['code'])}: owed is {owed} ⭐ (earned {earned} − paid {paid}); {amount} is more than that.")
    await m.answer(f"Record a payout of <b>{amount}</b> ⭐ to <b>{html.escape(partner['code'])}</b>? Owed now: {owed} ⭐ → {owed - amount} ⭐ after.\n"
                   f"This only records it; send the Stars yourself.",
                   reply_markup=Kb(inline_keyboard=[[Btn(text="✅ Record", callback_data=f"adm:po:{partner['id']}:{amount}"),
                                                     Btn(text="Cancel", callback_data="adm:noop:0")]]))


@router.message(Command("user"))
async def user(m: Message, command: CommandObject):
    if m.from_user.id != config.ADMIN_ID:
        return
    try:
        uid = int((command.args or "").strip())
    except ValueError:
        return await m.answer("Usage: /user &lt;telegram_id&gt;")
    u = await storage.get_user(uid)
    if not u:
        return await m.answer("Not found")
    pays = await storage.user_payments(uid, 5)
    boost = await storage.active_boost(uid)
    unlocks = ", ".join(sorted(str(i) for i in await storage.unlocked_ids(uid)))
    p = "\n".join(f"#{x['id']} {x['amount']} {x['currency']} · {x['plan']} · {x.get('status') or 'ok'} · {x['created_at'][:10]}"
                  for x in pays) or "none"
    ctx = await storage.user_context(uid)
    from inbox import admin_kb
    await m.answer(
        f"<b>{html.escape(u.get('username') or u.get('first_name') or str(uid))}</b> (<code>{uid}</code>)\n"
        f"stage: {u['sales_stage']} | ref: {html.escape(str(u.get('ref') or '-'))} | lang: {u.get('lang')} | intro pick: {ctx['opener'] or '-'}\n"
        f"paid: {u.get('is_paid')} | boost until: {boost.date() if boost else '-'} | unlocked chats: {unlocks or '-'} | "
        f"paused: {u.get('automation_paused')} | blocked by admin: {'yes' if u.get('banned_at') else 'no'} | blocked the bot: {u.get('blocked')}{' since ' + str(u['blocked_at'])[:10] if u.get('blocked') and u.get('blocked_at') else ''} | "
        f"18+: {str(u.get('age_confirmed_at') or '-')[:10]} | opted out of reminders: {'yes' if u.get('marketing_opt_out_at') else 'no'}\n"
        f"cards opened: {ctx['cards']} · boost info: {ctx['boost_info']}× · likes: {ctx['likes']} · messages left: {ctx['messages']} · started: "
        f"{str(ctx['started'] or '-')[:10]}\n"
        f"msgs: {u.get('total_messages')} today: {u.get('daily_message_count')}/{config.DAILY_LIMIT} | reminders: {u.get('reminder_stage')}\n\n"
        f"<b>Payments</b> (refund: /refund id)\n{p}", reply_markup=admin_kb(uid))
