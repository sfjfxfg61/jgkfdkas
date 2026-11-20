"""Paid products: access to the private channel, priced in Telegram Stars (XTR).

Default plans are derived from STARS_PRICE / ACCESS_DAYS and can be overridden or extended with PLANS_JSON.
A bad PLANS_JSON never crashes the bot: it is logged and ignored.
"""
import json
import logging
import re
from dataclasses import dataclass

import config

log = logging.getLogger("catalog")
KEY_RE = re.compile(r"^[a-z0-9_]{1,16}$")
MAX_STARS = 10000                                   # also the CHECK bound used by manual_offer_drafts


@dataclass(frozen=True)
class Plan:
    key: str
    stars: int
    days: int  # 0 = lifetime


def _valid(key: str, stars, days) -> Plan | None:
    try:
        stars, days = int(stars), int(days)
    except (TypeError, ValueError):
        return None
    if not KEY_RE.match(key) or not (1 <= stars <= MAX_STARS) or not (0 <= days <= 3650):
        return None
    return Plan(key, stars, days)


def _build() -> dict[str, Plan]:
    base = Plan("access", config.STARS_PRICE, config.ACCESS_DAYS)
    plans = {"access": base}
    if base.days:                                   # derived tiers only make sense for a time-limited base plan
        for p in (_valid("renew", round(base.stars * 0.8), base.days),
                  _valid("long", round(base.stars * 2.5), base.days * 3)):
            if p:
                plans[p.key] = p
    vip = _valid("vip", min(MAX_STARS, base.stars * 8), 0)
    if vip:
        plans["vip"] = vip
    if config.PLANS_JSON:
        try:
            raw = json.loads(config.PLANS_JSON)
            assert isinstance(raw, dict)
        except Exception:
            log.warning("PLANS_JSON is not a valid JSON object, ignored")
            raw = {}
        for key, spec in raw.items():
            key = str(key).strip().lower()
            p = _valid(key, (spec or {}).get("stars"), (spec or {}).get("days", 0)) if isinstance(spec, dict) else None
            if p:
                plans[key] = p
            else:
                log.warning("PLANS_JSON entry %r is invalid (need key [a-z0-9_]{1,16}, stars 1..%s, days 0..3650), skipped",
                            key, MAX_STARS)
    return plans


PLANS: dict[str, Plan] = _build()
DEFAULT_PLAN = "access"


def find_plan(key: str | None) -> Plan | None:
    """Strict lookup: None for unknown keys (used to validate payloads)."""
    return PLANS.get((key or "").strip().lower())


def get_plan(key: str | None = None) -> Plan:
    """Lenient lookup: unknown/empty key -> default plan."""
    return find_plan(key) or PLANS[DEFAULT_PLAN]


def offered_plans(expired: bool = False) -> list[Plan]:
    keys = list(config.PITCH_PLANS)
    if expired and config.EXPIRED_PLAN in PLANS:
        keys = [config.EXPIRED_PLAN] + [k for k in keys if k != config.EXPIRED_PLAN]
    out, seen = [], set()
    for k in keys:
        if k in PLANS and k not in seen:
            out.append(PLANS[k])
            seen.add(k)
    return out or [PLANS[DEFAULT_PLAN]]


# payload: "plan:<key>:<stars>:<user_id>"  (legacy "plan:<key>" is still accepted)
@dataclass(frozen=True)
class Payload:
    key: str
    stars: int | None
    uid: int | None


def build_payload(plan: Plan, uid: int) -> str:
    return f"plan:{plan.key}:{plan.stars}:{uid}"


def parse_payload(payload: str | None) -> Payload | None:
    parts = (payload or "").split(":")
    if len(parts) not in (2, 4) or parts[0] != "plan" or not KEY_RE.match(parts[1]):
        return None
    if len(parts) == 2:
        return Payload(parts[1], None, None)
    try:
        return Payload(parts[1], int(parts[2]), int(parts[3]))
    except ValueError:
        return None
