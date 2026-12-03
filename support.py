"""/paysupport (required by the Telegram Stars terms) + a small ticket flow.

User:  /paysupport -> short help + button -> ticket is created (rate-limited) and the admin gets a card with the user's
       latest payments; the user may add ONE message with details (attached to the ticket).
Admin: /tickets (open list), /reply <ticket_id> <text> (sent to the user), ticket card buttons: refund / close.
No promises of refunds are made to the user: the text only says the case will be reviewed and answered."""
import html, logging, time
from datetime import timedelta
from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import CallbackQuery, InlineKeyboardButton as Btn, InlineKeyboardMarkup as Kb, Message
import config, flows, payments, storage
from strings import t, detect_lang

log = logging.getLogger("support")
router = Router()
NOTE_WINDOW_SEC = 600
_awaiting: dict[int, tuple[int, float]] = {}            # uid -> (ticket_id, deadline); in memory is enough: 10 minute window


def _waiting(m: Message) -> bool:
    e = _awaiting.get(m.from_user.id) if m.from_user else None
    return bool(e and e[1] > time.monotonic())


def _fmt_payment(p: dict) -> str:
    flags = ("✅" if p.get("delivered_at") else "⏳") if p.get("delivery_expected") else "·"
    extra = f" ({html.escape(str(p['review_reason']))})" if p.get("review_reason") else ""
    return (f"#{p['id']} {p['amount']}⭐ {html.escape(str(p['plan']))} <b>{html.escape(str(p.get('status') or 'ok'))}</b>{extra} {flags} "
            f"{str(p['created_at'])[:16]} <code>{html.escape(p['telegram_charge_id'])}</code>")


async def _ticket_card(bot: Bot, tk: dict, u: dict, pays: list[dict], extra: str = ""):
    uid = tk["user_id"]
    lines = [f"🛟 <b>Ticket #{tk['id']}</b> ({html.escape(tk['kind'])}) · user <code>{uid}</code> @{html.escape(u.get('username') or '-')} "
             f"· lang {html.escape(str(u.get('lang')))} · ref {html.escape(str(u.get('ref') or '-'))}"]
    lines += [_fmt_payment(p) for p in pays] or ["(no payments)"]
    if extra:
        lines.append(f"\n✉️ {html.escape(extra)[:1500]}")
    rows = [[Btn(text=f"↩️ Refund #{p['id']}", callback_data=f"adm:rf:{p['id']}")] for p in pays[:3] if p.get("status") != "refunded"]
    rows.append([Btn(text="✅ Close", callback_data=f"adm:tc:{tk['id']}"), Btn(text="⏸ Pause", callback_data=f"adm:pause:{uid}")])
    await payments.alert_admin(bot, "\n".join(lines) + f"\n\nReply: /reply {tk['id']} text", Kb(inline_keyboard=rows))


# ---------------- user side ----------------
@router.message(Command("paysupport"))
async def cmd_paysupport(m: Message):
    u = await storage.get_user(m.from_user.id)
    lang = (u or {}).get("lang") or detect_lang(m.from_user.language_code)
    text = t(lang, "paysupport")
    if config.SUPPORT_CONTACT:
        text += "\n\n" + t(lang, "pay_help_contact", contact=html.escape(config.SUPPORT_CONTACT))
    await m.answer(text, reply_markup=Kb(inline_keyboard=[[Btn(text=t(lang, "btn_pay_help"), callback_data="sp:go")]]))


@router.callback_query(F.data == "sp:go")
async def cb_support_go(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, cb.from_user.username, cb.from_user.first_name, detect_lang(cb.from_user.language_code))
        lang = u.get("lang") or "en"
        if await storage.count_tickets(uid, storage.now() - timedelta(days=1)) >= config.TICKETS_PER_DAY:
            return await bot.send_message(uid, t(lang, "pay_help_limit"))
        pays = await storage.user_payments(uid, 3)
        tk = await storage.create_ticket(uid, "user", pays[0]["id"] if pays else None)
        _awaiting[uid] = (tk["id"], time.monotonic() + NOTE_WINDOW_SEC)
        if len(_awaiting) > 5000:
            now = time.monotonic()
            for k in [k for k, v in _awaiting.items() if v[1] < now]:
                _awaiting.pop(k, None)
        await bot.send_message(uid, t(lang, "pay_help_sent", id=tk["id"]))
    await _ticket_card(bot, tk, u, pays)


@router.message(F.text & ~F.text.startswith("/"), _waiting)
async def on_support_note(m: Message, bot: Bot):
    uid = m.from_user.id
    tid, _ = _awaiting.pop(uid)
    u = await storage.get_user(uid) or {}
    text = m.text[:1000]
    await storage.append_ticket_note(tid, text)
    tk = await storage.get_ticket(tid)
    await m.answer(t(u.get("lang") or detect_lang(m.from_user.language_code), "pay_help_note_saved"))
    if tk:
        await _ticket_card(bot, tk, u, await storage.user_payments(uid, 3), extra=text)


# ---------------- admin side ----------------
@router.message(Command("tickets"))
async def cmd_tickets(m: Message):
    if m.from_user.id != config.ADMIN_ID:
        return
    rows = await storage.open_tickets(15)
    if not rows:
        return await m.answer("No open tickets ✅")
    await m.answer("\n".join(f"#{r['id']} · {html.escape(r['kind'])} · user <code>{r['user_id']}</code> · pay #{r.get('payment_id') or '-'} · "
                             f"{str(r['created_at'])[:16]}" for r in rows) + "\n\n/reply &lt;id&gt; text")


@router.message(Command("reply"))
async def cmd_reply(m: Message, command: CommandObject, bot: Bot):
    if m.from_user.id != config.ADMIN_ID:
        return
    parts = (command.args or "").split(None, 1)
    if len(parts) != 2 or not parts[0].isdigit():
        return await m.answer("Usage: /reply &lt;ticket_id&gt; &lt;text&gt;")
    tk = await storage.get_ticket(int(parts[0]))
    if not tk:
        return await m.answer("Ticket not found.")
    u = await storage.get_user(tk["user_id"]) or {}
    lang = u.get("lang") or "en"
    try:
        await bot.send_message(tk["user_id"], t(lang, "support_reply", id=tk["id"]) + "\n\n" + html.escape(parts[1][:3000]))
    except Exception as e:
        return await m.answer(f"❌ Not delivered: {html.escape(str(e))[:200]}")
    await m.answer("✅ Sent.")
