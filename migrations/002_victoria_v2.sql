-- Victoria 2.0: ADDITIVE changes to existing v4 tables. Apply AFTER 001_victoria_v4.sql.
-- Snapshot/backup the Supabase database first. Does NOT alter payments or access_grants.
begin;
select pg_advisory_xact_lock(hashtext('victoria-v2-onboarding'));

alter table public.users add column if not exists country_code text;

-- v4 accepted 8 languages. Extend accepted UI languages with Polish.
alter table public.users drop constraint if exists users_lang_v4_check;
alter table public.users drop constraint if exists users_lang_v2_check;
alter table public.users add constraint users_lang_v2_check
    check (lang in ('ru','en','uk','de','es','fr','it','pl','pt'));

-- The country field is explicitly selected by users; do not populate it from language.
-- Legacy onboarding_complete states are retained to avoid interrupting existing customers.

create index if not exists users_country_v2_idx
    on public.users(country_code) where country_code is not null;

-- Start tracking without creating marketing follow-up jobs when disabled.
create or replace function public.v2_start(p_uid bigint) returns void
language plpgsql set search_path=public as $$
begin
 update public.users
 set first_bot_start_at=coalesce(first_bot_start_at,now())
 where user_id=p_uid;
end $$;
commit;
