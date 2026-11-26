"""Shared bot helpers: typing-delay sender, profile cards, keyboards, flood guard."""
import asyncio, html, logging, time
from collections import defaultdict, deque
from datetime import datetime
from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb
import catalog, config, storage
from strings import t, ui_lang, LANG_NAMES, UI_LANGS

log = logging.getLogger("flows")
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
_hits: dict[int, deque] = {}


def lock(uid: int) -> asyncio.Lock:
    """Per-user lock: aiogram handles updates concurrently, this stops double-tap races."""
    if len(_locks) > 5000:                                  # prune idle locks so the dict can't grow forever
        for k in [k for k, v in _locks.items() if not v.locked()]:
            _locks.pop(k, None)
    return _locks[uid]


def allow_message(uid: int) -> bool:
    """In-memory flood guard (no DB hit): at most RATE_BURST texts per RATE_WINDOW_SEC per user."""
    ts, win = time.monotonic(), config.RATE_WINDOW_SEC
    q = _hits.setdefault(uid, deque())
    while q and ts - q[0] > win:
        q.popleft()
    if len(q) >= config.RATE_BURST:
        return False
    q.append(ts)
    if len(_hits) > 5000:
        for k in [k for k, v in _hits.items() if not v or ts - v[-1] > win]:
            _hits.pop(k, None)
    return True


# ---------------- profile data (localized, never mixed: one UI language per screen) ----------------
def esc(s: str | None) -> str:
    return html.escape(s or "")


def pname(p: dict | None, lang: str) -> str:
    if not p:
        return config.PERSONA_NAME
    names = p.get("names") or {}
    return names.get(ui_lang(lang)) or names.get("en") or p["slug"].title()


def pbio(p: dict, lang: str) -> str:
    bio = p.get("bio") or {}
    return bio.get(ui_lang(lang)) or bio.get("en") or ""


def chat_url(p: dict | None) -> str | None:
    user = ((p or {}).get("chatter_username") or config.OPERATOR or "").strip().lstrip("@")
    return f"https://t.me/{user}" if user else None


def date_str(d: datetime) -> str:
    return d.strftime("%d.%m.%Y")


# ---------------- keyboards ----------------
def age_kb(lang: str) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, "btn_age_yes"), callback_data="age:yes"),
                                Btn(text=t(lang, "btn_age_no"), callback_data="age:no")]])


def report_btn(lang: str, screen: str, pid: int = 0) -> Btn:
    return Btn(text=t(lang, "btn_report"), callback_data=f"rp:{screen}:{pid}")


def card_kb(lang: str, p: dict, unlocked: bool, multi: bool) -> Kb:
    rows = []
    url = chat_url(p)
    if unlocked:
        if url:
            rows.append([Btn(text=t(lang, "btn_open_chat", name=esc(pname(p, lang))), url=url)])
    else:
        rows.append([Btn(text=t(lang, "btn_unlock", price=catalog.price("unlock")), callback_data=f"buy:unlock:{p['id']}")])
    if multi:
        rows.append([Btn(text=t(lang, "btn_next"), callback_data=f"pn:{p['id']}")])
    rows.append([Btn(text=t(lang, "btn_boost", price=catalog.price("boost")), callback_data="buy:boost")])
    if config.STORIES_CHANNEL_URL and not p.get("is_anchor"):       # passive link; the stories product is sold in its own channel
        rows.append([Btn(text=t(lang, "btn_stories"), url=config.STORIES_CHANNEL_URL)])
    rows.append([report_btn(lang, "p", p["id"])])
    return Kb(inline_keyboard=rows)


def open_chat_kb(lang: str, p: dict | None) -> Kb | None:
    """Keyboard under 'chat unlocked' messages: open chat + Report."""
    rows = []
    url = chat_url(p)
    if url:
        rows.append([Btn(text=t(lang, "btn_open_chat", name=esc(pname(p, lang))), url=url)])
    rows.append([report_btn(lang, "u", (p or {}).get("id", 0))])
    return Kb(inline_keyboard=rows)


def home_kb(lang: str, name: str) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, "btn_home", name=esc(name)), callback_data="home")]])


def report_reason_kb(lang: str, screen: str, pid: int) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, f"reason_{r}"), callback_data=f"rr:{screen}:{pid}:{r}")]
                               for r in storage.REPORT_REASONS])


def lang_kb() -> Kb:
    """Native language names are labels, not copy; the surrounding text is in the user's current language."""
    return Kb(inline_keyboard=[[Btn(text=LANG_NAMES[c], callback_data=f"lang:{c}")] for c in UI_LANGS])


# ---------------- senders ----------------
async def say(bot: Bot, uid: int, text: str, kb=None, delay: float = 1.0) -> bool:
    try:
        await bot.send_chat_action(uid, ChatAction.TYPING)
        await asyncio.sleep(delay)
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return False
    await storage.log_message(uid, "assistant", text)
    return True


async def send_card(bot: Bot, uid: int, lang: str, p: dict, unlocked: bool, multi: bool) -> bool:
    """Profile card: photo + caption when profile.photo_file_id is set (falls back to text if Telegram rejects the file_id)."""
    text = t(lang, "card_anchor" if p.get("is_anchor") else "card_other", name=esc(pname(p, lang)), bio=esc(pbio(p, lang)))
    kb = card_kb(lang, p, unlocked, multi)
    photo = p.get("photo_file_id")
    try:
        await bot.send_chat_action(uid, ChatAction.UPLOAD_PHOTO if photo else ChatAction.TYPING)
        await asyncio.sleep(0.6)
        if photo:
            try:
                await bot.send_photo(uid, photo, caption=text, reply_markup=kb)
            except TelegramBadRequest:
                log.warning("send_photo failed for profile %s (bad file_id?), sending text instead", p.get("slug"))
                await bot.send_message(uid, text, reply_markup=kb)
        else:
            await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return False
    await storage.log_message(uid, "assistant", text)
    return True
