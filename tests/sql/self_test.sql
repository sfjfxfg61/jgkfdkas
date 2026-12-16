-- SQL self-test for 003_release.sql.
-- Run on a COPY of the database (or staging) AFTER applying 003_release.sql. Everything happens inside a transaction that
-- is rolled back at the end: no row survives. Any failed ASSERT stops the script with its message.
-- Written without database access: it has not been executed yet. A failure may be a typo in this test: read the message.
begin;

do $$
declare
  r jsonb; v_pid bigint; v_pid2 bigint; v_inv uuid; v_inv2 uuid; v_inv3 uuid; v_pay bigint; v_cnt integer; v_pct numeric;
  u1 constant bigint := 990000001; u2 constant bigint := 990000002; u3 constant bigint := 990000003; p1 constant bigint := 990000100;
begin
  -- ---------- fixtures ----------
  insert into public.users (user_id, lang, ref) values (u1, 'ru', 'selftest'), (u2, 'de', 'selftest'), (u3, 'en', 'direct');
  insert into public.traffic_partners (telegram_user_id, code, display_name, commission_pct) values (p1, 'selftest', 'Self Test', 30);
  insert into public.profiles (slug, is_anchor, active) values ('selftest_a', false, true) returning id into v_pid;
  insert into public.profiles (slug, is_anchor, active) values ('selftest_b', false, true) returning id into v_pid2;

  -- ---------- 1. valid unlock: payment + entitlement + invoice + commission, one transaction ----------
  insert into public.invoices (user_id, kind, profile_id, stars) values (u1, 'unlock', v_pid, 100) returning id into v_inv;
  r := public.reserve_checkout(u1, v_inv, 100, 'XTR', 24);
  assert r->>'status' = 'ok', 'reserve_checkout should accept a fresh invoice, got ' || r::text;
  r := public.process_stars_payment_v2(u1, 'st-c1', 'v2:x', 100, 'XTR', 'unlock', v_pid, 7, v_inv, '{"t":1}'::jsonb, true, null);
  assert r->>'status' = 'ok' and r->>'plan' = 'unlock', 'valid unlock: ' || r::text;
  v_pay := (r->>'payment_id')::bigint;
  assert (select count(*) from public.chat_unlocks where user_id = u1 and profile_id = v_pid and revoked_at is null) = 1, 'unlock row missing';
  assert (select sales_stage from public.users where user_id = u1) = 'chatting', 'stage should be chatting';
  assert (select status from public.invoices where id = v_inv) = 'paid', 'invoice should be paid';
  assert (select commission_stars from public.traffic_commissions where payment_id = v_pay) = 30, 'commission should be 30 of 100';
  assert (select delivery_expected from public.payments where id = v_pay), 'delivery_expected should be true';

  -- ---------- 2. same charge again: duplicate, nothing new ----------
  r := public.process_stars_payment_v2(u1, 'st-c1', 'v2:x', 100, 'XTR', 'unlock', v_pid, 7, v_inv, null, true, null);
  assert r->>'status' = 'duplicate' and (r->>'payment_id')::bigint = v_pay, 'duplicate charge: ' || r::text;
  assert (select count(*) from public.payments where telegram_charge_id = 'st-c1') = 1, 'duplicate wrote a second payment';
  assert (select count(*) from public.traffic_commissions where payment_id = v_pay) = 1, 'duplicate wrote a second commission';

  -- ---------- 3. second payment for the same unlock: review, no entitlement, no commission ----------
  insert into public.invoices (user_id, kind, profile_id, stars) values (u1, 'unlock', v_pid, 100) returning id into v_inv2;
  r := public.reserve_checkout(u1, v_inv2, 100, 'XTR', 24);
  assert r->>'status' = 'already', 'an already unlocked profile must be refused at pre_checkout: ' || r::text;
  r := public.process_stars_payment_v2(u1, 'st-c2', 'v2:y', 100, 'XTR', 'unlock', v_pid, 7, v_inv2, null, true, null);
  assert r->>'status' = 'review' and r->>'reason' = 'already_unlocked', 'double payment must go to review: ' || r::text;
  assert (select count(*) from public.chat_unlocks where user_id = u1) = 1, 'review payment created a second unlock';
  assert (select count(*) from public.traffic_commissions where payment_id = (r->>'payment_id')::bigint) = 0, 'review payment must not earn a commission';
  v_cnt := (select count(*) from public.payments where user_id = u1 and status = 'review');
  assert v_cnt = 1, 'exactly one review payment expected';

  -- ---------- 4. boost: one at a time, no silent stacking ----------
  insert into public.invoices (user_id, kind, stars) values (u1, 'boost', 1000) returning id into v_inv3;
  r := public.process_stars_payment_v2(u1, 'st-b1', 'v2:z', 1000, 'XTR', 'boost', 0, 7, v_inv3, null, true, null);
  assert r->>'status' = 'ok', 'boost: ' || r::text;
  assert (select ends_at from public.boosts where user_id = u1) between now() + interval '6 days 23 hours' and now() + interval '7 days 1 hour', 'boost should last 7 days';
  r := public.process_stars_payment_v2(u1, 'st-b2', 'v2:z2', 1000, 'XTR', 'boost', 0, 7, null, null, true, null);
  assert r->>'status' = 'review' and r->>'reason' = 'boost_active', 'second boost must not stack: ' || r::text;
  assert (select count(*) from public.boosts where user_id = u1) = 1, 'a second boost row was created';

  -- ---------- 5. invalid order (p_valid = false): review, nothing granted, no commission ----------
  r := public.process_stars_payment_v2(u2, 'st-bad', 'garbage', 100, 'XTR', 'unknown', 0, 7, null, null, false, 'amount_mismatch');
  assert r->>'status' = 'review', 'invalid order: ' || r::text;
  assert (select count(*) from public.chat_unlocks where user_id = u2) = 0 and (select count(*) from public.traffic_commissions where user_id = u2) = 0, 'invalid order granted something';
  assert (select plan from public.payments where telegram_charge_id = 'st-bad') = 'unknown', 'plan should be unknown';

  -- ---------- 6. pre_checkout reservation: parallel invoices, wrong amount, expiry ----------
  insert into public.invoices (user_id, kind, profile_id, stars) values (u2, 'unlock', v_pid2, 100) returning id into v_inv;
  insert into public.invoices (user_id, kind, profile_id, stars) values (u2, 'unlock', v_pid2, 100) returning id into v_inv2;
  assert public.reserve_checkout(u2, v_inv, 100, 'XTR', 24)->>'status' = 'ok', 'first invoice should be accepted';
  assert public.reserve_checkout(u2, v_inv2, 100, 'XTR', 24)->>'status' = 'busy', 'second invoice for the same item must be busy';
  assert public.reserve_checkout(u2, v_inv, 100, 'XTR', 24)->>'status' = 'ok', 'the reserved invoice itself may be retried';
  assert public.reserve_checkout(u2, v_inv, 99, 'XTR', 24)->>'status' = 'price', 'wrong amount';
  assert public.reserve_checkout(u2, v_inv, 100, 'USD', 24)->>'status' = 'price', 'wrong currency';
  assert public.reserve_checkout(u3, v_inv, 100, 'XTR', 24)->>'status' = 'invalid', 'another user''s invoice';
  update public.invoices set created_at = now() - interval '2 days' where id = v_inv2;
  assert public.reserve_checkout(u2, v_inv2, 100, 'XTR', 24)->>'status' = 'expired', 'old invoice';

  -- ---------- 7. self-referral earns nothing ----------
  insert into public.users (user_id, lang, ref) values (p1, 'en', 'selftest');
  r := public.process_stars_payment_v2(p1, 'st-self', 'v2:s', 100, 'XTR', 'unlock', v_pid, 7, null, null, true, null);
  assert r->>'status' = 'ok', 'self purchase is allowed';
  assert (select count(*) from public.traffic_commissions where user_id = p1) = 0, 'a partner must not earn on their own payment';

  -- ---------- 8. refund: access revoked (history kept), commission voided, can buy again, repeat is harmless ----------
  r := public.refund_payment_db(v_pay, 'self-test');
  assert r->>'status' = 'ok' and r->>'was' = 'ok', 'refund: ' || r::text;
  assert (select status from public.payments where id = v_pay) = 'refunded', 'payment should be refunded';
  assert (select revoked_at is not null from public.chat_unlocks where payment_id = v_pay), 'unlock must be revoked, not deleted';
  assert (select voided_at is not null from public.traffic_commissions where payment_id = v_pay), 'commission must be voided, not deleted';
  assert (select sales_stage from public.users where user_id = u1) = 'browsing', 'stage should leave chatting';
  assert public.refund_payment_db(v_pay, 'again')->>'status' = 'already', 'a second refund is a no-op';
  insert into public.invoices (user_id, kind, profile_id, stars) values (u1, 'unlock', v_pid, 100) returning id into v_inv;
  assert public.reserve_checkout(u1, v_inv, 100, 'XTR', 24)->>'status' = 'ok', 'after a refund the profile can be bought again';
  r := public.process_stars_payment_v2(u1, 'st-c3', 'v2:r', 100, 'XTR', 'unlock', v_pid, 7, v_inv, null, true, null);
  assert r->>'status' = 'ok', 'repurchase after refund: ' || r::text;
  assert (select count(*) from public.chat_unlocks where user_id = u1 and profile_id = v_pid) = 2, 'history row + new active row expected';
  -- refund of a review payment revokes nothing
  r := public.refund_payment_db((select id from public.payments where telegram_charge_id = 'st-c2'), 'review refund');
  assert r->>'status' = 'ok' and r->>'was' = 'review', 'review refund: ' || r::text;
  assert (select count(*) from public.chat_unlocks where user_id = u1 and revoked_at is null) = 1, 'review refund must not revoke the real unlock';

  -- ---------- 9. audience partition ----------
  update public.users set blocked = true where user_id = u2;
  update public.users set last_active_at = now() - interval '40 days' where user_id = u3;
  r := public.audience_snapshot(30);
  assert (r->>'total')::int = (r->>'active')::int + (r->>'inactive')::int + (r->>'blocked')::int, 'audience must partition: ' || r::text;
  assert (r->>'blocked')::int >= 1 and (r->>'inactive')::int >= 1, 'blocked / inactive not counted: ' || r::text;

  -- ---------- 10. counters ----------
  v_cnt := public.bump_daily_count(u3);
  assert v_cnt = 1, 'daily counter should start at 1';
  v_cnt := public.bump_daily_count(u3);
  assert v_cnt = 2, 'daily counter should count up';
  update public.users set daily_message_date = current_date - 1, daily_message_count = 50 where user_id = u3;
  v_cnt := public.bump_daily_count(u3);
  assert v_cnt = 1, 'daily counter should restart on a new day';
  perform public.track_event(u3, 'selftest_event', '{"profile":"selftest_a"}'::jsonb);
  perform public.track_event(u3, 'selftest_event', '{}'::jsonb);
  assert (select hits from public.funnel_progress where user_id = u3 and event = 'selftest_event') = 2, 'funnel hits';
  assert (select count(*) from public.events where user_id = u3 and event = 'selftest_event') = 2, 'event rows';
  perform public.track_event(u3, 'card', '{"profile":"selftest_a"}'::jsonb);
  assert (public.profile_card_views(now() - interval '1 hour')->'selftest_a'->>'users')::int = 1, 'profile_card_views';

  -- ---------- 11. delivery lease ----------
  v_pay := (select id from public.payments where telegram_charge_id = 'st-c3');
  assert public.claim_delivery(v_pay) = true, 'first claim wins';
  assert public.claim_delivery(v_pay) = false, 'the lease blocks a second claimer';
  update public.payments set delivery_claimed_at = now() - interval '5 minutes' where id = v_pay;
  assert public.claim_delivery(v_pay) = true, 'an expired lease can be taken over';
  update public.payments set delivered_at = now(), admin_notified_at = now() where id = v_pay;
  update public.payments set delivery_claimed_at = null where id = v_pay;
  assert public.claim_delivery(v_pay) = false, 'a fully delivered payment is never claimed again';

  -- ---------- 12. stale jobs ----------
  insert into public.automation_jobs (user_id, job_type, status, scheduled_at, dedupe_key, locked_at, attempts)
  values (u3, 'followup', 'processing', now(), 'selftest-j1', now() - interval '1 hour', 0),
         (u3, 'followup', 'processing', now(), 'selftest-j2', now() - interval '1 hour', 2),
         (u3, 'followup', 'processing', now(), 'selftest-j3', now(), 0);
  v_cnt := public.recover_stale_jobs(10, 3);                         -- a copy of production may hold more stale jobs
  assert v_cnt >= 2, 'at least the two stale test jobs expected';
  assert (select status from public.automation_jobs where dedupe_key = 'selftest-j1') = 'pending', 'stale job goes back to pending';
  assert (select status from public.automation_jobs where dedupe_key = 'selftest-j2') = 'failed', 'a job out of attempts fails';
  assert (select status from public.automation_jobs where dedupe_key = 'selftest-j3') = 'processing', 'a fresh lock is left alone';

  -- ---------- 13. permissions ----------
  assert not has_function_privilege('anon', 'public.process_stars_payment_v2(bigint,text,text,integer,text,text,bigint,integer,uuid,jsonb,boolean,text)', 'execute'), 'anon must not call the payment rpc';
  assert not exists (select 1 from pg_tables where schemaname = 'public' and not rowsecurity), 'every public table must have RLS enabled';

  -- ---------- 14. likes, admin ban, manual grants (section K) ----------
  insert into public.profile_likes (user_id, profile_id) values (u3, v_pid);
  begin
    insert into public.profile_likes (user_id, profile_id) values (u3, v_pid);
    assert false, 'a second like of the same profile must be refused';
  exception when unique_violation then null;
  end;
  assert (select status from public.profile_likes where user_id = u3 and profile_id = v_pid) = 'pending', 'a new like is pending';
  update public.users set banned_at = now() where user_id = u3;
  assert (select banned_at is not null from public.users where user_id = u3), 'admin ban is stored';
  insert into public.chat_unlocks (user_id, profile_id, source) values (u3, v_pid, 'admin');      -- manual grant: no payment row
  begin
    insert into public.chat_unlocks (user_id, profile_id, source) values (u3, v_pid, 'admin');
    assert false, 'a second ACTIVE unlock of the same profile must be refused';
  exception when unique_violation then null;
  end;
  insert into public.boosts (user_id, starts_at, ends_at, source) values (u3, now(), now() + interval '1 day', 'admin');
  assert not exists (select 1 from public.payments where user_id = u3), 'manual grants create no payment (no revenue)';

  raise notice 'ALL SQL SELF-TESTS PASSED';
end $$;

rollback;
