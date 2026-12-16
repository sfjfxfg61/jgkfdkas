"""Every user message reaches the admin; the admin can answer any of them (text, photo, voice...). In-memory fakes only."""
import sys, types, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import config, flows, matching, mirror, storage, adminpanel

VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "chat_v", "photo_file_id": None,
        "names": {"ru": "Вика"}, "bio": {"ru": "Тёплая."}}


class FakeBot:
    def __init__(self): self.sent, self.copied, self._n = [], [], 100
    async def send_message(self, uid, text, **k):
        self._n += 1; self.sent.append((uid, text, k)); return types.SimpleNamespace(message_id=self._n)
    async def copy_message(self, to, frm, mid, **k):
        self._n += 1; self.copied.append((to, frm, mid, k)); return types.SimpleNamespace(message_id=self._n)


def msg(uid=7, mid=1, ctype="text", text="hi", caption=None, chat="private", is_bot=False, reply=None):
    return types.SimpleNamespace(from_user=types.SimpleNamespace(id=uid, first_name="Ann", is_bot=is_bot), chat=types.SimpleNamespace(id=uid, type=chat),
                                 content_type=ctype, text=text if ctype == "text" else None, caption=caption, message_id=mid,
                                 successful_payment=None, reply_to_message=reply, replies=[])


class MirrorTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config.ADMIN_ID = 1
        self.u = {"user_id": 7, "first_name": "Ann", "username": "ann", "lang": "ru", "sales_stage": "browsing", "automation_paused": False,
                  "gate_passed_at": "x", "blocked": False}
        mirror._marked.clear(); mirror._route.clear(); storage.BANNED.clear()
        async def get_user(uid): return self.u if uid == 7 else None
        async def last_match(uid): return None
        async def anchor(): return VIKA
        async def prio(uid, pid): return {"dm": False, "boost_until": None}
        async def get_profile_any(pid): return VIKA if pid in (0, 1) else None
        storage.get_user, storage.last_match_profile, storage.anchor_profile, storage.unlock_priority, storage.get_profile_any = get_user, last_match, anchor, prio, get_profile_any

    async def test_a_text_of_a_paused_user_is_not_lost(self):
        self.u["automation_paused"] = True                               # the bot is silent for him: the handler drops the text
        bot = FakeBot(); self.assertTrue(await mirror.mirror_message(bot, msg(text="помоги <b>мне</b>")))
        uid, card, _ = bot.sent[-1]
        self.assertEqual(uid, 1); self.assertIn("помоги &lt;b&gt;мне&lt;/b&gt;", card); self.assertIn("u7 p1", card); self.assertIn("bot paused", card)

    async def test_a_text_already_delivered_as_a_message_card_is_not_sent_twice(self):
        bot = FakeBot(); mirror.mark(7, 5)
        self.assertFalse(await mirror.mirror_message(bot, msg(mid=5))); self.assertEqual(bot.sent, [])
        self.assertTrue(await mirror.mirror_message(bot, msg(mid=6)))     # a different message still goes

    async def test_media_is_copied_under_its_card_and_can_be_answered(self):
        bot = FakeBot()
        await mirror.mirror_message(bot, msg(mid=9, ctype="photo", caption="смотри"))
        card_id = 101
        self.assertIn("📷 Photo", bot.sent[0][1]); self.assertIn("смотри", bot.sent[0][1])
        to, frm, mid, kw = bot.copied[0]
        self.assertEqual((to, frm, mid, kw["reply_to_message_id"]), (1, 7, 9, card_id))
        self.assertEqual(mirror.lookup(102), (7, 1)); self.assertEqual(mirror.lookup(card_id), (7, 1))    # replying to the copy finds the user

    async def test_what_must_not_be_mirrored(self):
        bot = FakeBot()
        for m in (msg(text="/start"), msg(uid=1), msg(is_bot=True), msg(chat="group"), msg(ctype="successful_payment"), msg(ctype="new_chat_members")):
            self.assertFalse(await mirror.mirror_message(bot, m))
        storage.BANNED.add(7); self.assertFalse(await mirror.mirror_message(bot, msg()))
        self.assertEqual(bot.sent, [])

    async def test_a_user_without_a_row_and_without_profiles_still_reaches_the_admin(self):
        async def none(): return None
        storage.anchor_profile = none
        bot = FakeBot(); self.assertTrue(await mirror.mirror_message(bot, msg(uid=8)))
        self.assertIn("u8 p0", bot.sent[0][1]); self.assertIn("no user row yet", bot.sent[0][1])

    async def test_a_failing_admin_chat_never_breaks_the_bot(self):
        class Bad(FakeBot):
            async def send_message(self, *a, **k): raise RuntimeError("telegram down")
        self.assertFalse(await mirror.mirror_message(Bad(), msg()))

    async def test_middleware_runs_the_handler_first_and_mirrors_even_after_an_error(self):
        order, bot = [], FakeBot()
        async def handler(ev, data): order.append("handler"); mirror.mark(7, 3); return "r"
        self.assertEqual(await mirror.Mirror()(handler, msg(mid=3), {"bot": bot}), "r"); self.assertEqual(bot.sent, [])     # delivered by the handler: no duplicate
        async def boom(ev, data): raise ValueError("handler crashed")
        with self.assertRaises(ValueError):
            await mirror.Mirror()(boom, msg(mid=4), {"bot": bot})
        self.assertEqual(len(bot.sent), 1)                                                                                  # but the admin still sees the message


class AdminReplyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config.ADMIN_ID = 1; mirror._route.clear()
        async def get_user(uid): return {"user_id": 7, "lang": "ru"}
        async def get_profile_any(pid): return VIKA
        async def anchor(): return VIKA
        storage.get_user, storage.get_profile_any, storage.anchor_profile = get_user, get_profile_any, anchor

    def reply(self, to, **kw):
        m = msg(uid=1, ctype=kw.pop("ctype", "text"), text=kw.pop("text", "ответ"), reply=to, **kw)
        async def r(text): m.replies.append(text)
        m.reply = r; m.chat.id = 1
        return m

    def test_only_replies_to_a_card_match(self):
        card = types.SimpleNamespace(text="x\nu7 p1\nReply", caption=None, message_id=5)
        self.assertTrue(matching._is_card_reply(self.reply(card)))
        self.assertFalse(matching._is_card_reply(self.reply(types.SimpleNamespace(text="random", caption=None, message_id=6))))
        self.assertFalse(matching._is_card_reply(self.reply(card, text="/refund 3")))               # a command is never an answer
        self.assertFalse(matching._is_card_reply(msg(uid=2, reply=card)))                             # a user can not answer as the profile

    async def test_text_and_photo_answers_reach_the_user(self):
        bot = FakeBot(); card = types.SimpleNamespace(text="u7 p1", caption=None, message_id=5)
        await matching.admin_reply(self.reply(card, text="привет"), bot)
        uid, text, _ = bot.sent[-1]; self.assertEqual(uid, 7); self.assertIn("привет", text)
        mirror._route[77] = (7, 1)                                                                    # a copied photo, no text on it
        photo = self.reply(types.SimpleNamespace(text=None, caption=None, message_id=77), ctype="photo")
        await matching.admin_reply(photo, bot)
        self.assertEqual(bot.copied[-1][:3], (7, 1, photo.message_id)); self.assertEqual(photo.replies[-1], "✅ Sent")


class ResetTests(unittest.IsolatedAsyncioTestCase):
    async def test_reset_needs_a_confirmation_for_other_accounts_only(self):
        config.ADMIN_ID = 1; calls = []
        async def get_user(uid): return {"user_id": uid}
        async def reset(uid): calls.append(uid)
        async def boost(uid): return None
        storage.get_user, storage.reset_user_state, storage.active_boost = get_user, reset, boost
        def cmdmsg(uid):
            m = types.SimpleNamespace(from_user=types.SimpleNamespace(id=uid), answers=[])
            async def answer(t, **k): m.answers.append(t)
            m.answer = answer; return m
        m = cmdmsg(1); await adminpanel.cmd_adminreset(m, types.SimpleNamespace(args=None)); self.assertEqual(calls, [1])      # yourself: no question
        m = cmdmsg(1); await adminpanel.cmd_adminreset(m, types.SimpleNamespace(args="55")); self.assertEqual(calls, [1]); self.assertIn("Repeat as", m.answers[0])
        m = cmdmsg(1); await adminpanel.cmd_adminreset(m, types.SimpleNamespace(args="55 yes")); self.assertEqual(calls, [1, 55])
        m = cmdmsg(2); await adminpanel.cmd_adminreset(m, types.SimpleNamespace(args=None)); self.assertEqual(calls, [1, 55])  # not the admin


if __name__ == "__main__":
    unittest.main()
