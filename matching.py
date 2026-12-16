"""Likes (approved by the admin = a match) and messages left for a profile.

Flow: the user likes a profile -> the admin gets a card with Approve / Decline -> on Approve the user receives the match
screen (the profile with the Boost menu: 1 / 7 / 30 days, or "Open chat" if a Boost is already active; "Leave a message"; Report).
A declined like is silent.
A message left for a profile is passed on to the admin; the admin answers by replying to that card, and the answer
reaches the user as coming from the profile. The bot keeps no chat history: the only thing remembered while the user
types is which profile the message is for (in memory, a few minutes).
"""
import html, logging, re, time
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command
from aiogram.types import CallbackQuery, ForceReply, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, mirror, storage
from strings import t

log = logging.getLogger("matching")
router = Router()

MSG_MAX = 1000                                   # characters per message left for a profile
COMPOSE_TTL = 900                                # seconds the "write your message" state lives
_compose: dict[int, tuple[int, float]] = {}      # user id -> (profile id, expires at)
_MSG_RE = r"(?<!\w)u(\d+) p(\d+)(?!\w)"          # routing tag printed on the admin's message card


def _is_admin(uid: int) -> bool:
    return uid == config.ADMIN_ID


def compose_target(uid: int) -> int | None:
    """Profile the user's next text is meant for (set by "Leave a message"); expires after COMPOSE_TTL."""
    v = _compose.get(uid)
    if not v:
        return None
    if v[1] < time.monotonic():
        _compose.pop(uid, None)
        return None
    return v[0]


def _who(u: dict) -> str:
    name = html.escape(u.get("first_name") or u.get("username") or str(u["user_id"]))
    uname = f" @{html.escape(u['username'])}" if u.get("username") else ""
    return f"<a href='tg://user?id={u['user_id']}'>{name}</a>{uname} (<code>{u['user_id']}</code>) · {html.escape(str(u.get('lang') or '-'))}"


def priority_text(prio: dict) -> str:
    """Real, recorded facts only: a paid/granted DM with this profile first, then an active boost."""
    out = []
    if prio.get("dm"):
        out.append("🔴 <b>MAX PRIORITY</b>: DM unlocked with this profile")
    if prio.get("boost_until"):
        out.append(f"🚀 <b>BOOST</b> until {flows.date_str(prio['boost_until'])}")
    return "\n".join(out)


# ---------------- user: like ----------------
@router.callback_query(F.data.regexp(r"^lk:\d+$"))
async def cb_like(cb: CallbackQuery, bot: Bot):
    uid = cb.from_user.id
    pid = int(cb.data[3:])
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in flows.AGE_PENDING or flows.needs_gate(u):
            return await cb.answer()
        lang = u.get("lang") or "en"
        p = await storage.get_profile(pid)
        if not p or not flows.is_browsable(p) or await storage.has_unlock(uid, pid):
            return await cb.answer()
        L = flows.screen_lang(p, lang)
        like = await storage.add_like(uid, pid)
        if like is None:                                           # double tap / already liked
            return await cb.answer(t(L, "like_toast"))
        await storage.track(uid, "like", profile=p["slug"])
        await cb.answer(t(L, "like_toast"))
        try:
            multi = len(await flows.browsable()) > 1
            await cb.message.edit_reply_markup(reply_markup=flows.card_kb(L, p, "pending", multi))
        except Exception:
            pass
        await send_like_card(bot, u, p, like)
        await flows.touch(uid, u, f"lk{like['id']}")               # the Boost menu comes with the match (after the admin approves), not here


# ---------------- admin: like cards ----------------
async def send_like_card(bot: Bot, u: dict, p: dict, like: dict):
    prio = priority_text(await storage.unlock_priority(u["user_id"], p["id"]))
    text = (f"❤️ <b>Like #{like['id']}</b> → <b>{html.escape(p['slug'])}</b>\n{_who(u)}" + (f"\n{prio}" if prio else ""))
    kb = Kb(inline_keyboard=[[Btn(text="✅ Approve (match)", callback_data=f"lk:ok:{like['id']}"),
                              Btn(text="✖ Decline", callback_data=f"lk:no:{like['id']}")]])
    try:
        await bot.send_message(config.ADMIN_ID, text, reply_markup=kb)
    except Exception:
        log.exception("could not send like card %s to the admin (use /likes)", like["id"])


@router.callback_query(F.data.regexp(r"^lk:(ok|no):\d+$"))
async def cb_decide(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb.from_user.id):
        return await cb.answer("Not allowed", show_alert=True)
    _, action, raw = cb.data.split(":")
    like = await storage.decide_like(int(raw), "approved" if action == "ok" else "declined")
    if not like:
        await cb.answer("Already decided", show_alert=True)
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
    note = "✖ Declined (the user is not notified)"
    if action == "ok":
        note = "✅ Approved: the match was sent"
        u = await storage.get_user(like["user_id"])
        p = await storage.get_profile_any(like["profile_id"])
        try:
            state = await flows.card_state(like["user_id"], p["id"])      # "matched" = the Boost menu; "unlocked" = a Boost is already active: open chat
            sent = await flows.send_card(bot, like["user_id"], (u or {}).get("lang") or "en", p, state, False)
            if not sent:
                note = "✅ Approved, but the user has blocked the bot: nothing was delivered"
            else:
                await storage.track(like["user_id"], "match", profile=p["slug"])
        except Exception:
            log.exception("match delivery failed for like %s", like["id"])
            note = "⚠️ Approved, but sending the match FAILED (see the log). The like stays approved."
    await cb.answer("Done")
    try:
        await cb.message.edit_text(f"{cb.message.html_text}\n\n{note}", reply_markup=None)
    except Exception:
        pass


@router.message(Command("likes"))
async def cmd_likes(m: Message, bot: Bot):
    """Pending likes, boosted users first (that is the priority in the queue), then oldest first."""
    if not _is_admin(m.from_user.id):
        return
    rows = await storage.pending_likes(10)
    if not rows:
        return await m.answer("No pending likes ✅")
    for like in rows:
        u = await storage.get_user(like["user_id"])
        p = await storage.get_profile_any(like["profile_id"])
        if u and p:
            await send_like_card(bot, u, p, like)


# ---------------- user: leave a message for a profile ----------------
@router.callback_query(F.data.regexp(r"^msg:\d+$"))
async def cb_message(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in flows.AGE_PENDING or flows.needs_gate(u):
            return
        p = await storage.get_profile_any(int(cb.data[4:]))
        if not p:
            return
        L = flows.screen_lang(p, u.get("lang") or "en")
        _compose[uid] = (p["id"], time.monotonic() + COMPOSE_TTL)
        await bot.send_message(uid, t(L, "msg_prompt", name=flows.esc(flows.pname(p, L))),
                               reply_markup=ForceReply(force_reply=True, input_field_placeholder=t(L, "msg_placeholder")))


async def deliver_message(bot: Bot, u: dict, pid: int, text: str, mid: int | None = None):
    """The user's text for a profile -> the admin (with the priority facts). Nothing is stored."""
    uid = u["user_id"]
    lang = u.get("lang") or "en"
    p = await storage.get_profile_any(pid)
    if not p:
        _compose.pop(uid, None)
        return
    L = flows.screen_lang(p, lang)
    if len(text) > MSG_MAX:
        return await flows.say(bot, uid, t(L, "msg_too_long", n=MSG_MAX), delay=0.2)
    prio = priority_text(await storage.unlock_priority(uid, pid))
    card = (f"✉️ <b>Message</b> for <b>{html.escape(p['slug'])}</b>\n{_who(u)}" + (f"\n{prio}" if prio else "") +
            f"\n\n{html.escape(text)}\n\n<code>u{uid} p{pid}</code>\n<i>Reply to this message to answer as the profile.</i>")
    try:
        await bot.send_message(config.ADMIN_ID, card)
    except Exception:
        log.exception("could not pass a message on to the admin (user %s)", uid)
        return await flows.say(bot, uid, t(L, "err_busy"), delay=0.2)
    _compose.pop(uid, None)
    mirror.mark(uid, mid)                                      # the mirror must not send this message a second time
    await storage.track(uid, "msg_sent", profile=p["slug"])
    await flows.say(bot, uid, t(L, "msg_sent"), flows.home_kb(lang, await storage.anchor_profile()), delay=0.2)


# ---------------- admin: answer a message (reply to its card) ----------------
def _reply_target(m) -> tuple[int, int] | None:
    """Who a reply of the admin is for: the routing tag printed on the card (text or caption), else the copied media's registered id."""
    r = getattr(m, "reply_to_message", None)
    if r is None:
        return None
    mt = re.search(_MSG_RE, (getattr(r, "text", None) or getattr(r, "caption", None) or ""))
    if mt:
        return int(mt.group(1)), int(mt.group(2))
    return mirror.lookup(getattr(r, "message_id", None))


def _is_card_reply(m) -> bool:
    return m.from_user is not None and m.from_user.id == config.ADMIN_ID and _reply_target(m) is not None and not (m.text or "").startswith("/")


@router.message(_is_card_reply)
async def admin_reply(m: Message, bot: Bot):
    """The admin answers as the profile. A text is wrapped like a profile message (with the 'leave a message' button);
    anything else (photo, voice, sticker, video, file...) is copied to the user as it is."""
    uid, pid = _reply_target(m)
    u = await storage.get_user(uid)
    p = await storage.get_profile_any(pid) if pid else await storage.anchor_profile()
    if not u or not p:
        return await m.reply("User or profile not found.")
    L = flows.screen_lang(p, u.get("lang") or "en")
    kb = Kb(inline_keyboard=[[flows.msg_btn(L, p)]])
    try:
        if m.text:
            await bot.send_message(uid, t(L, "msg_from", name=flows.esc(flows.pname(p, L)), text=html.escape(m.text)), reply_markup=kb)
        else:
            await bot.copy_message(uid, m.chat.id, m.message_id, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return await m.reply("The user has blocked the bot: not delivered.")
    except Exception:
        log.exception("admin reply failed for user %s", uid)
        return await m.reply("⚠️ Could not deliver (see the log).")
    await m.reply("✅ Sent")
