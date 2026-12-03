"""Update middleware: per-user throttle for EVERY message/tap (the old flood guard only covered texts) + cheap
`last_active_at` bookkeeping, so the audience split (active / inactive / blocked) reflects button users too.
Never blocks the admin or Telegram's payment confirmations."""
import logging, time
from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery
import config, storage
from throttle import SlidingWindow

log = logging.getLogger("guard")
TOUCH_EVERY_SEC = 600


class Guard(BaseMiddleware):
    def __init__(self) -> None:
        self._win = SlidingWindow(config.THROTTLE_BURST, config.THROTTLE_WINDOW_SEC)
        self._touched: dict[int, float] = {}

    async def __call__(self, handler, event, data):
        user = data.get("event_from_user")
        if user is None or user.id == config.ADMIN_ID or getattr(event, "successful_payment", None):
            return await handler(event, data)                 # a payment confirmation must never be throttled
        if user.id in storage.BANNED:                         # blocked by the admin: no answer, no processing
            if isinstance(event, CallbackQuery):
                try:
                    await event.answer()
                except Exception:
                    pass
            return None
        if not self._win.allow(user.id):
            log.info("throttled user=%s", user.id)
            if isinstance(event, CallbackQuery):
                try:
                    await event.answer()                      # stop the spinner, do nothing else
                except Exception:
                    pass
            return None
        ts = time.monotonic()
        if ts - self._touched.get(user.id, -TOUCH_EVERY_SEC) >= TOUCH_EVERY_SEC:
            self._touched[user.id] = ts
            if len(self._touched) > 20000:
                self._touched = {k: v for k, v in self._touched.items() if ts - v < TOUCH_EVERY_SEC}
            try:
                await storage.touch_active(user.id)
            except Exception:
                log.exception("touch_active failed")
        return await handler(event, data)
