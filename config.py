"""Environment config.

Required vars fail fast with ONE clear message listing everything that is missing.
Optional / numeric vars never crash the bot: bad values fall back to defaults and are logged.
Deprecated vars (PUB_LINK_*, STARS_PRICE, ACCESS_DAYS, PRIVATE_CHANNEL_ID, ...) are tolerated and ignored.
"""
import logging
import os
import sys

log = logging.getLogger("config")


def _bool(name: str, default: bool = True) -> bool:
    v = os.getenv(name)
    return default if v is None or not v.strip() else v.strip().lower() in ("1", "true", "yes", "on")


def _int(name: str, default: int, lo: int | None = None, hi: int | None = None) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        v = int(raw)
    except ValueError:
        log.warning("env %s=%r is not an integer, using default %s", name, raw, default)
        return default
    if lo is not None and v < lo:
        log.warning("env %s=%s is below %s, clamped", name, v, lo)
        v = lo
    if hi is not None and v > hi:
        log.warning("env %s=%s is above %s, clamped", name, v, hi)
        v = hi
    return v


def _hhmm(s: str, fallback: int) -> int:
    try:
        h, m = s.strip().split(":")
        return max(0, min(23, int(h))) * 60 + max(0, min(59, int(m)))
    except Exception:
        log.warning("REMINDER_TIME=%r is not HH:MM, using fallback", s)
        return fallback


def _csv(name: str, default: str) -> list[str]:
    raw = os.getenv(name)
    raw = default if raw is None or not raw.strip() else raw
    return [x.strip().lower() for x in raw.split(",") if x.strip()]


# --- required (fail fast, all at once) ---
_missing: list[str] = []


def _req(name: str) -> str:
    v = (os.getenv(name) or "").strip()
    if not v:
        _missing.append(name)
    return v


BOT_TOKEN = _req("BOT_TOKEN")
SUPABASE_URL = _req("SUPABASE_URL")
SUPABASE_KEY = _req("SUPABASE_KEY")            # service_role key (bot is server-side)
_admin_raw = _req("ADMIN_ID")
ADMIN_ID = 0
if _admin_raw:
    try:
        ADMIN_ID = int(_admin_raw)
    except ValueError:
        _missing.append("ADMIN_ID (must be a number)")
if _missing:
    sys.exit("Missing/invalid required env vars: " + ", ".join(_missing))

# --- chatter: fallback Telegram username for "Open chat" when a profile has no chatter_username of its own ---
OPERATOR = (os.getenv("OPERATOR_DM_USERNAME") or os.getenv("OPERATOR_USERNAME") or "").strip().lstrip("@")
if not OPERATOR:
    log.warning("OPERATOR_DM_USERNAME is not set: profiles without chatter_username will have no 'Open chat' button")

# --- 18+ stories channel: a SEPARATE product with its own payments. The bot only promotes it (link / one gentle message). ---
# No fallback to the legacy PRIVATE_CHANNEL_URL any more: it pointed to the old closed paid channel (different product).
# Promo and the passive button stay OFF until STORIES_CHANNEL_URL is set.
STORIES_CHANNEL_URL = (os.getenv("STORIES_CHANNEL_URL") or "").strip()

# --- infra / behaviour ---
PORT = _int("PORT", 8080, 1, 65535)
FOLLOWUPS_ENABLED = _bool("FOLLOWUPS_ENABLED", True)
DAILY_LIMIT = _int("DAILY_MESSAGE_LIMIT", 60, 1, 10000)
RATE_BURST = _int("RATE_BURST", 5, 1, 100)            # max text messages per RATE_WINDOW_SEC per user (in-memory flood guard)
RATE_WINDOW_SEC = _int("RATE_WINDOW_SEC", 10, 1, 600)
PERSONA_NAME = os.getenv("PERSONA_NAME", "Vika").strip() or "Vika"   # fallback only; real names live in profiles.names

# --- products (Telegram Stars / XTR only; see catalog.py) ---
UNLOCK_PRICE = _int("UNLOCK_PRICE", 100, 1, 10000)    # unlock a private chat with one profile


def _boost_tiers(raw: str) -> tuple[tuple[int, int], ...]:
    """BOOST_TIERS="250:1,1000:7" -> ((stars, days), ...) sorted by days. Bad value -> the default, logged."""
    default = ((250, 1), (1000, 7))
    out: list[tuple[int, int]] = []
    try:
        for part in raw.split(","):
            stars, days = (int(x) for x in part.strip().split(":"))
            if not (1 <= stars <= 10000 and 1 <= days <= 90):
                raise ValueError
            out.append((stars, days))
        if not out or len({s for s, _ in out}) != len(out) or len({d for _, d in out}) != len(out):
            raise ValueError
    except ValueError:
        log.warning("env BOOST_TIERS=%r is invalid (use stars:days,stars:days with unique values), using 250:1,1000:7", raw)
        return default
    return tuple(sorted(out, key=lambda x: x[1]))


BOOST_TIERS = _boost_tiers((os.getenv("BOOST_TIERS") or "").strip() or "250:1,1000:7")   # (stars, days) pairs, one boost active at a time
BOOST_PROMO_EVERY = _int("BOOST_PROMO_EVERY", 5, 2, 50)    # the boost offer is shown after the 1st like, then after every N-th profile (never inside a profile)

# --- reports (anti-spam) ---
REPORT_PER_HOUR = _int("REPORT_PER_HOUR", 3, 1, 100)
REPORT_PER_DAY = _int("REPORT_PER_DAY", 5, 1, 1000)

# --- reminders: only sent inside an 11h window starting at REMINDER_TIME (REMINDER_TIMEZONE) ---
REMINDER_TIMEZONE = os.getenv("REMINDER_TIMEZONE", "Europe/Berlin")
REMINDER_START_MIN = _hhmm(os.getenv("REMINDER_TIME", "10:00"), 600)
REMINDER_END_MIN = min(REMINDER_START_MIN + 660, 1439)
REMINDER_GAPS_HOURS = [24, 96, 240]  # delay before reminder 1, 2, 3 (rare on purpose)
REMINDER_MIN_GAP_HOURS = 20          # hard floor between ANY two proactive messages to one user
MAX_REMINDERS = 3                    # users.reminder_stage CHECK allows 0..3
PROMO_DELAY_MINUTES = _int("PROMO_DELAY_MINUTES", 15, 1, 10080)   # first stories-channel promo this long after 18+ is confirmed (sent inside the daily window)
PROMO_MIN_GAP_DAYS = _int("PROMO_MIN_GAP_DAYS", 1, 0, 60)   # min distance from the user's last proactive message (reminder or promo); keep it below PROMO_REPEAT_DAYS
PROMO_REPEAT_DAYS = _int("PROMO_REPEAT_DAYS", 2, 1, 365)   # stories-channel promo repeats this often (a gentle, periodic reminder)

# --- payments / support / abuse protection (Step 2) ---
SUPPORT_CONTACT = (os.getenv("SUPPORT_CONTACT") or "").strip().lstrip("@")   # optional public contact shown by /paysupport
INVOICE_TTL_HOURS = _int("INVOICE_TTL_HOURS", 24, 1, 720)           # an unpaid invoice stops being payable after this
INVOICES_PER_HOUR = _int("INVOICES_PER_HOUR", 6, 1, 100)            # invoices a single user may open per hour
TICKETS_PER_DAY = _int("TICKETS_PER_DAY", 3, 1, 50)                 # /paysupport requests per user per day
THROTTLE_BURST = _int("THROTTLE_BURST", 12, 1, 200)                 # ANY updates (taps, commands, texts) per window per user
THROTTLE_WINDOW_SEC = _int("THROTTLE_WINDOW_SEC", 10, 1, 600)
ACTIVE_DAYS = _int("ACTIVE_DAYS", 30, 1, 365)                       # "active user" = seen within this many days
RECONCILE_ENABLED = _bool("RECONCILE_ENABLED", True)                # compare Telegram's Stars ledger with our payments table
RECONCILE_EVERY_MIN = _int("RECONCILE_EVERY_MIN", 30, 5, 1440)
RECONCILE_LOOKBACK_HOURS = _int("RECONCILE_LOOKBACK_HOURS", 48, 1, 720)

# --- funnel (Step 3) ---
OPENER_ENABLED = _bool("OPENER_ENABLED", True)                      # one-tap "how would you like to start" before the offer
SHOW_UNFINISHED_PROFILES = _bool("SHOW_UNFINISHED_PROFILES", False)  # false: non-anchor profiles need a chat contact AND a photo to be shown
STORIES_CHANNEL_LANGS = tuple(x.strip().lower() for x in (os.getenv("STORIES_CHANNEL_LANGS") or "").split(",") if x.strip())  # e.g. "ru,uk"; empty = all

# --- deprecated: accepted and ignored ---
DEPRECATED_VARS = ("PUB_LINK_DE", "PUB_LINK_EN", "PUB_LINK_ES", "PUB_LINK_FR", "PUB_LINK_RU", "PUB_LINK_UK",
                   "VIP_PROMOS_ENABLED", "CHATTER_IDS", "PRIVATE_CHANNEL_ID", "STARS_PRICE", "ACCESS_DAYS",
                   "PLANS_JSON", "PITCH_PLANS", "EXPIRED_PLAN", "WARMUP_QUESTIONS", "HANDOFF_HOURS",
                   "HANDOFF_RETURN_ENABLED", "PRIVATE_CHANNEL_URL", "AGE_RETRY_COOLDOWN_HOURS", "BOOST_PRICE", "BOOST_DAYS", "PROMO_DELAY_HOURS")
_present = [v for v in DEPRECATED_VARS if os.getenv(v) is not None]
if _present:
    log.info("Deprecated env vars present and ignored (safe to delete in Render): %s", ", ".join(_present))
