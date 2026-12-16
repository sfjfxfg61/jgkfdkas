create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
create table public.users (
  user_id bigint primary key, username text, first_name text,
  lang varchar default 'en', ref text default 'direct', is_paid boolean default false, created_at timestamptz default now(),
  style text not null default 'warm', is_premium boolean not null default false, market text not null default 'global',
  pricing_variant text not null default 'control', subscription_tier text not null default 'free',
  subscription_recurring boolean not null default false, subscription_canceled boolean not null default false, subscription_charge_id text,
  onboarding_complete boolean not null default false, proactive_enabled boolean not null default false, premium_until timestamptz,
  daily_message_count integer not null default 0, daily_message_date date not null default current_date, total_messages integer not null default 0,
  xp integer not null default 0, blocked boolean not null default false, last_active_at timestamptz not null default now(),
  last_proactive_at timestamptz, human_takeover_until timestamptz, updated_at timestamptz not null default now(),
  last_reminder_at timestamptz, reminder_stage smallint not null default 0, channel_member boolean not null default false,
  region_confirmed boolean not null default false, public_channel_member boolean not null default false, public_channel_lang text,
  public_channel_checked_at timestamptz, sales_stage text not null default 'new', last_offer_at timestamptz, last_checkout_at timestamptz,
  last_payment_at timestamptz, automation_paused boolean not null default false, admin_notes text, last_admin_reply_at timestamptz,
  subscription_payload text, vip_offer_expires_at timestamptz, acquisition_lang text, language_selected boolean not null default false,
  experiment_variant text, first_bot_start_at timestamptz, next_reminder_at timestamptz, assistant_messages bigint not null default 0,
  country_code text);
create table public.messages (id bigint generated always as identity primary key, user_id bigint not null references public.users(user_id),
  role text not null, content text not null, created_at timestamptz not null default now(), telegram_message_id bigint);
create table public.payments (id bigint generated always as identity primary key, user_id bigint not null references public.users(user_id),
  telegram_charge_id text not null unique, payload text not null, amount integer not null check (amount > 0), currency text not null default 'XTR',
  plan text not null default 'plus', market text not null default 'global', pricing_variant text not null default 'control',
  duration_days integer not null default 30, recurring boolean not null default false, refunded_at timestamptz, created_at timestamptz not null default now(),
  entitlement_until timestamptz, subscription_root text);
create table public.events (id bigint generated always as identity primary key, user_id bigint not null references public.users(user_id),
  event text not null, properties jsonb not null default '{}'::jsonb, created_at timestamptz not null default now());
create table public.automation_jobs (id bigint generated always as identity primary key, user_id bigint not null references public.users(user_id),
  job_type text not null, status text not null default 'pending', scheduled_at timestamptz not null, sent_at timestamptz,
  dedupe_key text not null unique, payload jsonb not null default '{}'::jsonb, last_error text, created_at timestamptz not null default now());
create table public.traffic_partners (id bigint generated always as identity primary key, telegram_user_id bigint not null unique,
  code text not null unique, display_name text not null, commission_pct numeric not null default 30, active boolean not null default true,
  created_at timestamptz not null default now(), updated_at timestamptz not null default now());
create table public.traffic_commissions (id bigint generated always as identity primary key, partner_id bigint not null references public.traffic_partners(id),
  payment_id bigint not null unique references public.payments(id), user_id bigint not null references public.users(user_id),
  gross_stars integer not null, commission_pct numeric not null, commission_stars integer not null, created_at timestamptz not null default now());
create table public.partner_payouts (id bigint generated always as identity primary key, partner_id bigint not null references public.traffic_partners(id),
  amount_stars integer not null, note text, created_at timestamptz not null default now());
create table public.funnel_progress (user_id bigint not null references public.users(user_id), event text not null, first_at timestamptz not null,
  last_at timestamptz not null, hits bigint not null default 1, primary key (user_id, event));
