-- 004_gate.sql : entry gate (welcome + "subscribe and check"), delayed first "crush" message, welcome-text A/B test.
-- Additive and idempotent. Run AFTER 003_release.sql (already applied in production) and BEFORE deploying this code version.
-- Not executed anywhere by the author: rehearse on a copy first.

alter table public.users add column if not exists gate_passed_at timestamptz;

-- users.experiment_variant already exists (text, nullable): it now holds the welcome-text variant ('a' | 'b' | 'c').
-- Constrain it so a typo can never create a fourth, invisible variant. NOT VALID keeps old rows (if any) untouched.
do $$
begin
  if not exists (select 1 from pg_constraint where conname = 'users_experiment_variant_chk') then
    alter table public.users
      add constraint users_experiment_variant_chk
      check (experiment_variant is null or experiment_variant in ('a', 'b', 'c')) not valid;
  end if;
end $$;

-- Per-variant statistics read users by variant: a partial index keeps that cheap.
create index if not exists users_experiment_variant_idx on public.users (experiment_variant) where experiment_variant is not null;

-- Rollback (only if needed):
--   alter table public.users drop constraint if exists users_experiment_variant_chk;
--   drop index if exists public.users_experiment_variant_idx;
--   alter table public.users drop column if exists gate_passed_at;
