import asyncio, html, logging, re
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")   # before config import: its warnings must be visible

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery
import catalog, config, flows, inbox, stats, storage, workers
from strings import t, detect_lang, classify_intent

log = logging.getLogger("main")
router = Router()
QUESTIONS = ["q1", "q2", "q3"][:config.WARMUP_QUESTIONS]      # configurable warm-up length (WARMUP_QUESTIONS=0..3)
PITCH_BY_INTENT = {"hot": "pitch_hot", "soft": "pitch_soft"}


def clean_ref(arg: str | None) -> str | None:
    s = re.sub(r"[^A-Za-z0-9_\-]", "", (arg or "").strip())[:64]
    return s or None


def warm_index(stage: str) -> int:
    """'warm_2' -> 2 (the question the user is currently answering), anything else -> 0."""
    m = re.fullmatch(r"warm_([1-3])", stage or "")
    return int(m.group(1)) if m else 0


async def _drop_kb(cb: CallbackQuery):
    try:
        await cb.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


async def _pitch(bot: Bot, uid: int, lang: str, anchor: str, key: str = "pitch", soft: bool = False, expired: bool = False):
    await flows.say(bot, uid, t(lang, key), flows.pitch_kb(lang, expired=expired, soft=soft), delay=1.5)
    await storage.schedule_followup(uid, 0, anchor)


async def _to_pitch(bot: Bot, u: dict, lang: str, anchor: str, intent: str = "neutral"):
    """warm-up finished (or skipped) -> pitched. The answers shape the pitch: hesitant leads get a softer text with
    the DM button first, eager leads a direct one."""
    uid = u["user_id"]
    await storage.update_user(uid, sales_stage="pitched")
    await storage.track(uid, "pitched", ref=u.get("ref"), intent=intent)
    await _pitch(bot, uid, lang, anchor, PITCH_BY_INTENT.get(intent, "pitch"), soft=(intent == "soft"))


# ---------------- funnel ----------------
@router.message(CommandStart())
async def on_start(m: Message, command: CommandObject, bot: Bot):
    uid = m.from_user.id
    lang0 = detect_lang(m.from_user.language_code)
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, lang0, clean_ref(command.args))
        u = await storage.release_expired_handoff(u)
        lang = u.get("lang") or lang0
        if storage.is_human_active(u):
            return
        await storage.cancel_pending_jobs(uid)
        await storage.track(uid, "start", ref=u.get("ref"))
        stage = u.get("sales_stage") or "new"
        anchor = f"s{m.message_id}"
        if u.get("is_paid"):
            return await flows.deliver_access(bot, uid, lang, again=True)
        k = warm_index(stage)
        if k and k <= len(QUESTIONS):                   # resume warm-up where they left off
            await flows.say(bot, uid, t(lang, QUESTIONS[k - 1]))
            await storage.schedule_followup(uid, 0, anchor)
        elif k:                                         # warm-up was shortened in config since: skip ahead
            await _to_pitch(bot, u, lang, anchor)
        elif stage in ("pitched", "expired", "dm_handoff"):
            await _pitch(bot, uid, lang, anchor, "pitch_again", expired=(stage == "expired"))
        else:                                           # new / opted_out -> age gate
            await flows.say(bot, uid, t(lang, "greet", name=html.escape(m.from_user.first_name or ""),
                                        persona=config.PERSONA_NAME), flows.age_kb(lang))


@router.callback_query(F.data.in_({"age:yes", "age:no"}))
async def on_age(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    await _drop_kb(cb)
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u):
            return
        lang = u.get("lang") or "en"
        if cb.data == "age:no":
            await storage.update_user(uid, sales_stage="opted_out")
            await storage.track(uid, "age_no")
            return await flows.say(bot, uid, t(lang, "underage"), delay=0.3)
        if u.get("sales_stage") not in ("new", "opted_out"):
            return                                      # double tap
        if not u.get("experiment_variant"):             # which warm-up length this lead saw (for later comparison)
            await storage.update_user(uid, experiment_variant=f"warmup{len(QUESTIONS)}")
        await storage.track(uid, "age_ok", ref=u.get("ref"))
        anchor = f"cb{cb.id}"
        if not QUESTIONS:
            return await _to_pitch(bot, u, lang, anchor)
        await storage.update_user(uid, sales_stage="warm_1")
        await flows.say(bot, uid, t(lang, QUESTIONS[0]))
        await storage.schedule_followup(uid, 0, anchor)


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(m: Message, bot: Bot):
    uid = m.from_user.id
    if not flows.allow_message(uid):                    # flood guard: silently drop, zero DB writes
        return
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, detect_lang(m.from_user.language_code))
        u = await storage.release_expired_handoff(u)
        lang = u.get("lang") or "en"
        n = await storage.bump_daily(u)
        if n > config.DAILY_LIMIT:                      # hard daily cap: not stored, not processed
            if n == config.DAILY_LIMIT + 1:
                await flows.say(bot, uid, t(lang, "rate_limited"), delay=0.3)
            return
        await storage.log_message(uid, "user", m.text)
        if storage.is_human_active(u):
            return
        stage = u.get("sales_stage") or "new"
        if stage in ("dm_handoff", "paid"):
            return
        await storage.cancel_pending_jobs(uid)
        await storage.update_user(uid, reminder_stage=0)
        anchor = f"m{m.message_id}"
        if stage in ("new", "opted_out"):
            return await flows.say(bot, uid, t(lang, "greet", name=html.escape(m.from_user.first_name or ""),
                                               persona=config.PERSONA_NAME), flows.age_kb(lang))
        k = warm_index(stage)
        if k:
            await storage.save_memory(uid, f"warmup_{k}", m.text)
            intent = "neutral"
            if k == 3:
                intent = classify_intent(lang, m.text)
                await storage.save_memory(uid, "intent", intent)
            if k < len(QUESTIONS):
                await storage.update_user(uid, sales_stage=f"warm_{k + 1}")
                await flows.say(bot, uid, t(lang, QUESTIONS[k]))
                await storage.schedule_followup(uid, 0, anchor)
            else:
                await _to_pitch(bot, u, lang, anchor, intent)
        else:                                           # pitched / expired
            await _pitch(bot, uid, lang, anchor, "pitch_again", expired=(stage == "expired"))


@router.message(Command("stop"))
async def on_stop(m: Message):
    uid = m.from_user.id
    u = await storage.get_user(uid)
    if not u:
        return
    await storage.cancel_pending_jobs(uid)
    if u.get("sales_stage") not in ("paid", "dm_handoff"):
        await storage.update_user(uid, sales_stage="opted_out")
    await m.answer(t(u.get("lang") or "en", "stopped"))


@router.message(Command("lang"))
async def on_lang(m: Message, command: CommandObject):
    code = (command.args or "").strip().lower()
    if code not in ("en", "de"):
        return await m.answer("/lang en | /lang de")
    await storage.update_user(m.from_user.id, lang=code, language_selected=True)
    await m.answer(t(code, "lang_set"))


@router.callback_query(F.data == "dm")
async def cb_dm(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    async with flows.lock(cb.from_user.id):
        u = await storage.get_user(cb.from_user.id)
        if u:
            await inbox.do_handoff(bot, u, u.get("lang") or "en")


# ---------------- payments (Telegram Stars) ----------------
@router.callback_query(F.data.regexp(r"^buy(:[a-z0-9_]{1,16})?$"))
async def cb_buy(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    u = await storage.get_user(uid) or {}
    lang = u.get("lang") or "en"
    key = cb.data.split(":", 1)[1] if ":" in cb.data else None      # bare "buy" = keyboards sent before the multi-plan update
    plan = catalog.find_plan(key) if key else catalog.get_plan()
    if not plan:
        log.warning("buy for unknown plan %r from %s", key, uid)
        return await bot.send_message(uid, t(lang, "pitch_again"), reply_markup=flows.pitch_kb(lang))
    desc = t(lang, "invoice_desc_days", days=plan.days) if plan.days else t(lang, "invoice_desc_life")
    await storage.track(uid, "invoice", ref=u.get("ref"), plan=plan.key)
    await bot.send_invoice(chat_id=uid, title=t(lang, "invoice_title"), description=desc,
                           payload=catalog.build_payload(plan, uid), currency="XTR",
                           prices=[LabeledPrice(label=t(lang, "invoice_title"), amount=plan.stars)])


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    """Last gate before Telegram takes the Stars: valid payload, known plan, XTR, amount == current plan price,
    and the invoice belongs to the payer."""
    err = None
    parsed = catalog.parse_payload(q.invoice_payload)
    plan = catalog.find_plan(parsed.key) if parsed else None
    if not parsed or q.currency != "XTR":
        err = "Invalid order, please try again."
    elif not plan:
        err = "This offer is no longer available."
    elif q.total_amount != plan.stars or (parsed.stars is not None and parsed.stars != q.total_amount):
        err = "The price has changed. Please open the offer again."
    elif parsed.uid is not None and parsed.uid != q.from_user.id:
        err = "Invalid order, please try again."
    if err:
        log.warning("pre_checkout rejected: user=%s payload=%r amount=%s %s -> %s",
                    q.from_user.id, q.invoice_payload, q.total_amount, q.currency, err)
    await q.answer(ok=err is None, error_message=err)


@router.message(F.successful_payment)
async def on_paid(m: Message, bot: Bot):
    sp, uid = m.successful_payment, m.from_user.id
    parsed = catalog.parse_payload(sp.invoice_payload)
    plan = catalog.find_plan(parsed.key) if parsed else None
    unknown_plan = plan is None
    if unknown_plan:                                    # money is already taken: never drop the payment
        plan = catalog.get_plan()
        log.error("paid with unknown plan payload %r, falling back to %s", sp.invoice_payload, plan.key)
    u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, detect_lang(m.from_user.language_code))
    lang = u.get("lang") or "en"
    ends_at = storage.compute_ends_at(u, plan.days)
    pay = await storage.record_payment(u, sp.telegram_payment_charge_id, sp.invoice_payload, sp.total_amount,
                                       sp.currency, plan.key, plan.days, ends_at)
    if pay is None:
        return                                          # duplicate delivery of the same payment
    commission = None
    try:
        await storage.grant_access(uid, sp.telegram_payment_charge_id, pay["id"], plan.key, ends_at)
        await storage.cancel_pending_jobs(uid)
        await storage.track(uid, "paid", amount=sp.total_amount, ref=u.get("ref"), plan=plan.key)
        await flows.deliver_access(bot, uid, lang)
    except Exception:
        log.exception("post-payment step failed for %s charge=%s", uid, sp.telegram_payment_charge_id)
        await bot.send_message(config.ADMIN_ID, f"❗ Post-payment error for <code>{uid}</code>, charge "
                                                f"<code>{html.escape(sp.telegram_payment_charge_id)}</code>. Check access manually.")
    if sp.currency == "XTR":
        try:
            commission = await storage.credit_partner(uid, u.get("ref"), pay["id"], sp.total_amount)
        except Exception:
            log.exception("credit_partner failed for payment %s", pay["id"])
    note = (f"💰 Paid: <code>{uid}</code> @{html.escape(m.from_user.username or '-')} | {sp.total_amount} {sp.currency} | "
            f"plan: {plan.key} | ref: {html.escape(str(u.get('ref') or '-'))}")
    if commission:
        note += f"\n🤝 Partner <b>{html.escape(commission['code'])}</b>: +{commission['commission_stars']} ⭐ ({commission['pct']:g}%)"
    if unknown_plan:
        note += f"\n⚠️ Unknown plan in payload <code>{html.escape(sp.invoice_payload)}</code>, granted default plan. Review manually."
    await bot.send_message(config.ADMIN_ID, note)


# ---------------- infra ----------------
async def health(_):
    return web.Response(text="ok")


async def main():
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    dp.include_routers(inbox.router, stats.router, router)
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
    worker = asyncio.create_task(workers.worker_loop(bot))
    try:
        await bot.delete_webhook(drop_pending_updates=False)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
