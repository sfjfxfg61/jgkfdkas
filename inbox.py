"""Admin tools: pause/resume per user, profile photo helper (file_id), /profiles, Report flow + /reports."""
import html, logging, time
from datetime import timedelta
from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, storage
from strings import t

log = logging.getLogger("inbox")
router = Router()


def admin_kb(uid: int) -> Kb:
    return Kb(inline_keyboard=[[Btn(text="⏸ Pause bot", callback_data=f"adm:pause:{uid}"),
                                Btn(text="▶️ Resume bot", callback_data=f"adm:resume:{uid}")]])


def _is_admin(user_id: int) -> bool:
    return user_id == config.ADMIN_ID


# ---------------- admin button actions ----------------
@router.callback_query(F.data.startswith("adm:"))
async def admin_actions(cb: CallbackQuery):
    if not _is_admin(cb.from_user.id):
        return await cb.answer("Not allowed", show_alert=True)
    try:
        _, action, arg = cb.data.split(":")
        arg = int(arg)
    except ValueError:
        return await cb.answer("Bad data", show_alert=True)
    if action == "pause":
        await storage.cancel_pending_jobs(arg)
        await storage.update_user(arg, automation_paused=True)
        await cb.answer("Bot paused for this user")
    elif action == "resume":
        await storage.cancel_pending_jobs(arg)
        stage = await storage.resume(arg)
        if stage == "browsing":                         # restart the reminder chain
            await storage.schedule_followup(arg, 0, f"adm{int(time.time())}")
        await cb.answer("Bot resumed for this user")
    elif action == "rep":
        await storage.mark_report_reviewed(arg)
        await cb.answer("Marked as reviewed")
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    elif action == "ph":
        await _attach_photo(cb, arg)
    else:
        await cb.answer("Unknown action", show_alert=True)


# ---------------- profile photo helper ----------------
@router.message(F.photo, F.from_user.id == config.ADMIN_ID)
async def admin_photo(m: Message):
    """Admin sends a photo -> bot replies with its file_id. Caption = profile slug attaches it instantly;
    otherwise tap the profile to attach it to. Highest resolution (photo[-1]) is used."""
    fid = m.photo[-1].file_id
    slug = (m.caption or "").strip().lower().lstrip("/@#")
    if slug:
        p = await storage.get_profile_by_slug(slug)
        if p:
            await storage.set_profile_photo(p["id"], fid)
            return await m.reply(f"✅ Photo attached to <b>{html.escape(p['slug'])}</b>\n<code>{html.escape(fid)}</code>")
    profs = await storage.all_profiles()
    rows, row = [], []
    for p in profs:
        row.append(Btn(text=f"📎 {p['slug']}" + (" ✅" if p.get("photo_file_id") else ""), callback_data=f"adm:ph:{p['id']}"))
        if len(row) == 2:
            rows.append(row)
            row = []
    if row:
        rows.append(row)
    note = f"Unknown profile “{html.escape(slug)}”.\n\n" if slug else ""
    await m.reply(f"{note}<b>file_id</b>:\n<code>{html.escape(fid)}</code>\n\nAttach this photo to a profile 👇",
                  reply_markup=Kb(inline_keyboard=rows) if rows else None)


async def _attach_photo(cb: CallbackQuery, profile_id: int):
    src = cb.message.reply_to_message if cb.message else None
    if not src or not src.photo:
        return await cb.answer("Original photo not found, send it again", show_alert=True)
    p = await storage.get_profile_any(profile_id)
    if not p:
        return await cb.answer("Profile not found", show_alert=True)
    fid = src.photo[-1].file_id
    await storage.set_profile_photo(profile_id, fid)
    await cb.answer("Attached ✅")
    try:
        await cb.message.edit_text(f"✅ Photo attached to <b>{html.escape(p['slug'])}</b>\n<code>{html.escape(fid)}</code>")
    except Exception:
        pass


@router.message(Command("profiles"))
async def cmd_profiles(m: Message):
    if not _is_admin(m.from_user.id):
        return
    profs = await storage.all_profiles()
    lines = [f"#{p['id']} <b>{html.escape(p['slug'])}</b>{' ⭐anchor' if p['is_anchor'] else ''}{'' if p['active'] else ' ⛔inactive'} · "
             f"photo {'✅' if p.get('photo_file_id') else '❌'} · chatter: {html.escape(p.get('chatter_username') or '(default)')}"
             for p in profs]
    await m.answer("<b>Profiles</b>\n" + ("\n".join(lines) or "none") +
                   "\n\n📷 Send me a photo (caption = slug) to set a profile photo and see its file_id.")


# ---------------- Report flow (user side) ----------------
async def _limited(uid: int) -> bool:
    n = storage.now()
    return (await storage.count_reports(uid, n - timedelta(hours=1)) >= config.REPORT_PER_HOUR
            or await storage.count_reports(uid, n - timedelta(days=1)) >= config.REPORT_PER_DAY)


@router.callback_query(F.data.regexp(r"^rp:[pub]:\d+$"))
async def report_start(cb: CallbackQuery):
    _, screen, pid = cb.data.split(":")
    u = await storage.get_user(cb.from_user.id)
    if not u:
        return await cb.answer()
    lang = u.get("lang") or "en"
    if await _limited(cb.from_user.id):
        return await cb.answer(t(lang, "report_limit"), show_alert=True)
    await cb.answer()
    await cb.message.answer(t(lang, "report_pick"), reply_markup=flows.report_reason_kb(lang, screen, int(pid)))


@router.callback_query(F.data.regexp(r"^rr:[pub]:\d+:(spam|inappropriate|payment|other)$"))
async def report_submit(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    _, screen, pid, reason = cb.data.split(":")
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u:
            return
        lang = u.get("lang") or "en"
        try:
            if await _limited(uid):
                return await cb.message.edit_text(t(lang, "report_limit"))
            profile = await storage.get_profile_any(int(pid)) if int(pid) else None
            row = await storage.add_report(uid, profile["id"] if profile else None, storage.REPORT_SCREENS[screen], reason)
        except Exception:
            log.exception("report failed for %s", uid)
            return await cb.message.edit_text(t(lang, "err_busy"))
        try:
            await cb.message.edit_text(t(lang, "report_thanks"))
        except Exception:
            pass
    name = html.escape(u.get("username") or u.get("first_name") or str(uid))
    card = (f"⚠️ <b>Report #{row['id']}</b>\n"
            f"User: <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>) | lang: {lang}\n"
            f"Screen: {storage.REPORT_SCREENS[screen]} | Profile: {html.escape(profile['slug']) if profile else '-'}\n"
            f"Reason: <b>{reason}</b>")
    kb = Kb(inline_keyboard=[[Btn(text="✅ Reviewed", callback_data=f"adm:rep:{row['id']}")],
                             *admin_kb(uid).inline_keyboard])
    try:
        await bot.send_message(config.ADMIN_ID, card, reply_markup=kb)
    except Exception:
        log.exception("could not notify admin about report %s", row["id"])


@router.message(Command("reports"))
async def cmd_reports(m: Message):
    if not _is_admin(m.from_user.id):
        return
    rows = await storage.open_reports(10)
    if not rows:
        return await m.answer("No open reports ✅")
    lines = [f"#{r['id']} · {r['created_at'][:16].replace('T', ' ')} · user <code>{r['user_id']}</code> · {r['screen']} · {r['reason']}"
             for r in rows]
    kb = Kb(inline_keyboard=[[Btn(text=f"✅ #{r['id']}", callback_data=f"adm:rep:{r['id']}") for r in rows[i:i + 5]]
                             for i in range(0, len(rows), 5)])
    await m.answer("<b>Open reports</b> (latest 10)\n" + "\n".join(lines), reply_markup=kb)
