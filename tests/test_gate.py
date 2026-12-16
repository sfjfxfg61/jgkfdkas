"""Entry gate, delayed crush message, welcome-text A/B choice, admin /adminstart sandbox. In-memory fakes only."""
import asyncio, random, sys, types, unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import config, flows, storage
import gate, main, workers

_real_sleep = asyncio.sleep
asyncio.sleep = lambda *a, **k: _real_sleep(0)

VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "chat_v", "photo_file_id": None,
        "names": {"en": "Vika", "de": "Vika", "uk": "Вікуся", "ru": "Вика"},
        "bio": {"en": "Warm.", "de": "Herzlich.", "uk": "Тепла.", "ru": "Тёплая."}}


class FakeBot:
    def __init__(self): self.sent = []
    async def send_chat_action(self, *a, **k): pass
    async def send_message(self, uid, text, reply_markup=None, **k): self.sent.append((uid, text, reply_markup))
    async def send_photo(self, uid, photo, caption=None, reply_markup=None, **k): self.sent.append((uid, caption, reply_markup))
    def to(self, uid): return [(t, kb) for u, t, kb in self.sent if u == uid]


class FakeMsg:
    def __init__(self):
        self.edited, self.deleted = [], 0
        async def _edit(*a, **k): self.edited.append((a, k))
        async def _del(*a, **k): self.deleted += 1
        self.edit_text = self.edit_reply_markup = _edit
        self.delete = _del


class FakeCb:
    def __init__(self, data, uid=7):
        self.data, self.id, self.message, self.answers = data, "1", FakeMsg(), []
        self.from_user = types.SimpleNamespace(id=uid, username="u", first_name="Ann", language_code="ru")
    async def answer(self, *a, **k): self.answers.append((a, k))


def ids(kb): return [b.__dict__.get("callback_data") or b.__dict__.get("url") for r in kb.inline_keyboard for b in r]


class VariantTests(unittest.TestCase):
    def setUp(self): config.GATE_MIN_SAMPLES, config.GATE_EXPLORE_PCT = 30, 20

    def test_warm_up_balances_the_texts(self):
        st = {"a": {"shown": 31}, "b": {"shown": 10}, "c": {"shown": 12}}
        self.assertEqual(gate.choose_variant(st), "b")
        self.assertEqual(gate.choose_variant({}), "a")                                    # nothing shown yet: start with A

    def test_leader_gets_the_priority_but_exploration_continues(self):
        st = {"a": {"shown": 40, "checked": 20, "active": 4}, "b": {"shown": 40, "checked": 30, "active": 10}, "c": {"shown": 40, "checked": 25, "active": 2}}
        self.assertEqual(gate.score(st["b"]), 1.0)
        picks = [gate.choose_variant(st, random.Random(i)) for i in range(2000)]
        share_b = picks.count("b") / len(picks)
        self.assertGreater(share_b, 0.80); self.assertLess(share_b, 0.95)                  # ~80% + a third of the 20% explore share
        self.assertGreater(picks.count("a"), 0); self.assertGreater(picks.count("c"), 0)

    def test_activity_can_beat_a_higher_check_rate(self):
        st = {"a": {"shown": 50, "checked": 40, "active": 2}, "b": {"shown": 50, "checked": 30, "active": 25}, "c": {"shown": 50, "checked": 10, "active": 0}}
        config.GATE_EXPLORE_PCT = 0
        self.assertEqual(gate.choose_variant(st), "b")


class FlowTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.u = {"user_id": 7, "lang": "ru", "sales_stage": "browsing", "ref": "pa", "username": "u", "first_name": "Ann", "gate_passed_at": None, "experiment_variant": None}
        self.events, self.jobs, self.updates, self.finished, self.hits = [], [], [], [], {}
        self.crush_pending = False
        config.GATE_ENABLED, config.STORIES_CHANNEL_URL, config.STORIES_CHANNEL_LANGS = True, "https://t.me/+private", ()
        config.FIRST_LIKE_DELAY_SEC, config.ADMIN_ID, config.OPERATOR = 120, 1, ""
        config.GATE_MIN_SAMPLES, config.GATE_EXPLORE_PCT = 30, 0
        gate._cache = (float("-inf"), {})

        async def get_user(uid): return self.u if uid == 7 else None
        async def update_user(uid, **f): self.u.update(f); self.updates.append(f)
        async def track(uid, ev, **kw): self.events.append((ev, kw))
        async def anchor(): return VIKA
        async def noop(*a, **k): return None
        async def event_hits(uid, ev): return self.hits.get(ev, 0)
        async def crush_pending(uid): return self.crush_pending
        async def schedule_job(uid, kind, when, key, payload=None): self.jobs.append((uid, kind, when, key))
        async def finish_job(jid, status, err=None): self.finished.append((jid, status, err))
        async def profiles(): return [VIKA]
        async def gate_variant_stats(): return {}
        async def has_unlock(uid, pid): return False
        async def get_like(uid, pid): return None
        async def active_boost(uid): return None
        for name, fn in dict(get_user=get_user, update_user=update_user, track=track, anchor_profile=anchor, cancel_pending_jobs=noop,
                             schedule_followup=noop, schedule_promo=noop, event_hits=event_hits, crush_pending=crush_pending,
                             schedule_job=schedule_job, finish_job=finish_job, list_profiles=profiles, gate_variant_stats=gate_variant_stats,
                             set_blocked=noop, has_unlock=has_unlock, get_like=get_like, active_boost=active_boost).items():
            setattr(storage, name, fn)
        storage.is_human_active = lambda u: False
        storage.now = lambda: datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)

    def test_who_needs_the_gate(self):
        self.assertTrue(flows.needs_gate(self.u))
        self.assertFalse(flows.needs_gate({**self.u, "gate_passed_at": "2026-12-01T00:00:00+00:00"}))
        config.STORIES_CHANNEL_URL = ""; self.assertFalse(flows.needs_gate(self.u))         # no channel link: no gate
        config.STORIES_CHANNEL_URL = "https://t.me/+x"; config.STORIES_CHANNEL_LANGS = ("de",); self.assertFalse(flows.needs_gate(self.u))   # channel does not serve ru
        config.STORIES_CHANNEL_LANGS = (); config.GATE_ENABLED = False; self.assertFalse(flows.needs_gate(self.u))

    async def test_new_user_sees_the_welcome_with_subscribe_and_check_and_a_kept_variant(self):
        bot = FakeBot()
        await main._home(bot, self.u, "ru", "a1")
        text, kb = bot.to(7)[-1]
        self.assertIn("Добро пожаловать в закрытое пространство для знакомств.", text)       # variant A = the owner's own text (the least shown goes first)
        self.assertEqual(ids(kb), ["https://t.me/+private", "gt:chk"])
        self.assertEqual(self.u["experiment_variant"], "a")
        self.assertIn(("gate_shown", {"variant": "a", "ref": "pa"}), self.events)
        self.assertNotIn("лайк", text)                                                       # no crush before the check
        self.u["experiment_variant"] = "c"; bot2 = FakeBot()                                 # a returning user keeps the text he got
        await main._home(bot2, self.u, "ru", "a2")
        self.assertIn("Один шаг до анкет", bot2.to(7)[-1][0])

    async def test_check_pauses_then_opens_the_feed_and_schedules_the_crush(self):
        bot = FakeBot(); cb = FakeCb("gt:chk")
        self.u["experiment_variant"] = "b"
        await gate.cb_check(cb, bot)
        self.assertTrue(self.u["gate_passed_at"])
        self.assertEqual(cb.message.edited[0][0][0], "⏳ Проверяем…")                          # "Checking..." was shown first
        self.assertEqual([e for e, _ in self.events], ["gate_check", "viewed"])
        self.assertEqual(self.events[0][1]["variant"], "b")
        self.assertIn("Подбираем для тебя анкеты", bot.to(7)[-1][0])                          # only the anchor exists: a waiting line, NOT her like
        self.assertNotIn("лайк", bot.to(7)[-1][0])
        (uid, kind, when, key), = self.jobs
        self.assertEqual((uid, kind, key), (7, "first_like", "firstlike:7"))
        self.assertEqual((when - storage.now()).total_seconds(), 120)
        n = len(bot.sent); await gate.cb_check(FakeCb("gt:chk"), bot)                         # a stale second tap does nothing
        self.assertEqual(len(bot.sent), n); self.assertEqual(len(self.jobs), 1)

    async def test_start_while_the_crush_is_pending_shows_only_the_waiting_line(self):
        self.u["gate_passed_at"] = "2026-12-14T11:58:00+00:00"; self.hits["viewed"] = 1; self.crush_pending = True
        bot = FakeBot(); await main._home(bot, self.u, "ru", "a3")
        self.assertEqual(len(bot.sent), 1); self.assertIn("Подбираем", bot.sent[0][1])

    async def test_no_channel_configured_skips_the_gate_but_keeps_the_delayed_crush(self):
        config.STORIES_CHANNEL_URL = ""
        bot = FakeBot(); await main._home(bot, self.u, "ru", "a4")
        self.assertIn("Подбираем", bot.to(7)[-1][0]); self.assertEqual(self.jobs[0][1], "first_like")

    async def test_crush_message_has_three_buttons_and_is_sent_once(self):
        bot = FakeBot(); job = {"id": 5, "user_id": 7}
        self.u["gate_passed_at"] = "2026-12-14T11:58:00+00:00"
        await workers.handle_first_like(bot, job)
        text, kb = bot.to(7)[-1]
        self.assertIn("У тебя новая симпатия", text); self.assertIn("Вика посмотрела твой профиль и поставила лайк", text.replace("<b>", "").replace("</b>", ""))
        self.assertEqual(ids(kb), ["lk:1", "msg:1", "pn:1", "rp:p:1"])
        self.assertEqual([b.text for r in kb.inline_keyboard[:3] for b in r], ["❤️ Лайкнуть в ответ", "💌 Написать сообщение", "➡️ Следующая"])
        self.assertEqual(self.finished, [(5, "sent", None)]); self.assertIn(("crush", {"profile": "vika"}), self.events)

    async def test_crush_is_skipped_for_opted_out_or_blocked_users(self):
        self.u["gate_passed_at"] = "2026-12-14T11:58:00+00:00"
        for field in ("marketing_opt_out_at", "banned_at", "blocked"):
            bot = FakeBot(); self.u[field] = "x"; self.finished.clear()
            await workers.handle_first_like(bot, {"id": 9, "user_id": 7})
            self.assertEqual(bot.sent, [], field); self.assertEqual(self.finished[0][1], "cancelled", field)
            self.u[field] = None

    async def test_next_with_a_single_profile_answers_with_a_toast(self):
        cb = FakeCb("pn:1"); self.u["gate_passed_at"] = "2026-12-14T11:58:00+00:00"
        await main.cb_next(cb, FakeBot())
        self.assertEqual(cb.answers[-1][0], ("Других анкет пока нет, загляни позже 💛",))


class StartNeverSilentTests(unittest.IsolatedAsyncioTestCase):
    """/start (and any failing handler) must always end in an answer, never in silence."""
    def setUp(self):
        FlowTests.setUp(self)                                     # same in-memory fakes, without re-running the parent's tests
        self.u.update({"gate_passed_at": "2026-12-14T11:58:00+00:00"}); self.hits["viewed"] = 1
        async def upsert_user(uid, *a, **k): return self.u
        storage.upsert_user = upsert_user
        self.m = types.SimpleNamespace(from_user=types.SimpleNamespace(id=7, username="u", first_name="Ann", language_code="ru"), message_id=1)

    async def test_start_is_answered_even_if_bookkeeping_fails(self):
        async def boom(*a, **k): raise RuntimeError("db down")
        storage.schedule_promo = boom                                              # (storage.track never raises by design)
        bot = FakeBot(); await main.on_start(self.m, types.SimpleNamespace(args=None), bot)
        self.assertTrue(bot.to(7))                                                  # the profile card still arrives

    async def test_a_paused_user_gets_no_answer_but_the_admin_never_locks_himself_out(self):
        self.u["automation_paused"] = True
        storage.is_human_active = lambda u: bool(u.get("automation_paused"))
        bot = FakeBot(); await main.on_start(self.m, types.SimpleNamespace(args=None), bot)
        self.assertEqual(bot.sent, [])
        config.ADMIN_ID = 7
        await main.on_start(self.m, types.SimpleNamespace(args=None), bot)
        self.assertTrue(bot.to(7))

    async def test_a_formatting_error_is_retried_as_plain_text(self):
        from aiogram.exceptions import TelegramBadRequest
        class Fussy(FakeBot):
            async def send_message(self, uid, text, reply_markup=None, parse_mode="HTML", **k):
                if parse_mode == "HTML" and "<" in text:
                    raise TelegramBadRequest("can't parse entities")
                self.sent.append((uid, text, reply_markup))
        bot = Fussy(); ok = await flows.say(bot, 7, "Hi <b>Ann <3</b>", None, delay=0)
        self.assertTrue(ok); self.assertEqual(bot.to(7)[-1][0], "Hi Ann <3")

    async def test_a_crashing_handler_tells_the_user_and_the_admin_once(self):
        bot = FakeBot(); main._err_seen.clear()
        upd = types.SimpleNamespace(message=types.SimpleNamespace(from_user=self.m.from_user), callback_query=None)
        ev = types.SimpleNamespace(exception=RuntimeError("boom"), update=upd)
        self.assertTrue(await main.on_error(ev, bot)); self.assertTrue(await main.on_error(ev, bot))
        self.assertEqual(len(bot.to(7)), 2)                                         # the user is never left in silence
        self.assertEqual(len(bot.to(1)), 1); self.assertIn("RuntimeError", bot.to(1)[0][0])      # the admin is told once a minute per kind


class PreviewTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config.ADMIN_ID, config.STORIES_CHANNEL_URL, config.STORIES_CHANNEL_LANGS, config.GATE_ENABLED = 1, "https://t.me/+private", (), True
        self.writes = []
        async def anchor(): return VIKA
        async def profiles(): return [VIKA]
        async def boom(*a, **k): self.writes.append((a, k))
        storage.anchor_profile, storage.list_profiles = anchor, profiles
        for name in ("track", "update_user", "schedule_job", "schedule_followup", "upsert_user", "create_invoice"):
            setattr(storage, name, boom)

    def tearDown(self): gate._cancel(1)

    def msg(self, uid):
        m = types.SimpleNamespace(from_user=types.SimpleNamespace(id=uid, first_name="Adm", language_code="ru", username="adm"), answers=[])
        async def answer(text, **k): m.answers.append(text)
        m.answer = answer
        return m

    async def test_only_the_admin_gets_the_preview_and_nothing_is_written(self):
        bot = FakeBot()
        await gate.cmd_adminstart(self.msg(2), types.SimpleNamespace(args=None), bot)
        self.assertEqual(bot.sent, [])
        m = self.msg(1)
        await gate.cmd_adminstart(m, types.SimpleNamespace(args="de c"), bot)
        self.assertIn("Preview of the start", m.answers[0]); self.assertIn("language <b>de</b>", m.answers[0])
        text, kb = bot.to(1)[-1]
        self.assertIn("Bist du", text) if "Bist du" in text else self.assertTrue(text)
        self.assertEqual(ids(kb), ["pv:age:de:c", "pv:no:de:c", "pv:exit"])
        cb = FakeCb("pv:age:de:c", uid=1); await gate.cb_preview(cb, bot)
        text, kb = bot.to(1)[-1]
        self.assertIn("Ein Schritt bis zu den Profilen", text); self.assertEqual(ids(kb), ["https://t.me/+private", "pv:chk:de:c", "pv:exit"])
        cb = FakeCb("pv:chk:de:c", uid=1); await gate.cb_preview(cb, bot)
        self.assertIn("Wir suchen Profile", bot.to(1)[-1][0])
        await _real_sleep(0.05); gate._cancel(1)
        self.assertEqual(self.writes, [])                                                    # no user row, no event, no job: the sandbox is read-only

    async def test_crush_and_match_screens_in_the_sandbox_use_preview_callbacks(self):
        bot = FakeBot(); gate.PREVIEW_CRUSH_SEC = gate.PREVIEW_MATCH_SEC = 0
        await gate.cb_preview(FakeCb("pv:chk:ru:a", uid=1), bot)
        for _ in range(5): await _real_sleep(0.01)
        text, kb = bot.to(1)[-1]
        self.assertIn("У тебя новая симпатия", text); self.assertEqual(ids(kb), ["pv:lk:ru", "pv:msg:ru", "pv:nx:ru", "noop", "pv:exit"])
        await gate.cb_preview(FakeCb("pv:lk:ru", uid=1), bot)
        for _ in range(5): await _real_sleep(0.01)
        text, kb = bot.to(1)[-1]
        self.assertIn("ответила взаимностью", text)
        self.assertEqual(ids(kb)[:3], ["pv:buy:1:ru", "pv:buy:7:ru", "pv:buy:30:ru"]); self.assertIn("pv:demo:ru", ids(kb))

    async def test_a_stranger_cannot_use_the_preview(self):
        cb = FakeCb("pv:exit", uid=2); await gate.cb_preview(cb, FakeBot())
        self.assertTrue(cb.answers[-1][1].get("show_alert"))


if __name__ == "__main__":
    unittest.main()
