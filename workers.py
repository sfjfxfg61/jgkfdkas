"""Background worker: rare reminders + one-off stories-channel promo. Never blocks the bot loop.

Every proactive message passes the same guards: FOLLOWUPS_ENABLED, blocked, automation_paused / human_takeover_until,
the daily sending window in REMINDER_TIMEZONE, and a hard minimum gap between ANY two proactive messages to one user.
"""
import asyncio, logging, os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb
import config, flows, storage
from strings import t

log = logging.getLogger("workers")
WORKER_ID = f"render-{os.getpid()}"
FOLLOWUP_STAGES = ("browsing",)                 # chatting users are handled by the chatter, never by reminders
PROMO_STAGES = ("browsing", "chatting")
MAX_ATTEMPTS = 3
RETRY_DELAY = timedelta(minutes=5)

try:
    TZ = ZoneInfo(config.REMINDER_TIMEZONE)
except Exception:
    log.warning("REMINDER_TIMEZONE=%r is invalid, using UTC", config.REMINDER_TIMEZONE)
    TZ = ZoneInfo("UTC")


def next_window_start() -> datetime | None:
    """None if we're inside the allowed sending window now, else the next window start (UTC)."""
    local = datetime.now(TZ)
    minute = local.hour * 60 + local.minute
    if config.REMINDER_START_MIN <= minute < config.REMINDER_END_MIN:
        return None
    day = local.date() if minute < config.REMINDER_START_MIN else local.date() + timedelta(days=1)
    start = datetime.combine(day, time(config.REMINDER_START_MIN // 60, config.REMINDER_START_MIN % 60), tzinfo=TZ)
    return start.astimezone(timezone.utc)


def _blocked_for_proactive(u: dict | None) -> bool:
    return (not config.FOLLOWUPS_ENABLED or not u or bool(u.get("blocked")) or storage.is_human_active(u)
            or bool(u.get("automation_paused")))


async def handle_followup(bot: Bot, job: dict):
    uid = job["user_id"]
    stage = int((job.get("payload") or {}).get("stage", 0))
    u = await storage.get_user(uid)
    if _blocked_for_proactive(u) or u.get("sales_stage") not in FOLLOWUP_STAGES or stage >= config.MAX_REMINDERS:
        return await storage.finish_job(job["id"], "cancelled")

    last = storage.parse_ts(u.get("last_reminder_at"))
    floor = timedelta(hours=config.REMINDER_MIN_GAP_HOURS)
    if last and storage.now() - last < floor:           # frequency cap across reminder chains and promo
        return await storage.reschedule_job(job["id"], last + floor)
    later = next_window_start()
    if later:                                           # don't ping people at night
        return await storage.reschedule_job(job["id"], later)

    lang = u.get("lang") or "en"
    name = flows.pname(await storage.anchor_profile(), lang)
    text = t(lang, "followup", name=flows.esc(name))[stage]
    try:
        await bot.send_message(uid, text, reply_markup=flows.home_kb(lang, name))
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")          # right after the send: a later error must not trigger a re-send
    await storage.log_message(uid, "assistant", text)
    await storage.update_user(uid, reminder_stage=min(stage + 1, 3), last_reminder_at=storage.iso(storage.now()))
    await storage.schedule_followup(uid, stage + 1, f"j{job['id']}")     # deterministic: a retry of this job can't fork the chain


async def handle_stories_promo(bot: Bot, job: dict):
    """One gentle, native promo of the separate 18+ stories channel. Nothing is sold here."""
    uid = job["user_id"]
    u = await storage.get_user(uid)
    if (_blocked_for_proactive(u) or not config.STORIES_CHANNEL_URL or u.get("stories_promo_at")
            or u.get("sales_stage") not in PROMO_STAGES):
        return await storage.finish_job(job["id"], "cancelled")

    last = storage.parse_ts(u.get("last_reminder_at"))
    gap = timedelta(days=config.PROMO_MIN_GAP_DAYS)
    if last and storage.now() - last < gap:
        return await storage.reschedule_job(job["id"], last + gap)
    later = next_window_start()
    if later:
        return await storage.reschedule_job(job["id"], later)

    lang = u.get("lang") or "en"
    text = t(lang, "promo")
    kb = Kb(inline_keyboard=[[Btn(text=t(lang, "btn_stories"), url=config.STORIES_CHANNEL_URL)]])
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")
    await storage.log_message(uid, "assistant", text)
    stamp = storage.iso(storage.now())
    await storage.update_user(uid, stories_promo_at=stamp, last_reminder_at=stamp)


HANDLERS = {"followup": handle_followup, "stories_promo": handle_stories_promo}


async def worker_loop(bot: Bot, interval: int = 60):
    while True:
        try:
            await storage.recover_stale_jobs()
            for job in await storage.due_jobs():
                if not await storage.claim_job(job, WORKER_ID):
                    continue
                attempt = (job.get("attempts") or 0) + 1
                try:
                    handler = HANDLERS.get(job.get("job_type"))
                    if handler:
                        await handler(bot, job)
                    else:                               # e.g. legacy handoff_return jobs
                        await storage.finish_job(job["id"], "cancelled", "unknown job_type")
                except Exception as e:
                    log.exception("job %s failed (attempt %s)", job["id"], attempt)
                    if attempt < MAX_ATTEMPTS:          # transient error (network, Telegram 5xx): retry later
                        await storage.reschedule_job(job["id"], storage.now() + RETRY_DELAY, str(e)[:500])
                    else:
                        await storage.finish_job(job["id"], "failed", str(e)[:500])
        except Exception:
            log.exception("worker loop error")
        await asyncio.sleep(interval)
