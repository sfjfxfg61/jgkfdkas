"""Pure analytics over plain rows (no database, no Telegram): everything the admin reports are built from, so every number
has a unit test. All money is in Telegram Stars (XTR) as recorded in the bot; Telegram's own fee / payout conversion
is not modelled.

Definitions
  gross received   every Star taken from users in the period (valid + refunded + on hold)
  refunded         payments with status 'refunded' (returned to the user)
  on hold          payments with status 'review' (taken, not delivered, waiting for a manual decision)
  valid revenue    payments with status 'ok' (delivered, not refunded)
  commissions      partner commissions that are NOT voided and belong to a payment that is still 'ok'
  net              valid revenue - commissions
  avg check        valid revenue / number of valid payments
  ARPU / ARPPU     valid revenue of the cohort / cohort users  |  / paying cohort users
  unpaid invoices  share of invoices that did not end in a payment (all, and 'settled' = older than the invoice TTL)
  audience         total = active + inactive + blocked; active = not blocked and seen within ACTIVE_DAYS
"""
from collections import defaultdict
from datetime import datetime, timedelta

OPENER_PICKS = ("hi", "ask", "smile", "flirt")
OPENER_ORDER = OPENER_PICKS + ("skip", None)


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:.0f}%" if b else "–"


def avg(total: int, n: int) -> str:
    return f"{total / n:.0f}" if n else "–"


def _xtr(rows):
    return [p for p in rows if p.get("currency", "XTR") == "XTR"]


def _ok(p) -> bool:
    return (p.get("status") or "ok") == "ok"


# ---------------- revenue ----------------
def valid_commission(c: dict, ok_payment_ids: set) -> bool:
    return not c.get("voided_at") and c["payment_id"] in ok_payment_ids


def revenue(payments: list[dict], commissions: list[dict]) -> dict:
    pays = _xtr(payments)
    ok = [p for p in pays if _ok(p)]
    refunded = [p for p in pays if p.get("status") == "refunded"]
    hold = [p for p in pays if p.get("status") == "review"]
    ok_ids = {p["id"] for p in ok}
    comm = sum(c["commission_stars"] for c in commissions if valid_commission(c, ok_ids))
    s = lambda rows: sum(p["amount"] for p in rows)
    valid = s(ok)
    return {"gross": s(ok) + s(refunded) + s(hold), "refunded": s(refunded), "on_hold": s(hold), "valid": valid,
            "commission": comm, "net": valid - comm, "n_ok": len(ok), "n_refunded": len(refunded), "n_hold": len(hold),
            "avg_check": avg(valid, len(ok)), "payers": len({p["user_id"] for p in ok})}


def by_product(payments: list[dict]) -> dict:
    out: dict[str, dict] = defaultdict(lambda: {"ok": 0, "valid": 0, "refunded": 0, "refunded_stars": 0, "hold": 0})
    for p in _xtr(payments):
        d = out[p["plan"]]
        if _ok(p):
            d["ok"] += 1; d["valid"] += p["amount"]
        elif p.get("status") == "refunded":
            d["refunded"] += 1; d["refunded_stars"] += p["amount"]
        elif p.get("status") == "review":
            d["hold"] += 1
    return dict(out)


# ---------------- funnel ----------------
def funnel(users: list[dict], reached: dict, payments: list[dict]) -> dict:
    ids = {u["user_id"] for u in users}
    payers = {p["user_id"] for p in _xtr(payments) if _ok(p)} & ids
    opener = defaultdict(int)
    for u in users:
        opener[u.get("opener")] += 1
    return {"users": len(ids), "started": len(reached.get("start", set()) & ids), "age_ok": len(reached.get("age_ok", set()) & ids),
            "age_no": len(reached.get("age_no", set()) & ids), "viewed": len(reached.get("viewed", set()) & ids),
            "picked": sum(opener[k] for k in OPENER_PICKS), "skipped": opener["skip"],
            "invoice": len(reached.get("invoice", set()) & ids), "paid": len(payers)}


def by_opener(users: list[dict], payments: list[dict]) -> list[dict]:
    """Does the intro pay off? users / paying users / valid revenue per pick (None = never answered)."""
    pay = defaultdict(int)
    for p in _xtr(payments):
        if _ok(p):
            pay[p["user_id"]] += p["amount"]
    g: dict = {k: {"n": 0, "payers": 0, "rev": 0} for k in OPENER_ORDER}
    for u in users:
        d = g.setdefault(u.get("opener"), {"n": 0, "payers": 0, "rev": 0})
        d["n"] += 1
        if u["user_id"] in pay:
            d["payers"] += 1
            d["rev"] += pay[u["user_id"]]
    return [{"opener": k, **v} for k, v in g.items() if v["n"]]


def by_lang(users: list[dict], payments: list[dict]) -> list[dict]:
    pay = defaultdict(int)
    for p in _xtr(payments):
        if _ok(p):
            pay[p["user_id"]] += p["amount"]
    g: dict = defaultdict(lambda: {"n": 0, "payers": 0, "rev": 0})
    for u in users:
        d = g[u.get("lang") or "?"]
        d["n"] += 1
        if u["user_id"] in pay:
            d["payers"] += 1
            d["rev"] += pay[u["user_id"]]
    return sorted(({"lang": k, **v} for k, v in g.items()), key=lambda x: (-x["rev"], -x["n"]))


# ---------------- invoices ----------------
def invoices_summary(invoices: list[dict], ttl_hours: int, now: datetime, parse) -> dict:
    """`parse` turns the stored timestamp into a datetime (storage.parse_ts)."""
    out = {"all": _inv_bucket(), "unlock": _inv_bucket(), "boost": _inv_bucket()}
    for i in invoices:
        if i.get("status") == "rejected":
            continue
        age_h = (now - parse(i["created_at"])).total_seconds() / 3600
        for key in ("all", i["kind"]):
            b = out[key]
            b["created"] += 1
            if i["status"] == "paid":
                b["paid"] += 1
            elif age_h >= ttl_hours:
                b["lapsed"] += 1                      # unpaid and no longer payable: a settled "no"
            else:
                b["pending"] += 1
    for b in out.values():
        b["unpaid_share"] = pct(b["created"] - b["paid"], b["created"])
        b["settled_unpaid_share"] = pct(b["lapsed"], b["lapsed"] + b["paid"])
    return out


def _inv_bucket() -> dict:
    return {"created": 0, "paid": 0, "pending": 0, "lapsed": 0}


# ---------------- sources / profiles ----------------
def by_ref(users: list[dict], reached: dict, payments: list[dict], commissions: list[dict]) -> list[dict]:
    ref_of = {u["user_id"]: (u.get("ref") or "direct") for u in users}
    ok_ids = {p["id"] for p in _xtr(payments) if _ok(p)}
    g: dict = defaultdict(lambda: {"n": 0, "age": 0, "viewed": 0, "inv": 0, "payers": set(), "rev": 0, "comm": 0})
    for u in users:
        uid, d = u["user_id"], g[ref_of[u["user_id"]]]
        d["n"] += 1
        d["age"] += uid in reached.get("age_ok", ())
        d["viewed"] += uid in reached.get("viewed", ())
        d["inv"] += uid in reached.get("invoice", ())
    for p in _xtr(payments):
        r = ref_of.get(p["user_id"])
        if r and _ok(p):
            g[r]["payers"].add(p["user_id"])
            g[r]["rev"] += p["amount"]
    for c in commissions:
        r = ref_of.get(c["user_id"])
        if r and valid_commission(c, ok_ids):
            g[r]["comm"] += c["commission_stars"]
    rows = [{"ref": k, "n": v["n"], "age": v["age"], "viewed": v["viewed"], "inv": v["inv"], "payers": len(v["payers"]),
             "rev": v["rev"], "comm": v["comm"], "net": v["rev"] - v["comm"]} for k, v in g.items()]
    return sorted(rows, key=lambda r: (-r["rev"], -r["n"]))


def by_profile(profiles: list[dict], views: dict, payments: list[dict], unlock_profile: dict) -> list[dict]:
    """views: {slug: {views, users}} from events; unlock_profile: {payment_id: profile_id} from chat_unlocks (kept after refunds)."""
    slug = {p["id"]: p["slug"] for p in profiles}
    g: dict = defaultdict(lambda: {"unlocks": 0, "rev": 0, "refunded": 0})
    for p in _xtr(payments):
        if p["plan"] != "unlock":
            continue
        s = slug.get(unlock_profile.get(p["id"]))
        if not s:
            continue
        if _ok(p):
            g[s]["unlocks"] += 1; g[s]["rev"] += p["amount"]
        elif p.get("status") == "refunded":
            g[s]["refunded"] += 1
    names = set(g) | set(views) | set(slug.values())
    rows = []
    for s in names:
        v = views.get(s, {})
        rows.append({"slug": s, "viewers": v.get("users", 0), "views": v.get("views", 0), **g[s]})
    return sorted(rows, key=lambda r: (-r["rev"], -r["viewers"]))


# ---------------- partners ----------------
def partner_ledger(partners: list[dict], commissions: list[dict], payment_status: dict, payouts: list[dict]) -> list[dict]:
    """Per partner: valid sales, gross, earned (valid commissions), voided (refunded / not delivered), paid out, owed.
    owed < 0 means the partner was paid more than is currently earned (e.g. a refund after a payout)."""
    ok_ids = {pid for pid, st in payment_status.items() if (st or "ok") == "ok"}
    led = {p["id"]: {"partner": p, "sales": 0, "gross": 0, "earned": 0, "voided_n": 0, "voided": 0, "paid_out": 0, "last_payout": None}
           for p in partners}
    for c in commissions:
        d = led.get(c["partner_id"])
        if not d:
            continue
        if valid_commission(c, ok_ids):
            d["sales"] += 1; d["gross"] += c["gross_stars"]; d["earned"] += c["commission_stars"]
        else:
            d["voided_n"] += 1; d["voided"] += c["commission_stars"]
    for x in payouts:
        d = led.get(x["partner_id"])
        if d:
            d["paid_out"] += x["amount_stars"]
            if not d["last_payout"] or x["created_at"] > d["last_payout"]:
                d["last_payout"] = x["created_at"]
    for d in led.values():
        d["owed"] = d["earned"] - d["paid_out"]
    return list(led.values())


# ---------------- audience (mirror of the SQL audience_snapshot, used by tests and as documentation) ----------------
def audience(users: list[dict], active_days: int, now: datetime, parse) -> dict:
    cut = now - timedelta(days=active_days)
    blocked = sum(1 for u in users if u.get("blocked"))
    active = sum(1 for u in users if not u.get("blocked") and parse(u["last_active_at"]) >= cut)
    inactive = sum(1 for u in users if not u.get("blocked") and parse(u["last_active_at"]) < cut)
    return {"total": len(users), "blocked": blocked, "active": active, "inactive": inactive}
