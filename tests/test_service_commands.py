"""Service commands (/terms, /help) and the unlock confirmation. Pure: no aiogram needed.
Guards: Telegram asks payment bots to answer /terms; the unlock text names the profile it was bought for;
the terms copy repeats the project rules (18+, manual refunds only, one boost at a time)."""
import re, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import strings


class ServiceCommandTests(unittest.TestCase):
    def test_terms_and_help_exist_in_every_language(self):
        for l in strings.UI_LANGS:
            for k in ("terms", "help", "cmd_terms"):
                self.assertTrue(strings.STR[l][k].strip(), f"{l}.{k}")
            self.assertIn("18+", strings.STR[l]["terms"], l)
            self.assertNotIn("{price}", strings.STR[l]["terms"], l)        # the Boost prices live on the buttons (BOOST_TIERS), not in the terms text
            self.assertLessEqual(len(strings.t(l, "terms", price=100)), 4096, l)
            self.assertLessEqual(len(strings.STR[l]["cmd_terms"]), 256, l)

    def test_terms_do_not_promise_automatic_refunds(self):
        # the sentence about refunds must state that they are NOT automatic and depend on the team's approval
        markers = {"en": ("not automatic", "approves"), "de": ("nicht automatisch", "freigibt"),
                   "uk": ("не відбувається автоматично", "погодить"), "ru": ("не происходит автоматически", "одобрит")}
        for l, ms in markers.items():
            for m in ms:
                self.assertIn(m, strings.STR[l]["terms"], f"{l}: {m}")

    def test_unlock_confirmations_name_the_profile(self):
        for l in strings.UI_LANGS:
            for k in ("unlocked_ok", "unlocked_nolink"):
                self.assertIn("{name}", strings.STR[l][k], f"{l}.{k}")
            self.assertIn("Vika", strings.t(l, "unlocked_ok", name="Vika"))

    def test_handlers_and_menu_registered(self):
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn('Command("terms")', src)
        self.assertIn('Command("help")', src)
        self.assertRegex(src, r'names = \("start", "lang", "paysupport", "terms"\)')
        for l in strings.UI_LANGS:                                   # the menu reads cmd_<name> for every listed command
            self.assertIn("cmd_terms", strings.STR[l])


if __name__ == "__main__":
    unittest.main()
