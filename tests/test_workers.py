"""Step 4: reminders, promo, sending window, retries. Fakes only."""
import asyncio, sys, types, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import config, storage, workers, payments

_real_sleep = asyncio.sleep
asyncio.sleep = lambda *a, **k: _real_sleep(0)
BERLIN = ZoneInfo("Europe/Berlin")
VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "chat_v", "photo_file_id": None,
        "names": {"en": "Vika", "ru": "Вика"}, "bio": {"en": "x", "ru": "х"}}


def freeze(local_dt: datetime):
    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return local_dt.astimezone(tz) if tz else local_dt
    workers.datetime = FakeDT


class FakeBot:
    def __init__(self): self.sent, self.error = [], None
    async def send_message(self, uid, text, reply_markup=None, **k):
        if self.error: raise self.error
        self.sent.append((uid, text, reply_markup))


class WindowTests(unittest.TestCase):
    def setUp(self):
        self._dt = workers.datetime
        workers.TZ = BERLIN
        config.REMINDER_START_MIN, config.REMINDER_END_MIN = 10 * 60, 21 * 60
    def tearDown(self): workers.datetime = self._dt

    def test_inside_the_window_sends(self):
        freeze(datetime(2026, 12, 2, 12, 0, tzinfo=BERLIN)); self.assertIsNone(workers.next_window_start())
        freeze(datetime(2026, 12, 2, 10, 0, tzinfo=BERLIN)); self.assertIsNone(workers.next_window_start())

    def test_early_morning_waits_for_today(self):
        freeze(datetime(2026, 12, 2, 8, 30, tzinfo=BERLIN))
        self.assertEqual(workers.next_window_start(), datetime(2026, 12, 2, 10, 0, tzinfo=BERLIN).astimezone(timezone.utc))

    def test_evening_and_night_wait_for_tomorrow(self):
        for h, m in ((21, 0), (23, 30), (0, 5)):
            day = 2 if h else 2
            freeze(datetime(2026, 12, day, h, m, tzinfo=BERLIN))
            want_day = day if h == 0 else day + 1
            self.assertEqual(workers.next_window_start(), datetime(2026, 12, want_day, 10, 0, tzinfo=BERLIN).astimezone(timezone.utc), (h, m))


_REAL_SCHEDULE_PROMO = storage.schedule_promo           # the fakes below replace the module attribute


class JobBase(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self._dt = workers.datetime
        workers.TZ = BERLIN
        freeze(datetime(2026, 12, 2, 12, 0, tzinfo=BERLIN))              # inside the window
        config.REMINDER_START_MIN, config.REMINDER_END_MIN = 600, 1260
        config.FOLLOWUPS_ENABLED, config.MAX_REMINDERS, config.REMINDER_MIN_GAP_HOURS, config.PROMO_MIN_GAP_DAYS = True, 3, 20, 3
        config.STORIES_CHANNEL_URL, config.STORIES_CHANNEL_LANGS, config.OPERATOR, config.INVOICE_TTL_HOURS = "https://t.me/+private", (), "", 24
        self.u = {"user_id": 7, "lang": "ru", "sales_stage": "browsing", "blocked": False, "automation_paused": False,
                  "last_reminder_at": None, "stories_promo_at": None, "marketing_opt_out_at": None}
        self.calls, self.cart = [], None
        s = storage
        async def get_user(uid): return self.u
        async def finish(jid, status, err=None): self.calls.append(("finish", status))
        async def resched(jid, when, error=None, attempts=None): self.calls.append(("resched", when, attempts))
        async def update(uid, **f): self.u.update(f); self.calls.append(("update", f))
        async def sched(uid, stage, key): self.calls.append(("schedule", stage))
        async def anchor(): return VIKA
        async def cart(uid, ttl): return self.cart
        async def noop(*a, **k): return None
        async def blocked(uid, b): self.calls.append(("blocked", b))
        async def promo_next(uid, stamp=None): self.calls.append(("next_promo", stamp))
        for k, v in dict(get_user=get_user, finish_job=finish, reschedule_job=resched, update_user=update, schedule_followup=sched,
                         anchor_profile=anchor, abandoned_checkout_profile=cart, set_blocked=blocked, schedule_promo=promo_next).items():
            setattr(s, k, v)
        s.is_human_active = lambda u: bool(u.get("human_takeover_until"))
        s.now = lambda: datetime(2026, 12, 2, 11, 0, tzinfo=timezone.utc)
        self.job = {"id": 1, "user_id": 7, "payload": {"stage": 0}}
        self.bot = FakeBot()
    def tearDown(self): workers.datetime = self._dt
    def kinds(self): return [c[0] if c[0] != "finish" else "finish:" + c[1] for c in self.calls]


class FollowupTests(JobBase):
    async def test_sends_stage_text_with_buttons_and_chains_the_next_stage(self):
        await workers.handle_followup(self.bot, self.job)
        text, kb = self.bot.sent[0][1], self.bot.sent[0][2]
        self.assertIn("Привет", text)
        self.assertEqual([b.callback_data for r in kb.inline_keyboard for b in r], ["home", "stop:me"])
        self.assertEqual(self.kinds(), ["finish:sent", "update", "schedule"]); self.assertTrue(self.job["_final"])
        self.assertEqual(self.calls[1][1]["reminder_stage"], 1)

    async def test_third_reminder_is_the_last_one(self):
        self.job["payload"]["stage"] = 2
        await workers.handle_followup(self.bot, self.job)
        self.assertIn("последнее напоминание", self.bot.sent[0][1])

    async def test_never_touches_these_users(self):
        for change in ({"blocked": True}, {"automation_paused": True}, {"marketing_opt_out_at": "x"}, {"human_takeover_until": "x"},
                       {"sales_stage": "chatting"}, {"sales_stage": "age_denied"}, {"sales_stage": "new"}):
            self.u.update(blocked=False, automation_paused=False, marketing_opt_out_at=None, sales_stage="browsing"); self.u.pop("human_takeover_until", None)
            self.u.update(change); self.calls.clear(); self.bot.sent.clear()
            await workers.handle_followup(self.bot, self.job)
            self.assertEqual((self.bot.sent, self.kinds()), ([], ["finish:cancelled"]), change)

    async def test_switch_off_and_chain_end(self):
        config.FOLLOWUPS_ENABLED = False
        await workers.handle_followup(self.bot, self.job); self.assertEqual(self.kinds(), ["finish:cancelled"])
        config.FOLLOWUPS_ENABLED = True; self.calls.clear(); self.job["payload"]["stage"] = 3
        await workers.handle_followup(self.bot, self.job); self.assertEqual(self.kinds(), ["finish:cancelled"])

    async def test_frequency_cap_defers_without_spending_an_attempt(self):
        self.u["last_reminder_at"] = "2026-12-02T06:00:00+00:00"                         # 5 h before "now" (11:00 UTC)
        await workers.handle_followup(self.bot, self.job)
        self.assertEqual(self.bot.sent, []); kind, when, attempts = self.calls[0]
        self.assertEqual((kind, attempts), ("resched", None)); self.assertEqual(when, datetime(2026, 12, 3, 2, 0, tzinfo=timezone.utc))

    async def test_night_defers_to_the_next_window(self):
        freeze(datetime(2026, 12, 2, 23, 0, tzinfo=BERLIN))
        await workers.handle_followup(self.bot, self.job)
        self.assertEqual(self.bot.sent, []); self.assertEqual(self.calls[0][0], "resched"); self.assertIsNone(self.calls[0][2])

    async def test_abandoned_checkout_changes_only_the_first_text(self):
        self.cart = VIKA
        await workers.handle_followup(self.bot, self.job)
        text, kb = self.bot.sent[0][1], self.bot.sent[0][2]
        self.assertIn("всё ещё доступен", text)
        self.assertEqual([b.callback_data for r in kb.inline_keyboard for b in r], ["buy:unlock:1", "stop:me"])
        self.bot.sent.clear(); self.job["payload"]["stage"] = 1; self.u["last_reminder_at"] = None     # (the 20 h cap would defer it otherwise)
        await workers.handle_followup(self.bot, self.job); self.assertNotIn("всё ещё доступен", self.bot.sent[0][1])

    async def test_user_who_blocked_the_bot_is_recorded_not_retried(self):
        self.bot.error = workers.TelegramForbiddenError("blocked")
        await workers.handle_followup(self.bot, self.job)
        self.assertEqual(self.kinds(), ["blocked", "finish:cancelled"])

    async def test_bookkeeping_failure_after_the_send_does_not_raise(self):
        async def boom(uid, **f): raise ConnectionError("db")
        storage.update_user = boom
        await workers.handle_followup(self.bot, self.job)                               # must not raise: the message is out
        self.assertEqual(len(self.bot.sent), 1); self.assertTrue(self.job["_final"])


class PromoTests(JobBase):
    async def test_sent_once_with_the_channel_button(self):
        await workers.handle_stories_promo(self.bot, self.job)
        kb = self.bot.sent[0][2]
        self.assertEqual(kb.inline_keyboard[0][0].url, "https://t.me/+private")
        self.assertIn("stories_promo_at", self.u)
        self.assertEqual([c for c in self.calls if c[0] == "next_promo"], [("next_promo", self.u["stories_promo_at"])])   # the next one is scheduled
        self.calls.clear(); self.bot.sent.clear()
        await workers.handle_stories_promo(self.bot, self.job)                          # a duplicate job right after: no second promo
        self.assertEqual((self.bot.sent, self.kinds()), ([], ["finish:cancelled"]))

    async def test_repeats_after_the_repeat_period_only(self):
        config.PROMO_REPEAT_DAYS = 14
        self.u["stories_promo_at"] = "2026-11-25T11:00:00+00:00"                        # 7 days ago
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(self.bot.sent, [])
        self.u["stories_promo_at"] = "2026-11-17T11:00:00+00:00"                        # 15 days ago
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(len(self.bot.sent), 1)

    async def test_banned_users_get_nothing(self):
        self.u["banned_at"] = "2026-12-01T00:00:00+00:00"
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(self.bot.sent, [])

    async def test_schedule_keys_follow_the_last_promo(self):
        jobs = []
        async def schedule_job(uid, jt, when, key, payload=None): jobs.append((uid, jt, when, key))
        storage.schedule_job = schedule_job
        config.FOLLOWUPS_ENABLED, config.STORIES_CHANNEL_URL, config.PROMO_REPEAT_DAYS, config.PROMO_DELAY_MINUTES = True, "https://t.me/+x", 14, 15
        config.STORIES_PROMO_ENABLED = True
        await _REAL_SCHEDULE_PROMO(7, None)
        self.assertEqual((jobs[-1][1], jobs[-1][3]), ("stories_promo", "promo:7"))
        self.assertAlmostEqual((jobs[-1][2] - storage.now()).total_seconds(), 15 * 60, delta=5)      # the first promo: 15 minutes after 18+
        await _REAL_SCHEDULE_PROMO(7, "2026-12-01T10:00:00+00:00")
        self.assertEqual(jobs[-1][3], "promo:7:2026-12-01T10:00:00+00:00")
        self.assertEqual(jobs[-1][2], datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc))
        await _REAL_SCHEDULE_PROMO(7, "2026-12-01T10:00:00+00:00")                       # the same call again: the same key (idempotent)
        self.assertEqual(jobs[-1][3], jobs[-2][3])

    async def test_language_and_url_gates(self):
        config.STORIES_CHANNEL_LANGS = ("de",)
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(self.bot.sent, [])
        config.STORIES_CHANNEL_LANGS = (); config.STORIES_CHANNEL_URL = ""
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(self.bot.sent, [])

    async def test_keeps_its_distance_from_the_last_message(self):
        self.u["last_reminder_at"] = "2026-11-30T11:00:00+00:00"                        # 2 days ago, rule: 3 days
        await workers.handle_stories_promo(self.bot, self.job)
        self.assertEqual(self.bot.sent, []); self.assertEqual(self.calls[0][1], datetime(2026, 12, 3, 11, 0, tzinfo=timezone.utc))

    async def test_chatting_users_get_it_too_but_not_opted_out_ones(self):
        self.u["sales_stage"] = "chatting"
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(len(self.bot.sent), 1)
        self.u.update(stories_promo_at=None, marketing_opt_out_at="x"); self.bot.sent.clear()
        await workers.handle_stories_promo(self.bot, self.job); self.assertEqual(self.bot.sent, [])


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_one_failing_layer_never_stops_the_others(self):
        calls = []
        async def jobs(bot): calls.append("jobs"); raise RuntimeError("jobs down")
        async def retry(bot): calls.append("retry"); raise RuntimeError("db down")
        async def redeliver(bot): calls.append("redeliver")
        async def reconcile(bot): calls.append("reconcile")
        workers._run_jobs, payments.retry_pending, payments.redeliver, payments.reconcile = jobs, retry, redeliver, reconcile
        config.RECONCILE_ENABLED, config.RECONCILE_EVERY_MIN = True, 30
        n = []
        async def stop(*a, **k):
            n.append(1)
            if len(n) >= 2: raise asyncio.CancelledError
        asyncio.sleep = stop
        try:
            with self.assertRaises(asyncio.CancelledError):
                await workers.worker_loop(None, interval=1)
        finally:
            asyncio.sleep = lambda *a, **k: _real_sleep(0)
        self.assertEqual(calls.count("reconcile"), 1)                                   # ran at start-up, then every 30 min
        self.assertEqual(calls[:3], ["jobs", "retry", "reconcile"])


if __name__ == "__main__":
    unittest.main()
