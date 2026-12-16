import asyncio, html, logging, re, time
from datetime import timedelta
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")   # before config import: its warnings must be visible

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramForbiddenError
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import BotCommand, CallbackQuery, ChatMemberUpdated, ErrorEvent, LabeledPrice, Message, PreCheckoutQuery
import adminpanel, catalog, config, flows, gate, guard, inbox, matching, mirror, payments, stats, storage, support, workers
from flows import esc, pname
from strings import t, detect_lang, UI_LANGS, OPENERS

log = logging.getLogger("main")
router = Router()
GATE = flows.AGE_PENDING                      # users who still have to confirm 18+ ("opted_out" = legacy value)


def _closed(u: dict) -> bool:
    """The funnel is closed for this user: 18+ not confirmed yet, or the entry gate (subscribe + check) not passed yet."""
    return (u.get("sales_stage") or "new") in GATE or flows.needs_gate(u)


def clean_ref(arg: str | None) -> str | None:
    s = re.sub(r"[^A-Za-z0-9_\-]", "", (arg or "").strip())[:64]
    return s or None


async def _drop(cb: CallbackQuery):
    """Remove the tapped card (so the chat stays clean); if Telegram refuses (message too old), just drop its keyboard."""
    try:
        await cb.message.delete()
    except Exception:
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass


async def _show(bot: Bot, u: dict, lang: str, p: dict, anchor: str) -> bool:
    return await flows.show(bot, u, lang, p, anchor)


async def _home(bot: Bot, u: dict, lang: str, anchor: str):
    """Main screen. A brand-new user first passes the entry gate, then gets the feed; the anchor's like arrives later as the
    'new crush' message (a worker job), so until it has been sent /start only shows a waiting line. After that: the anchor profile."""
    uid = u["user_id"]
    if flows.needs_gate(u):
        return await gate.show_gate(bot, u, lang)
    if await storage.crush_pending(uid):
        return await flows.say(bot, uid, t(lang, "feed_wait"), delay=0.3)
    if not await storage.event_hits(uid, "viewed"):               # never saw the feed (gate switched off / not applicable): same entrance
        return await gate.open_feed(bot, u, lang, anchor)
    p = await storage.anchor_profile()
    if not p:
        log.error("no active profiles in the database: run migrations/001_vika_unlock_boost.sql")
        return await bot.send_message(uid, t(lang, "err_busy"))
    await storage.track(uid, "viewed", ref=u.get("ref"))
    if config.OPENER_ENABLED and not u.get("opener") and not await storage.has_unlock(uid, p["id"]):
        if await flows.send_intro(bot, uid, lang, p):
            await flows.touch(uid, u, anchor)
        return
    await _show(bot, u, lang, p, anchor)


async def _gate(bot: Bot, u: dict, lang: str, first_name: str | None):
    """18+ question. It is asked again every time until the user confirms: no door is ever closed for good."""
    await flows.say(bot, u["user_id"], t(lang, "greet", name=esc(first_name)), flows.age_kb(lang))


# ---------------- funnel ----------------
@router.message(CommandStart())
async def on_start(m: Message, command: CommandObject, bot: Bot):
    uid = m.from_user.id
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name,
                                      detect_lang(m.from_user.language_code), clean_ref(command.args))
        if storage.is_human_active(u) and uid != config.ADMIN_ID:        # a paused user gets no bot answers (the admin chats by hand); the admin never locks himself out
            return
        lang = u.get("lang") or "en"
        try:
            await storage.track(uid, "start", ref=u.get("ref"))
        except Exception:
            log.exception("track(start) failed: the answer goes out anyway")      # bookkeeping must never decide whether /start is answered
        if (u.get("sales_stage") or "new") in GATE:
            return await _gate(bot, u, lang, m.from_user.first_name)
        if not u.get("marketing_opt_out_at"):
            try:
                await storage.schedule_promo(uid, u.get("stories_promo_at"))     # idempotent: keeps the periodic promo chain alive
            except Exception:
                log.exception("schedule_promo failed: the answer goes out anyway")
        await _home(bot, u, lang, f"s{m.message_id}")


@router.callback_query(F.data.in_({"age:yes", "age:no"}))
async def on_age(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    await _drop(cb)
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u):
            return
        lang = u.get("lang") or "en"
        stage = u.get("sales_stage") or "new"
        if stage not in GATE:
            return                                      # double tap / an old gate message: never downgrade a verified user
        if cb.data == "age:no":                         # warn and ask again, as often as needed (no state change, nothing is locked)
            await storage.track(uid, "age_no")
            return await flows.say(bot, uid, t(lang, "underage"), flows.age_kb(lang), delay=0.3)
        fields = {"sales_stage": "browsing"}
        if not u.get("age_confirmed_at"):
            fields["age_confirmed_at"] = storage.iso(storage.now())
        await storage.update_user(uid, **fields)
        u.update(fields)
        await storage.track(uid, "age_ok", ref=u.get("ref"))
        if not u.get("marketing_opt_out_at"):
            await storage.schedule_promo(uid, u.get("stories_promo_at"))     # periodic stories-channel promo
        await _home(bot, u, lang, f"cb{cb.id}")


@router.callback_query(F.data == "home")
async def cb_home(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or (u.get("sales_stage") or "new") in GATE:
            return
        await _drop(cb)
        await _home(bot, u, u.get("lang") or "en", f"cb{cb.id}")


@router.callback_query(F.data.regexp(r"^pn:\d+$"))
async def cb_next(cb: CallbackQuery, bot: Bot):
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or _closed(u):
            return await cb.answer()
        lang = u.get("lang") or "en"
        profs = await flows.browsable()
        if not profs:
            return await cb.answer()
        if len(profs) < 2:                                # nothing else to show yet: say so instead of repeating the same card
            return await cb.answer(t(lang, "no_more"))
        await cb.answer()
        cur = int(cb.data[3:])
        idx = next((i for i, p in enumerate(profs) if p["id"] == cur), -1)
        nxt = profs[(idx + 1) % len(profs)]            # cycles through all active profiles
        await _drop(cb)
        if await _show(bot, u, lang, nxt, f"cb{cb.id}"):
            # the boost offer comes as its own message after every BOOST_PROMO_EVERY-th profile, never inside a profile
            if await storage.event_hits(uid, "card") % config.BOOST_PROMO_EVERY == 0 and not await storage.active_boost(uid):
                await flows.send_boost_offer(bot, uid, lang)


@router.callback_query(F.data.regexp(r"^op:(hi|ask|smile|flirt|skip)$"))
async def cb_opener(cb: CallbackQuery, bot: Bot):
    """The one-tap micro-engagement. The pick is stored as a tag (`users.opener`) and reported to the admin after a payment."""
    await cb.answer()
    uid = cb.from_user.id
    key = cb.data[3:]
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or _closed(u):
            return
        await _drop(cb)
        if not u.get("opener"):                         # the first answer counts, a double tap changes nothing
            await storage.update_user(uid, opener=key)
            u["opener"] = key
            await storage.track(uid, "opener", pick=key)
        p = await storage.anchor_profile()
        if p:
            await _show(bot, u, u.get("lang") or "en", p, f"cb{cb.id}")


@router.callback_query(F.data == "info:boost")
async def cb_boost_info(cb: CallbackQuery, bot: Bot):
    """What the boost is, before any invoice: priority for the chosen period (tiers), one boost at a time."""
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or storage.is_human_active(u) or _closed(u):
            return
        lang = u.get("lang") or "en"
        await _drop(cb)
        await storage.track(uid, "boost_info", ref=u.get("ref"))
        ends = await storage.active_boost(uid)
        if ends:
            return await flows.say(bot, uid, t(lang, "boost_active", date=flows.date_str(ends)), flows.home_kb(lang, await storage.anchor_profile()), delay=0.3)
        await flows.send_boost_offer(bot, uid, lang)


@router.callback_query(F.data == "x:close")
async def cb_close(cb: CallbackQuery):
    await cb.answer()
    await _drop(cb)


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery):
    await cb.answer()


async def _opt_out(uid: int, u: dict):
    await storage.cancel_pending_jobs(uid)
    stamp = storage.iso(storage.now())
    await storage.update_user(uid, marketing_opt_out_at=u.get("marketing_opt_out_at") or stamp,
                              stories_promo_at=u.get("stories_promo_at") or stamp)


@router.callback_query(F.data == "stop:me")
async def cb_stop(cb: CallbackQuery, bot: Bot):
    """Inline opt-out under every reminder (no /commands needed in the text)."""
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u:
            return
        await _opt_out(uid, u)
        try:
            await cb.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
        await bot.send_message(uid, t(u.get("lang") or "en", "stopped"))


@router.message(F.text & ~F.text.startswith("/"))
async def on_text(m: Message, bot: Bot):
    """A text is a message for the profile the user chose with "Leave a message" (it is passed on to the admin; the bot
    keeps no chat history). Without that choice the user is shown where to leave one."""
    uid = m.from_user.id
    if not flows.allow_message(uid):                    # flood guard: silently drop, zero DB writes
        return
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, m.from_user.username, m.from_user.first_name, detect_lang(m.from_user.language_code))
        lang = u.get("lang") or "en"
        n = await storage.bump_daily(uid)
        if n > config.DAILY_LIMIT:                      # hard daily cap: not processed
            if n == config.DAILY_LIMIT + 1:
                await flows.say(bot, uid, t(lang, "rate_limited"), delay=0.3)
            return
        if storage.is_human_active(u):
            return
        stage = u.get("sales_stage") or "new"
        if stage in GATE:
            return await _gate(bot, u, lang, m.from_user.first_name)
        if flows.needs_gate(u):
            return await gate.show_gate(bot, u, lang)
        pid = matching.compose_target(uid)
        if pid:
            return await matching.deliver_message(bot, u, pid, m.text, m.message_id)
        if stage == "chatting":                         # DM is handled by the profile's own account: point the way
            last = await storage.last_unlock_profile(uid)
            p = await storage.get_profile_any(last) if last else None
            if p:
                L = flows.screen_lang(p, lang)
                return await flows.say(bot, uid, t(L, "chat_open_hint", name=esc(pname(p, L))), flows.open_chat_kb(lang, p))
        # any other text is also a message for the team: it goes to the admin as a message for the profile of the user's last match
        # (else the anchor), so every written line can be answered from the admin chat (reply to the card)
        target = await storage.last_match_profile(uid) or await storage.anchor_profile()
        if target:
            return await matching.deliver_message(bot, u, target["id"], m.text, m.message_id)
        await flows.say(bot, uid, t(lang, "msg_need_profile"), flows.home_kb(lang, None), delay=0.3)


@router.message(Command("stop"))
async def on_stop(m: Message):
    """Stops proactive messages (reminders, promo) for good. Does NOT touch the 18+ state."""
    uid = m.from_user.id
    u = await storage.get_user(uid)
    if not u:
        return
    await _opt_out(uid, u)
    await m.answer(t(u.get("lang") or "en", "stopped"))


@router.message(Command("terms"))
async def on_terms(m: Message):
    """Terms of the purchase (Telegram asks payment bots to answer /terms). Text lives in strings.py."""
    u = await storage.get_user(m.from_user.id)
    lang = (u or {}).get("lang") or detect_lang(m.from_user.language_code)
    await m.answer(t(lang, "terms", price=config.UNLOCK_PRICE))


@router.message(Command("help"))
async def on_help(m: Message):
    """Short pointer to the command menu. Not listed in the menu itself; never printed on funnel screens."""
    u = await storage.get_user(m.from_user.id)
    lang = (u or {}).get("lang") or detect_lang(m.from_user.language_code)
    await m.answer(t(lang, "help"))


@router.message(Command("lang"))
async def on_lang(m: Message, command: CommandObject):
    u = await storage.get_user(m.from_user.id)
    lang = (u or {}).get("lang") or detect_lang(m.from_user.language_code)
    await m.answer(t(lang, "lang_pick"), reply_markup=flows.lang_kb())


@router.callback_query(F.data.regexp(r"^lang:[a-z]{2}$"))
async def cb_lang(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    code = cb.data[5:]
    uid = cb.from_user.id
    if code not in UI_LANGS:
        return
    async with flows.lock(uid):
        u = await storage.upsert_user(uid, cb.from_user.username, cb.from_user.first_name, detect_lang(cb.from_user.language_code))
        await storage.set_lang(uid, code)
        await _drop(cb)
        if storage.is_human_active(u):
            return await bot.send_message(uid, t(code, "lang_set"))
        if (u.get("sales_stage") or "new") in GATE:
            return await _gate(bot, u, code, cb.from_user.first_name)      # the gate is shown again, in the new language
        await bot.send_message(uid, t(code, "lang_set"))
        await _home(bot, {**u, "lang": code}, code, f"cb{cb.id}")


# ---------------- payments (Telegram Stars) ----------------
@router.callback_query(F.data.regexp(r"^buy:(unlock:\d+|boost:\d+)$"))
async def cb_buy(cb: CallbackQuery, bot: Bot):
    await cb.answer()
    uid = cb.from_user.id
    async with flows.lock(uid):
        u = await storage.get_user(uid)
        if not u or _closed(u):
            return
        lang = u.get("lang") or "en"
        parts = cb.data.split(":")
        if parts[1] == "boost":                          # the tier is chosen by its length; the price comes from BOOST_TIERS only
            return await payments.send_boost_invoice(bot, uid, lang, int(parts[2]), u.get("ref"))
        p = await storage.get_profile(int(parts[2]))
        if not p or not flows.is_browsable(p):
            return await bot.send_message(uid, t(lang, "err_unavailable"))
        L = flows.screen_lang(p, lang)                   # one language for the whole screen
        if await storage.has_unlock(uid, p["id"]):
            return await bot.send_message(uid, t(L, "already_unlocked", name=esc(pname(p, L))), reply_markup=flows.open_chat_kb(lang, p))
        like = await storage.get_like(uid, p["id"])
        if not config.UNLOCK_ENABLED or not (like and like["status"] == "approved"):      # the per-profile DM is retired (UNLOCK_ENABLED=false); only an approved match could buy it
            return await bot.send_message(uid, t(lang, "err_unavailable"))
        if await storage.count_invoices(uid, storage.now() - timedelta(hours=1)) >= config.INVOICES_PER_HOUR:
            return await bot.send_message(uid, t(lang, "err_rate"))
        name = pname(p, L)                               # invoice text is plain (no HTML)
        title, desc = t(L, "invoice_unlock_title", name=name), t(L, "invoice_unlock_desc", name=name)
        inv = await storage.create_invoice(uid, "unlock", p["id"], config.UNLOCK_PRICE)      # what was offered is now recorded server-side
        await storage.track(uid, "invoice", ref=u.get("ref"), plan="unlock")
        await bot.send_invoice(chat_id=uid, title=title[:32], description=desc[:255], payload=catalog.build_payload(inv),
                               currency="XTR", prices=[LabeledPrice(label=title[:32], amount=config.UNLOCK_PRICE)])


_CHECKOUT_ERR = {"invalid": "err_invalid", "price": "err_price", "expired": "err_unavailable",
                 "unavailable": "err_unavailable", "already": "err_already", "busy": "err_busy"}


async def _validate_legacy(q: PreCheckoutQuery) -> str | None:
    """Invoices issued before Step 2 (payload kind:ref:stars:uid) that are still open in someone's chat."""
    parsed = catalog.parse_legacy_payload(q.invoice_payload)
    if not parsed or q.currency != "XTR" or parsed.uid != q.from_user.id:
        return "err_invalid"
    if not catalog.valid_stars(parsed.kind, q.total_amount) or parsed.stars != q.total_amount:
        return "err_price"
    uid = q.from_user.id
    if parsed.kind == "unlock":
        if not await storage.get_profile(parsed.ref):
            return "err_unavailable"
        if await storage.has_unlock(uid, parsed.ref):
            return "err_already"
    elif await storage.active_boost(uid):
        return "err_already"
    return None


@router.pre_checkout_query()
async def pre_checkout(q: PreCheckoutQuery):
    """Last gate before Telegram takes the Stars (hard 10 s deadline): ONE database round trip for v2 invoices."""
    lang, key = detect_lang(q.from_user.language_code), None
    try:
        inv = catalog.parse_invoice_payload(q.invoice_payload)
        if inv:
            res = await storage.reserve_checkout(inv, q.from_user.id, q.total_amount, q.currency, config.INVOICE_TTL_HOURS)
            st = res.get("status")
            lang = res.get("lang") or lang
            key = None if st == "ok" else _CHECKOUT_ERR.get(st, "err_busy")
        else:
            u = await storage.get_user(q.from_user.id)
            lang = (u or {}).get("lang") or lang
            key = await _validate_legacy(q)
    except Exception:
        log.exception("pre_checkout failed for %s", q.from_user.id)
        key = "err_busy"
    if key:
        log.warning("pre_checkout rejected: user=%s payload=%r amount=%s %s -> %s",
                    q.from_user.id, q.invoice_payload, q.total_amount, q.currency, key)
    try:
        await q.answer(ok=key is None, error_message=t(lang, key) if key else None)
    except Exception:
        log.exception("pre_checkout answer failed (deadline?) user=%s", q.from_user.id)


@router.message(F.successful_payment)
async def on_paid(m: Message, bot: Bot):
    """Money is already taken: the receipt is made durable BEFORE anything else, and nothing below may raise."""
    r = payments.receipt_from(m.successful_payment, m.from_user)
    stored = await payments.receive(r)
    try:
        ok = await payments.process(bot, r)
    except Exception:
        log.exception("payment processing crashed charge=%s", r["charge"])
        ok = False
    if not ok:
        await payments.alert_unrecorded(bot, r, stored)
        try:
            await m.answer(t(detect_lang(m.from_user.language_code), "pay_review"))
        except Exception:
            log.exception("pay_review message failed")


# ---------------- last line of defence: no handler error may end in silence ----------------
_err_seen: dict[tuple, float] = {}


@router.errors()
async def on_error(event: ErrorEvent, bot: Bot):
    """Any exception in a handler: log it, give the user a short "try again" (never silence), and tell the admin once a minute per kind."""
    exc = event.exception
    log.error("handler failed: %r", exc, exc_info=exc)
    if isinstance(exc, (TelegramForbiddenError,)):
        return True
    upd = event.update
    cb = getattr(upd, "callback_query", None)
    msg = getattr(upd, "message", None)
    who = (getattr(cb, "from_user", None) or getattr(msg, "from_user", None))
    if who is not None and who.id != config.ADMIN_ID:
        try:
            u = await storage.get_user(who.id)
        except Exception:
            u = None
        try:
            if cb is not None:
                await cb.answer()
            await bot.send_message(who.id, t((u or {}).get("lang") or detect_lang(getattr(who, "language_code", None)), "err_busy"))
        except Exception:
            log.exception("could not tell the user about the error")
    key = (type(exc).__name__, str(exc)[:80])
    now = time.monotonic()
    if now - _err_seen.get(key, -3600) > 60:
        _err_seen[key] = now
        await payments.alert_admin(bot, f"⚠️ <b>Handler error</b> (user <code>{getattr(who, 'id', '?')}</code>): <code>{html.escape(type(exc).__name__)}</code>\n"
                                        f"<code>{html.escape(str(exc)[:600])}</code>\nFull traceback: Render logs.")
    return True


# ---------------- audience bookkeeping ----------------
@router.my_chat_member(F.chat.type == "private")
async def on_my_chat_member(ev: ChatMemberUpdated):
    """Telegram tells us immediately when a user blocks / unblocks the bot (instead of discovering it on a failed send)."""
    status = ev.new_chat_member.status
    if status in ("kicked", "left"):
        await storage.set_blocked(ev.from_user.id, True)
    elif status == "member":
        await storage.set_blocked(ev.from_user.id, False)


# ---------------- infra ----------------
async def health(_):
    return web.Response(text="ok")


async def _check_capabilities(bot: Bot):
    """Refunds and the Stars-ledger reconcile need a recent aiogram. Find out at start-up, not at the first refund."""
    missing = [n for n in ("refund_star_payment", "get_star_transactions") if not hasattr(bot, n)]
    if missing:
        log.warning("aiogram lacks %s: refunds / reconcile will not work", missing)
        await payments.alert_admin(bot, f"⚠️ This aiogram version lacks {', '.join(missing)}: refunds and the Stars-ledger "
                                        f"reconcile are unavailable. Upgrade aiogram before going live.")


async def _set_commands(bot: Bot):
    names = ("start", "lang", "paysupport", "terms")      # /stop and /help still work; the opt-out lives as a button under reminders
    try:
        await bot.set_my_commands([BotCommand(command=c, description=t("en", f"cmd_{c}")) for c in names])
        for code in UI_LANGS:
            await bot.set_my_commands([BotCommand(command=c, description=t(code, f"cmd_{c}")) for c in names], language_code=code)
    except Exception:
        log.exception("set_my_commands failed")


async def main():
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = Dispatcher()
    g = guard.Guard()
    dp.message.outer_middleware(g)                      # pre_checkout and my_chat_member are deliberately NOT throttled
    dp.callback_query.outer_middleware(g)
    dp.message.outer_middleware(mirror.Mirror())        # AFTER the throttle: every message that gets through also reaches the admin
    dp.include_routers(inbox.router, stats.router, support.router, adminpanel.router, gate.router, matching.router, router)
    app = web.Application()
    app.router.add_get("/", health)
    app.router.add_get("/health", health)
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", config.PORT).start()
    worker = asyncio.create_task(workers.worker_loop(bot))
    try:
        try:
            await storage.load_banned()
        except Exception:
            log.exception("could not load the list of banned users")
        await bot.delete_webhook(drop_pending_updates=False)
        await _set_commands(bot)
        await _check_capabilities(bot)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        worker.cancel()
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
