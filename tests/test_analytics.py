"""Step 4: every admin number has a test. Pure functions only (analytics.py): money, funnel, invoices, partners, audience."""
import sys, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analytics as an

NOW = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)
P = lambda s: datetime.fromisoformat(s)


def pay(i, uid, amount, plan="unlock", status="ok", cur="XTR"):
    return {"id": i, "user_id": uid, "amount": amount, "plan": plan, "status": status, "currency": cur}


def com(pid, uid, stars, partner=1, gross=None, voided=None):
    return {"payment_id": pid, "partner_id": partner, "user_id": uid, "commission_stars": stars, "gross_stars": gross or stars * 3, "voided_at": voided}


class RevenueTests(unittest.TestCase):
    def setUp(self):
        self.pays = [pay(1, 10, 100), pay(2, 11, 1000, "boost"), pay(3, 12, 100, status="refunded"),
                     pay(4, 13, 100, status="review"), pay(5, 10, 100), pay(6, 14, 100, cur="USD")]
        self.comm = [com(1, 10, 30), com(2, 11, 300), com(3, 12, 30), com(4, 13, 30), com(5, 10, 30, voided="2026-12-01")]

    def test_definitions(self):
        r = an.revenue(self.pays, self.comm)
        self.assertEqual((r["valid"], r["refunded"], r["on_hold"], r["gross"]), (1200, 100, 100, 1400))
        self.assertEqual(r["gross"], r["valid"] + r["refunded"] + r["on_hold"])
        self.assertEqual(r["commission"], 330)               # refunded, on-hold and voided commissions are NOT counted
        self.assertEqual(r["net"], 870)
        self.assertEqual((r["n_ok"], r["n_refunded"], r["n_hold"], r["payers"]), (3, 1, 1, 2))
        self.assertEqual(r["avg_check"], "400")

    def test_non_xtr_ignored_and_empty_safe(self):
        r = an.revenue([pay(1, 1, 5, cur="USD")], [])
        self.assertEqual((r["gross"], r["valid"], r["avg_check"]), (0, 0, "–"))

    def test_legacy_rows_without_status_count_as_ok(self):
        r = an.revenue([{"id": 1, "user_id": 1, "amount": 50, "plan": "plus", "currency": "XTR"}], [])
        self.assertEqual(r["valid"], 50)

    def test_commission_of_a_payment_that_is_no_longer_ok_is_dropped_even_if_not_voided(self):
        r = an.revenue([pay(1, 1, 100, status="refunded")], [com(1, 1, 30)])
        self.assertEqual(r["commission"], 0)

    def test_by_product(self):
        b = an.by_product(self.pays)
        self.assertEqual(b["unlock"], {"ok": 2, "valid": 200, "refunded": 1, "refunded_stars": 100, "hold": 1})
        self.assertEqual(b["boost"]["valid"], 1000)


class FunnelTests(unittest.TestCase):
    def test_funnel_counts_only_the_cohort(self):
        users = [{"user_id": i, "opener": o} for i, o in ((1, "hi"), (2, "skip"), (3, None), (4, "flirt"))]
        reached = {"start": {1, 2, 3, 4, 99}, "age_ok": {1, 2, 4}, "viewed": {1, 2, 4}, "invoice": {1, 4}, "age_no": {3}}
        f = an.funnel(users, reached, [pay(1, 1, 100), pay(2, 99, 100), pay(3, 4, 100, status="refunded")])
        self.assertEqual((f["users"], f["started"], f["age_ok"], f["age_no"], f["viewed"], f["invoice"], f["paid"]), (4, 4, 3, 1, 3, 2, 1))
        self.assertEqual((f["picked"], f["skipped"]), (2, 1))

    def test_opener_effect(self):
        users = [{"user_id": 1, "opener": "hi"}, {"user_id": 2, "opener": "hi"}, {"user_id": 3, "opener": "skip"}, {"user_id": 4, "opener": None}]
        rows = {r["opener"]: r for r in an.by_opener(users, [pay(1, 1, 100), pay(2, 3, 100), pay(3, 3, 1000, "boost")])}
        self.assertEqual((rows["hi"]["n"], rows["hi"]["payers"], rows["hi"]["rev"]), (2, 1, 100))
        self.assertEqual((rows["skip"]["payers"], rows["skip"]["rev"]), (1, 1100))
        self.assertEqual(rows[None]["n"], 1)
        self.assertNotIn("ask", rows)                         # empty groups are not listed

    def test_by_lang_sorted_by_revenue(self):
        users = [{"user_id": 1, "lang": "ru"}, {"user_id": 2, "lang": "de"}, {"user_id": 3, "lang": "de"}]
        rows = an.by_lang(users, [pay(1, 2, 100), pay(2, 1, 100, status="review")])
        self.assertEqual([r["lang"] for r in rows], ["de", "ru"])
        self.assertEqual((rows[0]["n"], rows[0]["payers"], rows[0]["rev"]), (2, 1, 100))
        self.assertEqual(rows[1]["rev"], 0)                   # review money is not revenue


class InvoiceTests(unittest.TestCase):
    def test_unpaid_share(self):
        mk = lambda i, kind, status, hours_ago: {"id": i, "kind": kind, "status": status, "created_at": (NOW - timedelta(hours=hours_ago)).isoformat()}
        inv = [mk(1, "unlock", "paid", 50), mk(2, "unlock", "open", 60), mk(3, "unlock", "checkout", 2), mk(4, "boost", "open", 30),
               mk(5, "boost", "paid", 1), mk(6, "unlock", "rejected", 99)]
        s = an.invoices_summary(inv, 24, NOW, P)
        self.assertEqual({k: s["all"][k] for k in ("created", "paid", "pending", "lapsed")}, {"created": 5, "paid": 2, "pending": 1, "lapsed": 2})
        self.assertEqual(s["all"]["unpaid_share"], "60%")
        self.assertEqual(s["all"]["settled_unpaid_share"], "50%")   # 2 lapsed vs 2 paid; the payable one is not a "no" yet
        self.assertEqual(s["unlock"]["created"], 3); self.assertEqual(s["boost"]["paid"], 1)

    def test_no_invoices(self):
        s = an.invoices_summary([], 24, NOW, P)
        self.assertEqual((s["all"]["unpaid_share"], s["all"]["settled_unpaid_share"]), ("–", "–"))


class SourceAndProfileTests(unittest.TestCase):
    def test_by_ref_net_of_valid_commission(self):
        users = [{"user_id": 1, "ref": "pa"}, {"user_id": 2, "ref": "pa"}, {"user_id": 3, "ref": None}]
        reached = {"age_ok": {1, 2, 3}, "viewed": {1, 2}, "invoice": {1}}
        pays = [pay(1, 1, 100), pay(2, 2, 100, status="refunded"), pay(3, 3, 100)]
        rows = {r["ref"]: r for r in an.by_ref(users, reached, pays, [com(1, 1, 30), com(2, 2, 30)])}
        self.assertEqual((rows["pa"]["n"], rows["pa"]["payers"], rows["pa"]["rev"], rows["pa"]["comm"], rows["pa"]["net"]), (2, 1, 100, 30, 70))
        self.assertEqual(rows["direct"]["rev"], 100)

    def test_by_profile_keeps_refunded_history(self):
        profiles = [{"id": 1, "slug": "vika"}, {"id": 2, "slug": "zoe"}]
        pays = [pay(1, 1, 100), pay(2, 2, 100, status="refunded"), pay(3, 3, 1000, "boost")]
        rows = {r["slug"]: r for r in an.by_profile(profiles, {"vika": {"users": 10, "views": 14}}, pays, {1: 1, 2: 1})}
        self.assertEqual((rows["vika"]["viewers"], rows["vika"]["unlocks"], rows["vika"]["rev"], rows["vika"]["refunded"]), (10, 1, 100, 1))
        self.assertEqual(rows["zoe"]["unlocks"], 0)


class PartnerLedgerTests(unittest.TestCase):
    partners = [{"id": 1, "code": "pa"}, {"id": 2, "code": "pb"}]

    def test_earned_voided_paid_owed(self):
        comm = [com(1, 10, 30), com(2, 11, 30), com(3, 12, 30), com(4, 13, 30, partner=2)]
        status = {1: "ok", 2: "refunded", 3: "review", 4: "ok"}
        led = {d["partner"]["code"]: d for d in an.partner_ledger(self.partners, comm, status, [{"partner_id": 1, "amount_stars": 10, "created_at": "2026-11-20"}])}
        a = led["pa"]
        self.assertEqual((a["sales"], a["earned"], a["voided_n"], a["voided"], a["paid_out"], a["owed"]), (1, 30, 2, 60, 10, 20))
        self.assertEqual(led["pb"]["owed"], 30)

    def test_refund_after_payout_makes_the_balance_negative(self):
        comm = [com(1, 10, 30)]
        before = an.partner_ledger(self.partners, comm, {1: "ok"}, [{"partner_id": 1, "amount_stars": 30, "created_at": "2026-11-20"}])[0]
        self.assertEqual(before["owed"], 0)
        after = an.partner_ledger(self.partners, comm, {1: "refunded"}, [{"partner_id": 1, "amount_stars": 30, "created_at": "2026-11-20"}])[0]
        self.assertEqual((after["earned"], after["paid_out"], after["owed"]), (0, 30, -30))

    def test_last_payout_is_the_newest(self):
        led = an.partner_ledger(self.partners, [], {}, [{"partner_id": 1, "amount_stars": 5, "created_at": "2026-11-01"},
                                                        {"partner_id": 1, "amount_stars": 5, "created_at": "2026-11-25"}])[0]
        self.assertEqual(led["last_payout"], "2026-11-25")

    def test_missing_status_counts_as_valid_legacy(self):
        led = an.partner_ledger(self.partners, [com(1, 10, 30)], {1: None}, [])[0]
        self.assertEqual(led["earned"], 30)


class AudienceTests(unittest.TestCase):
    def test_partition_and_history(self):
        u = lambda i, blocked, days: {"user_id": i, "blocked": blocked, "last_active_at": (NOW - timedelta(days=days)).isoformat()}
        users = [u(1, False, 1), u(2, False, 29), u(3, False, 31), u(4, True, 1), u(5, True, 90), u(6, False, 400)]
        a = an.audience(users, 30, NOW, P)
        self.assertEqual(a, {"total": 6, "blocked": 2, "active": 2, "inactive": 2})
        self.assertEqual(a["total"], a["active"] + a["inactive"] + a["blocked"])
        users[3]["blocked"] = False                          # a user unblocks: counted again, nobody disappears
        self.assertEqual(an.audience(users, 30, NOW, P)["total"], 6)


if __name__ == "__main__":
    unittest.main()
