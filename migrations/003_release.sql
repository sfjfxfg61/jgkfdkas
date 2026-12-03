-- 003_release.sql : the ONE migration of this rework (Steps 2-4 extend THIS file; there is no 004).
-- It is applied ONCE, together with the final code, in one maintenance window (stop the bot -> apply -> deploy -> start).
-- Nothing is applied to the production Supabase before all four steps are approved. Rehearse only on a COPY of the data.
-- It never deletes data: new objects are added, back-fills only fill NULLs, dead legacy tables are MOVED to schema `legacy`.
-- Idempotent: if it stops half-way it can be re-run. Written without database access: not executed anywhere yet.
-- Section K (likes / admin ban / manual grants) belongs to the same release; checked against the schema dump of the live database.

------------------------------------------------------------------------------------------------------------------
-- P. Preflight: prints what it finds (see "Messages" in the SQL editor); aborts only on a real blocker
------------------------------------------------------------------------------------------------------------------
do $$
declare
  n_users bigint; n_pay bigint; n_subs bigint; n_dup bigint; stages text;
begin
  select count(*) into n_users from public.users;
  select count(*) into n_pay   from public.payments;
  select count(*) into n_subs  from public.users where subscription_recurring and not subscription_canceled;
  select count(*) into n_dup   from (select 1 from public.chat_unlocks group by user_id, profile_id having count(*) > 1) d;
  select string_agg(sales_stage || '=' || c, ', ' order by c desc) into stages
    from (select sales_stage, count(*) c from public.users group by 1) s;
  raise notice 'PREFLIGHT users=%, payments=%, live recurring subscriptions=%, duplicate unlocks=%', n_users, n_pay, n_subs, n_dup;
  raise notice 'PREFLIGHT sales_stage distribution: %', stages;
  raise notice 'PREFLIGHT payments of the new products without a delivered unlock/boost (will be flagged review): %',
    (select count(*) from public.payments p where (p.plan = 'unknown'
       or (p.plan = 'unlock' and not exists (select 1 from public.chat_unlocks c where c.payment_id = p.id))
       or (p.plan = 'boost'  and not exists (select 1 from public.boosts b where b.payment_id = p.id))));
  if n_dup > 0 then
    raise exception 'chat_unlocks contains duplicate (user_id, profile_id) rows: resolve them first. Nothing was changed.';
  end if;
  if n_subs > 0 then
    raise notice 'PREFLIGHT live recurring Stars subscriptions exist: their renewals arrive as payments and will be recorded as "review" (not delivered). access_grants / subscription_cancellations stay in public.';
  end if;
end $$;

------------------------------------------------------------------------------------------------------------------
-- A0. History safety net: a frozen copy of every user's stage before this release touches any status (created once, never replaced)
------------------------------------------------------------------------------------------------------------------
create schema if not exists legacy;
revoke all on schema legacy from public, anon, authenticated;
create table if not exists legacy.users_stage_before_release as
  select user_id, sales_stage, blocked, last_active_at, now() as snapshot_at from public.users;

------------------------------------------------------------------------------------------------------------------
-- A. users: explicit consent / audience state (history is preserved: only NULLs are back-filled)
------------------------------------------------------------------------------------------------------------------
alter table public.users
  add column if not exists age_confirmed_at     timestamptz,
  add column if not exists age_denied_at        timestamptz,
  add column if not exists marketing_opt_out_at timestamptz,
  add column if not exists blocked_at           timestamptz,
  add column if not exists unblocked_at         timestamptz,
  add column if not exists opener               text;      -- user's own pick on the intro screen (hi/ask/smile/flirt/skip)

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'users_opener_chk') then
    alter table public.users add constraint users_opener_chk check (opener is null or opener in ('hi', 'ask', 'smile', 'flirt', 'skip'));
  end if;
end $$;

update public.users u set age_confirmed_at = f.first_at
  from public.funnel_progress f
 where f.user_id = u.user_id and f.event = 'age_ok' and u.age_confirmed_at is null;

-- "opted_out" used to mean BOTH "said No to 18+" and "/stop": split them using the recorded funnel events
update public.users u set age_denied_at = f.last_at, sales_stage = 'age_denied'
  from public.funnel_progress f
 where f.user_id = u.user_id and f.event = 'age_no' and u.sales_stage = 'opted_out' and u.age_denied_at is null;

update public.users set marketing_opt_out_at = coalesce(updated_at, now())
 where sales_stage = 'opted_out' and age_denied_at is null and marketing_opt_out_at is null;

-- real block time is unknown for old rows: updated_at is the closest approximation
update public.users set blocked_at = coalesce(updated_at, now()) where blocked and blocked_at is null;

create index if not exists users_created_at_idx on public.users (created_at);
create index if not exists users_ref_idx        on public.users (ref);

------------------------------------------------------------------------------------------------------------------
-- B. payments: status, raw receipt, delivery tracking, refund note
------------------------------------------------------------------------------------------------------------------
alter table public.payments
  add column if not exists status               text not null default 'ok',
  add column if not exists review_reason        text,
  add column if not exists raw                  jsonb,
  add column if not exists invoice_id           uuid,
  add column if not exists delivery_expected    boolean not null default false,   -- true only for rows written by the v2 path
  add column if not exists delivery_claimed_at  timestamptz,
  add column if not exists delivered_at         timestamptz,
  add column if not exists admin_notified_at    timestamptz,
  add column if not exists refund_note          text;

update public.payments set status = 'refunded' where refunded_at is not null and status = 'ok';

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'payments_status_chk') then
    alter table public.payments add constraint payments_status_chk check (status in ('ok', 'review', 'refunded'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'payments_currency_chk') then
    alter table public.payments add constraint payments_currency_chk check (currency = 'XTR') not valid;
  end if;
  begin
    alter table public.payments validate constraint payments_currency_chk;
  exception when others then
    raise notice 'payments_currency_chk stays NOT VALID (old rows with another currency exist): %', sqlerrm;
  end;
end $$;

-- Rows written by the OLD rpc for orders that were never delivered (unknown kind, duplicate unlock/boost) are flagged 'review'
-- so revenue and partner balances are not overstated. Only the new products are looked at (plan unlock / boost / unknown);
-- plans of the previous bot generation (plus, vip, ...) are left exactly as they are.
update public.payments p set status = 'review', review_reason = 'legacy_unknown_order'
 where p.plan = 'unknown' and p.status = 'ok';
update public.payments p set status = 'review', review_reason = 'legacy_not_delivered'
 where p.plan = 'unlock' and p.status = 'ok'
   and not exists (select 1 from public.chat_unlocks c where c.payment_id = p.id);
update public.payments p set status = 'review', review_reason = 'legacy_not_delivered'
 where p.plan = 'boost' and p.status = 'ok'
   and not exists (select 1 from public.boosts b where b.payment_id = p.id);

create index if not exists payments_user_created_idx on public.payments (user_id, created_at desc);
create index if not exists payments_undelivered_idx  on public.payments (created_at)
  where delivery_expected and (delivered_at is null or admin_notified_at is null);

------------------------------------------------------------------------------------------------------------------
-- C. invoices: what was offered (server-side), used by pre_checkout and by payment validation
------------------------------------------------------------------------------------------------------------------
create table if not exists public.invoices (
  id          uuid primary key default gen_random_uuid(),
  user_id     bigint not null references public.users(user_id),
  kind        text   not null check (kind in ('unlock', 'boost')),
  profile_id  bigint references public.profiles(id),
  stars       integer not null check (stars > 0),
  status      text   not null default 'open' check (status in ('open', 'checkout', 'paid', 'rejected')),
  checkout_at timestamptz,
  paid_at     timestamptz,
  payment_id  bigint references public.payments(id),
  created_at  timestamptz not null default now(),
  check ((kind = 'unlock') = (profile_id is not null))
);
create index if not exists invoices_user_created_idx on public.invoices (user_id, created_at desc);
create index if not exists invoices_user_item_idx    on public.invoices (user_id, kind, profile_id, status);

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'payments_invoice_fk') then
    alter table public.payments add constraint payments_invoice_fk foreign key (invoice_id) references public.invoices(id);
  end if;
end $$;

------------------------------------------------------------------------------------------------------------------
-- D. payment_inbox: durable receipt written BEFORE processing (no FK on purpose: it must accept any receipt)
------------------------------------------------------------------------------------------------------------------
create table if not exists public.payment_inbox (
  telegram_charge_id text primary key,
  user_id      bigint  not null,
  payload      text    not null,
  amount       integer not null,
  currency     text    not null,
  is_recurring boolean not null default false,
  raw          jsonb,
  source       text    not null default 'handler' check (source in ('handler', 'wal', 'reconcile')),
  status       text    not null default 'received' check (status in ('received', 'processed', 'failed')),
  attempts     integer not null default 0,
  last_error   text,
  created_at   timestamptz not null default now(),
  processed_at timestamptz
);
create index if not exists payment_inbox_open_idx on public.payment_inbox (status, created_at) where status <> 'processed';

------------------------------------------------------------------------------------------------------------------
-- E. support tickets (/paysupport, automatic review tickets)
------------------------------------------------------------------------------------------------------------------
create table if not exists public.support_tickets (
  id         bigint generated always as identity primary key,
  user_id    bigint not null references public.users(user_id),
  payment_id bigint references public.payments(id),
  kind       text   not null check (kind in ('user', 'auto_review', 'auto_nolink')),
  status     text   not null default 'open' check (status in ('open', 'closed')),
  note       text,
  created_at timestamptz not null default now(),
  closed_at  timestamptz
);
create index if not exists support_tickets_user_idx on public.support_tickets (user_id, created_at desc);
create index if not exists support_tickets_open_idx on public.support_tickets (created_at desc) where status = 'open';
create unique index if not exists support_tickets_auto_once on public.support_tickets (payment_id, kind)
  where kind <> 'user' and payment_id is not null;

------------------------------------------------------------------------------------------------------------------
-- F. existing tables: constraints / columns / indexes that were missing
------------------------------------------------------------------------------------------------------------------
-- Columns first: the partial unique index below references revoked_at.
alter table public.traffic_commissions add column if not exists voided_at timestamptz;   -- refunded / not delivered payment: commission voided, row kept
alter table public.chat_unlocks add column if not exists revoked_at timestamptz;          -- a refunded unlock is revoked, the row (history) stays
alter table public.boosts       add column if not exists revoked_at timestamptz;

-- One ACTIVE unlock per (user, profile). A plain UNIQUE (user_id, profile_id) from an older definition would forbid buying
-- again after a refund, so it is replaced by a partial unique index (revoked rows are history and do not count).
do $$
declare r record;
begin
  for r in select c.conname from pg_constraint c
            where c.conrelid = 'public.chat_unlocks'::regclass and c.contype = 'u'
              and (select array_agg(a.attname::text order by a.attname) from pg_attribute a
                    where a.attrelid = c.conrelid and a.attnum = any (c.conkey)) = array['profile_id', 'user_id']
  loop
    execute format('alter table public.chat_unlocks drop constraint %I', r.conname);
  end loop;
end $$;
drop index if exists public.chat_unlocks_user_profile_uq;
create unique index if not exists chat_unlocks_user_profile_active_uq on public.chat_unlocks (user_id, profile_id) where revoked_at is null;


-- commissions that the old rpc booked on payments that were refunded / never delivered: void them (kept for history)
update public.traffic_commissions c set voided_at = now()
  from public.payments p
 where p.id = c.payment_id and p.status in ('review', 'refunded') and c.voided_at is null;

create index if not exists events_user_created_idx  on public.events (user_id, created_at);
create index if not exists events_event_created_idx on public.events (event, created_at);
create index if not exists messages_user_created_idx on public.messages (user_id, created_at desc);
create index if not exists automation_jobs_due_idx  on public.automation_jobs (scheduled_at) where status = 'pending';
create index if not exists traffic_commissions_partner_idx on public.traffic_commissions (partner_id);
create index if not exists partner_payouts_partner_idx     on public.partner_payouts (partner_id);

------------------------------------------------------------------------------------------------------------------
-- G. RPCs (all SECURITY DEFINER, callable only by service_role)
------------------------------------------------------------------------------------------------------------------
-- G1. event + funnel counter in one atomic statement
create or replace function public.track_event(p_user_id bigint, p_event text, p_props jsonb default '{}'::jsonb)
returns void language sql security definer set search_path = public, pg_temp as $$
  with e as (
    insert into public.events (user_id, event, properties) values (p_user_id, p_event, coalesce(p_props, '{}'::jsonb))
  )
  insert into public.funnel_progress (user_id, event, first_at, last_at, hits)
  values (p_user_id, p_event, now(), now(), 1)
  on conflict (user_id, event) do update set last_at = now(), hits = public.funnel_progress.hits + 1;
$$;

-- G2. atomic daily counter (replaces the read-modify-write in Python)
create or replace function public.bump_daily_count(p_user_id bigint)
returns integer language plpgsql security definer set search_path = public, pg_temp as $$
declare n integer;
begin
  update public.users set
    daily_message_count = case when daily_message_date = current_date then daily_message_count + 1 else 1 end,
    daily_message_date  = current_date,
    total_messages      = total_messages + 1,
    last_active_at      = now(),
    updated_at          = now()
  where user_id = p_user_id
  returning daily_message_count into n;
  return coalesce(n, 0);
end $$;

-- G3. audience split (history kept: nothing is ever deleted, blocked users stay counted)
create or replace function public.audience_snapshot(p_active_days integer default 30)
returns jsonb language sql security definer stable set search_path = public, pg_temp as $$
  select jsonb_build_object(
    'total',         count(*),
    'blocked',       count(*) filter (where blocked),
    'active',        count(*) filter (where not blocked and last_active_at >= now() - make_interval(days => p_active_days)),
    'inactive',      count(*) filter (where not blocked and last_active_at <  now() - make_interval(days => p_active_days)),
    'age_confirmed', count(*) filter (where age_confirmed_at is not null),
    'paying',        count(*) filter (where is_paid))
  from public.users;
$$;

-- G3b. card views per profile (events.properties->>'profile'), one cheap aggregate
create or replace function public.profile_card_views(p_since timestamptz)
returns jsonb language sql security definer stable set search_path = public, pg_temp as $$
  select coalesce(jsonb_object_agg(profile, jsonb_build_object('views', views, 'users', users)), '{}'::jsonb)
    from (select properties ->> 'profile' as profile, count(*) as views, count(distinct user_id) as users
            from public.events where event = 'card' and created_at >= p_since and properties ->> 'profile' is not null
           group by 1) s;
$$;

-- G4. pre_checkout gate: validates the invoice and reserves it against a parallel invoice for the same item
create or replace function public.reserve_checkout(
  p_user_id bigint, p_invoice_id uuid, p_amount integer, p_currency text, p_ttl_hours integer)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_user public.users%rowtype;
  v_inv  public.invoices%rowtype;
begin
  select * into v_user from public.users where user_id = p_user_id for update;      -- serialises parallel checkouts of one user
  if not found then return jsonb_build_object('status', 'invalid'); end if;
  select * into v_inv from public.invoices where id = p_invoice_id;
  if not found or v_inv.user_id <> p_user_id or v_inv.status = 'rejected' then
    return jsonb_build_object('status', 'invalid', 'lang', v_user.lang);
  end if;
  if p_currency <> 'XTR' or p_amount <> v_inv.stars then
    return jsonb_build_object('status', 'price', 'lang', v_user.lang);
  end if;
  if v_inv.status = 'paid' then
    return jsonb_build_object('status', 'already', 'lang', v_user.lang);
  end if;
  if v_inv.created_at < now() - make_interval(hours => p_ttl_hours) then
    return jsonb_build_object('status', 'expired', 'lang', v_user.lang);
  end if;
  if v_inv.kind = 'unlock' then
    if not exists (select 1 from public.profiles where id = v_inv.profile_id and active) then
      return jsonb_build_object('status', 'unavailable', 'lang', v_user.lang);
    end if;
    if exists (select 1 from public.chat_unlocks where user_id = p_user_id and profile_id = v_inv.profile_id and revoked_at is null) then
      return jsonb_build_object('status', 'already', 'lang', v_user.lang);
    end if;
  elsif exists (select 1 from public.boosts where user_id = p_user_id and ends_at > now() and revoked_at is null) then
    return jsonb_build_object('status', 'already', 'lang', v_user.lang);
  end if;
  if exists (select 1 from public.invoices o
              where o.user_id = p_user_id and o.id <> v_inv.id and o.kind = v_inv.kind
                and o.profile_id is not distinct from v_inv.profile_id
                and o.status = 'checkout' and o.checkout_at > now() - interval '3 minutes') then
    return jsonb_build_object('status', 'busy', 'lang', v_user.lang);               -- another invoice for the same item is being paid right now
  end if;
  update public.invoices set status = 'checkout', checkout_at = now() where id = v_inv.id;
  return jsonb_build_object('status', 'ok', 'lang', v_user.lang);
end $$;

-- G5. payment: ONE transaction, idempotent per telegram_charge_id, commission ONLY for valid delivered payments
create or replace function public.process_stars_payment_v2(
  p_user_id bigint, p_charge_id text, p_payload text, p_amount integer, p_currency text,
  p_kind text, p_profile_id bigint, p_boost_days integer,
  p_invoice_id uuid default null, p_raw jsonb default null,
  p_valid boolean default true, p_review_reason text default null)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare
  v_user     public.users%rowtype;
  v_existing public.payments%rowtype;
  v_partner  public.traffic_partners%rowtype;
  v_pay_id   bigint;
  v_status   text := 'ok';
  v_reason   text := p_review_reason;
  v_ends     timestamptz;
  v_plan     text := case when p_kind in ('unlock', 'boost') then p_kind else 'unknown' end;
  v_comm     integer;
begin
  select * into v_user from public.users where user_id = p_user_id for update;
  if not found then return jsonb_build_object('status', 'user_missing'); end if;

  select * into v_existing from public.payments where telegram_charge_id = p_charge_id;
  if found then
    return jsonb_build_object('status', 'duplicate', 'payment_id', v_existing.id, 'payment_status', v_existing.status);
  end if;

  -- decide the outcome BEFORE writing (all under the per-user row lock)
  if not coalesce(p_valid, true) or p_kind not in ('unlock', 'boost') then
    v_status := 'review'; v_reason := coalesce(v_reason, 'invalid_order');
  elsif p_kind = 'unlock' then
    if not exists (select 1 from public.profiles where id = p_profile_id) then
      v_status := 'review'; v_reason := 'profile_missing';
    elsif exists (select 1 from public.chat_unlocks where user_id = p_user_id and profile_id = p_profile_id and revoked_at is null) then
      v_status := 'review'; v_reason := 'already_unlocked';
    end if;
  elsif exists (select 1 from public.boosts where user_id = p_user_id and ends_at > now() and revoked_at is null) then
    v_status := 'review'; v_reason := 'boost_active';                                  -- one boost at a time, no silent stacking
  else
    v_ends := now() + make_interval(days => greatest(p_boost_days, 1));
  end if;

  insert into public.payments (user_id, telegram_charge_id, payload, amount, currency, plan, market, pricing_variant,
                               duration_days, entitlement_until, status, review_reason, raw, invoice_id, delivery_expected)
  values (p_user_id, p_charge_id, p_payload, p_amount, p_currency, v_plan, v_user.market, v_user.pricing_variant,
          case when v_status = 'ok' and p_kind = 'boost' then greatest(p_boost_days, 1) else 0 end,
          case when v_status = 'ok' then v_ends end, v_status, v_reason, p_raw, p_invoice_id, true)
  on conflict (telegram_charge_id) do nothing
  returning id into v_pay_id;
  if v_pay_id is null then return jsonb_build_object('status', 'duplicate'); end if;

  if v_status = 'ok' then
    if p_kind = 'unlock' then
      insert into public.chat_unlocks (user_id, profile_id, payment_id) values (p_user_id, p_profile_id, v_pay_id)
        on conflict (user_id, profile_id) where revoked_at is null do nothing;
      if not found then                                                              -- lost a race that the checks above cannot see
        v_status := 'review'; v_reason := 'already_unlocked';
        update public.payments set status = 'review', review_reason = v_reason, entitlement_until = null where id = v_pay_id;
      end if;
    else
      insert into public.boosts (user_id, payment_id, starts_at, ends_at) values (p_user_id, v_pay_id, now(), v_ends);
    end if;
  end if;

  if v_status = 'ok' then
    update public.users set is_paid = true, last_payment_at = now(), updated_at = now(),
           sales_stage = case when p_kind = 'unlock' then 'chatting' else sales_stage end
     where user_id = p_user_id;
  end if;

  if p_invoice_id is not null then
    update public.invoices set status = 'paid', paid_at = now(), payment_id = v_pay_id where id = p_invoice_id;
  end if;

  -- partner commission: ONLY a valid, delivered XTR payment (never for review / unknown / already-unlocked duplicates)
  if v_status = 'ok' and p_currency = 'XTR' and v_user.ref is not null and v_user.ref <> 'direct' then
    select * into v_partner from public.traffic_partners
     where code = lower(v_user.ref) and active and telegram_user_id <> p_user_id;
    if found then
      v_comm := floor(p_amount * v_partner.commission_pct / 100.0)::integer;
      insert into public.traffic_commissions (partner_id, payment_id, user_id, gross_stars, commission_pct, commission_stars)
      values (v_partner.id, v_pay_id, p_user_id, p_amount, v_partner.commission_pct, v_comm)
      on conflict (payment_id) do nothing;
    end if;
  end if;

  return jsonb_build_object('status', v_status, 'reason', v_reason, 'payment_id', v_pay_id, 'plan', v_plan,
                            'ends_at', v_ends, 'partner_code', v_partner.code, 'commission_stars', v_comm,
                            'commission_pct', v_partner.commission_pct);
end $$;

-- G6. delivery lease: only one worker/handler at a time may deliver a payment
create or replace function public.claim_delivery(p_payment_id bigint)
returns boolean language plpgsql security definer set search_path = public, pg_temp as $$
begin
  update public.payments set delivery_claimed_at = now()
   where id = p_payment_id and status <> 'refunded'
     and (delivered_at is null or admin_notified_at is null)
     and (delivery_claimed_at is null or delivery_claimed_at < now() - interval '2 minutes');
  return found;
end $$;

-- G7. refund bookkeeping (the Stars themselves are returned by the bot via refundStarPayment BEFORE this is called)
create or replace function public.refund_payment_db(p_payment_id bigint, p_note text)
returns jsonb language plpgsql security definer set search_path = public, pg_temp as $$
declare v_pay public.payments%rowtype;
begin
  select * into v_pay from public.payments where id = p_payment_id for update;
  if not found then return jsonb_build_object('status', 'missing'); end if;
  if v_pay.status = 'refunded' then return jsonb_build_object('status', 'already'); end if;

  update public.payments set status = 'refunded', refunded_at = now(), refund_note = p_note where id = p_payment_id;
  if v_pay.status = 'ok' then
    update public.chat_unlocks set revoked_at = now() where payment_id = p_payment_id and revoked_at is null;   -- history stays
    update public.boosts set ends_at = least(ends_at, now()), revoked_at = now() where payment_id = p_payment_id and revoked_at is null;
    update public.users set sales_stage = 'browsing'
     where user_id = v_pay.user_id and sales_stage = 'chatting'
       and not exists (select 1 from public.chat_unlocks where user_id = v_pay.user_id and revoked_at is null);
  end if;
  update public.traffic_commissions set voided_at = now() where payment_id = p_payment_id and voided_at is null;
  return jsonb_build_object('status', 'ok', 'was', v_pay.status);
end $$;

-- G8. stale jobs: back to pending, or failed once the retry budget is used up
create or replace function public.recover_stale_jobs(p_minutes integer, p_max integer)
returns integer language plpgsql security definer set search_path = public, pg_temp as $$
declare n integer;
begin
  update public.automation_jobs set
    attempts  = attempts + 1,
    status    = case when attempts + 1 >= p_max then 'failed' else 'pending' end,
    locked_at = null, locked_by = null,
    last_error = coalesce(last_error, 'recovered from a stale lock')
  where status = 'processing' and locked_at < now() - make_interval(mins => p_minutes);
  get diagnostics n = row_count;
  return n;
end $$;

------------------------------------------------------------------------------------------------------------------
-- K. Likes (admin-approved matches), admin ban, manual grants
------------------------------------------------------------------------------------------------------------------
-- users.banned_at = blocked by the ADMIN (users.blocked / blocked_at = the user blocked the bot: different thing, used by /audience)
alter table public.users add column if not exists banned_at timestamptz;

create table if not exists public.profile_likes (
  id          bigint generated always as identity primary key,
  user_id     bigint      not null references public.users(user_id),
  profile_id  bigint      not null references public.profiles(id),
  status      text        not null default 'pending' check (status in ('pending', 'approved', 'declined')),
  created_at  timestamptz not null default now(),
  decided_at  timestamptz,
  unique (user_id, profile_id)
);
create index if not exists profile_likes_pending_idx on public.profile_likes (created_at) where status = 'pending';

-- Manual grants by the admin (/grant): the access exists without a payment, so it never shows up as revenue.
alter table public.chat_unlocks alter column payment_id drop not null;
alter table public.boosts       alter column payment_id drop not null;
alter table public.chat_unlocks add column if not exists source text not null default 'paid';
alter table public.boosts       add column if not exists source text not null default 'paid';
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'chat_unlocks_source_chk') then
    alter table public.chat_unlocks add constraint chat_unlocks_source_chk check (source in ('paid', 'admin'));
  end if;
  if not exists (select 1 from pg_constraint where conname = 'boosts_source_chk') then
    alter table public.boosts add constraint boosts_source_chk check (source in ('paid', 'admin'));
  end if;
end $$;

------------------------------------------------------------------------------------------------------------------
-- H. permissions for everything new
------------------------------------------------------------------------------------------------------------------
revoke all on function public.track_event(bigint, text, jsonb)                                   from public, anon, authenticated;
revoke all on function public.bump_daily_count(bigint)                                            from public, anon, authenticated;
revoke all on function public.audience_snapshot(integer)                                          from public, anon, authenticated;
revoke all on function public.profile_card_views(timestamptz)                                    from public, anon, authenticated;
revoke all on function public.reserve_checkout(bigint, uuid, integer, text, integer)              from public, anon, authenticated;
revoke all on function public.process_stars_payment_v2(bigint, text, text, integer, text, text, bigint, integer, uuid, jsonb, boolean, text)
                                                                                                  from public, anon, authenticated;
revoke all on function public.claim_delivery(bigint)                                              from public, anon, authenticated;
revoke all on function public.refund_payment_db(bigint, text)                                     from public, anon, authenticated;
revoke all on function public.recover_stale_jobs(integer, integer)                                from public, anon, authenticated;

grant execute on function public.track_event(bigint, text, jsonb)                                 to service_role;
grant execute on function public.bump_daily_count(bigint)                                         to service_role;
grant execute on function public.audience_snapshot(integer)                                       to service_role;
grant execute on function public.profile_card_views(timestamptz)                                 to service_role;
grant execute on function public.reserve_checkout(bigint, uuid, integer, text, integer)           to service_role;
grant execute on function public.process_stars_payment_v2(bigint, text, text, integer, text, text, bigint, integer, uuid, jsonb, boolean, text)
                                                                                                  to service_role;
grant execute on function public.claim_delivery(bigint)                                           to service_role;
grant execute on function public.refund_payment_db(bigint, text)                                  to service_role;
grant execute on function public.recover_stale_jobs(integer, integer)                            to service_role;

revoke all on public.invoices, public.payment_inbox, public.support_tickets, public.profile_likes from anon, authenticated;

------------------------------------------------------------------------------------------------------------------
-- I. Retire legacy objects (same release: the new code does not use them any more). Data is MOVED, never deleted;
--    reversible with: ALTER TABLE legacy.<name> SET SCHEMA public;
------------------------------------------------------------------------------------------------------------------
drop function if exists public.process_stars_payment(bigint, text, text, integer, text, text, bigint, integer);

do $$
declare t text;
begin
  foreach t in array array['memories', 'pending_replies', 'call_requests', 'call_requests_archive', 'manual_offer_drafts',
                           'messages_archive', 'events_archive', 'automation_errors_archive', 'telegram_updates', 'v4_state']
  loop
    if to_regclass('public.' || t) is not null then
      execute format('alter table public.%I set schema legacy', t);
    end if;
  end loop;
  if not exists (select 1 from public.users where subscription_recurring and not subscription_canceled) then
    if to_regclass('public.access_grants') is not null then alter table public.access_grants set schema legacy; end if;
    if to_regclass('public.subscription_cancellations') is not null then alter table public.subscription_cancellations set schema legacy; end if;
  end if;
end $$;
-- Deliberately NOT done: dropping legacy users/payments columns, a CHECK on users.sales_stage, ON DELETE rules.

------------------------------------------------------------------------------------------------------------------
-- J. Row Level Security on every remaining public table (this is what 002_rls_optional.sql did; it is part of the release now).
--    The bot uses the service_role key, which bypasses RLS. Anything that reads these tables with the anon/authenticated
--    key stops working: the release assumes there is no such app.
------------------------------------------------------------------------------------------------------------------
do $$ declare r record; begin
  for r in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', r.tablename);
  end loop;
end $$;

------------------------------------------------------------------------------------------------------------------
-- Verification (run after the migration; expect the numbers noted):
--   select count(*) from public.payments where status <> 'ok';                  -- only refunded legacy rows, usually 0
--   select count(*) from public.users where age_confirmed_at is not null;       -- = users that ever pressed "18+" (from funnel_progress)
--   select sales_stage, count(*) from public.users group by 1 order by 2 desc;  -- 'age_denied' appears, 'opted_out' shrinks
--   select proname from pg_proc where proname in ('process_stars_payment_v2','reserve_checkout','track_event',
--          'bump_daily_count','audience_snapshot','claim_delivery','refund_payment_db','recover_stale_jobs');  -- 8 rows
------------------------------------------------------------------------------------------------------------------
