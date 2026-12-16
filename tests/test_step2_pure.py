"""Step 2 smoke tests for the pure modules (no aiogram / Supabase needed). Full suite comes in Step 4.
Run:  python -m unittest discover -s tests -v   (from the project root)"""
import asyncio, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "1:x"); os.environ.setdefault("ADMIN_ID", "1")
os.environ.setdefault("SUPABASE_URL", "http://x"); os.environ.setdefault("SUPABASE_KEY", "x")

import locks, throttle, wal


class FakeClock:
    def __init__(self): self.t = 0.0
    def __call__(self): return self.t


class ThrottleTests(unittest.TestCase):
    def test_burst_then_block_then_recover(self):
        c = FakeClock(); w = throttle.SlidingWindow(3, 10, clock=c)
        self.assertEqual([w.allow(1) for _ in range(4)], [True, True, True, False])
        self.assertTrue(w.allow(2))                       # other users are independent
        c.t = 11
        self.assertTrue(w.allow(1))                       # window slid

    def test_prune_idle_keys(self):
        c = FakeClock(); w = throttle.SlidingWindow(1, 1, max_keys=5, clock=c)
        for k in range(10): w.allow(k)
        c.t = 5
        w.allow(99)
        self.assertLessEqual(len(w), 2)


class LockTests(unittest.IsolatedAsyncioTestCase):
    async def test_serialises_same_key_and_cleans_up(self):
        l, order = locks.KeyedLocks(), []
        async def job(name):
            async with l(7):
                order.append(name + ":in"); await asyncio.sleep(0.01); order.append(name + ":out")
        await asyncio.gather(job("a"), job("b"), job("c"))
        self.assertEqual(order[0::2], ["a:in", "b:in", "c:in"])
        self.assertTrue(all(order[i].endswith(":in") and order[i + 1].endswith(":out") for i in range(0, 6, 2)))
        self.assertEqual(len(l), 0)                       # nothing leaks, nothing is pruned under a waiter

    async def test_cleanup_after_exception(self):
        l = locks.KeyedLocks()
        with self.assertRaises(ValueError):
            async with l(1): raise ValueError
        self.assertEqual(len(l), 0)
        async with l(1): pass                              # lock is usable again


class WalTests(unittest.TestCase):
    def test_roundtrip_and_failed_records_are_kept(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.jsonl"
            for i in range(3): self.assertTrue(wal.append({"charge": f"c{i}", "uid": i}, p))
            recs, toks = wal.take(p)
            self.assertEqual([r["charge"] for r in recs], ["c0", "c1", "c2"])
            wal.append({"charge": "c3", "uid": 3}, p)      # arrives while the previous batch is being processed
            wal.done(toks, [recs[1]], p)                   # c1 could not be ingested
            recs2, toks2 = wal.take(p)
            self.assertEqual(sorted(r["charge"] for r in recs2), ["c1", "c3"])
            wal.done(toks2, [], p)
            self.assertEqual(wal.take(p)[0], [])

    def test_leftover_draining_file_is_picked_up(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.jsonl"
            wal.append({"charge": "x"}, p)
            _, toks = wal.take(p)                          # simulate a crash: done() never called
            recs, _ = wal.take(p)
            self.assertEqual([r["charge"] for r in recs], ["x"])


class CatalogTests(unittest.TestCase):
    def setUp(self):
        import catalog; self.c = catalog

    def test_v2_payload(self):
        inv = self.c.new_invoice_id()
        self.assertEqual(self.c.parse_invoice_payload(self.c.build_payload(inv)), inv)
        for bad in (None, "", "v2:xyz", "v2:" + "g" * 32, "unlock:1:100:5", "v2:" + inv.upper()):
            self.assertIsNone(self.c.parse_invoice_payload(bad))
        self.assertLessEqual(len(self.c.build_payload(inv)), 128)    # Telegram payload limit

    def test_legacy_payload(self):
        p = self.c.parse_legacy_payload("unlock:3:100:42")
        self.assertEqual((p.kind, p.ref, p.stars, p.uid), ("unlock", 3, 100, 42))
        for bad in ("", "x:1:1:1", "unlock:a:1:1", "unlock:1:1", "v2:" + "a" * 32):
            self.assertIsNone(self.c.parse_legacy_payload(bad))


if __name__ == "__main__":
    unittest.main()
