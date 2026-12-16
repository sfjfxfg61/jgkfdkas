"""Admin tools: pause/resume per user, refunds, /audience, profile photo helper (file_id), Report flow + /reports. Profiles / users / grants: adminpanel.py."""
import html, logging, time
from datetime import timedelta
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, payments, storage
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
async def admin_actions(cb: CallbackQuery, bot: Bot):
    if not _is_admin(cb.from_user.id):
        return await cb.answer("Not allowed", show_alert=True)
    try:
        _, action, *rest = cb.data.split(":")
        arg = int(rest[0])
        extra = [int(x) for x in rest[1:]]
    except (ValueError, IndexError):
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
    elif action == "rf":                                # refund step 1: ask for confirmation (a refund also revokes access)
        p = await storage.get_payment(arg)
        if not p:
            return await cb.answer("Payment not found", show_alert=True)
        await cb.answer()
        await cb.message.answer(_refund_prompt(p), reply_markup=Kb(inline_keyboard=[[
            Btn(text="⚠️ Confirm refund", callback_data=f"adm:rfy:{arg}"), Btn(text="Cancel", callback_data="adm:noop:0")]]))
    elif action == "rfy":                               # refund step 2
        await cb.answer("Working…")
        text = await payments.refund(bot, arg, f"admin {cb.from_user.id}")
        try:
            await cb.message.edit_text(text, reply_markup=None)
        except Exception:
            await cb.message.answer(text)
    elif action == "po" and len(extra) == 1:            # record a partner payout: adm:po:<partner_id>:<stars>
        async with flows.lock(cb.from_user.id):
            earned_paid = await storage.partner_owed(arg)
            owed = earned_paid[0] - earned_paid[1]
            if extra[0] > owed:
                await cb.answer("Owed amount changed, run /partners again", show_alert=True)
                return
            row = await storage.add_payout(arg, extra[0], f"admin {cb.from_user.id}")
        if row is None:
            return await cb.answer("Already recorded a moment ago", show_alert=True)
        await cb.answer("Recorded")
        try:
            await cb.message.edit_text(f"✅ Payout of {extra[0]} ⭐ recorded (id {row['id']}). Owed now: {owed - extra[0]} ⭐.", reply_markup=None)
        except Exception:
            pass
    elif action == "noop":
        await cb.answer("Cancelled")
        try:
            await cb.message.delete()
        except Exception:
            pass
    elif action == "tc":
        await storage.close_ticket(arg)
        await cb.answer("Ticket closed")
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    else:
        await cb.answer("Unknown action", show_alert=True)


def _refund_prompt(p: dict) -> str:
    revoke = "The access/boost granted by this payment will be revoked and the partner commission voided." if p.get("status") == "ok" else "Nothing was granted by this payment."
    return (f"↩️ Refund payment #{p['id']}: {p['amount']} ⭐ · {html.escape(str(p['plan']))} · {html.escape(str(p.get('status')))} · "
            f"user <code>{p['user_id']}</code>\n{revoke}")


@router.message(Command("refund"))
async def cmd_refund(m: Message, command: CommandObject):
    """/refund <payment_id> -> same two-step confirmation as the button."""
    if not _is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip()
    p = await storage.get_payment(int(arg)) if arg.isdigit() else None
    if not p:
        return await m.answer("Usage: /refund &lt;payment_id&gt; (the id is shown in /user and in payment alerts)")
    await m.answer(_refund_prompt(p), reply_markup=Kb(inline_keyboard=[[
        Btn(text="⚠️ Confirm refund", callback_data=f"adm:rfy:{p['id']}"), Btn(text="Cancel", callback_data="adm:noop:0")]]))


@router.message(Command("audience"))
async def cmd_audience(m: Message):
    """Audience split. Groups are intentionally not shown: the bot works in private chats only (no group support and no
    group my_chat_member tracking), so a 'groups' number would be made up."""
    if not _is_admin(m.from_user.id):
        return
    s = await storage.audience_snapshot(config.ACTIVE_DAYS)
    if not s:
        return await m.answer("No data.")
    await m.answer(f"👥 <b>Audience</b> (all-time, history kept)\nTotal users: <b>{s.get('total', 0)}</b>\n"
                   f"Active (seen ≤ {config.ACTIVE_DAYS} d): <b>{s.get('active', 0)}</b>\n"
                   f"Inactive (not seen for {config.ACTIVE_DAYS}+ d): <b>{s.get('inactive', 0)}</b>\n"
                   f"Blocked the bot: <b>{s.get('blocked', 0)}</b>\n"
                   f"Confirmed 18+: {s.get('age_confirmed', 0)} · Paying: {s.get('paying', 0)}")


# ---------------- profile photo helper ----------------
@router.message(F.photo, F.from_user.id == config.ADMIN_ID, ~F.reply_to_message)   # a photo sent as a reply is an answer to a user (matching.admin_reply)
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
