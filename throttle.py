"""In-memory sliding-window limiter (no DB hit). Used by the flood guard and the update middleware."""
import time
from collections import deque


class SlidingWindow:
    def __init__(self, burst: int, window: float, max_keys: int = 5000, clock=time.monotonic) -> None:
        self.burst, self.window, self.max_keys, self._clock = burst, window, max_keys, clock
        self._hits: dict[int, deque] = {}

    def allow(self, key: int) -> bool:
        ts = self._clock()
        q = self._hits.setdefault(key, deque())
        while q and ts - q[0] > self.window:
            q.popleft()
        if len(q) >= self.burst:
            return False
        q.append(ts)
        if len(self._hits) > self.max_keys:                       # prune idle keys so the dict can't grow forever
            for k in [k for k, v in self._hits.items() if not v or ts - v[-1] > self.window]:
                self._hits.pop(k, None)
        return True

    def __len__(self) -> int:
        return len(self._hits)
