-- Already confirmed from the schema dump of the live database (users has no sales_stage CHECK; traffic_commissions.payment_id is UNIQUE;
-- traffic_partners.telegram_user_id is NOT NULL; payments columns match 003; chat_unlocks has no revoked_at yet; chat_unlocks.payment_id is
-- UNIQUE and gets NULLable in section K). The queries below re-check the rest on the copy, and anything that changed since the dump.
-- READ-ONLY. Run on the COPY BEFORE 003_release.sql (it changes nothing). Each block answers one assumption that
-- 003 / self_test.sql make about the existing schema and that could not be checked offline (no Postgres was available).
-- Paste the output of every block back for review. Syntax was not executed against Postgres either: if a block
-- errors, send the error text, it is a typo in this helper, not in your database.

-- 1. Constraints on the tables 003 touches. Expect: chat_unlocks has a unique (user_id, profile_id) (003 replaces it with a partial one);
--    traffic_commissions has a unique on payment_id (process_stars_payment_v2 uses ON CONFLICT (payment_id));
--    users.sales_stage has NO check that forbids 'age_denied'; payments.plan / currency checks are listed.
select conrelid::regclass as tbl, conname, contype, pg_get_constraintdef(oid) as def
from pg_constraint
where conrelid in ('public.users'::regclass, 'public.payments'::regclass, 'public.chat_unlocks'::regclass,
                   'public.boosts'::regclass, 'public.traffic_commissions'::regclass, 'public.traffic_partners'::regclass)
order by 1, 2;

-- 2. Unique indexes (a plain unique index on chat_unlocks(user_id, profile_id) that is NOT a constraint would survive 003 and block a re-buy after a refund).
select tablename, indexname, indexdef
from pg_indexes
where schemaname = 'public' and tablename in ('chat_unlocks', 'boosts', 'traffic_commissions', 'payments') and indexdef ilike '%unique%'
order by 1, 2;

-- 3. NOT NULL columns without a default: every INSERT done by the RPCs / self_test must provide them.
--    Expect only columns that 003 / the RPCs / self_test fill (users: user_id; payments: user_id, telegram_charge_id, stars, ...).
select table_name, column_name, data_type
from information_schema.columns
where table_schema = 'public'
  and table_name in ('users', 'payments', 'traffic_partners', 'traffic_commissions', 'automation_jobs', 'profiles', 'chat_unlocks', 'boosts')
  and is_nullable = 'NO' and column_default is null and is_identity = 'NO' and is_generated = 'NEVER'
order by table_name, ordinal_position;

-- 4. Types of the keys that new tables reference (users.user_id, profiles.id, payments.id must match the FK columns in 003 sections C and E).
select table_name, column_name, data_type
from information_schema.columns
where table_schema = 'public'
  and ((table_name = 'users' and column_name = 'user_id') or (table_name = 'profiles' and column_name = 'id')
    or (table_name = 'payments' and column_name in ('id', 'user_id', 'refunded_at', 'plan', 'telegram_charge_id'))
    or (table_name = 'traffic_partners' and column_name in ('code', 'telegram_user_id', 'commission_pct')))
order by table_name, column_name;

-- 5. What depends on the tables that section I moves to schema "legacy". Views / functions / triggers listed here would break or follow the move.
with moved(t) as (values ('memories'), ('pending_replies'), ('call_requests'), ('call_requests_archive'), ('manual_offer_drafts'),
                         ('messages_archive'), ('events_archive'), ('automation_errors_archive'), ('telegram_updates'), ('v4_state'))
select 'view' as kind, c.relname::text as moved_table, v.relname::text as dependent
from pg_depend d
join pg_rewrite r on r.oid = d.objid
join pg_class v on v.oid = r.ev_class
join pg_class c on c.oid = d.refobjid
join moved on moved.t = c.relname
where c.relnamespace = 'public'::regnamespace and v.oid <> c.oid
union
select 'function', moved.t::text, p.proname::text
from pg_proc p, moved
where p.pronamespace = 'public'::regnamespace and p.prosrc ilike '%' || moved.t || '%'
union
select 'trigger', c.relname::text, tg.tgname::text
from pg_trigger tg
join pg_class c on c.oid = tg.tgrelid
join moved on moved.t = c.relname
where c.relnamespace = 'public'::regnamespace and not tg.tgisinternal
order by 1, 2, 3;

-- 6. Foreign keys that point INTO the moved tables (the FK moves with them, but you should know about it).
select conrelid::regclass as from_table, conname, confrelid::regclass as to_table
from pg_constraint
where contype = 'f' and confrelid::regclass::text in ('memories', 'pending_replies', 'call_requests', 'call_requests_archive', 'manual_offer_drafts',
      'messages_archive', 'events_archive', 'automation_errors_archive', 'telegram_updates', 'v4_state');

-- 7. Anything on anon / authenticated keys? 003 section J turns on RLS everywhere: a policy-less table is invisible to those roles.
--    Existing policies (should be none or known):
select schemaname, tablename, policyname, roles, cmd from pg_policies where schemaname = 'public' order by 2, 3;

-- 8. Row counts you should compare with the PREFLIGHT notices of 003.
select 'users' as t, count(*) from public.users
union all select 'payments', count(*) from public.payments
union all select 'chat_unlocks', count(*) from public.chat_unlocks
union all select 'boosts', count(*) from public.boosts;
