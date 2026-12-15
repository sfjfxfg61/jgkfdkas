"""Step 4: payment contour with in-memory fakes: classification, idempotent delivery, retries, refunds, reconcile, WAL."""
import asyncio, sys, tempfile, types, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _stubs  # noqa
import catalog, config, payments, storage, wal

_real_sleep = asyncio.sleep
asyncio.sleep = lambda *a, **k: _real_sleep(0)
Forbidden = payments.TelegramForbiddenError
INV = "a" * 32
VIKA = {"id": 1, "slug": "vika", "chatter_username": "chat_v", "names": {"en": "Vika"}, "bio": {"en": "x"}, "is_anchor": True}


class FakeBot:
    def __init__(self): self.sent, self.fail, self.refunds, self.refund_error, self.txs = [], None, [], None, []
    async def send_message(self, uid, text, reply_markup=None, **k):
        if self.fail: raise self.fail
        self.sent.append((uid, text, reply_markup))
    async def refund_star_payment(self, user_id, telegram_payment_charge_id):
        if self.refund_error: raise self.refund_error
        self.refunds.append((user_id, telegram_payment_charge_id))
    async def get_star_transactions(self, offset=0, limit=100):
        return types.SimpleNamespace(transactions=self.txs[offset:offset + limit])


def receipt(**kw):
    r = {"charge": "c1", "uid": 5, "payload": catalog.build_payload(INV), "amount": 100, "currency": "XTR", "recurring": False, "raw": None}
    r.update(kw); return r


class Base(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        config.ADMIN_ID, config.OPERATOR, config.UNLOCK_PRICE, config.BOOST_TIERS = 1, "", 100, ((250, 1), (500, 7), (1000, 30))
        self.log = []
        self.payment = {"id": 9, "user_id": 5, "status": "ok", "plan": "unlock", "amount": 100, "currency": "XTR", "telegram_charge_id": "c1",
                        "delivered_at": None, "admin_notified_at": None, "review_reason": None, "entitlement_until": None}
        self.invoice = {"user_id": 5, "stars": 100, "kind": "unlock", "profile_id": 1}
        self.claim, self.rpc_result, self.tickets = True, {"status": "ok", "payment_id": 9, "plan": "unlock"}, []
        s = storage
        async def noop(*a, **k): return None
        async def get_invoice(h): return self.invoice
        async def rpc(r, cls, days): self.log.append(("rpc", cls)); self.days = days; return self.rpc_result
        async def get_payment(pid): return self.payment
        async def claim(pid): return self.claim
        async def mark_delivered(pid): self.payment["delivered_at"] = "now"; self.log.append("delivered")
        async def mark_admin(pid): self.payment["admin_notified_at"] = "now"; self.log.append("admin_notified")
        async def ticket(uid, kind, pid=None, note=None): self.tickets.append(kind); return {"id": len(self.tickets)}
        async def get_user(uid): return {"user_id": uid, "lang": "en", "username": "ann", "ref": "pa"}
        async def unlock_pid(pid): return 1
        async def profile_any(pid): return VIKA
        async def ctx(uid): return {"lang": "en", "ref": "pa", "opener": "hi", "cards": 2, "boost_info": 0, "likes": 3, "messages": 1, "started": datetime.now(timezone.utc), "days": 1}
        async def commission(pid): return None
        async def active_boost(uid): return datetime.now(timezone.utc) + timedelta(days=7)
        for k, v in dict(get_invoice=get_invoice, process_payment_v2=rpc, get_payment=get_payment, claim_delivery=claim,
                         mark_delivered=mark_delivered, mark_admin_notified=mark_admin, create_ticket=ticket, get_user=get_user,
                         unlock_profile_id=unlock_pid, get_profile_any=profile_any, user_context=ctx, commission_for_payment=commission,
                         active_boost=active_boost, inbox_mark=noop, inbox_put=noop, cancel_pending_jobs=noop, track=noop,
                         set_blocked=noop, upsert_user=noop).items():
            setattr(s, k, v)
        s.is_duplicate_error = lambda e: False


class ClassifyTests(Base):
    async def test_boost_tiers(self):
        self.invoice = {"user_id": 5, "stars": 250, "kind": "boost", "profile_id": None}
        c = await payments._classify(receipt(amount=250))
        self.assertEqual((c["valid"], c["kind"]), (True, "boost"))
        await payments._fulfil_once(receipt(amount=250)); self.assertEqual(self.days, 1)          # the length comes from the tier with exactly this price
        self.invoice = {"user_id": 5, "stars": 1000, "kind": "boost", "profile_id": None}
        await payments._fulfil_once(receipt(amount=1000)); self.assertEqual(self.days, 30)
        self.invoice = {"user_id": 5, "stars": 500, "kind": "boost", "profile_id": None}
        await payments._fulfil_once(receipt(amount=500)); self.assertEqual(self.days, 7)
        self.invoice = {"user_id": 5, "stars": 999, "kind": "boost", "profile_id": None}           # tiers were changed after the invoice was issued
        c = await payments._classify(receipt(amount=999))
        self.assertEqual((c["valid"], c["reason"]), (False, "boost_tier_unknown"))
        self.assertEqual((catalog.boost_days(250), catalog.boost_days(500), catalog.boost_days(1000), catalog.boost_days(5)), (1, 7, 30, None))
        self.assertTrue(catalog.valid_stars("boost", 250)); self.assertFalse(catalog.valid_stars("boost", 100)); self.assertTrue(catalog.valid_stars("unlock", 100))

    async def test_v2_valid(self):
        c = await payments._classify(receipt())
        self.assertEqual((c["valid"], c["kind"], c["ref"], c["invoice"]), (True, "unlock", 1, INV))

    async def test_rejections(self):
        for kw, reason in ((dict(uid=6), "invoice_missing"), (dict(amount=99), "amount_mismatch"), (dict(currency="USD"), "currency"),
                           (dict(recurring=True), "recurring_not_supported"), (dict(payload="garbage"), "legacy_payload")):
            c = await payments._classify(receipt(**kw))
            self.assertEqual((c["valid"], c["reason"]), (False, reason), kw)

    async def test_unknown_invoice(self):
        self.invoice = None
        self.assertEqual((await payments._classify(receipt()))["reason"], "invoice_missing")

    async def test_legacy_payload_is_still_honoured(self):
        c = await payments._classify(receipt(payload="unlock:1:100:5"))
        self.assertEqual((c["valid"], c["kind"], c["ref"]), (True, "unlock", 1))
        self.assertFalse((await payments._classify(receipt(payload="unlock:1:100:6")))["valid"])      # someone else's invoice


class ProcessTests(Base):
    async def test_ok_payment_is_recorded_and_delivered_once(self):
        bot = FakeBot()
        self.assertTrue(await payments.process(bot, receipt()))
        self.assertEqual([x[0] for x in bot.sent], [5, 1])                  # user message, admin note
        self.assertIn("delivered", self.log); self.assertIn("admin_notified", self.log)
        n = len(bot.sent)
        await payments.process(bot, receipt())                              # Telegram re-delivers: flags make it a no-op
        self.assertEqual(len(bot.sent), n)

    async def test_duplicate_result_still_reaches_delivery(self):
        self.rpc_result = {"status": "duplicate", "payment_id": 9}
        bot = FakeBot()
        self.assertTrue(await payments.process(bot, receipt()))
        self.assertEqual(len(bot.sent), 2)                                  # first run crashed before delivery: repaired now

    async def test_db_outage_keeps_the_receipt_pending(self):
        async def boom(*a, **k): raise ConnectionError("down")
        storage.process_payment_v2 = boom
        marks = []
        async def mark(charge, status, err, attempts): marks.append((status, attempts))
        storage.inbox_mark = mark
        self.assertFalse(await payments.process(FakeBot(), receipt(), attempts_before=2))
        self.assertEqual(marks[-1], ("failed", 3))

    async def test_missing_user_row_is_created_then_the_payment_is_recorded(self):
        calls = []
        async def rpc(r, cls, days): calls.append(1); return {"status": "user_missing"} if len(calls) == 1 else self.rpc_result
        created = []
        async def upsert(*a, **k): created.append(a[0])
        storage.process_payment_v2, storage.upsert_user = rpc, upsert
        self.assertTrue(await payments.process(FakeBot(), receipt()))
        self.assertEqual((len(calls), created), (2, [5]))

    async def test_invalid_order_goes_to_review_with_ticket_and_refund_button(self):
        self.rpc_result = {"status": "review", "payment_id": 9}
        self.payment.update(status="review", review_reason="already_unlocked")
        bot = FakeBot()
        await payments.process(bot, receipt())
        user_text = bot.sent[0][1]; admin_text, admin_kb = bot.sent[1][1], bot.sent[1][2]
        self.assertIn("MANUAL REVIEW", admin_text); self.assertIn("auto_review", self.tickets)
        self.assertIn("adm:rf:9", [b.callback_data for r in admin_kb.inline_keyboard for b in r])
        self.assertNotIn("bot", user_text.lower().split())


class DeliveryTests(Base):
    async def test_somebody_else_holds_the_lease(self):
        self.claim = False
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        self.assertEqual(bot.sent, [])

    async def test_blocked_user_is_marked_unreachable_but_admin_still_learns(self):
        bot = FakeBot(); bot.fail = Forbidden("blocked")
        blocked = []
        async def set_blocked(uid, b): blocked.append((uid, b))
        storage.set_blocked = set_blocked
        await payments._tell_user(bot, 5, "en", self.payment)
        self.assertEqual(blocked, [(5, True)])
        bot.fail = None
        await payments.deliver_payment(bot, dict(self.payment))
        self.assertEqual(len(bot.sent), 2)

    async def test_transient_send_failure_is_retried_later(self):
        bot = FakeBot(); bot.fail = RuntimeError("network")
        await payments.deliver_payment(bot, self.payment)
        self.assertNotIn("delivered", self.log); self.assertNotIn("admin_notified", self.log)
        bot.fail = None
        await payments.deliver_payment(bot, self.payment)
        self.assertIn("delivered", self.log); self.assertIn("admin_notified", self.log)

    async def test_only_the_missing_half_is_sent(self):
        self.payment["delivered_at"] = "earlier"
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        self.assertEqual([x[0] for x in bot.sent], [1])

    async def test_refunded_payment_is_never_delivered(self):
        self.payment["status"] = "refunded"
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        self.assertEqual(bot.sent, [])

    async def test_missing_chat_link_does_not_promise_anything_and_opens_a_ticket(self):
        global VIKA
        async def profile_any(pid): return {**VIKA, "chatter_username": None}
        storage.get_profile_any = profile_any
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        self.assertIn("preparing your link", bot.sent[0][1]); self.assertIn("auto_nolink", self.tickets)
        self.assertIn("NO LINK", bot.sent[1][1])

    async def test_admin_note_carries_real_context_only(self):
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        note = bot.sent[1][1]
        for part in ("context", "intro pick: hi", "cards opened: 2", "ref pa", "likes: 3", "messages left: 1", "MAX PRIORITY"):
            self.assertIn(part, note)                                   # a paid DM is the top priority for the admin

    async def test_boost_message_and_note(self):
        self.payment.update(plan="boost", amount=1000, entitlement_until="2026-12-08T00:00:00+00:00")
        bot = FakeBot(); await payments.deliver_payment(bot, self.payment)
        self.assertIn("Boost is active until 08.12.2026", bot.sent[0][1]); self.assertIn("BOOST", bot.sent[1][1])


class RefundTests(Base):
    async def test_happy_path_and_idempotence(self):
        db = []
        async def refund_db(pid, note): db.append(pid); return {"status": "ok", "was": "ok"}
        storage.refund_db = refund_db
        bot = FakeBot(); text = await payments.refund(bot, 9, "admin 1")
        self.assertEqual(bot.refunds, [(5, "c1")]); self.assertIn("refunded", text); self.assertEqual(db, [9])

    async def test_already_refunded_at_telegram_still_updates_the_db(self):
        db = []
        async def refund_db(pid, note): db.append(pid); return {"status": "ok", "was": "review"}
        storage.refund_db = refund_db
        bot = FakeBot(); bot.refund_error = RuntimeError("Bad Request: CHARGE_ALREADY_REFUNDED")
        await payments.refund(bot, 9, "x"); self.assertEqual(db, [9])

    async def test_telegram_refusal_leaves_the_db_alone(self):
        db = []
        async def refund_db(pid, note): db.append(pid); return {}
        storage.refund_db = refund_db
        bot = FakeBot(); bot.refund_error = RuntimeError("Bad Request: CHARGE_NOT_FOUND")
        text = await payments.refund(bot, 9, "x")
        self.assertEqual(db, []); self.assertIn("refused", text)

    async def test_db_failure_after_telegram_refund_says_it_is_safe_to_repeat(self):
        async def refund_db(pid, note): raise ConnectionError("down")
        storage.refund_db = refund_db
        text = await payments.refund(FakeBot(), 9, "x")
        self.assertIn("safe to repeat", text)

    async def test_unknown_and_already_refunded(self):
        self.payment["status"] = "refunded"
        self.assertIn("already refunded", await payments.refund(FakeBot(), 9, "x"))
        async def none(pid): return None
        storage.get_payment = none
        self.assertIn("not found", await payments.refund(FakeBot(), 9, "x"))


class ReconcileTests(Base):
    def tx(self, tid, hours_ago=1, payload="v2:" + "b" * 32, user=True, refund=False):
        src = types.SimpleNamespace(type="user", user=types.SimpleNamespace(id=5, username="ann", first_name="Ann"), invoice_payload=payload) if user else None
        return types.SimpleNamespace(id=tid, amount=100, date=datetime.now(timezone.utc) - timedelta(hours=hours_ago), source=None if refund else src)

    async def test_only_missing_recent_incoming_payments_are_recovered(self):
        config.RECONCILE_LOOKBACK_HOURS = 48
        bot = FakeBot(); bot.txs = [self.tx("known"), self.tx("missing"), self.tx("refund", refund=True), self.tx("old", hours_ago=100), self.tx("nopayload", payload=None)]
        async def known(ids): return {"known"}
        puts, processed = [], []
        async def put(r, source="handler"): puts.append((r["charge"], source))
        async def process(b, r, **k): processed.append(r["charge"]); return True
        storage.known_charges, storage.inbox_put, payments.process = known, put, process
        await payments.reconcile(bot)
        self.assertEqual(puts, [("missing", "reconcile")]); self.assertEqual(processed, ["missing"])
        self.assertTrue(any("Reconcile recovered" in s[1] for s in bot.sent))

    async def test_missing_method_is_a_warning_not_a_crash(self):
        bot = types.SimpleNamespace()
        await payments.reconcile(bot)                                      # no get_star_transactions: returns quietly


class WalAndRetryTests(Base):
    async def test_receive_falls_back_to_the_wal_when_the_db_is_down(self):
        async def boom(*a, **k): raise ConnectionError("down")
        storage.inbox_put = boom
        with tempfile.TemporaryDirectory() as d:
            wal.default_path = lambda: Path(d) / "w.jsonl"
            self.assertFalse(await payments.receive(receipt()))
            recs, toks = wal.take(); wal.done(toks, [])
            self.assertEqual([r["charge"] for r in recs], ["c1"])

    async def test_retry_pending_reingests_wal_and_processes_rows_and_gives_up_loudly(self):
        with tempfile.TemporaryDirectory() as d:
            wal.default_path = lambda: Path(d) / "w.jsonl"
            wal.append(receipt(charge="from_wal"))
            puts = []
            async def put(r, source="handler"): puts.append((r["charge"], source))
            async def pending(**k): return [{"telegram_charge_id": "p1", "user_id": 5, "payload": "x", "amount": 100, "currency": "XTR", "attempts": 9},
                                            {"telegram_charge_id": "p2", "user_id": 5, "payload": "x", "amount": 100, "currency": "XTR", "attempts": 1}]
            seen = []
            async def process(b, r, attempts_before=0, inline_retries=1): seen.append((r["charge"], attempts_before)); return False
            storage.inbox_put, storage.inbox_pending, payments.process = put, pending, process
            bot = FakeBot(); await payments.retry_pending(bot)
            self.assertEqual(puts, [("from_wal", "wal")]); self.assertEqual(seen, [("p1", 9), ("p2", 1)])
            self.assertEqual(sum("Gave up" in s[1] for s in bot.sent), 1)    # only the row that used up its attempts

    async def test_unrecorded_payment_alert_has_everything_needed_to_book_it_by_hand(self):
        bot = FakeBot(); await payments.alert_unrecorded(bot, receipt(), stored=False)
        text = bot.sent[0][1]
        for part in ("c1", "100 XTR", "NOT recorded", "local file"):
            self.assertIn(part, text)


if __name__ == "__main__":
    unittest.main()
