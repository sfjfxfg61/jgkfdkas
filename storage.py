"""Supabase access, matched to the provided DDL. supabase-py is sync, so every call runs in a thread."""
import asyncio, logging
from datetime import datetime, timedelta, timezone
import time
from supabase import create_client, Client
import config

log = logging.getLogger("storage")
_sb: Client | None = None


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
    """Manual pause by admin, or an unexpired takeover window (legacy column, kept for compatibility)."""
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


async def resume(user_id: int) -> str | None:
    """Admin 'Resume': clears the manual pause / takeover flag. Returns the user's stage."""
    await update_user(user_id, automation_paused=False, human_takeover_until=None)
    u = await get_user(user_id)
    return (u or {}).get("sales_stage")


async def set_lang(user_id: int, lang: str):
    await update_user(user_id, lang=lang, language_selected=True)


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


# ---------------- profiles ----------------
_prof_cache: tuple[float, list[dict]] = (0.0, [])
_PROF_TTL = 60.0


async def list_profiles() -> list[dict]:
    """Active profiles: anchor first, then sort_order, id. Cached for 60s (the list is tiny and read on every screen)."""
    global _prof_cache
    ts, rows = _prof_cache
    if rows and time.monotonic() - ts < _PROF_TTL:
        return rows
    rows = await run(lambda: sb().table("profiles").select("*").eq("active", True)
                     .order("is_anchor", desc=True).order("sort_order").order("id").execute().data)
    _prof_cache = (time.monotonic(), rows)
    return rows


def _invalidate_profiles():
    global _prof_cache
    _prof_cache = (0.0, [])


async def all_profiles() -> list[dict]:
    """Admin view: includes inactive profiles, never cached."""
    return await run(lambda: sb().table("profiles").select("*").order("is_anchor", desc=True)
                     .order("sort_order").order("id").execute().data)


async def get_profile(profile_id: int) -> dict | None:
    return next((p for p in await list_profiles() if p["id"] == profile_id), None)


async def get_profile_any(profile_id: int) -> dict | None:
    """Including inactive (a paid unlock must keep working even if the profile was hidden afterwards)."""
    r = await run(lambda: sb().table("profiles").select("*").eq("id", profile_id).limit(1).execute().data)
    return r[0] if r else None


async def get_profile_by_slug(slug: str) -> dict | None:
    r = await run(lambda: sb().table("profiles").select("*").eq("slug", slug).limit(1).execute().data)
    return r[0] if r else None


async def anchor_profile() -> dict | None:
    rows = await list_profiles()
    return next((p for p in rows if p.get("is_anchor")), rows[0] if rows else None)


async def set_profile_photo(profile_id: int, file_id: str):
    await run(lambda: sb().table("profiles").update({"photo_file_id": file_id}).eq("id", profile_id).execute())
    _invalidate_profiles()


# ---------------- entitlements ----------------
async def has_unlock(user_id: int, profile_id: int) -> bool:
    r = await run(lambda: sb().table("chat_unlocks").select("id").eq("user_id", user_id)
                  .eq("profile_id", profile_id).limit(1).execute().data)
    return bool(r)


async def last_unlock_profile(user_id: int) -> int | None:
    r = await run(lambda: sb().table("chat_unlocks").select("profile_id").eq("user_id", user_id)
                  .order("created_at", desc=True).limit(1).execute().data)
    return r[0]["profile_id"] if r else None


async def unlocked_ids(user_id: int) -> set[int]:
    r = await run(lambda: sb().table("chat_unlocks").select("profile_id").eq("user_id", user_id).execute().data)
    return {x["profile_id"] for x in r}


async def active_boost(user_id: int) -> datetime | None:
    """End of the user's currently active boost, or None."""
    r = await run(lambda: sb().table("boosts").select("ends_at").eq("user_id", user_id)
                  .gt("ends_at", iso(now())).order("ends_at", desc=True).limit(1).execute().data)
    return parse_ts(r[0]["ends_at"]) if r else None


# ---------------- payments ----------------
async def process_payment(user_id: int, charge_id: str, payload: str, amount: int, currency: str,
                          kind: str, profile_id: int, boost_days: int) -> dict:
    """ONE transaction in Postgres (RPC process_stars_payment): payment row + unlock/boost + partner commission.
    Idempotent per telegram_charge_id: a repeat returns {"status": "duplicate"} and changes nothing.
    Status: ok | duplicate | user_missing | review_profile_missing | review_already_unlocked | review_unknown_kind."""
    params = {"p_user_id": user_id, "p_charge_id": charge_id, "p_payload": payload, "p_amount": amount,
              "p_currency": currency, "p_kind": kind, "p_profile_id": profile_id, "p_boost_days": boost_days}
    r = await run(lambda: sb().rpc("process_stars_payment", params).execute().data)
    return r if isinstance(r, dict) else {}


# ---------------- reports ----------------
REPORT_REASONS = ("spam", "inappropriate", "payment", "other")
REPORT_SCREENS = {"p": "profile", "u": "unlock", "b": "boost"}


async def count_reports(user_id: int, since: datetime) -> int:
    r = await run(lambda: sb().table("reports").select("id", count="exact").eq("user_id", user_id)
                  .gte("created_at", iso(since)).execute())
    return r.count or 0


async def add_report(user_id: int, profile_id: int | None, screen: str, reason: str) -> dict:
    row = {"user_id": user_id, "profile_id": profile_id, "screen": screen, "reason": reason}
    return (await run(lambda: sb().table("reports").insert(row).execute().data))[0]


async def mark_report_reviewed(report_id: int):
    await run(lambda: sb().table("reports").update({"status": "reviewed"}).eq("id", report_id).execute())


async def open_reports(limit: int = 10) -> list[dict]:
    return await run(lambda: sb().table("reports").select("*").eq("status", "open")
                     .order("created_at", desc=True).limit(limit).execute().data)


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


async def schedule_promo(user_id: int):
    """One gentle 18+ stories-channel promo per user (dedupe_key is per user, so it can only ever be created once)."""
    if config.FOLLOWUPS_ENABLED and config.STORIES_CHANNEL_URL:
        await schedule_job(user_id, "stories_promo", now() + timedelta(hours=config.PROMO_DELAY_HOURS), f"promo:{user_id}")


async def cancel_pending_jobs(user_id: int):
    """Cancels pending reminder jobs when the user acts. The one-off stories promo is NOT cancelled by activity
    (its handler re-checks every guard itself)."""
    await run(lambda: sb().table("automation_jobs").update({"status": "cancelled"})
              .eq("user_id", user_id).eq("status", "pending").neq("job_type", "stories_promo").execute())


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
