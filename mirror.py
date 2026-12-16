"""Every message a user sends reaches the admin, whatever the bot did with it.

Before this module only texts that passed all the funnel checks became a card (the "Write" button flow). Dropped silently: texts of
users whose bot is paused (takeover), texts beyond the daily cap, texts sent before 18+ / the gate, texts of paying users in a chat,
and every photo, voice, sticker, video, file. Now an outer middleware (installed after the throttle) forwards all of them once the
normal handler has run; a text that deliver_message() already passed on is skipped (mark()), so nothing arrives twice.
Commands (/start, /stop ...) are not messages for a profile and are not mirrored.
Answering: reply to the card (or to the copied media, which is registered in `_route`); matching.admin_reply does the rest."""
import html, logging, time
from collections import OrderedDict
from aiogram import BaseMiddleware
import config, storage

log = logging.getLogger("mirror")
CONTENT = {"text", "photo", "video", "voice", "video_note", "audio", "document", "sticker", "animation", "contact", "location",
           "venue", "poll", "dice"}
TEXT_MAX = 3500
_marked: OrderedDict = OrderedDict()           # (user_id, message_id) -> time: already delivered as a "✉️ Message" card
_route: OrderedDict = OrderedDict()            # admin-side message_id -> (user_id, profile_id): lets the admin reply to a copied media
KEEP = 4000


def _bounded(d: OrderedDict, key, value):
    d[key] = value
    while len(d) > KEEP:
        d.popitem(last=False)


def mark(user_id: int, message_id: int | None):
    if message_id:
        _bounded(_marked, (user_id, message_id), time.monotonic())


def lookup(admin_message_id: int | None):
    return _route.get(admin_message_id)


def _kind(m) -> str:
    return {"text": "💬 Message", "photo": "📷 Photo", "video": "🎬 Video", "voice": "🎤 Voice message", "video_note": "⚪ Video note",
            "audio": "🎵 Audio", "document": "📎 File", "sticker": "💟 Sticker", "animation": "🎞 GIF", "contact": "👤 Contact",
            "location": "📍 Location", "venue": "📍 Place", "poll": "📊 Poll", "dice": "🎲 Dice"}.get(m.content_type, f"📨 {m.content_type}")


async def _state_line(u: dict | None) -> str:
    if not u:
        return "no user row yet"
    bits = [f"stage: {u.get('sales_stage') or 'new'}"]
    if u.get("automation_paused"):
        bits.append("⏸ bot paused for this user")
    if flows_needs_gate(u):
        bits.append("channel gate not passed")
    if u.get("blocked"):
        bits.append("blocked the bot")
    return " · ".join(bits)


def flows_needs_gate(u: dict) -> bool:
    import flows
    return flows.needs_gate(u)


async def mirror_message(bot, m) -> bool:
    """Sends the admin a card (+ a copy of the media). Never raises. True = a card was sent."""
    try:
        user = m.from_user
        if (not user or user.is_bot or user.id == config.ADMIN_ID or m.chat.type != "private" or user.id in storage.BANNED
                or getattr(m, "successful_payment", None) or m.content_type not in CONTENT):
            return False
        text = m.text or ""
        if text.startswith("/") or (user.id, m.message_id) in _marked:
            return False
        import flows, matching
        u = await storage.get_user(user.id)
        p = await storage.last_match_profile(user.id) or await storage.anchor_profile()
        pid = p["id"] if p else 0
        body = text or (m.caption or "")
        body = html.escape(body[:TEXT_MAX]) + ("…" if len(body) > TEXT_MAX else "")
        who = matching._who(u) if u else f"<a href='tg://user?id={user.id}'>{html.escape(user.first_name or str(user.id))}</a> (<code>{user.id}</code>)"
        prio = ""
        if u and pid:
            try:
                prio = matching.priority_text(await storage.unlock_priority(user.id, pid))
            except Exception:
                log.exception("priority lookup failed for %s", user.id)
        card = (f"{_kind(m)} · for <b>{html.escape(p['slug']) if p else '-'}</b>\n{who}" + (f"\n{prio}" if prio else "") +
                f"\n<i>{await _state_line(u)}</i>" + (f"\n\n{body}" if body else "") +
                f"\n\n<code>u{user.id} p{pid}</code>\n<i>Reply to this message to answer as the profile.</i>")
        sent = await bot.send_message(config.ADMIN_ID, card)
        _bounded(_route, sent.message_id, (user.id, pid))
        if m.content_type != "text":
            try:
                cp = await bot.copy_message(config.ADMIN_ID, m.chat.id, m.message_id, reply_to_message_id=sent.message_id)
                _bounded(_route, cp.message_id, (user.id, pid))
            except Exception:
                log.exception("could not copy the media of %s to the admin", user.id)
                await bot.send_message(config.ADMIN_ID, f"⚠️ The {m.content_type} above could not be copied (see the log).", reply_to_message_id=sent.message_id)
        return True
    except Exception:
        log.exception("mirroring a message failed")
        return False


class Mirror(BaseMiddleware):
    """Runs the normal handlers first (so deliver_message can mark what it passed on), then mirrors the rest. Install AFTER Guard."""
    async def __call__(self, handler, event, data):
        try:
            return await handler(event, data)
        finally:
            bot = data.get("bot")
            if bot is not None and getattr(event, "from_user", None) is not None:
                await mirror_message(bot, event)
