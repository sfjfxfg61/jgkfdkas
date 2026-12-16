"""Supabase access, matched to the provided DDL. supabase-py is sync, so every call runs in a thread."""
import asyncio, logging, uuid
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
    """Paginate past PostgREST's 1000-row default cap. `order` must be UNIQUE for stable pages (ties can skip or repeat rows between
    pages); a composite key is written "user_id,event"."""
    out: list[dict] = []
    start = 0
    while True:
        def _f(s=start):
            q = sb().table(table).select(cols)
            if gte:
                q = q.gte(*gte)
            if flt:
                q = flt(q)
            for col in order.split(","):
                q = q.order(col.strip())
            return q.range(s, s + 999).execute().data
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
            upd["unblocked_at"] = iso(now())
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


async def bump_daily(user_id: int) -> int:
    """Atomic in Postgres (RPC bump_daily_count): no read-modify-write race, one round trip."""
    r = await run(lambda: sb().rpc("bump_daily_count", {"p_user_id": user_id}).execute().data)
    return int(r or 0)


async def touch_active(user_id: int):
    await run(lambda: sb().table("users").update({"last_active_at": iso(now())}).eq("user_id", user_id).execute())


async def set_blocked(user_id: int, blocked: bool):
    """Only real transitions are written, so blocked_at / unblocked_at keep the time of the actual change."""
    f = {"blocked": True, "blocked_at": iso(now())} if blocked else {"blocked": False, "unblocked_at": iso(now())}
    try:
        await run(lambda: sb().table("users").update(f).eq("user_id", user_id).eq("blocked", not blocked).execute())
    except Exception:
        log.exception("set_blocked failed for %s", user_id)


async def audience_snapshot(active_days: int) -> dict:
    r = await run(lambda: sb().rpc("audience_snapshot", {"p_active_days": active_days}).execute().data)
    return r if isinstance(r, dict) else {}


async def resume(user_id: int) -> str | None:
    """Admin 'Resume': clears the manual pause / takeover flag. Returns the user's stage."""
    await update_user(user_id, automation_paused=False, human_takeover_until=None)
    u = await get_user(user_id)
    return (u or {}).get("sales_stage")


async def set_lang(user_id: int, lang: str):
    await update_user(user_id, lang=lang, language_selected=True)


# ---------------- messages / memories / tracking ----------------
async def track(user_id: int, event: str, **props):
    """events (raw log) + funnel_progress (first/last/hits) in ONE atomic RPC. Never raises."""
    try:
        await run(lambda: sb().rpc("track_event", {"p_user_id": user_id, "p_event": event, "p_props": props}).execute())
    except Exception:
        log.exception("track failed")


async def event_hits(user_id: int, event: str) -> int:
    """How many times the user did `event` (funnel_progress.hits)."""
    r = await run(lambda: sb().table("funnel_progress").select("hits").eq("user_id", user_id).eq("event", event).limit(1).execute().data)
    return int(r[0]["hits"]) if r else 0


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
                  .eq("profile_id", profile_id).is_("revoked_at", "null").limit(1).execute().data)
    return bool(r)


async def last_unlock_profile(user_id: int) -> int | None:
    r = await run(lambda: sb().table("chat_unlocks").select("profile_id").eq("user_id", user_id)
                  .is_("revoked_at", "null").order("created_at", desc=True).limit(1).execute().data)
    return r[0]["profile_id"] if r else None


async def unlocked_ids(user_id: int) -> set[int]:
    r = await run(lambda: sb().table("chat_unlocks").select("profile_id").eq("user_id", user_id)
                  .is_("revoked_at", "null").execute().data)
    return {x["profile_id"] for x in r}


async def active_boost(user_id: int) -> datetime | None:
    """End of the user's currently active boost, or None."""
    r = await run(lambda: sb().table("boosts").select("ends_at").eq("user_id", user_id)
                  .gt("ends_at", iso(now())).is_("revoked_at", "null").order("ends_at", desc=True).limit(1).execute().data)
    return parse_ts(r[0]["ends_at"]) if r else None


# ---------------- funnel context (real, recorded facts only) ----------------
async def abandoned_checkout_profile(user_id: int, ttl_hours: int) -> dict | None:
    """The profile of the user's newest UNPAID unlock invoice (still within its validity), if the chat is not unlocked yet."""
    since = iso(now() - timedelta(hours=ttl_hours))
    rows = await run(lambda: sb().table("invoices").select("profile_id").eq("user_id", user_id).eq("kind", "unlock")
                     .in_("status", ["open", "checkout"]).gte("created_at", since).order("created_at", desc=True).limit(1).execute().data)
    if not rows or not rows[0].get("profile_id"):
        return None
    pid = rows[0]["profile_id"]
    if await has_unlock(user_id, pid):
        return None
    return await get_profile(pid)


async def user_context(user_id: int) -> dict:
    """What the system actually knows about the user's path (no guesses): language, source, own pick on the intro screen,
    how many cards were opened, when they started. Printed as one line in the admin payment note."""
    u = await get_user(user_id) or {}
    rows = await run(lambda: sb().table("funnel_progress").select("event,hits").eq("user_id", user_id).execute().data)
    hits = {r["event"]: r["hits"] for r in rows}
    started = parse_ts(u.get("first_bot_start_at")) or parse_ts(u.get("created_at"))
    return {"lang": u.get("lang"), "ref": u.get("ref"), "opener": u.get("opener"), "cards": hits.get("card", 0),
            "boost_info": hits.get("boost_info", 0), "likes": hits.get("like", 0), "messages": hits.get("msg_sent", 0), "started": started,
            "days": (now() - started).days if started else None}


# ---------------- invoices ----------------
async def create_invoice(user_id: int, kind: str, profile_id: int | None, stars: int) -> str:
    """Server-side record of what was offered. Returns the invoice id (32 hex chars) used in the v2 payload."""
    inv = uuid.uuid4()
    row = {"id": str(inv), "user_id": user_id, "kind": kind, "profile_id": profile_id or None, "stars": stars}
    await run(lambda: sb().table("invoices").insert(row).execute())
    return inv.hex


async def get_invoice(inv_hex: str) -> dict | None:
    iid = str(uuid.UUID(inv_hex))
    r = await run(lambda: sb().table("invoices").select("*").eq("id", iid).limit(1).execute().data)
    return r[0] if r else None


async def count_invoices(user_id: int, since: datetime) -> int:
    r = await run(lambda: sb().table("invoices").select("id", count="exact").eq("user_id", user_id)
                  .gte("created_at", iso(since)).execute())
    return r.count or 0


async def reserve_checkout(inv_hex: str, user_id: int, amount: int, currency: str, ttl_hours: int) -> dict:
    """pre_checkout gate in ONE RPC: validates the invoice, entitlement and reserves it against a parallel invoice
    for the same item (closes the double-payment race). Returns {"status": ok|invalid|price|expired|unavailable|already|busy, "lang"}."""
    params = {"p_user_id": user_id, "p_invoice_id": str(uuid.UUID(inv_hex)), "p_amount": amount,
              "p_currency": currency, "p_ttl_hours": ttl_hours}
    r = await run(lambda: sb().rpc("reserve_checkout", params).execute().data)
    return r if isinstance(r, dict) else {"status": "error"}


# ---------------- payments ----------------
async def process_payment_v2(r: dict, cls: dict, boost_days: int) -> dict:
    """ONE transaction in Postgres (RPC process_stars_payment_v2): payment + unlock/boost + invoice + partner commission
    (commission ONLY for valid, delivered payments). Idempotent per telegram_charge_id.
    Result status: ok | review | duplicate | user_missing."""
    params = {"p_user_id": r["uid"], "p_charge_id": r["charge"], "p_payload": r["payload"], "p_amount": r["amount"],
              "p_currency": r["currency"], "p_kind": cls["kind"], "p_profile_id": cls["ref"], "p_boost_days": boost_days,
              "p_invoice_id": str(uuid.UUID(cls["invoice"])) if cls.get("invoice") else None,
              "p_raw": r.get("raw"), "p_valid": bool(cls["valid"]), "p_review_reason": cls.get("reason")}
    res = await run(lambda: sb().rpc("process_stars_payment_v2", params).execute().data)
    return res if isinstance(res, dict) else {}


async def get_payment(payment_id: int) -> dict | None:
    r = await run(lambda: sb().table("payments").select("*").eq("id", payment_id).limit(1).execute().data)
    return r[0] if r else None


async def user_payments(user_id: int, limit: int = 5) -> list[dict]:
    return await run(lambda: sb().table("payments").select("*").eq("user_id", user_id)
                     .order("created_at", desc=True).limit(limit).execute().data)


async def unlock_profile_id(payment_id: int) -> int | None:
    r = await run(lambda: sb().table("chat_unlocks").select("profile_id").eq("payment_id", payment_id).limit(1).execute().data)
    return r[0]["profile_id"] if r else None


async def commission_for_payment(payment_id: int) -> dict | None:
    r = await run(lambda: sb().table("traffic_commissions").select("commission_stars,commission_pct,partner_id,voided_at")
                  .eq("payment_id", payment_id).limit(1).execute().data)
    if not r:
        return None
    p = await run(lambda: sb().table("traffic_partners").select("code").eq("id", r[0]["partner_id"]).limit(1).execute().data)
    return {**r[0], "code": p[0]["code"] if p else "?"}


async def claim_delivery(payment_id: int) -> bool:
    """Atomic: only one caller at a time (2 min lease) may deliver / notify for a payment."""
    r = await run(lambda: sb().rpc("claim_delivery", {"p_payment_id": payment_id}).execute().data)
    return bool(r)


async def mark_delivered(payment_id: int):
    await run(lambda: sb().table("payments").update({"delivered_at": iso(now())}).eq("id", payment_id).execute())


async def mark_admin_notified(payment_id: int):
    await run(lambda: sb().table("payments").update({"admin_notified_at": iso(now())}).eq("id", payment_id).execute())


async def undelivered(older_sec: int = 45, newer_hours: int = 72, limit: int = 20) -> list[dict]:
    """Payments written by the v2 path whose user message or admin note has not gone out yet."""
    lo, hi = iso(now() - timedelta(hours=newer_hours)), iso(now() - timedelta(seconds=older_sec))
    return await run(lambda: sb().table("payments").select("*").eq("delivery_expected", True)
                     .or_("delivered_at.is.null,admin_notified_at.is.null")
                     .gte("created_at", lo).lt("created_at", hi).order("created_at").limit(limit).execute().data)


async def refund_db(payment_id: int, note: str) -> dict:
    r = await run(lambda: sb().rpc("refund_payment_db", {"p_payment_id": payment_id, "p_note": note}).execute().data)
    return r if isinstance(r, dict) else {}


# ---------------- payment inbox (durable receipt, written BEFORE processing) ----------------
async def inbox_put(r: dict, source: str = "handler"):
    row = {"telegram_charge_id": r["charge"], "user_id": r["uid"], "payload": r["payload"], "amount": r["amount"],
           "currency": r["currency"], "is_recurring": bool(r.get("recurring")), "raw": r.get("raw"), "source": source}
    await run(lambda: sb().table("payment_inbox").upsert(row, on_conflict="telegram_charge_id", ignore_duplicates=True).execute())


async def inbox_mark(charge: str, status: str, error: str | None, attempts: int):
    f = {"status": status, "last_error": error, "attempts": attempts}
    if status == "processed":
        f["processed_at"] = iso(now())
    await run(lambda: sb().table("payment_inbox").update(f).eq("telegram_charge_id", charge).execute())


async def inbox_pending(older_sec: int = 30, limit: int = 20, max_attempts: int = 10) -> list[dict]:
    cutoff = iso(now() - timedelta(seconds=older_sec))
    return await run(lambda: sb().table("payment_inbox").select("*").in_("status", ["received", "failed"])
                     .lt("attempts", max_attempts).lt("created_at", cutoff).order("created_at").limit(limit).execute().data)


async def known_charges(charges: list[str]) -> set[str]:
    """Charge ids that we already hold (processed payment, or a receipt that is still being retried)."""
    if not charges:
        return set()
    a = await run(lambda: sb().table("payments").select("telegram_charge_id").in_("telegram_charge_id", charges).execute().data)
    b = await run(lambda: sb().table("payment_inbox").select("telegram_charge_id").in_("telegram_charge_id", charges).execute().data)
    return {x["telegram_charge_id"] for x in a} | {x["telegram_charge_id"] for x in b}


# ---------------- support tickets ----------------
async def create_ticket(user_id: int, kind: str, payment_id: int | None = None, note: str | None = None) -> dict:
    row = {"user_id": user_id, "kind": kind, "payment_id": payment_id, "note": note}
    return (await run(lambda: sb().table("support_tickets").insert(row).execute().data))[0]


async def count_tickets(user_id: int, since: datetime) -> int:
    r = await run(lambda: sb().table("support_tickets").select("id", count="exact").eq("user_id", user_id)
                  .eq("kind", "user").gte("created_at", iso(since)).execute())
    return r.count or 0


async def get_ticket(ticket_id: int) -> dict | None:
    r = await run(lambda: sb().table("support_tickets").select("*").eq("id", ticket_id).limit(1).execute().data)
    return r[0] if r else None


async def append_ticket_note(ticket_id: int, text: str):
    tk = await get_ticket(ticket_id)
    old = (tk or {}).get("note") or ""
    new = (old + "\n" + text)[-4000:] if old else text[:4000]
    await run(lambda: sb().table("support_tickets").update({"note": new}).eq("id", ticket_id).execute())


async def close_ticket(ticket_id: int):
    await run(lambda: sb().table("support_tickets").update({"status": "closed", "closed_at": iso(now())})
              .eq("id", ticket_id).execute())


async def open_tickets(limit: int = 15) -> list[dict]:
    return await run(lambda: sb().table("support_tickets").select("*").eq("status", "open")
                     .order("created_at", desc=True).limit(limit).execute().data)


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


async def schedule_promo(user_id: int, stories_promo_at=None):
    """Periodic, gentle stories-channel promo. The dedupe_key follows the user's last promo, so calling this again
    (every /start does) never creates a second job for the same step: first promo `promo:<uid>`, the next ones
    `promo:<uid>:<last promo timestamp>`, PROMO_REPEAT_DAYS after the previous one."""
    if not (config.FOLLOWUPS_ENABLED and config.STORIES_CHANNEL_URL and config.STORIES_PROMO_ENABLED):
        return                                  # the entry gate replaced the periodic promo (STORIES_PROMO_ENABLED=false by default)
    last = parse_ts(stories_promo_at)
    if last is None:
        await schedule_job(user_id, "stories_promo", now() + timedelta(minutes=config.PROMO_DELAY_MINUTES), f"promo:{user_id}")
    else:
        await schedule_job(user_id, "stories_promo", last + timedelta(days=config.PROMO_REPEAT_DAYS), f"promo:{user_id}:{iso(last)}")


async def cancel_pending_jobs(user_id: int):
    """Cancels pending reminder jobs when the user acts. The one-off stories promo is NOT cancelled by activity
    (its handler re-checks every guard itself)."""
    await run(lambda: sb().table("automation_jobs").update({"status": "cancelled"})
              .eq("user_id", user_id).eq("status", "pending").neq("job_type", "stories_promo").execute())


async def due_jobs(limit: int = 20) -> list[dict]:
    return await run(lambda: sb().table("automation_jobs").select("*").eq("status", "pending")
                     .lte("scheduled_at", iso(now())).order("scheduled_at").limit(limit).execute().data)


async def claim_job(job: dict, worker: str) -> bool:
    """Optimistic claim: only one worker can flip pending -> processing. Does NOT touch `attempts`:
    deferrals (night window, frequency cap) are not failures; only real errors consume the retry budget."""
    r = await run(lambda: sb().table("automation_jobs")
                  .update({"status": "processing", "locked_at": iso(now()), "locked_by": worker})
                  .eq("id", job["id"]).eq("status", "pending").execute().data)
    return bool(r)


async def finish_job(job_id: int, status: str, error: str | None = None):
    fields = {"status": status, "last_error": error}
    if status == "sent":
        fields["sent_at"] = iso(now())
    await run(lambda: sb().table("automation_jobs").update(fields).eq("id", job_id).execute())


async def reschedule_job(job_id: int, when: datetime, error: str | None = None, attempts: int | None = None):
    f = {"status": "pending", "scheduled_at": iso(when), "locked_at": None, "locked_by": None, "last_error": error}
    if attempts is not None:
        f["attempts"] = attempts
    await run(lambda: sb().table("automation_jobs").update(f).eq("id", job_id).execute())


async def recover_stale_jobs(minutes: int = 10, max_attempts: int = 3):
    """Jobs stuck in `processing` (process killed mid-send): back to pending, or failed once the budget is used up."""
    try:
        await run(lambda: sb().rpc("recover_stale_jobs", {"p_minutes": minutes, "p_max": max_attempts}).execute())
    except Exception:
        log.exception("recover_stale_jobs failed")


# ---------------- analytics / partners ----------------
async def profile_card_views(since: datetime) -> dict:
    r = await run(lambda: sb().rpc("profile_card_views", {"p_since": iso(since)}).execute().data)
    return r if isinstance(r, dict) else {}


async def get_partner(code: str) -> dict | None:
    r = await run(lambda: sb().table("traffic_partners").select("*").eq("code", code.lower()).limit(1).execute().data)
    return r[0] if r else None


async def partner_owed(partner_id: int) -> tuple[int, int]:
    """(earned, paid_out) for one partner: only non-voided commissions of payments that are still valid (status ok)."""
    comm = await fetch_all("traffic_commissions", "payment_id,commission_stars,voided_at", "payment_id",
                           flt=lambda q: q.eq("partner_id", partner_id))
    ids = [c["payment_id"] for c in comm if not c.get("voided_at")]
    ok: set[int] = set()
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        rows = await run(lambda c=chunk: sb().table("payments").select("id,status").in_("id", c).execute().data)
        ok |= {r["id"] for r in rows if (r.get("status") or "ok") == "ok"}
    earned = sum(c["commission_stars"] for c in comm if not c.get("voided_at") and c["payment_id"] in ok)
    paid = sum(x["amount_stars"] for x in await fetch_all("partner_payouts", "id,amount_stars", "id",
                                                          flt=lambda q: q.eq("partner_id", partner_id)))
    return earned, paid


async def add_payout(partner_id: int, amount: int, note: str) -> dict | None:
    """Records a payout. Returns None when the same amount was recorded for this partner in the last 60 s (double tap)."""
    since = iso(now() - timedelta(seconds=60))
    dup = await run(lambda: sb().table("partner_payouts").select("id").eq("partner_id", partner_id)
                    .eq("amount_stars", amount).gte("created_at", since).limit(1).execute().data)
    if dup:
        return None
    row = {"partner_id": partner_id, "amount_stars": amount, "note": note[:500]}
    return (await run(lambda: sb().table("partner_payouts").insert(row).execute().data))[0]


# ---------------- likes (admin-approved matches) ----------------
async def add_like(user_id: int, profile_id: int) -> dict | None:
    """Stores a pending like. None = this user already liked this profile (UNIQUE(user_id, profile_id))."""
    row = {"user_id": user_id, "profile_id": profile_id, "status": "pending"}
    r = await run(lambda: sb().table("profile_likes").upsert(row, on_conflict="user_id,profile_id", ignore_duplicates=True).execute().data)
    return r[0] if r else None


async def get_like(user_id: int, profile_id: int) -> dict | None:
    r = await run(lambda: sb().table("profile_likes").select("*").eq("user_id", user_id).eq("profile_id", profile_id).limit(1).execute().data)
    return r[0] if r else None


async def get_like_by_id(like_id: int) -> dict | None:
    r = await run(lambda: sb().table("profile_likes").select("*").eq("id", like_id).limit(1).execute().data)
    return r[0] if r else None


async def decide_like(like_id: int, status: str) -> dict | None:
    """pending -> approved | declined, exactly once. None = it was already decided (double tap / two admins)."""
    r = await run(lambda: sb().table("profile_likes").update({"status": status, "decided_at": iso(now())})
                  .eq("id", like_id).eq("status", "pending").execute().data)
    return r[0] if r else None


async def likes_count(user_id: int) -> int:
    r = await run(lambda: sb().table("profile_likes").select("id", count="exact").eq("user_id", user_id).execute())
    return r.count or 0


async def pending_likes(limit: int = 10) -> list[dict]:
    """Pending likes, boosted users first (that is the priority), then oldest first."""
    rows = await run(lambda: sb().table("profile_likes").select("*").eq("status", "pending").order("created_at").limit(200).execute().data)
    if not rows:
        return []
    ids = list({r["user_id"] for r in rows})
    boosted: set[int] = set()
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        b = await run(lambda c=chunk: sb().table("boosts").select("user_id").in_("user_id", c)
                      .gt("ends_at", iso(now())).is_("revoked_at", "null").execute().data)
        boosted |= {x["user_id"] for x in b}
    rows.sort(key=lambda r: (r["user_id"] not in boosted, r["created_at"]))
    return rows[:limit]


async def unlock_priority(user_id: int, profile_id: int | None) -> dict:
    """What the admin needs to order the work: a paid DM with this profile (top), an active boost (next)."""
    dm = await has_unlock(user_id, profile_id) if profile_id else False
    return {"dm": dm, "boost_until": await active_boost(user_id)}


# ---------------- entry gate / first crush / welcome-text A/B ----------------
GATE_ACTIVITY_EVENTS = ("like", "msg_sent", "boost_info", "invoice", "paid", "channel_join_request")   # what counts as "active" after the gate


async def crush_pending(user_id: int) -> bool:
    """True while the user's delayed 'new crush' message has not been sent yet (job pending / being processed)."""
    r = await run(lambda: sb().table("automation_jobs").select("id").eq("dedupe_key", f"firstlike:{user_id}")
                  .in_("status", ["pending", "processing"]).limit(1).execute().data)
    return bool(r)


async def last_match_profile(user_id: int) -> dict | None:
    """The profile of the user's newest APPROVED like (None if there is none)."""
    r = await run(lambda: sb().table("profile_likes").select("profile_id").eq("user_id", user_id).eq("status", "approved")
                  .order("decided_at", desc=True).limit(1).execute().data)
    return await get_profile_any(r[0]["profile_id"]) if r else None


async def gate_variant_stats() -> dict[str, dict]:
    """Per welcome-text variant: shown (users who got it), checked (pressed 'Check access'), active (did something real afterwards),
    requested (asked to join the channel; only when the bot is an admin there). Reads whole tables: fine at the current size."""
    users = await fetch_all("users", "user_id,experiment_variant", "user_id", flt=lambda q: q.not_.is_("experiment_variant", "null"))
    by_user = {u["user_id"]: u["experiment_variant"] for u in users}
    events = ("gate_check",) + GATE_ACTIVITY_EVENTS
    fp = await fetch_all("funnel_progress", "user_id,event", "user_id,event", flt=lambda q: q.in_("event", list(events)))
    out = {v: {"shown": 0, "checked": 0, "active": 0, "requested": 0} for v in ("a", "b", "c")}
    seen: dict[int, set] = {}
    for r in fp:
        seen.setdefault(r["user_id"], set()).add(r["event"])
    for uid, v in by_user.items():
        if v not in out:
            continue
        ev = seen.get(uid, set())
        out[v]["shown"] += 1
        out[v]["checked"] += "gate_check" in ev
        out[v]["active"] += bool(ev & set(GATE_ACTIVITY_EVENTS))
        out[v]["requested"] += "channel_join_request" in ev
    return out


async def recent_payments(limit: int = 15) -> list[dict]:
    return await run(lambda: sb().table("payments").select("id,user_id,amount,plan,status,created_at,entitlement_until")
                     .order("id", desc=True).limit(limit).execute().data)


async def reset_user_state(user_id: int):
    """Admin testing: the user starts from zero (18+ question, gate, crush, likes). Payments, boosts and unlocks are NOT touched
    (money history stays); the event log stays too, only the per-user funnel counters and jobs are cleared."""
    await run(lambda: sb().table("automation_jobs").delete().eq("user_id", user_id).execute())
    await run(lambda: sb().table("funnel_progress").delete().eq("user_id", user_id).execute())
    await run(lambda: sb().table("profile_likes").delete().eq("user_id", user_id).execute())
    await update_user(user_id, sales_stage="new", age_confirmed_at=None, age_denied_at=None, gate_passed_at=None, experiment_variant=None,
                      opener=None, automation_paused=False, human_takeover_until=None, marketing_opt_out_at=None, stories_promo_at=None,
                      reminder_stage=0, next_reminder_at=None, last_reminder_at=None, last_offer_at=None, last_checkout_at=None)


# ---------------- admin: ban, manual grants, profile editing ----------------
BANNED: set[int] = set()          # users blocked by the admin; filled at start-up, kept in sync by /block and /unblock


async def load_banned():
    rows = await fetch_all("users", "user_id", "user_id", flt=lambda q: q.not_.is_("banned_at", "null"))
    BANNED.clear()
    BANNED.update(r["user_id"] for r in rows)


async def set_banned(user_id: int, banned: bool) -> bool:
    """False = no such user."""
    if not await get_user(user_id):
        return False
    await run(lambda: sb().table("users").update({"banned_at": iso(now()) if banned else None, "updated_at": iso(now())})
              .eq("user_id", user_id).execute())
    (BANNED.add if banned else BANNED.discard)(user_id)
    return True


async def grant_unlock(user_id: int, profile_id: int) -> bool:
    """Manual DM access (no payment row, source='admin'). False = the user already has it."""
    if await has_unlock(user_id, profile_id):
        return False
    await run(lambda: sb().table("chat_unlocks").insert({"user_id": user_id, "profile_id": profile_id, "source": "admin"}).execute())
    await update_user(user_id, sales_stage="chatting")
    return True


async def grant_boost(user_id: int, days: int) -> datetime | None:
    """Manual boost (source='admin'). None = a boost is already active (no stacking)."""
    if await active_boost(user_id):
        return None
    ends = now() + timedelta(days=days)
    await run(lambda: sb().table("boosts").insert({"user_id": user_id, "starts_at": iso(now()), "ends_at": iso(ends), "source": "admin"}).execute())
    return ends


async def create_profile(slug: str) -> dict:
    r = await run(lambda: sb().table("profiles").insert({"slug": slug, "active": True, "is_anchor": False, "sort_order": 100}).execute().data)
    _invalidate_profiles()
    return r[0]


async def update_profile(profile_id: int, **fields):
    await run(lambda: sb().table("profiles").update(fields).eq("id", profile_id).execute())
    _invalidate_profiles()


async def profile_refs(profile_id: int) -> int:
    """Rows that reference the profile (unlocks, likes, reports, invoices): a profile with history is hidden, never deleted."""
    n = 0
    for table in ("chat_unlocks", "profile_likes", "reports", "invoices"):
        r = await run(lambda t=table: sb().table(t).select("id", count="exact").eq("profile_id", profile_id).limit(1).execute())
        n += r.count or 0
    return n


async def delete_profile(profile_id: int):
    await run(lambda: sb().table("profiles").delete().eq("id", profile_id).execute())
    _invalidate_profiles()
