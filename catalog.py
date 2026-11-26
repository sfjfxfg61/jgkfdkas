"""Products (Telegram Stars / XTR only).

  unlock:<profile_id>  - paid access to a private chat with one profile (UNLOCK_PRICE), handled by a chatter
  boost                - profile boost / priority in matching for BOOST_DAYS days (BOOST_PRICE)

Invoice payload: "<kind>:<ref>:<stars>:<uid>"  (ref = profile id for unlock, 0 for boost). <= 128 bytes.
18+ stories / photo packs are NOT sold here: that is a separate product with its own in-channel payments.
"""
from dataclasses import dataclass
import config

KINDS = ("unlock", "boost")


@dataclass(frozen=True)
class Payload:
    kind: str
    ref: int
    stars: int
    uid: int


def price(kind: str) -> int | None:
    return {"unlock": config.UNLOCK_PRICE, "boost": config.BOOST_PRICE}.get(kind)


def build_payload(kind: str, ref: int, uid: int) -> str:
    return f"{kind}:{ref}:{price(kind)}:{uid}"


def parse_payload(s: str | None) -> Payload | None:
    parts = (s or "").split(":")
    if len(parts) != 4 or parts[0] not in KINDS:
        return None
    try:
        return Payload(parts[0], int(parts[1]), int(parts[2]), int(parts[3]))
    except ValueError:
        return None
