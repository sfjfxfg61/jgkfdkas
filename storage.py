"""Supabase access, matched to the provided DDL. supabase-py is sync, so every call runs in a thread."""
import asyncio, logging, re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_DOWN
from supabase import create_client, Client
import config

log = logging.getLogger("storage")
_sb: Client | None = None
PARTNER_CODE_RE = re.compile(r"^[a-z0-9_]{3,32}$")   # same as traffic_partners.code CHECK


def sb() -> Client:
    global _sb
    if _sb is None:
        _sb = create_client(config.SUPABASE_URL, config.SUPABASE_KEY)
    return _sb


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(d: datetime) -> str:
    return d.isoformat()


def parse_ts(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def is_duplicate_error(e: Exception) -> bool:
    s = str(e).lower()
    return "23505" in s or "duplicate" in s or "unique" in s


async def run(fn):
    return await asyncio.to_thread(fn)


async def fetch_all(table: str, cols: str, order: str, gte: tuple | None = None, flt=None) -> list[dict]:
    """Paginate past PostgREST's 1000-row default cap. `order` must be a unique-ish column for stable pages."""
    out: list[dict] = []
    start = 0
    while True:
        def _f(s=start):
            q = sb().table(table).select(cols)
            if gte:
                q = q.gte(*gte)
            if flt:
                q = flt(q)
            return q.order(order).range(s, s + 999).execute().data
        rows = await run(_f)
        out += rows
        if len(rows) < 1000:
            return out
        start += 1000


# ---------------- users ----------------
async def upsert_user(user_id: int, username: str | None, first_name: str | None, lang: str, ref: str | None = None) -> dict:
    """Create the user or touch it. Writes ONLY fields that actually changed and never overwrites
    lang / stage / payment / subscription fields. Attribution (ref): first real source wins, frozen after payment."""
    def _f():
        def _get():
            r = sb().table("users").select("*").eq("user_id", user_id).limit(1).execute().data
            return r[0] if r else None
        row = _get()
        if row is None:
            new = {"user_id": user_id, "username": username, "first_name": first_name, "lang": lang,
                   "acquisition_lang": lang, "ref": ref or "direct", "sales_stage": "new",
                   "first_bot_start_at": iso(now())}
            try:
                return sb().table("users").insert(new).execute().data[0]
            except Exception:           # concurrent insert of the same user
                row = _get()
                if row is None:
                    raise
        upd: dict = {}
        if username != row.get("username"):
            upd["username"] = username
        if first_name != row.get("first_name"):
            upd["first_name"] = first_name
        if row.get("blocked"):
            upd["blocked"] = False
        la = parse_ts(row.get("last_active_at"))
        if la is None or (now() - la).total_seconds() > 60:
            upd["last_active_at"] = iso(now())
        if ref and row.get("ref") in (None, "direct") and not row.get("is_paid"):
            upd["ref"] = ref
        if upd:
            sb().table("users").update(upd).eq("user_id", user_id).execute()
        return {**row, **upd}
    return await run(_f)


async def get_user(user_id: int) -> dict | None:
    r = await run(lambda: sb().table("users").select("*").eq("user_id", user_id).limit(1).execute().data)
    return r[0] if r else None


async def update_user(user_id: int, **fields):
    fields["updated_at"] = iso(now())
    await run(lambda: sb().table("users").update(fields).eq("user_id", user_id).execute())


def is_human_active(u: dict) -> bool:
    """Manual pause by admin, or an unexpired operator handoff."""
    if u.get("automation_paused"):
        return True
    h = parse_ts(u.get("human_takeover_until"))
    return bool(h and h > now())


async def bump_daily(u: dict) -> int:
    today = now().date().isoformat()
    n = 1 if str(u.get("daily_message_date")) != today else (u.get("daily_message_count") or 0) + 1
    await update_user(u["user_id"], daily_message_count=n, daily_message_date=today,
                      total_messages=(u.get("total_messages") or 0) + 1)
    u["daily_message_count"], u["daily_message_date"] = n, today
    return n


async def set_handoff(user_id: int, hours: int | None = None) -> datetime:
    """Park the lead with the operator for `hours`. Does NOT set automation_paused (that flag is the admin's
    manual pause and never expires), so the lead can come back automatically."""
    until = now() + timedelta(hours=hours or config.HANDOFF_HOURS)
    await update_user(user_id, sales_stage="dm_handoff", human_takeover_until=iso(until))
    return until


async def resume(user_id: int) -> str | None:
    """Admin 'Resume': clears pause/handoff and returns the lead to the pitch. Returns the new stage if changed."""
    u = await get_user(user_id)
    fields: dict = {"automation_paused": False, "human_takeover_until": None}
    stage = None
    if u and u.get("sales_stage") == "dm_handoff":
        stage = fields["sales_stage"] = "pitched"
    await update_user(user_id, **fields)
    return stage


async def release_expired_handoff(u: dict) -> dict:
    """Lazy safety net: an unpaid lead whose handoff window is over goes back to 'pitched'."""
    if u.get("sales_stage") != "dm_handoff" or u.get("is_paid") or u.get("automation_paused"):
        return u
    h = parse_ts(u.get("human_takeover_until"))
    if h and h > now():
        return u
    await update_user(u["user_id"], sales_stage="pitched", human_takeover_until=None)
    return {**u, "sales_stage": "pitched", "human_takeover_until": None}


# ---------------- messages / memories / tracking ----------------
async def log_message(user_id: int, role: str, text: str):
    row = {"user_id": user_id, "role": role, "content": (text or "")[:8000]}
    try:
        await run(lambda: sb().table("messages").insert(row).execute())
    except Exception:
        log.exception("log_message failed")


async def recent_messages(user_id: int, limit: int = 8) -> list[dict]:
    r = await run(lambda: sb().table("messages").select("role,content").eq("user_id", user_id)
                  .order("created_at", desc=True).limit(limit).execute().data)
    return list(reversed(r))


async def save_memory(user_id: int, key: str, value: str):
    value = (value or "")[:500]

    def _f():
        r = sb().table("memories").select("id").eq("user_id", user_id).eq("memory_key", key).limit(1).execute().data
        if r:
            sb().table("memories").update({"memory_value": value, "updated_at": iso(now())}).eq("id", r[0]["id"]).execute()
        else:
            sb().table("memories").insert({"user_id": user_id, "memory_key": key, "memory_value": value}).execute()
    try:
        await run(_f)
    except Exception:
        log.exception("save_memory failed")


async def get_memory(user_id: int, key: str) -> str | None:
    try:
        r = await run(lambda: sb().table("memories").select("memory_value").eq("user_id", user_id)
                      .eq("memory_key", key).limit(1).execute().data)
        return r[0]["memory_value"] if r else None
    except Exception:
        log.exception("get_memory failed")
        return None


async def track(user_id: int, event: str, **props):
    """events (raw log) + funnel_progress (first/last/hits per user+event). Never raises."""
    def _f():
        sb().table("events").insert({"user_id": user_id, "event": event, "properties": props}).execute()
        r = sb().table("funnel_progress").select("hits").eq("user_id", user_id).eq("event", event).limit(1).execute().data
        t = iso(now())
        if r:
            sb().table("funnel_progress").update({"last_at": t, "hits": (r[0]["hits"] or 0) + 1}) \
                .eq("user_id", user_id).eq("event", event).execute()
        else:
            sb().table("funnel_progress").insert({"user_id": user_id, "event": event, "first_at": t, "last_at": t}).execute()
    try:
        await run(_f)
    except Exception:
        log.exception("track failed")


# ---------------- payments / access / partners ----------------
async def record_payment(user: dict, charge_id: str, payload: str, amount: int, currency: str,
                         plan: str, days: int, ends_at: datetime) -> dict | None:
    """Returns the new payment row, or None if this charge was already recorded (Telegram retries)."""
    def _f():
        if sb().table("payments").select("id").eq("telegram_charge_id", charge_id).limit(1).execute().data:
            return None
        row = {"user_id": user["user_id"], "telegram_charge_id": charge_id, "payload": payload, "amount": amount,
               "currency": currency, "plan": plan, "duration_days": days or 36500, "entitlement_until": iso(ends_at),
               "market": user.get("market") or "global", "pricing_variant": user.get("pricing_variant") or "control"}
        try:
            return sb().table("payments").insert(row).execute().data[0]
        except Exception as e:
            if is_duplicate_error(e):
                return None
            raise
    return await run(_f)


async def credit_partner(user_id: int, ref: str | None, payment_id: int, gross_stars: int) -> dict | None:
    """If `ref` is an active traffic_partners.code, record the commission. Idempotent per payment_id
    (traffic_commissions.payment_id is UNIQUE). Returns {code, commission_stars, pct} or None."""
    code = (ref or "").strip().lower()
    if not PARTNER_CODE_RE.match(code):
        return None

    def _f():
        p = sb().table("traffic_partners").select("id,telegram_user_id,commission_pct,code") \
            .eq("code", code).eq("active", True).limit(1).execute().data
        if not p:
            return None
        p = p[0]
        if p["telegram_user_id"] == user_id:                 # partners don't earn on their own purchases
            return None
        if sb().table("traffic_commissions").select("id").eq("payment_id", payment_id).limit(1).execute().data:
            return None
        pct = Decimal(str(p["commission_pct"]))
        stars = int((Decimal(gross_stars) * pct / 100).to_integral_value(rounding=ROUND_DOWN))
        row = {"partner_id": p["id"], "payment_id": payment_id, "user_id": user_id, "gross_stars": gross_stars,
               "commission_pct": float(pct), "commission_stars": stars}
        try:
            sb().table("traffic_commissions").insert(row).execute()
        except Exception as e:
            if is_duplicate_error(e):
                return None
            raise
        return {"code": p["code"], "commission_stars": stars, "pct": float(pct)}
    return await run(_f)


def compute_ends_at(u: dict | None, days: int) -> datetime:
    base = now()
    cur = parse_ts((u or {}).get("premium_until"))
    if cur and cur > base:
        base = cur                                  # renewals stack
    return base + timedelta(days=days or 36500)


async def grant_access(user_id: int, charge_id: str, payment_id: int, tier: str, ends_at: datetime):
    row = {"source": f"stars:{charge_id}", "user_id": user_id, "payment_id": payment_id, "tier": tier,
           "ends_at": iso(ends_at)}
    await run(lambda: sb().table("access_grants").upsert(row, on_conflict="source").execute())
    await update_user(user_id, is_paid=True, is_premium=True, subscription_tier=tier, premium_until=iso(ends_at),
                      sales_stage="paid", last_payment_at=iso(now()), human_takeover_until=None)


async def expired_grants(limit: int = 20) -> list[dict]:
    return await run(lambda: sb().table("access_grants").select("*").lte("ends_at", iso(now()))
                     .is_("revoked_at", "null").is_("expired_processed_at", "null").limit(limit).execute().data)


async def has_active_grant(user_id: int) -> bool:
    r = await run(lambda: sb().table("access_grants").select("source").eq("user_id", user_id)
                  .gt("ends_at", iso(now())).is_("revoked_at", "null").limit(1).execute().data)
    return bool(r)


async def mark_grant_processed(source: str):
    await run(lambda: sb().table("access_grants").update({"expired_processed_at": iso(now())})
              .eq("source", source).execute())


# ---------------- automation_jobs ----------------
async def schedule_job(user_id: int, job_type: str, when: datetime, dedupe_key: str, payload: dict | None = None):
    """Insert a job; a repeated call with the same dedupe_key is a silent no-op (UNIQUE + ignore_duplicates)."""
    row = {"user_id": user_id, "job_type": job_type, "status": "pending", "scheduled_at": iso(when),
           "dedupe_key": dedupe_key, "payload": payload or {}}
    try:
        await run(lambda: sb().table("automation_jobs").upsert(row, on_conflict="dedupe_key", ignore_duplicates=True).execute())
    except Exception:
        log.exception("schedule_job failed (%s)", dedupe_key)


async def schedule_followup(user_id: int, stage: int, anchor: str):
    """`anchor` identifies the event that causes this reminder chain (telegram message id, callback id, parent job id).
    The same event retried => same dedupe_key => no duplicate job. A new user event => a new key."""
    if not config.FOLLOWUPS_ENABLED or stage >= config.MAX_REMINDERS:
        return
    when = now() + timedelta(hours=config.REMINDER_GAPS_HOURS[stage])
    await schedule_job(user_id, "followup", when, f"followup:{user_id}:{stage}:{anchor}", {"stage": stage})


async def schedule_handoff_return(user_id: int, until: datetime):
    if config.HANDOFF_RETURN_ENABLED:
        await schedule_job(user_id, "handoff_return", until, f"handoff_return:{user_id}:{int(until.timestamp())}")


async def cancel_pending_jobs(user_id: int):
    await run(lambda: sb().table("automation_jobs").update({"status": "cancelled"})
              .eq("user_id", user_id).eq("status", "pending").execute())


async def due_jobs(limit: int = 20) -> list[dict]:
    return await run(lambda: sb().table("automation_jobs").select("*").eq("status", "pending")
                     .lte("scheduled_at", iso(now())).order("scheduled_at").limit(limit).execute().data)


async def claim_job(job: dict, worker: str) -> bool:
    """Optimistic claim: only one worker can flip pending -> processing."""
    r = await run(lambda: sb().table("automation_jobs")
                  .update({"status": "processing", "locked_at": iso(now()), "locked_by": worker,
                           "attempts": (job.get("attempts") or 0) + 1})
                  .eq("id", job["id"]).eq("status", "pending").execute().data)
    return bool(r)


async def finish_job(job_id: int, status: str, error: str | None = None):
    fields = {"status": status, "last_error": error}
    if status == "sent":
        fields["sent_at"] = iso(now())
    await run(lambda: sb().table("automation_jobs").update(fields).eq("id", job_id).execute())


async def reschedule_job(job_id: int, when: datetime, error: str | None = None):
    await run(lambda: sb().table("automation_jobs").update(
        {"status": "pending", "scheduled_at": iso(when), "locked_at": None, "locked_by": None,
         "last_error": error}).eq("id", job_id).execute())


async def recover_stale_jobs(minutes: int = 10):
    cutoff = iso(now() - timedelta(minutes=minutes))
    await run(lambda: sb().table("automation_jobs").update({"status": "pending", "locked_at": None, "locked_by": None})
              .eq("status", "processing").lt("locked_at", cutoff).execute())
