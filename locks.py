"""Per-key async locks that disappear as soon as nobody holds or waits for them (no pruning race, no leak)."""
import asyncio
from contextlib import asynccontextmanager


class KeyedLocks:
    def __init__(self) -> None:
        self._d: dict[int, list] = {}          # key -> [Lock, holders+waiters]

    def __len__(self) -> int:
        return len(self._d)

    @asynccontextmanager
    async def __call__(self, key: int):
        ent = self._d.get(key)
        if ent is None:
            ent = self._d[key] = [asyncio.Lock(), 0]
        ent[1] += 1                            # registered BEFORE waiting, so the entry can't be dropped under a waiter
        try:
            async with ent[0]:
                yield
        finally:
            ent[1] -= 1
            if ent[1] == 0 and self._d.get(key) is ent:
                del self._d[key]
