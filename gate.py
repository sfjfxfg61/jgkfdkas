"""Entry gate, first "crush" message, welcome-text A/B test and the admin's start preview.

Flow for a new user:  /start -> 18+ question -> WELCOME (one of three texts) with [Subscribe] [Check access]
  -> first tap on "Check access": "Checking..." for GATE_CHECK_DELAY_SEC, then the feed opens (open_feed)
  -> FIRST_LIKE_DELAY_SEC later the worker sends the "new crush" message (workers.handle_first_like)
  -> like back -> the admin approves -> the Boost menu (flows.card_kb "matched").

The channel link is a private join-request link, so Telegram cannot tell the bot who really joined: "Check access" is a
soft check (it never verifies membership). The honest measurable signals are: pressed Check, what the user did afterwards,
and (only if the bot is an admin of the channel) the join requests it receives (on_join_request).

A/B test: users.experiment_variant ('a' | 'b' | 'c') = the welcome text. Score = (pressed Check + did something real) / shown.
Until every text was shown GATE_MIN_SAMPLES times they are balanced; after that the leader gets the traffic, except
GATE_EXPLORE_PCT % who still get a random text.
"""
import asyncio, logging, random, time
from datetime import timedelta
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, ChatJoinRequest, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, payments, storage
from strings import t, ui_lang, detect_lang, UI_LANGS

log = logging.getLogger("gate")
router = Router()
VARIANTS = ("a", "b", "c")
PREVIEW_CRUSH_SEC = 6            # the sandbox shows the delayed messages quickly
PREVIEW_MATCH_SEC = 3
STATS_TTL = 300.0


# ---------------- A/B: pure choice + cached statistics ----------------
def score(s: dict) -> float:
    """Share of the users who got this text and then pressed Check, plus the share who then did something real."""
    shown = s.get("shown", 0)
    return (s.get("checked", 0) + s.get("active", 0)) / shown if shown else 0.0


def choose_variant(st: dict[str, dict], rnd=random) -> str:
    shown = {v: st.get(v, {}).get("shown", 0) for v in VARIANTS}
    low = [v for v in VARIANTS if shown[v] < config.GATE_MIN_SAMPLES]
    if low:                                                     # warm-up: the least shown text goes next, so all three fill evenly
        return min(low, key=lambda v: (shown[v], v))
    if rnd.random() * 100 < config.GATE_EXPLORE_PCT:            # keep testing: a text that looks worse may have been unlucky
        return rnd.choice(VARIANTS)
    return max(VARIANTS, key=lambda v: (score(st.get(v, {})), -VARIANTS.index(v)))


_cache: tuple[float, dict] = (float("-inf"), {})


async def variant_stats(fresh: bool = False) -> dict:
    global _cache
    if fresh or time.monotonic() - _cache[0] > STATS_TTL:
        try:
            _cache = (time.monotonic(), await storage.gate_variant_stats())
        except Exception:
            log.exception("gate_variant_stats failed, using the last numbers")
            if not _cache[1]:
                return {}
    return _cache[1]


# ---------------- the gate screen ----------------
def gate_kb(L: str, variant: str = "a", preview: bool = False) -> Kb:
    check = f"pv:chk:{L}:{variant}" if preview else "gt:chk"
    rows = [[Btn(text=t(L, "btn_gate_join"), url=config.STORIES_CHANNEL_URL)], [Btn(text=t(L, "btn_gate_check"), callback_data=check)]]
    return Kb(inline_keyboard=rows + ([[EXIT_BTN]] if preview else []))


async def show_gate(bot: Bot, u: dict, lang: str) -> bool:
    uid = u["user_id"]
    L = ui_lang(lang)
    v = u.get("experiment_variant")
    if v not in VARIANTS:                                       # the text is chosen once and then kept for this user
        v = choose_variant(await variant_stats())
        await storage.update_user(uid, experiment_variant=v)
        u["experiment_variant"] = v
    await storage.track(uid, "gate_shown", variant=v, ref=u.get("ref"))
    return await flows.say(bot, uid, t(L, f"gate_{v}"), gate_kb(L, v), delay=0.8)


async def open_feed(bot: Bot, u: dict, lang: str, anchor: str):
    """After the gate: other profiles if there are any (neutral cards), else a short waiting line. The anchor's like arrives
    later as the 'new crush' message, never as the first screen."""
    uid = u["user_id"]
    await storage.track(uid, "viewed", ref=u.get("ref"))
    others = [p for p in await flows.browsable() if not p.get("is_anchor")]
    if not (others and await flows.show(bot, u, lang, others[0], anchor)):
        await flows.say(bot, uid, t(lang, "feed_wait"), delay=0.6)
    when = storage.now() + timedelta(seconds=config.FIRST_LIKE_DELAY_SEC)
    await storage.schedule_job(uid, "first_like", when, f"firstlike:{uid}")      # one per user, ever


async def _drop(cb: CallbackQuery):
    try:
        await cb.message.delete()
    except Exception:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass


@router.callback_query(F.data == "gt:chk")
async def cb_check(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in flows.AGE_PENDING:
            return
        if u.get("gate_passed_at"):                             # a stale button: the user is already through
            return await _drop(cb)
        lang = u.get("lang") or "en"
        try:
            await cb.message.edit_text(t(lang, "gate_checking"), reply_markup=None)
        except Exception:
            pass
        await asyncio.sleep(config.GATE_CHECK_DELAY_SEC)        # the micro-pause: "Checking..." is visible for a moment
        stamp = storage.iso(storage.now())
        await storage.update_user(uid, gate_passed_at=stamp)
        u["gate_passed_at"] = stamp
        await storage.track(uid, "gate_check", variant=u.get("experiment_variant"), ref=u.get("ref"))
        await _drop(cb)
        await open_feed(bot, u, lang, f"cb{cb.id}")


@router.chat_join_request()
async def on_join_request(ev: ChatJoinRequest):
    """Only fires when the bot is an admin of the channel (with the right to invite). A real signal, unlike the Check button."""
    try:
        u = await storage.get_user(ev.from_user.id)
        if u:
            await storage.track(u["user_id"], "channel_join_request", variant=u.get("experiment_variant"))
    except Exception:
        log.exception("join request tracking failed")


# ---------------- admin: statistics of the welcome texts ----------------
def _admin(uid: int) -> bool:
    return uid == config.ADMIN_ID


def _pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f}%" if b else "-"


@router.message(Command("gatestats"))
async def cmd_gatestats(m: Message):
    if not _admin(m.from_user.id):
        return
    st = await variant_stats(fresh=True)
    lines = ["📊 <b>Welcome texts (A/B)</b>", "<i>shown = got the text · checked = pressed “Check access” · active = then liked / wrote / opened the boost / paid</i>", ""]
    ready = all(st.get(v, {}).get("shown", 0) >= config.GATE_MIN_SAMPLES for v in VARIANTS)
    best = max(VARIANTS, key=lambda v: (score(st.get(v, {})), -VARIANTS.index(v))) if ready else None
    for v in VARIANTS:
        s = st.get(v, {"shown": 0, "checked": 0, "active": 0, "requested": 0})
        lines.append(f"{'🏆' if v == best else '▫️'} <b>{v.upper()}</b>: shown {s['shown']} · checked {s['checked']} ({_pct(s['checked'], s['shown'])}) · "
                     f"active {s['active']} ({_pct(s['active'], s['shown'])}) · join requests {s['requested']} · score {score(s):.2f}")
    if best:
        lines.append(f"\nPriority: <b>{best.upper()}</b> gets {100 - config.GATE_EXPLORE_PCT}% of new users, the rest is random.")
    else:
        lines.append(f"\nWarm-up: every text is shown {config.GATE_MIN_SAMPLES} times first, evenly. Then the leader gets the priority.")
    lines.append("\n<i>The channel button is a link: its taps cannot be counted. Join requests are counted only if the bot is an admin of the channel.</i>")
    await m.answer("\n".join(lines))


# ---------------- admin: /adminstart sandbox ----------------
EXIT_BTN = Btn(text="⛔ Exit preview (admin)", callback_data="pv:exit")
_tasks: dict[int, list[asyncio.Task]] = {}


def _later(uid: int, delay: float, fn):
    async def _run():
        try:
            await asyncio.sleep(delay)
            await fn()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("preview step failed")
    _tasks.setdefault(uid, []).append(asyncio.create_task(_run()))


def _cancel(uid: int):
    for task in _tasks.pop(uid, []):
        task.cancel()


def _pv(rows: list) -> Kb:
    return Kb(inline_keyboard=rows + [[EXIT_BTN]])


@router.message(Command("adminstart"))
async def cmd_adminstart(m: Message, command: CommandObject, bot: Bot):
    """Shows the admin the start exactly as a new user sees it. Nothing is written: no user row, no events, no jobs."""
    if not _admin(m.from_user.id):
        return
    uid = m.from_user.id
    args = (command.args or "").lower().split()
    lang = next((a for a in args if a in UI_LANGS), None) or ui_lang(detect_lang(m.from_user.language_code))
    v = next((a for a in args if a in VARIANTS), "a")
    _cancel(uid)
    note = (f"🔍 <b>Preview of the start</b> · language <b>{lang}</b> · welcome text <b>{v.upper()}</b>\n"
            "Nothing is saved: no user row, no events, no reminders. The bottom row of every screen is yours; everything above it is exactly what a user sees.\n"
            "Other views: /adminstart ru b · /adminstart de c (languages en de uk ru, texts a b c). /adminexit leaves.\n"
            "Boost buttons open a REAL invoice: pay the cheapest tier, then press Refund on the payment note. 🧪 shows the after-payment message without money.")
    if not config.STORIES_CHANNEL_URL:
        note += "\n⚠️ STORIES_CHANNEL_URL is not set: users would skip the gate."
    elif not flows.stories_ok(lang):
        note += "\n⚠️ STORIES_CHANNEL_LANGS excludes this language: users would skip the gate."
    await m.answer(note)
    kb = _pv([[Btn(text=t(lang, "btn_age_yes"), callback_data=f"pv:age:{lang}:{v}"), Btn(text=t(lang, "btn_age_no"), callback_data=f"pv:no:{lang}:{v}")]])
    await flows.say(bot, uid, t(lang, "greet", name=flows.esc(m.from_user.first_name)), kb, delay=0.2)


@router.message(Command("adminexit"))
async def cmd_adminexit(m: Message):
    if _admin(m.from_user.id):
        _cancel(m.from_user.id)
        await m.answer("✅ Preview closed. Nothing was saved.")


async def _pv_feed(bot: Bot, uid: int, L: str):
    """The screen after 'Check access' in the sandbox + the delayed crush."""
    others = [p for p in await flows.browsable() if not p.get("is_anchor")]
    if others:
        p = others[0]
        text, LL = flows.card_text(L, p, "new", None)
        kb = _pv([[Btn(text=t(LL, "btn_like"), callback_data=f"pv:lk:{LL}"), Btn(text=t(LL, "btn_next"), callback_data=f"pv:nx:{LL}")],
                  [Btn(text=t(LL, "btn_message"), callback_data=f"pv:msg:{LL}"), Btn(text=t(LL, "btn_report"), callback_data="noop")]])
        await flows._photo_or_text(bot, uid, p, text, kb)
    else:
        await bot.send_message(uid, t(L, "feed_wait"), reply_markup=_pv([]))
    anchor = await storage.anchor_profile()
    if not anchor:
        return await bot.send_message(uid, "⚠️ There is no anchor profile: the crush message cannot be shown.")

    async def _crush():
        LL = flows.screen_lang(anchor, L)
        kb = flows.crush_kb(LL, anchor, preview=True)
        kb.inline_keyboard.append([EXIT_BTN])
        await flows._photo_or_text(bot, uid, anchor, t(LL, "crush", name=flows.esc(flows.pname(anchor, LL))), kb)
    _later(uid, PREVIEW_CRUSH_SEC, _crush)


async def _pv_match(bot: Bot, uid: int, L: str):
    anchor = await storage.anchor_profile()
    if not anchor:
        return
    text, LL = flows.card_text(L, anchor, "matched", None)
    rows = flows.tier_rows(LL, preview=True) + [[Btn(text=t(LL, "btn_message"), callback_data=f"pv:msg:{LL}")], [Btn(text=t(LL, "btn_report"), callback_data="noop")],
                                               [Btn(text="🧪 Demo: message after payment (no money)", callback_data=f"pv:demo:{LL}")]]
    await flows._photo_or_text(bot, uid, anchor, text, _pv(rows))


@router.callback_query(F.data.startswith("pv:"))
async def cb_preview(cb: CallbackQuery, bot: Bot):
    if not _admin(cb.from_user.id):
        return await cb.answer("Not allowed", show_alert=True)
    uid = cb.from_user.id
    parts = cb.data.split(":")
    act = parts[1]
    lang = next((x for x in parts[2:] if x in UI_LANGS), "en")
    v = next((x for x in parts[2:] if x in VARIANTS), "a")
    if act == "exit":
        await cb.answer()
        _cancel(uid)
        await _drop(cb)
        return await bot.send_message(uid, "✅ Preview closed. Nothing was saved.")
    if act == "lk":
        await cb.answer(t(lang, "like_toast"))
        try:
            await cb.message.edit_reply_markup(reply_markup=_pv([[Btn(text=t(lang, "btn_like_sent"), callback_data="noop")]]))
        except Exception:
            pass
        _later(uid, PREVIEW_MATCH_SEC, lambda: _pv_match(bot, uid, lang))      # stands in for the admin's approval
        return
    if act == "nx":
        return await cb.answer(t(lang, "no_more"))
    await cb.answer()
    if act == "no":
        return await bot.send_message(uid, t(lang, "underage"), reply_markup=_pv([[Btn(text=t(lang, "btn_age_yes"), callback_data=f"pv:age:{lang}:{v}"),
                                                                                    Btn(text=t(lang, "btn_age_no"), callback_data=f"pv:no:{lang}:{v}")]]))
    if act == "age":
        await _drop(cb)
        if config.STORIES_CHANNEL_URL and flows.stories_ok(lang):
            return await bot.send_message(uid, t(lang, f"gate_{v}"), reply_markup=gate_kb(lang, v, preview=True))
        return await _pv_feed(bot, uid, lang)
    if act == "chk":
        try:
            await cb.message.edit_text(t(lang, "gate_checking"), reply_markup=None)
        except Exception:
            pass
        await asyncio.sleep(config.GATE_CHECK_DELAY_SEC)
        await _drop(cb)
        return await _pv_feed(bot, uid, lang)
    if act == "msg":
        anchor = await storage.anchor_profile()
        name = flows.esc(flows.pname(anchor, lang)) if anchor else ""
        return await bot.send_message(uid, t(lang, "msg_prompt", name=name))
    if act == "buy":
        try:
            days = int(parts[2])
            await storage.upsert_user(uid, cb.from_user.username, cb.from_user.first_name, detect_lang(cb.from_user.language_code))   # the invoice needs a user row
            await payments.send_boost_invoice(bot, uid, lang, days)
        except Exception as e:
            log.exception("preview invoice failed")
            await bot.send_message(uid, f"⚠️ Could not open the invoice: {e}")
        return
    if act == "demo":
        anchor = await storage.anchor_profile()
        LL = flows.screen_lang(anchor, lang)
        ob = flows._open_btn(LL, anchor) if anchor else None
        end = flows.date_str(storage.now() + timedelta(days=7))
        return await bot.send_message(uid, t(LL, "boost_ok", date=end), reply_markup=_pv(([[ob]] if ob else []) + [[Btn(text=t(LL, "btn_report"), callback_data="noop")]]))
