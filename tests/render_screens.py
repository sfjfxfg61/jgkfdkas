"""Renders every user-facing screen of the funnel in en/de/uk/ru into SCREENS.md (for review without running the bot)."""
import re, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import config, flows, strings
from aiogram.types import InlineKeyboardMarkup as Kb
config.STORIES_CHANNEL_URL = "https://t.me/stories_channel"
VIKA = {"id": 1, "slug": "vika", "is_anchor": True, "chatter_username": "vika_chat", "photo_file_id": "x",
        "names": {"en": "Vika", "de": "Vika", "uk": "Вікуся", "ru": "Вика"},
        "bio": {"en": "Warm, curious and a little playful. Loves late-night chats, good music and spontaneous plans.",
                "de": "Herzlich, neugierig und ein bisschen verspielt. Liebt späte Gespräche, gute Musik und spontane Pläne.",
                "uk": "Тепла, цікава й трохи грайлива. Любить нічні розмови, гарну музику та спонтанні плани.",
                "ru": "Тёплая, любознательная и немного игривая. Любит ночные разговоры, хорошую музыку и спонтанные планы."}}
ZOE = {"id": 2, "slug": "zoe", "is_anchor": False, "chatter_username": "zoe_chat", "photo_file_id": "x", "names": {"en": "Zoe"}, "bio": {"en": "Easygoing, loves hiking and board games."}}
md = lambda s: re.sub(r"</?b>", "**", s)
def kb(k): return "  ".join(f"[ {b.text} ]" for row in k.inline_keyboard for b in row) if k else ""
def rows(k): return "\n".join("    " + "  ".join(f"[ {b.text} ]" for b in row) for row in k.inline_keyboard)
out = ["# Funnel screens, rendered from the real code\n", "Photo + caption where a photo is set. Buttons shown as `[ label ]`, one row per line.\n"]
for l in strings.UI_LANGS:
    t, name, S = strings.t, flows.pname(VIKA, l), strings.STR[l]
    e = flows.esc(name)
    out.append(f"\n---\n## {l}\n")
    def block(title, text, k=None):
        out.append(f"**{title}**\n\n```\n{md(text)}\n" + (rows(k) + "\n" if k else "") + "```\n")
    block("1. 18+ question", t(l, "greet", name="Ann"), flows.age_kb(l))
    block("1b. After “No”: warning, and the question again (as often as needed)", t(l, "underage"), flows.age_kb(l))
    block("2. Intro (one tap before the profile)", t(l, "intro", name=e), flows.intro_kb(l, VIKA))
    block("3. Profile, no pick (“Just looking”)", flows.card_text(l, VIKA, "new", None)[0], flows.card_kb(l, VIKA, "new", True))
    block("3b. Profile after the pick “smile”", flows.card_text(l, VIKA, "new", "smile")[0])
    block("3c. Same profile after the like (keyboard of the same message)", flows.card_text(l, VIKA, "pending", None)[0], flows.card_kb(l, VIKA, "pending", True))
    block("3d. A profile without copy in this language (whole card in English)", flows.card_text(l, ZOE, "new", None)[0], flows.card_kb(flows.screen_lang(ZOE, l), ZOE, "new", True))
    block("4. Match (the admin approved the like)", flows.card_text(l, VIKA, "matched", None)[0], flows.card_kb(l, VIKA, "matched", False))
    block("5. “Leave a message”: prompt (opens the reply field)", t(l, "msg_prompt", name=e) + f"\n\n[input hint: {t(l, 'msg_placeholder')}]")
    block("5b. After sending", t(l, "msg_sent"), flows.home_kb(l, VIKA))
    block("5c. The profile answers (the admin replies to the message card)", t(l, "msg_from", name=e, text="Hi! Great to hear from you 💛"), Kb(inline_keyboard=[[flows.msg_btn(l, VIKA)]]))
    block("5d. Message too long", t(l, "msg_too_long", n=1000))
    block("5e. Text typed without choosing a profile", t(l, "msg_need_profile"), flows.home_kb(l, VIKA))
    block("6. Boost offer (own message: after the first like, then every BOOST_PROMO_EVERY-th profile; never inside a profile)", t(l, "boost_info"), flows.boost_kb(l))
    tiers = "\n".join(f"{t(l,'invoice_boost_title')} · {t(l,'invoice_boost_desc',days=d)}\n{st} ⭐" for st, d in config.BOOST_TIERS)
    block("7. Invoices (Telegram payment sheet)", f"{t(l,'invoice_unlock_title',name=name)}\n{t(l,'invoice_unlock_desc',name=name)}\n{config.UNLOCK_PRICE} ⭐\n\n{tiers}")
    block("8. After the DM payment (chat unlocked)", t(l, "unlocked_ok", name=e), flows.open_chat_kb(l, VIKA, upsell=True))
    block("8b. After a boost", t(l, "boost_ok", date="07.12.2026"))
    block("8c. Chat unlocked, link not set yet", t(l, "unlocked_nolink", name=e))
    for i, x in enumerate(t(l, "followup", name=e), 1):
        block(f"9.{i} Reminder {i} (24 h / 4 d / 10 d)", x, flows.reminder_kb(l, VIKA))
    block("9.4 Reminder 1 after an abandoned checkout", t(l, "followup_cart", name=e), flows.reminder_kb(l, VIKA, cart_profile=VIKA))
    out.append(f"**10. Stories-channel promo** (15 min after 18+, then every PROMO_REPEAT_DAYS = 2 days; /stop or the button stops it)\n\n```\n{t(l,'promo')}\n    [ {S['btn_stories_open']} ]  → channel link\n```\n")
    block("11. After opting out", t(l, "stopped"))
    block("12. /paysupport", t(l, "paysupport") + "\n\n" + t(l, "pay_help_contact", contact="support_name"), None)
    block("13. /terms", t(l, "terms", price=config.UNLOCK_PRICE), None)
    block("14. /help", t(l, "help"), None)
Path(__file__).resolve().parents[1].joinpath("SCREENS.md").write_text("\n".join(out), encoding="utf-8")
print("SCREENS.md written")
