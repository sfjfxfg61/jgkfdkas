"""Background worker: followups, handoff return, access expiry. Never blocks the bot loop."""
import asyncio, logging, os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
import config, flows, storage
from strings import t

log = logging.getLogger("workers")
WORKER_ID = f"render-{os.getpid()}"
FOLLOWUP_STAGES = ("warm_1", "warm_2", "warm_3", "pitched", "expired")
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


async def handle_followup(bot: Bot, job: dict):
    uid = job["user_id"]
    stage = int((job.get("payload") or {}).get("stage", 0))
    u = await storage.get_user(uid)
    if (not config.FOLLOWUPS_ENABLED or not u or u.get("blocked") or storage.is_human_active(u)
            or u.get("sales_stage") not in FOLLOWUP_STAGES or stage >= config.MAX_REMINDERS):
        return await storage.finish_job(job["id"], "cancelled")

    later = next_window_start()
    if later:                                           # don't ping people at night
        return await storage.reschedule_job(job["id"], later)

    lang = u.get("lang") or "en"
    text = t(lang, "followup")[stage]
    st = u.get("sales_stage")
    kb = flows.pitch_kb(lang, expired=(st == "expired")) if st in ("pitched", "expired") else None
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")          # right after the send: a later error must not trigger a re-send
    await storage.log_message(uid, "assistant", text)
    await storage.update_user(uid, reminder_stage=min(stage + 1, 3), last_reminder_at=storage.iso(storage.now()))
    await storage.schedule_followup(uid, stage + 1, f"j{job['id']}")     # deterministic: a retry of this job can't fork the chain


async def handle_handoff_return(bot: Bot, job: dict):
    """Operator window is over: if the lead is still unpaid, gently put them back into the funnel."""
    uid = job["user_id"]
    u = await storage.get_user(uid)
    if (not config.HANDOFF_RETURN_ENABLED or not u or u.get("blocked") or u.get("is_paid")
            or u.get("automation_paused")                # admin paused manually: never override
            or u.get("sales_stage") != "dm_handoff" or await storage.has_active_grant(uid)):
        return await storage.finish_job(job["id"], "cancelled")
    until = storage.parse_ts(u.get("human_takeover_until"))
    if until and until > storage.now():                  # window was extended meanwhile
        return await storage.reschedule_job(job["id"], until)
    later = next_window_start()
    if later:
        return await storage.reschedule_job(job["id"], later)

    lang = u.get("lang") or "en"
    text = t(lang, "handoff_return")
    try:
        await bot.send_message(uid, text, reply_markup=flows.pitch_kb(lang))
    except TelegramForbiddenError:
        await storage.update_user(uid, blocked=True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")
    await storage.log_message(uid, "assistant", text)
    await storage.update_user(uid, sales_stage="pitched", human_takeover_until=None, reminder_stage=0)
    await storage.track(uid, "handoff_returned", ref=u.get("ref"))
    await storage.schedule_followup(uid, 0, f"j{job['id']}")


HANDLERS = {"followup": handle_followup, "handoff_return": handle_handoff_return}


async def expire_access(bot: Bot):
    for g in await storage.expired_grants():
        uid = g["user_id"]
        try:
            if await storage.has_active_grant(uid):     # renewed in the meantime
                await storage.mark_grant_processed(g["source"])
                continue
            if config.PRIVATE_CHANNEL_ID:
                try:
                    cid = int(config.PRIVATE_CHANNEL_ID)
                    await bot.ban_chat_member(cid, uid)
                    await bot.unban_chat_member(cid, uid, only_if_is_banned=True)   # removed, can re-join after renewing
                except Exception as e:
                    log.warning("channel removal failed for %s: %s", uid, e)
            await storage.update_user(uid, is_paid=False, is_premium=False, subscription_tier="free", sales_stage="expired")
            await storage.mark_grant_processed(g["source"])
            u = await storage.get_user(uid) or {}
            lang = u.get("lang") or "en"
            try:
                await bot.send_message(uid, t(lang, "expired"), reply_markup=flows.pitch_kb(lang, expired=True))
                await storage.schedule_followup(uid, 0, f"exp{g['source'][-24:]}")
            except TelegramForbiddenError:
                await storage.update_user(uid, blocked=True)
        except Exception:
            log.exception("expire_access failed for %s", uid)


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
                    else:
                        await storage.finish_job(job["id"], "cancelled", "unknown job_type")
                except Exception as e:
                    log.exception("job %s failed (attempt %s)", job["id"], attempt)
                    if attempt < MAX_ATTEMPTS:          # transient error (network, Telegram 5xx): retry later
                        await storage.reschedule_job(job["id"], storage.now() + RETRY_DELAY, str(e)[:500])
                    else:
                        await storage.finish_job(job["id"], "failed", str(e)[:500])
            await expire_access(bot)
        except Exception:
            log.exception("worker loop error")
        await asyncio.sleep(interval)
