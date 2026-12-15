"""Screen logic (Step 3) with stub aiogram: one language per screen, which profiles are sold, keyboard contents."""
import re, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa: installs stand-ins for aiogram / supabase
import config, flows, strings

VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "chat_v", "photo_file_id": None,
        "names": {"en": "Vika", "de": "Vika", "uk": "Вікуся", "ru": "Вика"},
        "bio": {"en": "Warm and curious.", "de": "Herzlich und neugierig.", "uk": "Тепла й цікава.", "ru": "Тёплая и любознательная."}}
EN_ONLY = {"id": 2, "slug": "zoe", "is_anchor": False, "chatter_username": "chat_z", "photo_file_id": "AgAC",
           "names": {"en": "Zoe"}, "bio": {"en": "Easygoing."}}
PLACEHOLDER = {"id": 3, "slug": "anya", "is_anchor": False, "chatter_username": None, "photo_file_id": None,
               "names": {"en": "Anya"}, "bio": {"en": "Funny."}}


def flat(kb):
    return [b for row in kb.inline_keyboard for b in row]


class ScreenTests(unittest.TestCase):
    def setUp(self):
        config.OPERATOR = ""
        config.SHOW_UNFINISHED_PROFILES = False
        config.STORIES_CHANNEL_URL = "https://t.me/example"
        config.STORIES_CHANNEL_LANGS = ()

    def test_screen_language_is_one_per_card(self):
        self.assertEqual(flows.screen_lang(VIKA, "uk"), "uk")
        self.assertEqual(flows.screen_lang(VIKA, "es"), "en")             # unsupported UI language -> whole English screen
        self.assertEqual(flows.screen_lang(EN_ONLY, "ru"), "en")          # profile has no ru copy -> whole screen in English
        text, L = flows.card_text("ru", EN_ONLY, "new", None)
        self.assertEqual(L, "en")
        self.assertIsNone(re.search(r"[А-Яа-я]", text), text)             # no Cyrillic leaks into the English card
        kb = flows.card_kb(L, EN_ONLY, "new", True)
        self.assertIsNone(re.search(r"[А-Яа-я]", " ".join(b.text for b in flat(kb))))

    def test_cards_in_every_language_are_clean(self):
        for lang in strings.UI_LANGS:
            for opener in (None, "hi", "ask", "smile", "flirt"):
                text, L = flows.card_text(lang, VIKA, False, opener)
                self.assertNotIn("{", text); self.assertEqual(L, lang)
                if opener:
                    self.assertIn(strings.t(L, f"op_{opener}"), text)
            self.assertIn(flows.pname(VIKA, lang), flows.card_text(lang, VIKA, True, "hi")[0])

    def test_unfinished_profiles_are_not_sold(self):
        self.assertTrue(flows.is_browsable(VIKA))
        self.assertTrue(flows.is_browsable(EN_ONLY))                      # chat contact + photo set
        self.assertFalse(flows.is_browsable(PLACEHOLDER))                 # no contact, no photo
        no_en = {**EN_ONLY, "names": {"de": "Zoe"}, "bio": {"de": "Locker."}}
        self.assertFalse(flows.is_browsable(no_en))                       # no English copy to fall back to: hidden, never an empty card
        config.SHOW_UNFINISHED_PROFILES = True
        self.assertTrue(flows.is_browsable(PLACEHOLDER))

    def test_card_keyboard(self):
        def data(kb):
            return [b.__dict__.get("callback_data") or b.__dict__.get("url") for b in flat(kb)]
        new = data(flows.card_kb("en", VIKA, "new", True))              # a plain profile: like, next, message, report. No sales buttons.
        self.assertEqual(sorted(new), ["lk:1", "msg:1", "pn:1", "rp:p:1"])
        pending = data(flows.card_kb("en", VIKA, "pending", True))      # like sent: a label instead of the like button
        self.assertEqual(sorted(pending), ["msg:1", "noop", "pn:1", "rp:p:1"])
        self.assertEqual(data(flows.card_kb("en", VIKA, "new", False)).count("pn:1"), 0)     # a single profile: no "next"
        matched = data(flows.card_kb("en", VIKA, "matched", True))      # the match: the three Boost tiers, message, report
        self.assertEqual(sorted(matched), ["buy:boost:1", "buy:boost:30", "buy:boost:7", "msg:1", "rp:p:1"])
        config.UNLOCK_ENABLED = True                                    # the retired per-profile DM comes back only when switched on
        self.assertEqual(sorted(data(flows.card_kb("en", VIKA, "matched", True))), ["buy:unlock:1", "msg:1", "rp:p:1"])
        self.assertIn("100 ⭐", flat(flows.card_kb("en", VIKA, "matched", False))[0].text)
        config.UNLOCK_ENABLED = False
        unlocked = flows.card_kb("en", VIKA, "unlocked", False)
        self.assertEqual(flat(unlocked)[0].url, "https://t.me/chat_v")
        for state in ("new", "pending"):                                # nothing on a plain profile mentions money or boost
            for b in flat(flows.card_kb("en", VIKA, state, True)):
                self.assertNotIn("⭐", b.text); self.assertNotIn("Boost", b.text)
        self.assertNotIn("https://t.me/example", new)                   # no stories link on profiles any more

    def test_stories_language_gate(self):
        config.STORIES_CHANNEL_LANGS = ("ru", "uk")
        self.assertTrue(flows.stories_ok("ru")); self.assertFalse(flows.stories_ok("de")); self.assertFalse(flows.stories_ok("es"))
        config.STORIES_CHANNEL_URL = ""
        self.assertFalse(flows.stories_ok("ru"))

    def test_intro_and_reminder_keyboards(self):
        for lang in strings.UI_LANGS:
            data = [b.callback_data for b in flat(flows.intro_kb(lang, VIKA))]
            self.assertEqual(sorted(data), ["op:ask", "op:flirt", "op:hi", "op:skip", "op:smile"])
            rk = flat(flows.reminder_kb(lang, VIKA))
            self.assertEqual([b.callback_data for b in rk], ["home", "stop:me"])
            cart = flat(flows.reminder_kb(lang, VIKA, cart_profile=VIKA))
            self.assertEqual([b.callback_data for b in cart], ["buy:unlock:1", "stop:me"])
            bk = flat(flows.boost_kb(lang))
            self.assertEqual([b.callback_data for b in bk], ["buy:boost:1", "buy:boost:7", "buy:boost:30", "x:close"])     # default tiers: 250 ⭐ / 1 day, 500 ⭐ / 7 days, 1000 ⭐ / 30 days
            self.assertIn("250 ⭐", bk[0].text); self.assertIn("500 ⭐", bk[1].text); self.assertIn("1000 ⭐", bk[2].text)
            self.assertTrue(bk[0].text.startswith("⚡️") and bk[1].text.startswith("🔥") and bk[2].text.startswith("👑"))

    def test_callback_data_limits_and_no_commands_in_labels(self):
        kbs = [flows.card_kb(l, p, st, True) for l in strings.UI_LANGS for p in (VIKA, EN_ONLY) for st in ("new", "pending", "matched", "unlocked")]
        kbs += [flows.boost_kb(l) for l in strings.UI_LANGS]
        kbs += [flows.intro_kb(l, VIKA) for l in strings.UI_LANGS] + [flows.open_chat_kb(l, VIKA, upsell=True) for l in strings.UI_LANGS]
        for kb in kbs:
            for b in flat(kb):
                self.assertLessEqual(len((b.__dict__.get("callback_data") or "").encode()), 64)
                self.assertIsNone(re.search(r"(?<![\w/])/[a-z]{3,}", b.text), b.text)
                self.assertNotIn("&amp;", b.text)                         # names in buttons are plain text, not html-escaped


if __name__ == "__main__":
    unittest.main()
