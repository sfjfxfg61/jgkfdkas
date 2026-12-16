"""Shared bot helpers: typing-delay sender, profile cards, keyboards, flood guard."""
import asyncio, html, logging, re
from datetime import datetime
from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb
import catalog, config, storage
from locks import KeyedLocks
from throttle import SlidingWindow
from strings import t, ui_lang, LANG_NAMES, UI_LANGS, OPENERS, TIER_ICONS, days_label

log = logging.getLogger("flows")
AGE_PENDING = ("new", "opted_out", "age_denied")           # stages of users who still have to confirm 18+ ("opted_out" = legacy value)
lock = KeyedLocks()                                         # `async with flows.lock(uid):` - per-user lock, no pruning race
_flood = SlidingWindow(config.RATE_BURST, config.RATE_WINDOW_SEC)


def allow_message(uid: int) -> bool:
    """In-memory flood guard for texts (no DB hit): at most RATE_BURST texts per RATE_WINDOW_SEC per user.
    (All other updates are covered by guard.Guard.)"""
    return _flood.allow(uid)


# ---------------- profile data (localized, never mixed: one UI language per screen) ----------------
def esc(s: str | None) -> str:
    return html.escape(s or "")


def screen_lang(p: dict | None, lang: str | None) -> str:
    """ONE language for a whole profile screen. If the profile has no complete copy (name + bio) in the user's language,
    the entire screen switches to English instead of mixing languages inside one card."""
    ui = ui_lang(lang)
    if p and ui != "en":
        names, bio = p.get("names") or {}, p.get("bio") or {}
        if not (names.get(ui) and bio.get(ui)):
            return "en"
    return ui


def pname(p: dict | None, lang: str) -> str:
    if not p:
        return config.PERSONA_NAME
    names = p.get("names") or {}
    return names.get(screen_lang(p, lang)) or names.get("en") or p["slug"].title()


def pbio(p: dict, lang: str) -> str:
    bio = p.get("bio") or {}
    return bio.get(screen_lang(p, lang)) or bio.get("en") or ""


def chat_url(p: dict | None) -> str | None:
    user = ((p or {}).get("chatter_username") or config.OPERATOR or "").strip().lstrip("@")
    return f"https://t.me/{user}" if user else None


def is_browsable(p: dict) -> bool:
    """The anchor is always shown. Other profiles only once they are real: a chat contact, a photo and an English
    name + bio (the fallback language for users whose language has no copy) are set, unless
    SHOW_UNFINISHED_PROFILES=true. Prevents offering a chat with a placeholder or showing an empty card."""
    if p.get("is_anchor") or config.SHOW_UNFINISHED_PROFILES:
        return True
    names, bio = p.get("names") or {}, p.get("bio") or {}
    return bool(chat_url(p) and p.get("photo_file_id") and names.get("en") and bio.get("en"))


def stories_ok(lang: str | None) -> bool:
    """Stories channel promo / passive button only for languages the channel actually serves (STORIES_CHANNEL_LANGS)."""
    if not config.STORIES_CHANNEL_URL:
        return False
    return not config.STORIES_CHANNEL_LANGS or ui_lang(lang) in config.STORIES_CHANNEL_LANGS


def needs_gate(u: dict | None) -> bool:
    """The entry gate (welcome + subscribe + check) applies until the user has passed it once. It is skipped when it is
    switched off, when no channel link is set, or when the channel does not serve the user's language."""
    return bool(u and config.GATE_ENABLED and stories_ok(u.get("lang")) and not u.get("gate_passed_at"))


def date_str(d: datetime) -> str:
    return d.strftime("%d.%m.%Y")


# ---------------- keyboards (button labels are plain text: names are NOT html-escaped here) ----------------
def age_kb(lang: str) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, "btn_age_yes"), callback_data="age:yes"),
                                Btn(text=t(lang, "btn_age_no"), callback_data="age:no")]])


def report_btn(lang: str, screen: str, pid: int = 0) -> Btn:
    return Btn(text=t(lang, "btn_report"), callback_data=f"rp:{screen}:{pid}")


def _dm_btn(L: str, p: dict) -> Btn:
    return Btn(text=t(L, "btn_dm", price=catalog.price("unlock")), callback_data=f"buy:unlock:{p['id']}")


def msg_btn(L: str, p: dict) -> Btn:
    return Btn(text=t(L, "btn_message"), callback_data=f"msg:{p['id']}")


def _open_btn(L: str, p: dict) -> Btn | None:
    url = chat_url(p)
    return Btn(text=t(L, "btn_open_chat", name=pname(p, L)), url=url) if url else None


def intro_kb(L: str, p: dict) -> Kb:
    name = pname(p, L)
    b = lambda k: Btn(text=t(L, f"btn_op_{k}", name=name), callback_data=f"op:{k}")
    return Kb(inline_keyboard=[[b("hi"), b("ask")], [b("smile")], [b("flirt")], [b("skip")]])


def card_kb(L: str, p: dict, state: str, multi: bool) -> Kb:
    """Plain profile, no sales buttons. state: new | pending (like sent) | matched (like approved) | unlocked (DM paid)."""
    if state == "unlocked":
        ob = _open_btn(L, p)
        return Kb(inline_keyboard=([[ob]] if ob else []) + [[report_btn(L, "p", p["id"])]])
    if state == "matched":                                  # approved like: the Boost menu (the old per-profile DM is only sold with UNLOCK_ENABLED)
        buy = [[_dm_btn(L, p)]] if config.UNLOCK_ENABLED else tier_rows(L)
        return Kb(inline_keyboard=buy + [[msg_btn(L, p)], [report_btn(L, "p", p["id"])]])
    like = (Btn(text=t(L, "btn_like_sent"), callback_data="noop") if state == "pending"
            else Btn(text=t(L, "btn_like"), callback_data=f"lk:{p['id']}"))
    row1 = [like] + ([Btn(text=t(L, "btn_next"), callback_data=f"pn:{p['id']}")] if multi else [])
    return Kb(inline_keyboard=[row1, [msg_btn(L, p), report_btn(L, "p", p["id"])]])


def open_chat_kb(lang: str, p: dict | None, upsell: bool = False) -> Kb | None:
    """Under 'chat unlocked' messages: open chat (+ boost right after a purchase) + Report."""
    L = screen_lang(p, lang)
    rows = []
    ob = _open_btn(L, p) if p else None
    if ob:
        rows.append([ob])
    if upsell:
        rows.append([Btn(text=t(L, "btn_boost"), callback_data="info:boost")])
    rows.append([report_btn(L, "u", (p or {}).get("id", 0))])
    return Kb(inline_keyboard=rows)


def tier_rows(lang: str, preview: bool = False) -> list[list[Btn]]:
    """One button per boost tier (BOOST_TIERS), shortest first: icon, length, price. The price always comes from the config."""
    rows = []
    for i, (stars, days) in enumerate(catalog.boost_tiers()):
        icon = TIER_ICONS[min(i, len(TIER_ICONS) - 1)]
        rows.append([Btn(text=t(lang, "btn_boost_tier", icon=icon, label=days_label(lang, days), price=stars), callback_data=f"pv:buy:{days}:{lang}" if preview else f"buy:boost:{days}")])
    return rows


def boost_kb(lang: str) -> Kb:
    """The tiers + a way to dismiss the offer."""
    return Kb(inline_keyboard=tier_rows(lang) + [[Btn(text=t(lang, "btn_later"), callback_data="x:close")]])


def home_kb(lang: str, p: dict | None) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, "btn_home", name=pname(p, lang)), callback_data="home")]])


def reminder_kb(L: str, p: dict | None, cart_profile: dict | None = None) -> Kb:
    """Reminder buttons: the way back (or the DM purchase for an abandoned checkout) + an inline opt-out (no /commands in text)."""
    first = (_dm_btn(L, cart_profile) if cart_profile
             else Btn(text=t(L, "btn_home", name=pname(p, L)), callback_data="home"))
    return Kb(inline_keyboard=[[first], [Btn(text=t(L, "btn_stop_reminders"), callback_data="stop:me")]])


def report_reason_kb(lang: str, screen: str, pid: int) -> Kb:
    return Kb(inline_keyboard=[[Btn(text=t(lang, f"reason_{r}"), callback_data=f"rr:{screen}:{pid}:{r}")]
                               for r in storage.REPORT_REASONS])


def lang_kb() -> Kb:
    """Native language names are labels, not copy; the surrounding text is in the user's current language."""
    return Kb(inline_keyboard=[[Btn(text=LANG_NAMES[c], callback_data=f"lang:{c}")] for c in UI_LANGS])


# ---------------- screens ----------------
def card_text(lang: str, p: dict, state: str, opener: str | None) -> tuple[str, str]:
    """-> (text, screen language). `opener` is the user's own pick from the intro screen (or None)."""
    L = screen_lang(p, lang)
    name = esc(pname(p, L))
    kw = {"name": name, "bio": esc(pbio(p, L))}
    if state == "unlocked":
        key = "card_unlocked"
    elif state == "matched":
        key = "card_match"
    elif p.get("is_anchor"):
        key = "card_anchor_op" if opener in OPENERS else "card_anchor"
        if opener in OPENERS:
            kw["opener"] = t(L, f"op_{opener}", name=name)
    else:
        key = "card_other"
    return t(L, key, **kw), L


# ---------------- shared funnel helpers ----------------
async def touch(uid: int, u: dict, anchor: str):
    """The user did something: restart the single reminder chain (browsing users only, never for chatting ones)."""
    if u.get("sales_stage") != "browsing" or u.get("marketing_opt_out_at"):
        return
    await storage.cancel_pending_jobs(uid)
    if u.get("reminder_stage"):
        await storage.update_user(uid, reminder_stage=0)
    await storage.schedule_followup(uid, 0, anchor)


async def browsable() -> list[dict]:
    """Profiles a user may browse: the anchor + only finished ones (see is_browsable)."""
    return [p for p in await storage.list_profiles() if is_browsable(p)]


async def card_state(uid: int, profile_id: int) -> str:
    """new | pending (like sent, or declined: the user is not told) | matched (like approved) | unlocked (DM paid / granted, or an approved like while a Boost is active)."""
    if await storage.has_unlock(uid, profile_id):
        return "unlocked"
    like = await storage.get_like(uid, profile_id)
    if not like:
        return "new"
    if like["status"] != "approved":
        return "pending"
    return "unlocked" if await storage.active_boost(uid) else "matched"       # an active Boost opens the chat with ANY matched profile


# ---------------- the delayed "new crush" message ----------------
def crush_kb(L: str, p: dict, preview: bool = False) -> Kb:
    """Like back / write / next (+ report). `preview` swaps the callbacks for the admin's /adminstart sandbox (nothing is saved there)."""
    like, msg, nxt = ((f"pv:lk:{L}", f"pv:msg:{L}", f"pv:nx:{L}") if preview else (f"lk:{p['id']}", f"msg:{p['id']}", f"pn:{p['id']}"))
    rows = [[Btn(text=t(L, "btn_like_back"), callback_data=like)], [Btn(text=t(L, "btn_write"), callback_data=msg)],
            [Btn(text=t(L, "btn_crush_next"), callback_data=nxt)]]
    rows.append([Btn(text=t(L, "btn_report"), callback_data="noop" if preview else f"rp:p:{p['id']}")])
    return Kb(inline_keyboard=rows)


async def send_crush(bot: Bot, uid: int, lang: str, p: dict) -> bool:
    """'<name> viewed your profile and liked it' with three buttons. Sent by the worker FIRST_LIKE_DELAY_SEC after the gate."""
    L = screen_lang(p, lang)
    return await _photo_or_text(bot, uid, p, t(L, "crush", name=esc(pname(p, L))), crush_kb(L, p))


# ---------------- senders ----------------
def _plain(text: str) -> str:
    return html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", text or ""))


async def _send_text(bot: Bot, uid: int, text: str, kb=None):
    """send_message that survives a Telegram "can't parse entities" error: the same text goes out once more as plain text,
    so a stray character in a name or a bio never turns into silence."""
    try:
        return await bot.send_message(uid, text, reply_markup=kb)
    except TelegramBadRequest as e:
        log.warning("send_message to %s rejected (%s), retrying as plain text", uid, e)
        return await bot.send_message(uid, _plain(text), reply_markup=kb, parse_mode=None)


async def say(bot: Bot, uid: int, text: str, kb=None, delay: float = 1.0) -> bool:
    try:
        await bot.send_chat_action(uid, ChatAction.TYPING)
        await asyncio.sleep(delay)
        await _send_text(bot, uid, text, kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return False
    return True


async def _photo_or_text(bot: Bot, uid: int, p: dict, text: str, kb: Kb) -> bool:
    """Photo + caption when profile.photo_file_id is set (falls back to text if Telegram rejects the file_id)."""
    photo = p.get("photo_file_id")
    try:
        await bot.send_chat_action(uid, ChatAction.UPLOAD_PHOTO if photo else ChatAction.TYPING)
        await asyncio.sleep(0.6)
        if photo:
            try:
                await bot.send_photo(uid, photo, caption=text, reply_markup=kb)
            except TelegramBadRequest:
                log.warning("send_photo failed for profile %s (bad file_id?), sending text instead", p.get("slug"))
                await _send_text(bot, uid, text, kb)
        else:
            await _send_text(bot, uid, text, kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return False
    return True


async def send_card(bot: Bot, uid: int, lang: str, p: dict, state: str, multi: bool, opener: str | None = None) -> bool:
    text, L = card_text(lang, p, state, opener)
    return await _photo_or_text(bot, uid, p, text, card_kb(L, p, state, multi))


async def send_boost_offer(bot: Bot, uid: int, lang: str) -> bool:
    """The boost offer is its own message (never part of a profile): after the first like and then every BOOST_PROMO_EVERY profiles."""
    return await say(bot, uid, t(lang, "boost_info"), boost_kb(lang), delay=0.3)


async def send_intro(bot: Bot, uid: int, lang: str, p: dict) -> bool:
    """Micro-engagement before the offer: the same photo, the like, one tap to choose how to start."""
    L = screen_lang(p, lang)
    return await _photo_or_text(bot, uid, p, t(L, "intro", name=esc(pname(p, L))), intro_kb(L, p))


async def show(bot: Bot, u: dict, lang: str, p: dict, anchor: str) -> bool:
    """One profile card for the user (state-aware), counted as a view; restarts the reminder chain."""
    uid = u["user_id"]
    multi = len(await browsable()) > 1
    state = await card_state(uid, p["id"])
    await storage.track(uid, "card", profile=p["slug"])
    ok = await send_card(bot, uid, lang, p, state, multi, u.get("opener"))
    if ok:
        await touch(uid, u, anchor)
    return ok
