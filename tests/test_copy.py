"""Copy rules (Step 3): language purity per screen, identical placeholders in every language, no forbidden words,
no /commands on funnel screens, no unverifiable claims, Telegram length limits. Pure: needs no aiogram."""
import re, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import strings

PH = re.compile(r"\{(\w+)\}")
TAG = re.compile(r"</?[a-z]+>")
BRANDS = ("Telegram", "Stars")                                      # allowed Latin words inside uk/ru copy
FORBIDDEN = [r"\bbot\b", r"\bai\b", r"\bassistant\b", r"\bchatbot\b", r"\bbot\b".upper(), r"\bбот\w*", r"\bии\b", r"\bассистент\w*",
             r"нейро\w*", r"автоответ\w*", r"\bchatbot\w*", r"\bkünstliche\w*", r"\bштучн\w*"]
UNVERIFIABLE = [r"\bonline\b", r"онлайн", r"\bв сети\b", r"\bright now\b", r"\bsofort antwort\w*", r"\bwithin\b", r"\binnerhalb\b", r"протягом", r"в течение", r"в течении",
                r"\bguarantee\w*", r"гарантир\w*", r"\bgarantie\w*"]          # no reply-time promises, no guarantees
SKIP_LATIN = {"LANG_NAMES"}


def values(lang):
    for k, v in strings.STR[lang].items():
        for i, x in enumerate(v if isinstance(v, list) else [v]):
            yield f"{k}[{i}]" if isinstance(v, list) else k, x


class CopyTests(unittest.TestCase):
    def test_same_keys_everywhere(self):
        base = set(strings.STR["en"])
        for l in strings.UI_LANGS:
            self.assertEqual(set(strings.STR[l]), base, l)

    def test_same_placeholders_everywhere(self):
        for k, v in strings.STR["en"].items():
            en = [set(PH.findall(x)) for x in (v if isinstance(v, list) else [v])]
            for l in strings.UI_LANGS:
                lv = strings.STR[l][k]
                got = [set(PH.findall(x)) for x in (lv if isinstance(lv, list) else [lv])]
                self.assertEqual(got, en, f"{l}.{k}")

    def test_every_string_formats(self):
        kw = dict(name="N", bio="B", price=1, days=7, date="d", opener="o", id=1, contact="c", text="t", n=1000, icon="⚡️", label="30 days")
        for l in strings.UI_LANGS:
            for k, x in values(l):
                x.format(**kw)

    def test_no_language_mixing(self):
        for l in strings.UI_LANGS:
            for k, x in values(l):
                body = TAG.sub("", PH.sub("", x))
                for b in BRANDS:
                    body = body.replace(b, "")
                if l in ("en", "de"):
                    self.assertIsNone(re.search(r"[А-Яа-яЁёІіЇїЄєҐґ]", body), f"Cyrillic in {l}.{k}: {x}")
                else:
                    self.assertIsNone(re.search(r"[A-Za-z]{2,}", body), f"Latin words in {l}.{k}: {x}")
                if l == "ru":
                    self.assertIsNone(re.search(r"[ІіЇїЄєҐґ]", body), f"Ukrainian letters in ru.{k}")
                if l == "uk":
                    self.assertIsNone(re.search(r"[ЫыЭэЁёЪъ]", body), f"Russian-only letters in uk.{k}")

    def test_forbidden_words(self):
        for l in strings.UI_LANGS:
            for k, x in values(l):
                for pat in FORBIDDEN:
                    self.assertIsNone(re.search(pat, x, re.I), f"{l}.{k} contains {pat}: {x}")

    def test_no_unverifiable_claims(self):
        for l in strings.UI_LANGS:
            for k, x in values(l):
                for pat in UNVERIFIABLE:
                    self.assertIsNone(re.search(pat, x, re.I), f"{l}.{k} claims something unverifiable ({pat}): {x}")

    def test_no_commands_on_funnel_screens(self):
        for l in strings.UI_LANGS:
            for k, x in values(l):
                self.assertIsNone(re.search(r"(?<![\w/])/[a-z]{3,}", x), f"/command in {l}.{k}: {x}")

    def test_telegram_limits(self):
        for l in strings.UI_LANGS:
            S = strings.STR[l]
            bio = "x" * 600
            for k in ("card_anchor", "card_anchor_op", "card_other", "card_unlocked", "card_match", "crush"):
                self.assertLess(len(S[k].format(name="N" * 20, bio=bio, opener=S["op_smile"].format(name="N" * 20))), 1024, f"{l}.{k} caption")
            self.assertLessEqual(len(S["invoice_unlock_title"].format(name="N" * 12)), 32)
            self.assertLessEqual(len(S["invoice_boost_title"]), 32)
            self.assertLess(len(S["invoice_unlock_desc"].format(name="N" * 20)), 255)
            self.assertLess(len(S["invoice_boost_desc"].format(days=99)), 255)
            for k, x in values(l):
                if k.startswith("btn_"):
                    self.assertLessEqual(len(x.format(name="N" * 12, price=1000, days=7, icon="⚡️", label=strings.days_label(l, 30))), 40, f"{l}.{k}")

    def test_boost_copy_promises_only_the_three_agreed_perks(self):
        """The boost = messages on top, content and photos outside the public profile, priority in matching. Never speed or quality claims."""
        for l in strings.UI_LANGS:
            for k in ("boost_info", "card_match", "invoice_boost_desc", "boost_ok"):
                x = strings.STR[l][k].lower()
                for bad in ("besser", "better", "лучш", "кращ", "schnell", "fast", "быстр", "швидк", "guarant", "гарант", "garant"):
                    self.assertNotIn(bad, x, f"{l}.{k}")
            for k in ("boost_info", "card_match"):             # the full menu text lists all three perks (three dash lines)
                self.assertEqual(strings.STR[l][k].count("\n—"), 3, f"{l}.{k}")

    def test_gate_texts_ask_for_the_channel_and_the_check(self):
        for l in strings.UI_LANGS:
            for v in "abc":
                x = strings.STR[l][f"gate_{v}"]
                self.assertIn("👇", x, f"{l}.gate_{v}"); self.assertLess(len(x), 600, f"{l}.gate_{v}")
            self.assertEqual(len({strings.STR[l][f"gate_{v}"] for v in "abc"}), 3, l)      # three genuinely different texts

    def test_day_labels(self):
        self.assertEqual([strings.days_label("ru", n) for n in (1, 7, 30)], ["1 день", "7 дней", "30 дней"])
        self.assertEqual([strings.days_label("uk", n) for n in (1, 3, 30)], ["1 день", "3 дні", "30 днів"])
        self.assertEqual([strings.days_label("en", n) for n in (1, 7)], ["1 day", "7 days"])
        self.assertEqual([strings.days_label("de", n) for n in (1, 7)], ["1 Tag", "7 Tage"])


if __name__ == "__main__":
    unittest.main()
