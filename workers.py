"""Background worker: rare reminders + a periodic, gentle stories-channel promo. Never blocks the bot loop.

Every proactive message passes the same guards: FOLLOWUPS_ENABLED, blocked, automation_paused / human_takeover_until,
the daily sending window in REMINDER_TIMEZONE, and a hard minimum gap between ANY two proactive messages to one user.
"""
import asyncio, logging, os, socket, time as _time
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo
from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError
from aiogram.types import InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb
import config, flows, payments, storage
from strings import t

log = logging.getLogger("workers")
WORKER_ID = f"render-{socket.gethostname()}-{os.getpid()}"     # unique per instance, also during a deploy overlap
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
            or bool(u.get("automation_paused")) or bool(u.get("marketing_opt_out_at")) or bool(u.get("banned_at")))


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
    anchor = await storage.anchor_profile()
    cart_p = None
    if stage == 0:                                      # same chain, same timing: only the first text differs for an abandoned checkout
        cart_p = await storage.abandoned_checkout_profile(uid, config.INVOICE_TTL_HOURS)
        if cart_p and not flows.is_browsable(cart_p):
            cart_p = None
    p = cart_p or anchor
    L = flows.screen_lang(p, lang)
    name = flows.esc(flows.pname(p, L))
    text = t(L, "followup_cart", name=name) if cart_p else t(L, "followup", name=name)[stage]
    try:
        await bot.send_message(uid, text, reply_markup=flows.reminder_kb(L, anchor, cart_p))
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")          # right after the send ...
    job["_final"] = True                                 # ... and from here on worker_loop must NEVER reschedule this job
    try:
        await storage.update_user(uid, reminder_stage=min(stage + 1, 3), last_reminder_at=storage.iso(storage.now()))
        await storage.schedule_followup(uid, stage + 1, f"j{job['id']}")     # deterministic: a retry can't fork the chain
    except Exception:
        log.exception("bookkeeping after a sent reminder failed (job %s): message was sent, NOT retrying", job["id"])


async def handle_stories_promo(bot: Bot, job: dict):
    """A gentle, native promo of the separate 18+ stories channel, repeated every PROMO_REPEAT_DAYS. Nothing is sold here.
    A job that comes too soon after the previous promo (a duplicate chain) is cancelled, so there is only ever one chain."""
    uid = job["user_id"]
    u = await storage.get_user(uid)
    if (_blocked_for_proactive(u) or not flows.stories_ok(u.get("lang"))
            or u.get("sales_stage") not in PROMO_STAGES):          # also: only languages the channel serves
        return await storage.finish_job(job["id"], "cancelled")
    prev = storage.parse_ts(u.get("stories_promo_at"))
    if prev and storage.now() - prev < timedelta(days=config.PROMO_REPEAT_DAYS) - timedelta(hours=1):
        return await storage.finish_job(job["id"], "cancelled", "duplicate promo chain")

    last = storage.parse_ts(u.get("last_reminder_at"))
    gap = timedelta(days=config.PROMO_MIN_GAP_DAYS)
    if last and storage.now() - last < gap:
        return await storage.reschedule_job(job["id"], last + gap)
    later = next_window_start()
    if later:
        return await storage.reschedule_job(job["id"], later)

    lang = u.get("lang") or "en"
    text = t(lang, "promo")
    kb = Kb(inline_keyboard=[[Btn(text=t(lang, "btn_stories_open"), url=config.STORIES_CHANNEL_URL)]])
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")
    job["_final"] = True                                 # never re-send this promo because of a later error
    try:
        stamp = storage.iso(storage.now())
        await storage.update_user(uid, stories_promo_at=stamp, last_reminder_at=stamp)
        await storage.schedule_promo(uid, stamp)         # the next one, PROMO_REPEAT_DAYS later (dedupe key follows `stamp`)
    except Exception:
        log.exception("bookkeeping after the promo failed (job %s): message was sent, NOT retrying", job["id"])


async def handle_first_like(bot: Bot, job: dict):
    """The delayed 'new crush' message (FIRST_LIKE_DELAY_SEC after the gate). A reply to the user's own action, so it ignores the
    reminder window and the minimum gap; it still respects blocked / banned / paused / opted-out users. Sent once per user."""
    uid = job["user_id"]
    u = await storage.get_user(uid)
    if (not u or u.get("blocked") or u.get("banned_at") or u.get("marketing_opt_out_at") or storage.is_human_active(u)
            or (u.get("sales_stage") or "new") in flows.AGE_PENDING or flows.needs_gate(u)):
        return await storage.finish_job(job["id"], "cancelled")
    p = await storage.anchor_profile()
    if not p:
        return await storage.finish_job(job["id"], "cancelled", "no anchor profile")
    if not await flows.send_crush(bot, uid, u.get("lang") or "en", p):
        return await storage.finish_job(job["id"], "cancelled", "user blocked bot")
    await storage.finish_job(job["id"], "sent")
    job["_final"] = True                                 # never re-send because of a later error
    try:
        await storage.track(uid, "crush", profile=p["slug"])
        await flows.touch(uid, u, f"cr{job['id']}")      # the reminder chain starts from the crush
    except Exception:
        log.exception("bookkeeping after the crush message failed (job %s): message was sent, NOT retrying", job["id"])


HANDLERS = {"followup": handle_followup, "stories_promo": handle_stories_promo, "first_like": handle_first_like}


async def _run_jobs(bot: Bot):
    await storage.recover_stale_jobs(10, MAX_ATTEMPTS)
    for job in await storage.due_jobs():
        if not await storage.claim_job(job, WORKER_ID):
            continue
        attempt = (job.get("attempts") or 0) + 1        # deferrals (night window, frequency cap) do NOT count as attempts
        try:
            handler = HANDLERS.get(job.get("job_type"))
            if handler:
                await handler(bot, job)
            else:                                       # e.g. legacy handoff_return jobs
                await storage.finish_job(job["id"], "cancelled", "unknown job_type")
        except Exception as e:
            log.exception("job %s failed (attempt %s)", job["id"], attempt)
            if job.get("_final"):
                continue                                # already sent and marked: never put it back to pending
            if attempt < MAX_ATTEMPTS:                  # transient error (network, Telegram 5xx): retry later
                await storage.reschedule_job(job["id"], storage.now() + RETRY_DELAY, str(e)[:500], attempts=attempt)
            else:
                await storage.finish_job(job["id"], "failed", str(e)[:500])


async def worker_loop(bot: Bot, interval: int = 60):
    """One loop, three independent safety layers; a failure in one never stops the others."""
    last_reconcile = float("-inf")                      # run the first reconcile right after start-up
    while True:
        try:
            await _run_jobs(bot)
        except Exception:
            log.exception("job loop error")
        try:
            await payments.retry_pending(bot)           # receipts not recorded yet (DB was down / crash during on_paid)
            await payments.redeliver(bot)               # recorded but the user message / admin note did not go out
        except Exception:
            log.exception("payment retry loop error")
        if config.RECONCILE_ENABLED and _time.monotonic() - last_reconcile >= config.RECONCILE_EVERY_MIN * 60:
            last_reconcile = _time.monotonic()
            try:
                await payments.reconcile(bot)
            except Exception:
                log.exception("reconcile error")
        await asyncio.sleep(interval)
