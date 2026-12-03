"""Funnel behaviour with in-memory fakes: 18+ loop, intro -> plain profile, likes -> admin approval -> match -> DM,
messages left for a profile, boost offer cadence, inline opt-out."""
import asyncio, sys, types, unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import config, flows, storage
import main, matching

_real_sleep = asyncio.sleep
asyncio.sleep = lambda *a, **k: _real_sleep(0)

VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "chat_v", "photo_file_id": None,
        "names": {"en": "Vika", "de": "Vika", "uk": "Вікуся", "ru": "Вика"},
        "bio": {"en": "Warm.", "de": "Herzlich.", "uk": "Тепла.", "ru": "Тёплая."}}
ZOE = {"id": 2, "slug": "zoe", "is_anchor": False, "chatter_username": "chat_z", "photo_file_id": "AgAC",
       "names": {"en": "Zoe"}, "bio": {"en": "Easygoing."}}


class FakeBot:
    def __init__(self): self.sent, self.invoices = [], []
    async def send_chat_action(self, *a, **k): pass
    async def send_message(self, uid, text, reply_markup=None, **k): self.sent.append((uid, text, reply_markup))
    async def send_photo(self, uid, photo, caption=None, reply_markup=None, **k): self.sent.append((uid, caption, reply_markup))
    async def send_invoice(self, **k): self.invoices.append(k)
    def to(self, uid): return [(t, kb) for u, t, kb in self.sent if u == uid]


class FakeMsg:
    def __init__(self, html_text="card"):
        self.html_text, self.edited = html_text, []
        async def _e(*a, **k): self.edited.append(k)
        self.delete = self.edit_reply_markup = self.edit_text = _e


class FakeCb:
    def __init__(self, data, uid=7):
        self.data, self.id, self.from_user = data, "1", types.SimpleNamespace(id=uid, username="u", first_name="Ann", language_code="ru")
        self.message, self.answers = FakeMsg(), []
    async def answer(self, *a, **k): self.answers.append((a, k))


def cb_ids(kb): return sorted(b.callback_data for r in kb.inline_keyboard for b in r)


class FunnelTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.users = {7: {"user_id": 7, "lang": "ru", "sales_stage": "browsing", "opener": None, "ref": "direct", "username": "u", "first_name": "Ann"}}
        self.events, self.updates, self.unlocked, self.likes, self.hits, self.boost = [], [], set(), {}, 0, None
        self.profiles = [VIKA]
        config.OPENER_ENABLED, config.SHOW_UNFINISHED_PROFILES, config.OPERATOR, config.ADMIN_ID = True, False, "", 1
        config.UNLOCK_PRICE = 100
        matching._compose.clear()

        async def get_user(uid): return self.users.get(uid)
        async def update_user(uid, **f): self.users[uid].update(f); self.updates.append(f)
        async def track(uid, ev, **kw): self.events.append((ev, kw))
        async def anchor(): return VIKA
        async def has_unlock(uid, pid): return pid in self.unlocked
        async def profiles(): return self.profiles
        async def get_profile(pid): return next((p for p in self.profiles if p["id"] == pid), None)
        async def noop(*a, **k): return None
        async def active_boost(uid): return self.boost
        async def get_like(uid, pid): return self.likes.get((uid, pid))
        async def add_like(uid, pid):
            if (uid, pid) in self.likes: return None
            self.likes[(uid, pid)] = {"id": len(self.likes) + 1, "user_id": uid, "profile_id": pid, "status": "pending"}
            return self.likes[(uid, pid)]
        async def likes_count(uid): return sum(1 for k in self.likes if k[0] == uid)
        async def decide_like(lid, status):
            like = next((l for l in self.likes.values() if l["id"] == lid and l["status"] == "pending"), None)
            if like: like["status"] = status
            return like
        async def unlock_priority(uid, pid): return {"dm": pid in self.unlocked, "boost_until": self.boost}
        async def event_hits(uid, ev): return self.hits
        async def count_invoices(uid, since): return 0
        async def create_invoice(uid, kind, ref, amount): self.invoice = (kind, ref, amount); return "a" * 32
        for name, fn in dict(get_user=get_user, update_user=update_user, track=track, anchor_profile=anchor, has_unlock=has_unlock,
                             list_profiles=profiles, get_profile=get_profile, get_profile_any=get_profile, cancel_pending_jobs=noop,
                             schedule_followup=noop, schedule_promo=noop, active_boost=active_boost, set_blocked=noop,
                             get_like=get_like, add_like=add_like, likes_count=likes_count, decide_like=decide_like,
                             unlock_priority=unlock_priority, event_hits=event_hits, count_invoices=count_invoices,
                             create_invoice=create_invoice).items():
            setattr(storage, name, fn)
        storage.is_human_active = lambda u: False
        storage.now = lambda: datetime.now(timezone.utc)

    async def test_first_view_is_the_intro_then_a_plain_profile_with_the_pick(self):
        bot = FakeBot()
        await main._home(bot, self.users[7], "ru", "a1")
        _, text, kb = bot.sent[-1]
        self.assertIn("Как хочешь начать", text)
        self.assertEqual(cb_ids(kb), ["op:ask", "op:flirt", "op:hi", "op:skip", "op:smile"])
        await main.cb_opener(FakeCb("op:smile"), bot)
        self.assertEqual(self.users[7]["opener"], "smile")
        _, card, kb = bot.sent[-1]
        self.assertIn("Твой старт: шутка", card); self.assertNotIn("⭐", card)      # no sales text on a profile
        self.assertEqual(cb_ids(kb), ["lk:1", "msg:1", "rp:p:1"])                 # like, message, report (one profile: no "next")
        self.assertIn(("opener", {"pick": "smile"}), self.events)
        await main.cb_opener(FakeCb("op:hi"), bot)                                 # a second tap does not rewrite the first pick
        self.assertEqual(self.users[7]["opener"], "smile")

    async def test_skip_goes_straight_to_the_card(self):
        bot = FakeBot()
        await main.cb_opener(FakeCb("op:skip"), bot)
        self.assertEqual(self.users[7]["opener"], "skip")
        self.assertNotIn("Твой старт", bot.sent[-1][1])

    async def test_intro_is_not_shown_again_or_to_owners_of_a_chat(self):
        bot = FakeBot()
        self.users[7]["opener"] = "hi"
        await main._home(bot, self.users[7], "ru", "a")
        self.assertIn("Твой старт: приветствие", bot.sent[-1][1])
        self.users[7]["opener"] = None; self.unlocked.add(1)
        await main._home(bot, self.users[7], "ru", "b")
        self.assertIn("открыт", bot.sent[-1][1])                                   # unlocked card, no intro

    async def test_intro_can_be_switched_off(self):
        config.OPENER_ENABLED = False
        bot = FakeBot()
        await main._home(bot, self.users[7], "ru", "a")
        self.assertEqual(cb_ids(bot.sent[-1][2]), ["lk:1", "msg:1", "rp:p:1"])

    async def test_age_no_warns_and_asks_again_every_time(self):
        self.users[7]["sales_stage"] = "new"
        bot = FakeBot()
        for _ in range(3):                                                         # "No" never closes anything
            await main.on_age(FakeCb("age:no"), bot)
            _, text, kb = bot.sent[-1]
            self.assertIn("только для взрослых", text); self.assertIn("есть 18", text)
            self.assertEqual(cb_ids(kb), ["age:no", "age:yes"])
            self.assertEqual(self.users[7]["sales_stage"], "new")
        await main.on_age(FakeCb("age:yes"), bot)
        self.assertEqual(self.users[7]["sales_stage"], "browsing")
        self.assertTrue(self.users[7]["age_confirmed_at"])

    async def test_legacy_age_denied_user_can_confirm_again(self):
        self.users[7].update(sales_stage="age_denied")
        bot = FakeBot()
        await main._gate(bot, self.users[7], "ru", "Ann")
        self.assertEqual(cb_ids(bot.sent[-1][2]), ["age:no", "age:yes"])
        await main.on_age(FakeCb("age:yes"), bot)
        self.assertEqual(self.users[7]["sales_stage"], "browsing")

    async def test_text_without_a_chosen_profile_points_to_leave_a_message(self):
        bot = FakeBot()
        async def upsert(*a, **k): return self.users[7]
        async def bump(uid): return 1
        storage.upsert_user, storage.bump_daily = upsert, bump
        msg = types.SimpleNamespace(text="hi Vika", message_id=5, from_user=types.SimpleNamespace(id=7, username="u", first_name="Ann", language_code="ru"))
        await main.on_text(msg, bot)
        text, kb = bot.to(7)[-1]
        self.assertIn("Оставить сообщение", text); self.assertEqual(bot.to(1), [])  # nothing reached the admin

    async def test_like_goes_to_admin_then_match_then_dm(self):
        bot = FakeBot()
        cb = FakeCb("lk:1")
        await matching.cb_like(cb, bot)
        self.assertEqual(self.likes[(7, 1)]["status"], "pending")
        card, kb = bot.to(1)[-1]                                                   # the admin got the card with both buttons
        self.assertIn("Like #1", card); self.assertEqual(cb_ids(kb), ["lk:no:1", "lk:ok:1"])
        self.assertEqual(cb_ids(cb.message.edited[-1]["reply_markup"]), ["msg:1", "noop", "rp:p:1"])    # like button became "Like sent"
        self.assertTrue(any("buy:boost:1" in cb_ids(k) for _, k in bot.to(7) if k))                   # boost offer after the FIRST like
        n_user = len(bot.to(7))
        await matching.cb_like(FakeCb("lk:1"), bot)                                # double tap: nothing new
        self.assertEqual(len(bot.to(1)), 1); self.assertEqual(len(bot.to(7)), n_user)
        # the user cannot buy the DM before the approval
        await main.cb_buy(FakeCb("buy:unlock:1"), bot)
        self.assertEqual(bot.invoices, [])
        # the admin approves -> the match screen
        adm = FakeCb("lk:ok:1", uid=1)
        await matching.cb_decide(adm, bot)
        mt, mkb = bot.to(7)[-1]
        self.assertIn("мэтч", mt); self.assertEqual(cb_ids(mkb), ["buy:unlock:1", "msg:1", "rp:p:1"])
        self.assertIn("100 ⭐", mkb.inline_keyboard[0][0].text)
        n_matches = len(bot.to(7))
        again = FakeCb("lk:ok:1", uid=1)
        await matching.cb_decide(again, bot)                                       # a second tap is refused: the match is not sent twice
        self.assertEqual(len(bot.to(7)), n_matches)
        # now the invoice can be created
        await main.cb_buy(FakeCb("buy:unlock:1"), bot)
        self.assertEqual(self.invoice, ("unlock", 1, 100))

    async def test_declined_like_is_silent_and_only_the_admin_can_decide(self):
        bot = FakeBot()
        await matching.cb_like(FakeCb("lk:1"), bot)
        before = len(bot.to(7))
        stranger = FakeCb("lk:ok:1", uid=7)
        await matching.cb_decide(stranger, bot)
        self.assertEqual(self.likes[(7, 1)]["status"], "pending")                  # not allowed for a user
        await matching.cb_decide(FakeCb("lk:no:1", uid=1), bot)
        self.assertEqual(self.likes[(7, 1)]["status"], "declined"); self.assertEqual(len(bot.to(7)), before)

    async def test_message_for_a_profile_reaches_the_admin_with_priority_and_nothing_is_stored(self):
        bot = FakeBot()
        self.boost = datetime(2030, 1, 1, tzinfo=timezone.utc)
        await matching.cb_message(FakeCb("msg:1"), bot)
        self.assertEqual(matching.compose_target(7), 1)
        async def upsert(*a, **k): return self.users[7]
        async def bump(uid): return 1
        storage.upsert_user, storage.bump_daily = upsert, bump
        msg = types.SimpleNamespace(text="Привет!", message_id=5, from_user=types.SimpleNamespace(id=7, username="u", first_name="Ann", language_code="ru"))
        await main.on_text(msg, bot)
        card, _ = bot.to(1)[-1]
        self.assertIn("Привет!", card); self.assertIn("BOOST", card); self.assertIn("u7 p1", card)
        self.assertIsNone(matching.compose_target(7))
        self.assertFalse(hasattr(storage, "log_message") or hasattr(storage, "recent_messages"))       # no chat history in the bot
        long_msg = types.SimpleNamespace(text="x" * 1001, message_id=6, from_user=msg.from_user)
        await matching.cb_message(FakeCb("msg:1"), bot)
        n = len(bot.to(1)); await main.on_text(long_msg, bot)
        self.assertEqual(len(bot.to(1)), n)                                         # too long: asked to shorten, not passed on

    async def test_boost_offer_after_every_nth_profile_and_never_with_an_active_boost(self):
        self.profiles = [VIKA, ZOE]
        bot = FakeBot()
        config.BOOST_PROMO_EVERY = 5
        self.hits = 4
        await main.cb_next(FakeCb("pn:1"), bot)
        self.assertFalse(any("buy:boost:7" in cb_ids(k) for _, k in bot.to(7) if k))
        self.hits = 5
        await main.cb_next(FakeCb("pn:1"), bot)
        self.assertIn("buy:boost:7", cb_ids(bot.to(7)[-1][1]))                      # its own message right after the profile
        self.assertNotIn("buy:boost:7", cb_ids(bot.to(7)[-2][1]))                    # ... and not inside the profile
        self.boost = datetime(2030, 1, 1, tzinfo=timezone.utc); n = len(bot.to(7))
        await main.cb_next(FakeCb("pn:1"), bot)
        self.assertEqual(len(bot.to(7)), n + 1)                                     # only the profile

    async def test_inline_opt_out(self):
        bot = FakeBot()
        await main.cb_stop(FakeCb("stop:me"), bot)
        self.assertTrue(self.users[7]["marketing_opt_out_at"])
        self.assertIn("Напоминаний больше не будет", bot.sent[-1][1])


if __name__ == "__main__":
    unittest.main()
