"""Products (Telegram Stars / XTR only).

  unlock:<profile_id>  - paid access to a private chat with one profile (UNLOCK_PRICE)
  boost                - priority handling for a chosen period (BOOST_TIERS = stars:days pairs); one active boost per user.
                         The invoice stores only the stars; the period is the tier with exactly that price.

Invoice payload formats:
  v2      "v2:<invoice uuid hex>"            authoritative data (user, kind, profile, stars, age) lives in table `invoices`
  legacy  "<kind>:<ref>:<stars>:<uid>"       invoices issued before Step 2; still honoured while they are in flight
18+ stories / photo packs are NOT sold here: separate product with its own in-channel payments.
"""
import re, uuid
from dataclasses import dataclass
import config

KINDS = ("unlock", "boost")
_V2 = re.compile(r"^v2:([0-9a-f]{32})$")


@dataclass(frozen=True)
class Payload:                       # legacy format
    kind: str
    ref: int
    stars: int
    uid: int


def boost_tiers() -> tuple[tuple[int, int], ...]:
    return config.BOOST_TIERS


def boost_days(stars: int) -> int | None:
    """Period of the boost tier that costs exactly `stars`, else None."""
    return next((d for s, d in config.BOOST_TIERS if s == stars), None)


def boost_stars(days: int) -> int | None:
    return next((s for s, d in config.BOOST_TIERS if d == days), None)


def price(kind: str) -> int | None:
    """Single price of a product (the boost has several: see boost_tiers())."""
    return config.UNLOCK_PRICE if kind == "unlock" else None


def valid_stars(kind: str, stars: int) -> bool:
    return stars == config.UNLOCK_PRICE if kind == "unlock" else boost_days(stars) is not None


def new_invoice_id() -> str:
    return uuid.uuid4().hex


def build_payload(invoice_hex: str) -> str:
    return f"v2:{invoice_hex}"


def parse_invoice_payload(s: str | None) -> str | None:
    m = _V2.match(s or "")
    return m.group(1) if m else None


def parse_legacy_payload(s: str | None) -> Payload | None:
    parts = (s or "").split(":")
    if len(parts) != 4 or parts[0] not in KINDS:
        return None
    try:
        return Payload(parts[0], int(parts[1]), int(parts[2]), int(parts[3]))
    except ValueError:
        return None


def build_legacy_payload(kind: str, ref: int, uid: int) -> str:     # kept for tests / manual tooling
    return f"{kind}:{ref}:{price(kind)}:{uid}"
