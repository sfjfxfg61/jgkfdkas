"""Admin analytics (admin only): /stats [days], /sources [days], /partners, /user <id>. (/profiles and /reports live in inbox.py)"""
import html
from collections import defaultdict
from datetime import timedelta
from aiogram import Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message
import config, storage

router = Router()


def _days(c: CommandObject, default: int = 30) -> int:
    try:
        return max(1, min(365, int((c.args or "").split()[0])))
    except Exception:
        return default


def _pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f}%" if b else "–"


def _avg(total: int, n: int) -> str:
    return f"{total / n:.0f}" if n else "–"


async def _load(days: int):
    since = storage.iso(storage.now() - timedelta(days=days))
    users = await storage.fetch_all("users", "user_id,ref,lang,sales_stage,created_at", "user_id", ("created_at", since))
    ids = {u["user_id"] for u in users}
    fp = await storage.fetch_all("funnel_progress", "user_id,event", "user_id", ("first_at", since))
    reached: dict[str, set] = defaultdict(set)
    for r in fp:
        if r["user_id"] in ids:
            reached[r["event"]].add(r["user_id"])
    pays = await storage.fetch_all("payments", "id,user_id,amount,currency,plan,created_at", "id")
    return since, users, ids, reached, pays


def _step(label: str, cur: int, prev: int, total: int) -> str:
    return f"{label}: <b>{cur}</b> · {_pct(cur, prev)} of prev · {_pct(cur, total)} of all · lost {max(prev - cur, 0)}"


@router.message(Command("stats"))
async def stats(m: Message, command: CommandObject):
    if m.from_user.id != config.ADMIN_ID:
        return
    d = _days(command)
    since, users, ids, reached, pays = await _load(d)
    n = len(users)
    xtr = [p for p in pays if p["currency"] == "XTR"]
    cohort_pays = [p for p in xtr if p["user_id"] in ids]
    cohort_paid = {p["user_id"] for p in cohort_pays}
    cohort_rev = sum(p["amount"] for p in cohort_pays)
    window_rev = sum(p["amount"] for p in xtr if p["created_at"] >= since)
    started, age_ok, viewed = len(reached["start"]), len(reached["age_ok"]), len(reached["viewed"])
    invoice = reached["invoice"]
    engaged = len(invoice)
    paid = len(cohort_paid)
    plans: dict[str, list[int]] = defaultdict(list)
    for p in cohort_pays:
        plans[p["plan"]].append(p["amount"])
    langs: dict[str, int] = defaultdict(int)
    for u in users:
        langs[u.get("lang") or "?"] += 1
    lines = [f"📊 <b>Last {d} days</b> (cohort: users who started in this period)", f"Users: <b>{n}</b>", "",
             "<b>Funnel</b>  start → 18+ → saw Vika → invoice → paid",
             f"Started: <b>{started}</b>",
             _step("18+ confirmed", age_ok, started, started),
             _step("Saw Vika's card", viewed, age_ok, started),
             _step("Opened an invoice (unlock or boost)", engaged, viewed, started),
             _step("Paid", paid, engaged, started),
             f"Card → paid: {_pct(paid, viewed)}", "",
             "<b>Money</b>",
             f"Revenue (cohort): <b>{cohort_rev}</b> ⭐ · payments: {len(cohort_pays)}",
             f"Avg check: {_avg(cohort_rev, len(cohort_pays))} ⭐ · per payer: {_avg(cohort_rev, paid)} ⭐ · per user (ARPU): {_avg(cohort_rev, n)} ⭐",
             f"Stars received in period (any cohort): {window_rev} ⭐"]
    if plans:
        lines.append("By product: " + ", ".join(f"{k} {len(v)}× ({sum(v)}⭐)" for k, v in sorted(plans.items())))
    lines += ["", "Languages: " + ", ".join(f"{k}={v}" for k, v in sorted(langs.items()))]
    await m.answer("\n".join(lines))


@router.message(Command("sources"))
async def sources(m: Message, command: CommandObject):
    if m.from_user.id != config.ADMIN_ID:
        return
    d = _days(command)
    _, users, ids, reached, pays = await _load(d)
    comm = await storage.fetch_all("traffic_commissions", "payment_id,user_id,commission_stars", "payment_id")
    ref_of = {u["user_id"]: (u.get("ref") or "direct") for u in users}
    g = defaultdict(lambda: {"n": 0, "age": 0, "viewed": 0, "eng": 0, "paid": set(), "rev": 0, "comm": 0})
    for u in users:
        uid, r = u["user_id"], ref_of[u["user_id"]]
        g[r]["n"] += 1
        g[r]["age"] += uid in reached["age_ok"]
        g[r]["viewed"] += uid in reached["viewed"]
        g[r]["eng"] += uid in reached["invoice"]
    for p in pays:
        r = ref_of.get(p["user_id"])
        if r and p["currency"] == "XTR":
            g[r]["paid"].add(p["user_id"])
            g[r]["rev"] += p["amount"]
    for c in comm:
        r = ref_of.get(c["user_id"])
        if r:
            g[r]["comm"] += c["commission_stars"]
    rows = sorted(g.items(), key=lambda kv: (-kv[1]["rev"], -kv[1]["n"]))[:20]
    out = []
    for r, v in rows:
        paid = len(v["paid"])
        out.append(f"<b>{html.escape(r[:24])}</b>\n"
                   f"  {v['n']}→18+ {v['age']}→card {v['viewed']}→invoice {v['eng']}→paid {paid} ({_pct(paid, v['n'])})\n"
                   f"  {v['rev']}⭐ · check {_avg(v['rev'], paid)} · ARPU {_avg(v['rev'], v['n'])}"
                   + (f" · partner comm {v['comm']}⭐" if v["comm"] else ""))
    await m.answer(f"🧭 <b>Traffic sources, last {d} days</b>\nusers → 18+ → card → invoice → paid\n\n"
                   + ("\n".join(out) or "No data"))


@router.message(Command("partners"))
async def partners(m: Message):
    if m.from_user.id != config.ADMIN_ID:
        return
    parts = await storage.fetch_all("traffic_partners", "id,code,display_name,commission_pct,active", "id")
    comm = await storage.fetch_all("traffic_commissions", "partner_id,gross_stars,commission_stars", "payment_id")
    payouts = await storage.fetch_all("partner_payouts", "partner_id,amount_stars", "id")
    earned, gross, cnt, paid_out = defaultdict(int), defaultdict(int), defaultdict(int), defaultdict(int)
    for c in comm:
        earned[c["partner_id"]] += c["commission_stars"]
        gross[c["partner_id"]] += c["gross_stars"]
        cnt[c["partner_id"]] += 1
    for p in payouts:
        paid_out[p["partner_id"]] += p["amount_stars"]
    lines = [f"<b>{html.escape(p['display_name'])}</b> (<code>{html.escape(p['code'])}</code>){'' if p['active'] else ' ⛔'}\n"
             f"  {cnt[p['id']]} sales · gross {gross[p['id']]}⭐ · {p['commission_pct']}% → earned {earned[p['id']]}⭐ · "
             f"paid out {paid_out[p['id']]}⭐ · <b>owed {earned[p['id']] - paid_out[p['id']]}⭐</b>" for p in parts]
    await m.answer("🤝 <b>Partners (all time)</b>\n\n" + ("\n".join(lines) or "No partners"))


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
    pays = await storage.run(lambda: storage.sb().table("payments").select("amount,currency,plan,created_at")
                             .eq("user_id", uid).order("created_at", desc=True).limit(5).execute().data)
    boost = await storage.active_boost(uid)
    unlocks = ", ".join(sorted(str(i) for i in await storage.unlocked_ids(uid)))
    hist = await storage.recent_messages(uid, 6)
    h = "\n".join(f"{'👤' if x['role'] == 'user' else '🤖'} {html.escape((x['content'] or '')[:150])}" for x in hist) or "–"
    p = "\n".join(f"{x['amount']} {x['currency']} · {x['plan']} · {x['created_at'][:10]}"
                  for x in pays) or "none"
    from inbox import admin_kb
    await m.answer(
        f"<b>{html.escape(u.get('username') or u.get('first_name') or str(uid))}</b> (<code>{uid}</code>)\n"
        f"stage: {u['sales_stage']} | ref: {html.escape(str(u.get('ref') or '-'))} | lang: {u.get('lang')}\n"
        f"paid: {u.get('is_paid')} | boost until: {boost.date() if boost else '-'} | unlocked chats: {unlocks or '-'} | "
        f"paused: {u.get('automation_paused')} | blocked: {u.get('blocked')}\n"
        f"msgs: {u.get('total_messages')} today: {u.get('daily_message_count')}/{config.DAILY_LIMIT} | reminders: {u.get('reminder_stage')}\n\n"
        f"<b>Payments</b>\n{p}\n\n<b>Recent</b>\n{h}", reply_markup=admin_kb(uid))
