"""Admin panel: profiles (create / edit / delete, languages, photo), block / unblock users, manual grants.
Everything here answers only to ADMIN_ID. Admin UI text is English."""
import html, logging, re
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, storage
from strings import t, UI_LANGS

log = logging.getLogger("adminpanel")
router = Router()
SLUG_RE = re.compile(r"^[a-z0-9_]{2,24}$")                  # same rule as the profiles.slug CHECK
USER_RE = re.compile(r"^[A-Za-z0-9_]{5,32}$")
NAME_MAX, BIO_MAX = 64, 700

HELP = ("<b>Profiles</b>\n"
        "/profiles - list (languages, photo, contact, visible)\n"
        "/newprofile &lt;slug&gt; - create (a-z, 0-9, _)\n"
        "/pset &lt;slug&gt; name|bio &lt;lang&gt; &lt;text&gt; - lang: " + ", ".join(UI_LANGS) + "; text <code>-</code> removes that language\n"
        "/pset &lt;slug&gt; contact &lt;username|-&gt; · order &lt;n&gt; · active on|off\n"
        "/pshow &lt;slug&gt; [lang] - preview as a user sees it\n"
        "/pdel &lt;slug&gt; - delete (hidden instead if it has history)\n"
        "📷 photo: send it with the slug as caption\n\n"
        "<b>Users</b>\n"
        "/block &lt;id&gt; · /unblock &lt;id&gt;\n"
        "/grant unlock &lt;id&gt; &lt;slug&gt; · /grant boost &lt;id&gt; &lt;days&gt;\n\n"
        "<b>Queue</b>: /likes (pending likes, boosted first) - every text a user writes arrives as a card: reply to it to answer as the profile\n\n"
        "<b>Start and money</b>\n"
        "/adminstart [en|de|uk|ru] [a|b|c] - see the start exactly as a new user does (nothing is saved) · /adminexit leaves\n"
        "/adminreset [user id] - wipe the funnel state of YOUR account (or a test account) so /start runs the real flow from zero; payments and boosts stay\n"
        "/gatestats - which welcome text works best · /payments [n] - last payments · /stats · /refund &lt;payment id&gt;")


def _is_admin(uid: int) -> bool:
    return uid == config.ADMIN_ID


def _langs_done(p: dict) -> list[str]:
    names, bio = p.get("names") or {}, p.get("bio") or {}
    return [l for l in UI_LANGS if names.get(l) and bio.get(l)]


@router.message(Command("admin"))
async def cmd_admin(m: Message):
    if _is_admin(m.from_user.id):
        await m.answer(HELP)


# ---------------- profiles ----------------
@router.message(Command("profiles"))
async def cmd_profiles(m: Message):
    if not _is_admin(m.from_user.id):
        return
    rows = []
    for p in await storage.all_profiles():
        done = _langs_done(p)
        visible = p["active"] and flows.is_browsable(p)
        rows.append(f"#{p['id']} <b>{html.escape(p['slug'])}</b>{' ⭐anchor' if p['is_anchor'] else ''}{'' if p['active'] else ' ⛔off'} · "
                    f"order {p['sort_order']} · photo {'✅' if p.get('photo_file_id') else '❌'} · "
                    f"contact {html.escape(p.get('chatter_username') or '(default)')} · "
                    f"full copy: {', '.join(done) or 'none'} · shown to users: {'✅' if visible else '❌'}")
    await m.answer("<b>Profiles</b>\n" + ("\n".join(rows) or "none") +
                   "\n\nA profile is shown when it has a contact, a photo and English name + bio. Users whose language has no full copy "
                   "(name + bio) see the whole card in English. /admin for all commands.")


@router.message(Command("newprofile"))
async def cmd_newprofile(m: Message, command: CommandObject):
    if not _is_admin(m.from_user.id):
        return
    slug = (command.args or "").strip().lower()
    if not SLUG_RE.match(slug):
        return await m.answer("Usage: /newprofile &lt;slug&gt; (2-24 chars: a-z, 0-9, _)")
    if await storage.get_profile_by_slug(slug):
        return await m.answer("This slug already exists.")
    p = await storage.create_profile(slug)
    await m.answer(f"✅ Created <b>{html.escape(slug)}</b> (#{p['id']}). Hidden until it has a contact, a photo and English name + bio:\n"
                   f"/pset {slug} name en …\n/pset {slug} bio en …\n/pset {slug} contact username\n📷 send a photo with caption <code>{slug}</code>")


async def _get(m: Message, slug: str) -> dict | None:
    p = await storage.get_profile_by_slug(slug.lower()) if slug else None
    if not p:
        await m.answer("Profile not found. /profiles")
    return p


@router.message(Command("pset"))
async def cmd_pset(m: Message, command: CommandObject):
    if not _is_admin(m.from_user.id):
        return
    parts = (command.args or "").split(None, 3)
    usage = "Usage: /pset &lt;slug&gt; name|bio &lt;lang&gt; &lt;text&gt; · contact &lt;username|-&gt; · order &lt;n&gt; · active on|off"
    if len(parts) < 3:
        return await m.answer(usage)
    slug, field = parts[0], parts[1].lower()
    p = await _get(m, slug)
    if not p:
        return
    if field in ("name", "bio"):
        if len(parts) < 4 or parts[2].lower() not in UI_LANGS:
            return await m.answer(f"Usage: /pset {slug} {field} &lt;lang: {', '.join(UI_LANGS)}&gt; &lt;text&gt;")
        lang, text = parts[2].lower(), parts[3].strip()
        limit = NAME_MAX if field == "name" else BIO_MAX
        if len(text) > limit:
            return await m.answer(f"Too long ({len(text)} chars, max {limit}).")
        col = "names" if field == "name" else "bio"
        data = dict(p.get(col) or {})
        if text == "-":
            data.pop(lang, None)
        else:
            data[lang] = text
        await storage.update_profile(p["id"], **{col: data})
        return await m.answer(f"✅ {field} [{lang}] {'removed' if text == '-' else 'saved'} for <b>{html.escape(p['slug'])}</b>")
    arg = parts[2].strip()
    if field == "contact":
        user = arg.lstrip("@")
        if user != "-" and not USER_RE.match(user):
            return await m.answer("Telegram username: 5-32 chars (letters, digits, _), or <code>-</code> to clear.")
        await storage.update_profile(p["id"], chatter_username=None if user == "-" else user)
        return await m.answer(f"✅ contact {'cleared (default contact is used)' if user == '-' else '@' + html.escape(user)} for <b>{html.escape(p['slug'])}</b>")
    if field == "order":
        if not arg.isdigit() or int(arg) > 9999:
            return await m.answer("order: a number 0-9999 (smaller = earlier)")
        await storage.update_profile(p["id"], sort_order=int(arg))
        return await m.answer(f"✅ order {arg} for <b>{html.escape(p['slug'])}</b>")
    if field == "active":
        if arg.lower() not in ("on", "off"):
            return await m.answer("active: on or off")
        if arg.lower() == "off" and p["is_anchor"]:
            return await m.answer("The anchor profile cannot be switched off.")
        await storage.update_profile(p["id"], active=arg.lower() == "on")
        return await m.answer(f"✅ <b>{html.escape(p['slug'])}</b> is now {'ON' if arg.lower() == 'on' else 'OFF'}")
    await m.answer(usage)


@router.message(Command("pshow"))
async def cmd_pshow(m: Message, command: CommandObject, bot: Bot):
    """Preview the card exactly as a user in that language sees it (no buttons)."""
    if not _is_admin(m.from_user.id):
        return
    args = (command.args or "").split()
    p = await _get(m, args[0] if args else "")
    if not p:
        return
    lang = args[1].lower() if len(args) > 1 and args[1].lower() in UI_LANGS else "en"
    text, L = flows.card_text(lang, p, "new", None)
    await m.answer(f"Preview [{lang} → screen language {L}] · shown to users: {'✅' if p['active'] and flows.is_browsable(p) else '❌'}")
    await flows._photo_or_text(bot, m.from_user.id, p, text, None)


@router.message(Command("pdel"))
async def cmd_pdel(m: Message, command: CommandObject):
    if not _is_admin(m.from_user.id):
        return
    p = await _get(m, (command.args or "").strip())
    if not p:
        return
    if p["is_anchor"]:
        return await m.answer("The anchor profile cannot be deleted.")
    await m.answer(f"Delete <b>{html.escape(p['slug'])}</b>? If it has unlocks, likes, reports or invoices it is hidden instead (history is kept).",
                   reply_markup=Kb(inline_keyboard=[[Btn(text="⚠️ Delete", callback_data=f"pd:{p['id']}"),
                                                     Btn(text="Cancel", callback_data="adm:noop:0")]]))


@router.callback_query(F.data.regexp(r"^pd:\d+$"))
async def cb_pdel(cb: CallbackQuery):
    if not _is_admin(cb.from_user.id):
        return await cb.answer("Not allowed", show_alert=True)
    p = await storage.get_profile_any(int(cb.data[3:]))
    if not p or p["is_anchor"]:
        return await cb.answer("Not found", show_alert=True)
    if await storage.profile_refs(p["id"]):
        await storage.update_profile(p["id"], active=False)
        text = f"⛔ <b>{html.escape(p['slug'])}</b> has history, so it was hidden (not deleted)."
    else:
        await storage.delete_profile(p["id"])
        text = f"🗑 <b>{html.escape(p['slug'])}</b> deleted."
    await cb.answer("Done")
    try:
        await cb.message.edit_text(text, reply_markup=None)
    except Exception:
        pass


@router.message(Command("adminreset"))
async def cmd_adminreset(m: Message, command: CommandObject):
    """Replays the real start for a test account: 18+ question, gate, crush, likes begin from zero. Money history is kept."""
    if not _is_admin(m.from_user.id):
        return
    tokens = (command.args or "").lower().split()
    target = int(tokens[0]) if tokens and tokens[0].isdigit() else m.from_user.id
    if target != m.from_user.id and "yes" not in tokens:
        return await m.answer(f"This wipes the funnel state of user <code>{target}</code> (likes, counters, jobs; NOT payments). Repeat as /adminreset {target} yes")
    u = await storage.get_user(target)
    if not u:
        return await m.answer("User not found. For your own account send /start once first.")
    await storage.reset_user_state(target)
    note = ""
    if await storage.active_boost(target):
        note = "\n⚠️ This account still has an ACTIVE boost (kept on purpose), so approved likes will show “Open chat” instead of the tiers. /refund the test payment to revoke it."
    await m.answer(f"✅ Funnel state of <code>{target}</code> reset. Send /start now: the real flow runs from the 18+ question.{note}")


@router.message(Command("payments"))
async def cmd_payments(m: Message, command: CommandObject):
    """Last payments, newest first. A real payment from the preview shows up here too (refund it with /refund <id>)."""
    if not _is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip()
    n = int(arg) if arg.isdigit() else 15
    rows = await storage.recent_payments(max(1, min(50, n)))
    if not rows:
        return await m.answer("No payments yet.")
    icon = {"ok": "✅", "review": "⚠️", "refunded": "↩️"}
    lines = [f"{icon.get(r['status'], '•')} #{r['id']} · user <code>{r['user_id']}</code> · {r['amount']} ⭐ · {html.escape(str(r['plan']))} · "
             f"{html.escape(str(r['status']))} · {html.escape(str(r['created_at'])[:16].replace('T', ' '))}" for r in rows]
    await m.answer("<b>Last payments</b>\n" + "\n".join(lines) + "\n\n/refund &lt;payment id&gt; · /user &lt;id&gt;")


# ---------------- users ----------------
async def _user_id(m: Message, command: CommandObject) -> int | None:
    arg = (command.args or "").strip()
    if not arg.isdigit():
        await m.answer("Usage: /block &lt;user id&gt; or /unblock &lt;user id&gt;")
        return None
    return int(arg)


@router.message(Command("block"))
async def cmd_block(m: Message, command: CommandObject):
    if not _is_admin(m.from_user.id):
        return
    uid = await _user_id(m, command)
    if uid is None:
        return
    if uid == config.ADMIN_ID:
        return await m.answer("That is you.")
    if not await storage.set_banned(uid, True):
        return await m.answer("No such user.")
    await storage.cancel_pending_jobs(uid)
    await m.answer(f"⛔ User <code>{uid}</code> is blocked: the bot ignores them and sends them nothing.")


@router.message(Command("unblock"))
async def cmd_unblock(m: Message, command: CommandObject):
    if not _is_admin(m.from_user.id):
        return
    uid = await _user_id(m, command)
    if uid is None:
        return
    await m.answer(f"✅ User <code>{uid}</code> is unblocked." if await storage.set_banned(uid, False) else "No such user.")


@router.message(Command("grant"))
async def cmd_grant(m: Message, command: CommandObject, bot: Bot):
    """/grant unlock <user id> <slug> · /grant boost <user id> <days>. Manual: no payment is created (no revenue, no commission)."""
    if not _is_admin(m.from_user.id):
        return
    a = (command.args or "").split()
    if len(a) != 3 or a[0] not in ("unlock", "boost") or not a[1].isdigit():
        return await m.answer("Usage: /grant unlock &lt;user id&gt; &lt;slug&gt; · /grant boost &lt;user id&gt; &lt;days&gt;")
    uid = int(a[1])
    u = await storage.get_user(uid)
    if not u:
        return await m.answer("No such user.")
    lang = u.get("lang") or "en"
    if a[0] == "unlock":
        p = await storage.get_profile_by_slug(a[2].lower())
        if not p:
            return await m.answer("Profile not found. /profiles")
        if not await storage.grant_unlock(uid, p["id"]):
            return await m.answer("The user already has this chat unlocked.")
        L = flows.screen_lang(p, lang)
        text = t(L, "unlocked_ok" if flows.chat_url(p) else "unlocked_nolink", name=flows.esc(flows.pname(p, L)))
        kb = flows.open_chat_kb(lang, p)
        done = f"✅ DM with <b>{html.escape(p['slug'])}</b> granted to <code>{uid}</code>."
    else:
        if not a[2].isdigit() or not 1 <= int(a[2]) <= 90:
            return await m.answer("days: a number 1-90")
        ends = await storage.grant_boost(uid, int(a[2]))
        if not ends:
            return await m.answer("The user already has an active boost (no stacking).")
        text, kb = t(lang, "boost_ok", date=flows.date_str(ends)), None
        done = f"✅ Boost for {a[2]} d granted to <code>{uid}</code> (until {flows.date_str(ends)})."
    try:
        await bot.send_message(uid, text, reply_markup=kb)
    except TelegramForbiddenError:
        await storage.set_blocked(uid, True)
        done += "\n⚠️ The user has blocked the bot: they were not told."
    except Exception:
        log.exception("grant notice failed for %s", uid)
        done += "\n⚠️ Could not tell the user (see the log)."
    await m.answer(done)
