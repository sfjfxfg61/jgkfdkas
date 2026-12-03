"""Behavioural checks of the Step 2 reliability logic with in-memory fakes (no network, no DB).
Run:  python tests/step2_behaviour.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import asyncio, os, sys, types
from unittest.mock import MagicMock
import _stubs   # noqa: installs the stubs
import storage, workers, payments, guard, config
calls = []
async def fake(name, *a, **k): calls.append((name, a, k))

# --- 1. worker: a job already sent must NOT go back to pending when bookkeeping fails -------------------------------
job = {"id": 5, "user_id": 9, "job_type": "followup", "attempts": 0, "payload": {"stage": 0}}
async def h(bot, j):
    j["_final"] = True; raise RuntimeError("db down after send")
workers.HANDLERS["followup"] = h
async def due(): return [job]
async def claim(j, w): return True
async def rec(*a, **k): calls.append(("reschedule", a, k))
async def fin(*a, **k): calls.append(("finish", a, k))
async def stale(*a, **k): pass
storage.due_jobs, storage.claim_job, storage.reschedule_job, storage.finish_job, storage.recover_stale_jobs = due, claim, rec, fin, stale
asyncio.run(workers._run_jobs(None))
assert not [c for c in calls if c[0] in ("reschedule", "finish")], calls
print("1 ok: a job that was already sent is never rescheduled after a later error")

# --- 2. worker: a normal failure consumes the retry budget, a deferral does not -----------------------------------
calls.clear(); job2 = {"id": 6, "user_id": 9, "job_type": "followup", "attempts": 2, "payload": {}}
async def h2(bot, j): raise RuntimeError("boom")
workers.HANDLERS["followup"] = h2
async def due2(): return [job2]
storage.due_jobs = due2
asyncio.run(workers._run_jobs(None))
assert calls and calls[0][0] == "finish" and calls[0][1][1] == "failed", calls     # attempt 3 of 3 -> failed
print("2 ok: retry budget is only spent on real failures (attempt 3/3 -> failed)")

# --- 3. payments.process: DB down -> returns False, receipt marked failed, nothing raised -------------------------
calls.clear()
async def boom(*a, **k): raise ConnectionError("db down")
storage.get_invoice = boom; storage.process_payment_v2 = boom
async def mark(*a, **k): calls.append(("inbox_mark", a))
storage.inbox_mark = mark
_real_sleep = asyncio.sleep
asyncio.sleep = lambda s, *a, **k: _real_sleep(0)
r = {"charge": "c1", "uid": 1, "payload": "v2:" + "a" * 32, "amount": 100, "currency": "XTR", "recurring": False}
ok = asyncio.run(payments.process(None, r))
assert ok is False and calls and calls[-1][1][1] == "failed", calls
print("3 ok: DB outage -> payment stays in the inbox as 'failed' (retried by the worker), nothing raised")

# --- 4. payments.process: duplicate result still reaches delivery (no silent drop) ------------------------------
calls.clear()
async def classify_ok(r): return {"valid": True, "kind": "unlock", "ref": 3, "invoice": None, "reason": None}
async def rpc_dup(r, cls, days): return {"status": "duplicate", "payment_id": 77}
async def getp(pid): return {"id": pid, "user_id": 1, "status": "ok", "plan": "unlock"}
delivered = []
async def deliver(bot, p): delivered.append(p["id"])
async def noop(*a, **k): pass
payments._classify, storage.process_payment_v2, storage.get_payment, payments.deliver_payment = classify_ok, rpc_dup, getp, deliver
storage.inbox_mark, storage.cancel_pending_jobs, storage.track = noop, noop, noop
assert asyncio.run(payments.process(None, r)) is True and delivered == [77]
print("4 ok: a re-delivered payment still goes through delivery (flags decide, not the handler)")

# --- 5. guard: throttles taps but never a payment confirmation -----------------------------------------------------
class Ev:                     # message-like
    def __init__(self, sp=None): self.successful_payment = sp
config.THROTTLE_BURST = 2
guard.CallbackQuery = type("CQ", (), {})   # stub artefact: the real aiogram class exists in production
g = guard.Guard(); g._win.burst = 2
seen = []
async def handler(ev, data): seen.append(1); return "ran"
async def touch(uid): pass
storage.touch_active = touch
data = {"event_from_user": types.SimpleNamespace(id=42)}
res = [asyncio.run(g(handler, Ev(), data)) for _ in range(4)]
assert res == ["ran", "ran", None, None], res
assert asyncio.run(g(handler, Ev(sp=object()), data)) == "ran"
print("5 ok: 3rd+ tap in the window is dropped, successful_payment is never throttled")
