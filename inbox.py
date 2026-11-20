"""DM handoff to the single operator + admin pause/resume buttons."""
import html, time
from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
import config, flows, storage
from strings import t

router = Router()


def admin_kb(uid: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="⏸ Pause bot", callback_data=f"adm:pause:{uid}"),
        InlineKeyboardButton(text="▶️ Resume bot", callback_data=f"adm:resume:{uid}")]])


def _dm_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=t(lang, "btn_open_dm"), url=f"https://t.me/{config.OPERATOR}")]])


async def do_handoff(bot: Bot, user: dict, lang: str):
    """Park an unpaid lead with the operator for HANDOFF_HOURS, then (HANDOFF_RETURN_ENABLED) the worker returns
    them to the funnel. Already-parked leads just get the DM link again (no duplicate admin card)."""
    uid = user["user_id"]
    if not config.OPERATOR or user.get("is_paid"):
        return
    if user.get("sales_stage") == "dm_handoff" and storage.is_human_active(user):
        return await bot.send_message(uid, t(lang, "dm_handoff"), reply_markup=_dm_kb(lang))
    await storage.cancel_pending_jobs(uid)
    until = await storage.set_handoff(uid)
    await storage.schedule_handoff_return(uid, until)
    await storage.track(uid, "dm_click", ref=user.get("ref"))
    await bot.send_message(uid, t(lang, "dm_handoff"), reply_markup=_dm_kb(lang))
    hist = await storage.recent_messages(uid)
    lines = "\n".join(f"{'👤' if m['role'] == 'user' else '🤖'} {html.escape((m['content'] or '')[:200])}" for m in hist) or "–"
    name = html.escape(user.get("username") or user.get("first_name") or str(uid))
    card = (f"🔔 <b>DM handoff</b> (bot returns the lead to the funnel in {config.HANDOFF_HOURS}h if unpaid)\n"
            f"User: <a href='tg://user?id={uid}'>{name}</a> (<code>{uid}</code>)\n"
            f"Lang: {lang} | Ref: {html.escape(str(user.get('ref') or '-'))}\n\n<b>Recent:</b>\n{lines}")
    await bot.send_message(config.ADMIN_ID, card, reply_markup=admin_kb(uid))


@router.callback_query(F.data.startswith("adm:"))
async def admin_actions(cb: CallbackQuery):
    if cb.from_user.id != config.ADMIN_ID:
        return await cb.answer("Not allowed", show_alert=True)
    try:
        _, action, uid = cb.data.split(":")
        uid = int(uid)
    except ValueError:
        return await cb.answer("Bad data", show_alert=True)
    if action == "pause":
        await storage.cancel_pending_jobs(uid)
        await storage.update_user(uid, automation_paused=True)
        await cb.answer("Bot paused for this user")
    elif action == "resume":
        await storage.cancel_pending_jobs(uid)
        stage = await storage.resume(uid)
        if stage:                                           # lead returned to the pitch -> restart the reminder chain
            await storage.schedule_followup(uid, 0, f"adm{int(time.time())}")
        await cb.answer("Bot resumed for this user")
