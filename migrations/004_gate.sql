-- 004_gate.sql : entry gate (welcome + "subscribe and check"), delayed first "crush" message, welcome-text A/B test.
-- Additive and idempotent: safe to run again, also on top of the first version of this file.
-- Run AFTER 003_release.sql (already applied in production) and BEFORE deploying this code version.

-- !! The first version of this file put a CHECK on users.experiment_variant. Existing users hold the value 'legacy' there, and Postgres
-- !! re-checks a CHECK on every UPDATE of such a row (NOT VALID only skips the old rows at creation), so every update of those users
-- !! failed. Drop it. experiment_variant is left alone; the welcome-text variant now lives in its own column.
alter table public.users drop constraint if exists users_experiment_variant_chk;
drop index if exists public.users_experiment_variant_idx;

alter table public.users add column if not exists gate_passed_at timestamptz;
alter table public.users add column if not exists gate_variant text;           -- 'a' | 'b' | 'c' = the welcome text this user was shown

do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'users_gate_variant_chk') then
    alter table public.users add constraint users_gate_variant_chk check (gate_variant is null or gate_variant in ('a', 'b', 'c'));
  end if;
end $$;

create index if not exists users_gate_variant_idx on public.users (gate_variant) where gate_variant is not null;

-- Rollback (only if needed):
--   alter table public.users drop constraint if exists users_gate_variant_chk;
--   drop index if exists public.users_gate_variant_idx;
--   alter table public.users drop column if exists gate_variant, drop column if exists gate_passed_at;
