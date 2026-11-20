"""Environment config.

Required vars fail fast with ONE clear message listing everything that is missing.
Optional / numeric vars never crash the bot: bad values fall back to defaults and are logged.
Deprecated vars (PUB_LINK_*, VIP_PROMOS_ENABLED, ...) are tolerated and ignored.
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

# --- operator for DM handoff (optional now: without it the "DM" button is hidden, bot does not crash) ---
OPERATOR = (os.getenv("OPERATOR_DM_USERNAME") or os.getenv("OPERATOR_USERNAME") or "").strip().lstrip("@")
if not OPERATOR:
    log.warning("OPERATOR_DM_USERNAME is not set: the 'Personal DMs' button is disabled")

# --- delivery of paid access ---
PRIVATE_CHANNEL_URL = os.getenv("PRIVATE_CHANNEL_URL", "").strip()   # static fallback invite link
PRIVATE_CHANNEL_ID = os.getenv("PRIVATE_CHANNEL_ID", "").strip()     # optional -100xxxxxxxxxx: single-use links + auto-removal

# --- infra / behaviour ---
PORT = _int("PORT", 8080, 1, 65535)
FOLLOWUPS_ENABLED = _bool("FOLLOWUPS_ENABLED", True)
DAILY_LIMIT = _int("DAILY_MESSAGE_LIMIT", 60, 1, 10000)
RATE_BURST = _int("RATE_BURST", 5, 1, 100)            # max text messages per RATE_WINDOW_SEC per user (in-memory flood guard)
RATE_WINDOW_SEC = _int("RATE_WINDOW_SEC", 10, 1, 600)
PERSONA_NAME = os.getenv("PERSONA_NAME", "Mia").strip() or "Mia"

# --- funnel tuning ---
WARMUP_QUESTIONS = _int("WARMUP_QUESTIONS", 3, 0, 3)  # 0 = straight to pitch after 18+, 1..3 = number of warm-up questions
HANDOFF_HOURS = _int("HANDOFF_HOURS", 36, 1, 168)     # how long the lead is parked with the operator
HANDOFF_RETURN_ENABLED = _bool("HANDOFF_RETURN_ENABLED", True)  # after HANDOFF_HOURS, unpaid lead goes back to the funnel

# --- product (see catalog.py for plans) ---
STARS_PRICE = _int("STARS_PRICE", 250, 1, 10000)
ACCESS_DAYS = _int("ACCESS_DAYS", 30, 0, 3650)        # 0 = lifetime
PLANS_JSON = os.getenv("PLANS_JSON", "").strip()      # optional: {"vip": {"stars": 1500, "days": 0}, ...}
PITCH_PLANS = _csv("PITCH_PLANS", "access")           # plan keys shown on the pitch keyboard, in order
EXPIRED_PLAN = (os.getenv("EXPIRED_PLAN") or "renew").strip().lower()   # plan offered first to expired users

# --- reminders: only sent inside an 11h window starting at REMINDER_TIME (REMINDER_TIMEZONE) ---
REMINDER_TIMEZONE = os.getenv("REMINDER_TIMEZONE", "Europe/Berlin")
REMINDER_START_MIN = _hhmm(os.getenv("REMINDER_TIME", "10:00"), 600)
REMINDER_END_MIN = min(REMINDER_START_MIN + 660, 1439)
REMINDER_GAPS_HOURS = [4, 20, 48]   # delay before reminder 1, 2, 3
MAX_REMINDERS = 3                   # users.reminder_stage CHECK allows 0..3

# --- deprecated: accepted and ignored ---
DEPRECATED_VARS = ("PUB_LINK_DE", "PUB_LINK_EN", "PUB_LINK_ES", "PUB_LINK_FR", "PUB_LINK_RU", "PUB_LINK_UK",
                   "VIP_PROMOS_ENABLED", "CHATTER_IDS")
_present = [v for v in DEPRECATED_VARS if os.getenv(v) is not None]
if _present:
    log.info("Deprecated env vars present and ignored (safe to delete in Render): %s", ", ".join(_present))
