"""Shared bot helpers: typing-delay sender, keyboards, flood guard, access delivery."""
import asyncio, logging, time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
import catalog, config, storage
from strings import t

log = logging.getLogger("flows")
_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
_hits: dict[int, deque] = {}


def lock(uid: int) -> asyncio.Lock:
    """Per-user lock: aiogram handles updates concurrently, this stops double-tap races."""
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
    if len(_hits) > 5000:                                   # prune idle users so the dict can't grow forever
        for k in [k for k, v in _hits.items() if not v or ts - v[-1] > win]:
            _hits.pop(k, None)
    return True


def age_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(lang, "btn_age_yes"), callback_data="age:yes"),
        InlineKeyboardButton(text=t(lang, "btn_age_no"), callback_data="age:no")]])


def plan_label(lang: str, p: catalog.Plan) -> str:
    return t(lang, "plan_days", days=p.days) if p.days else t(lang, "plan_life")


def pitch_kb(lang: str, expired: bool = False, soft: bool = False) -> InlineKeyboardMarkup:
    """Buy button(s) for the offered plans + (if an operator is configured) the DM button.
    soft=True puts the DM button first for hesitant leads."""
    plans = catalog.offered_plans(expired)
    if len(plans) == 1:
        buy = [[InlineKeyboardButton(text=t(lang, "btn_stars", price=plans[0].stars), callback_data=f"buy:{plans[0].key}")]]
    else:
        buy = [[InlineKeyboardButton(text=t(lang, "btn_plan", label=plan_label(lang, p), price=p.stars),
                                     callback_data=f"buy:{p.key}")] for p in plans]
    dm = [[InlineKeyboardButton(text=t(lang, "btn_dm"), callback_data="dm")]] if config.OPERATOR else []
    return InlineKeyboardMarkup(inline_keyboard=(dm + buy) if soft else (buy + dm))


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


async def make_invite(bot: Bot, uid: int) -> str | None:
    """Single-use link if PRIVATE_CHANNEL_ID is set (bot must be channel admin), else the static URL."""
    if config.PRIVATE_CHANNEL_ID:
        try:
            link = await bot.create_chat_invite_link(
                chat_id=int(config.PRIVATE_CHANNEL_ID), member_limit=1, name=f"u{uid}",
                expire_date=datetime.now(timezone.utc) + timedelta(days=2))
            return link.invite_link
        except Exception:
            log.exception("create_chat_invite_link failed, falling back to static URL")
    return config.PRIVATE_CHANNEL_URL or None


async def deliver_access(bot: Bot, uid: int, lang: str, again: bool = False):
    link = await make_invite(bot, uid)
    if link:
        text = t(lang, "already_paid" if again else "paid_ok")
        kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t(lang, "btn_join"), url=link)]])
        await bot.send_message(uid, text, reply_markup=kb)
    else:
        text = t(lang, "paid_ok_nolink")
        await bot.send_message(uid, text)
        await bot.send_message(config.ADMIN_ID, f"⚠️ Paid user <code>{uid}</code> got no invite link. Set PRIVATE_CHANNEL_URL / PRIVATE_CHANNEL_ID.")
    await storage.log_message(uid, "assistant", text)
