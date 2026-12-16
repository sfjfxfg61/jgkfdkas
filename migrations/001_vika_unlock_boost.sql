-- 001: profiles, chat unlocks, boosts, reports, atomic Stars payment RPC.
-- Run in Supabase SQL editor BEFORE deploying the new code. Safe to re-run (IF NOT EXISTS / ON CONFLICT).

create table if not exists public.profiles (
  id bigint generated always as identity primary key,
  slug text not null unique check (slug ~ '^[a-z0-9_]{2,24}$'),
  is_anchor boolean not null default false,
  active boolean not null default true,
  sort_order integer not null default 100,
  chatter_username text,                         -- NULL => falls back to OPERATOR_DM_USERNAME
  names jsonb not null default '{}'::jsonb,      -- {"en":"Vika","de":"Vika","uk":"Вікуся","ru":"Вика"}
  bio jsonb not null default '{}'::jsonb,
  photo_file_id text,
  created_at timestamptz not null default now()
);
create unique index if not exists profiles_one_anchor on public.profiles (is_anchor) where is_anchor;

create table if not exists public.chat_unlocks (
  id bigint generated always as identity primary key,
  user_id bigint not null references public.users(user_id),
  profile_id bigint not null references public.profiles(id),
  payment_id bigint not null unique references public.payments(id),
  created_at timestamptz not null default now(),
  unique (user_id, profile_id)
);

create table if not exists public.boosts (
  id bigint generated always as identity primary key,
  user_id bigint not null references public.users(user_id),
  payment_id bigint not null unique references public.payments(id),
  starts_at timestamptz not null default now(),
  ends_at timestamptz not null,
  created_at timestamptz not null default now()
);
create index if not exists boosts_user_end on public.boosts (user_id, ends_at desc);

create table if not exists public.reports (
  id bigint generated always as identity primary key,
  user_id bigint not null references public.users(user_id),
  profile_id bigint references public.profiles(id),
  screen text not null check (screen in ('profile','unlock','boost')),
  reason text not null check (reason in ('spam','inappropriate','payment','other')),
  status text not null default 'open' check (status in ('open','reviewed')),
  created_at timestamptz not null default now()
);
create index if not exists reports_user_recent on public.reports (user_id, created_at desc);
create index if not exists reports_open on public.reports (status, created_at desc);

alter table public.users add column if not exists stories_promo_at timestamptz;

-- Seed: Vika (anchor) + placeholders. Real bios / photos / chatter can be edited later.
insert into public.profiles (slug, is_anchor, sort_order, names, bio) values
('vika', true, 1, '{"en": "Vika", "de": "Vika", "uk": "Вікуся", "ru": "Вика"}'::jsonb,
  '{"en": "Warm, curious and a little playful. Loves late-night chats, good music and spontaneous plans.", "de": "Herzlich, neugierig und ein bisschen verspielt. Liebt späte Gespräche, gute Musik und spontane Pläne.", "uk": "Тепла, цікава й трохи грайлива. Любить нічні розмови, гарну музику та спонтанні плани.", "ru": "Тёплая, любознательная и немного игривая. Любит ночные разговоры, хорошую музыку и спонтанные планы."}'::jsonb),
('anya', false, 10, '{"en": "Anya", "de": "Anya", "uk": "Аня", "ru": "Аня"}'::jsonb,
  '{"en": "Easygoing and funny. Coffee first, deep talks second.", "de": "Locker und witzig. Erst Kaffee, dann tiefe Gespräche.", "uk": "Легка на підйом і з почуттям гумору. Спочатку кава, потім глибокі розмови.", "ru": "Лёгкая на подъём и с чувством юмора. Сначала кофе, потом глубокие разговоры."}'::jsonb),
('mila', false, 20, '{"en": "Mila", "de": "Mila", "uk": "Міла", "ru": "Мила"}'::jsonb,
  '{"en": "Dreamy and a bit shy at first, but opens up fast.", "de": "Verträumt und anfangs etwas schüchtern, aber sie taut schnell auf.", "uk": "Мрійлива і спочатку трохи сором''язлива, але швидко відкривається.", "ru": "Мечтательная и поначалу немного застенчивая, но быстро раскрывается."}'::jsonb),
('sofi', false, 30, '{"en": "Sofi", "de": "Sofi", "uk": "Софі", "ru": "Софи"}'::jsonb,
  '{"en": "Bold, confident and always up for something new.", "de": "Mutig, selbstbewusst und immer offen für Neues.", "uk": "Смілива, впевнена і завжди готова до нового.", "ru": "Смелая, уверенная и всегда готова к новому."}'::jsonb)
on conflict (slug) do nothing;

-- Atomic, idempotent payment processing: payment + unlock/boost + partner commission in ONE transaction.
-- A repeated charge_id returns {"status":"duplicate"} and changes nothing.
create or replace function public.process_stars_payment(
  p_user_id bigint, p_charge_id text, p_payload text, p_amount integer, p_currency text,
  p_kind text, p_profile_id bigint, p_boost_days integer
) returns jsonb
language plpgsql security definer set search_path = public as $$
declare
  v_user public.users%rowtype;
  v_partner public.traffic_partners%rowtype;
  v_pay_id bigint;
  v_ends timestamptz;
  v_status text := 'ok';
  v_comm integer;
  v_code text;
begin
  select * into v_user from public.users where user_id = p_user_id for update;
  if not found then
    return jsonb_build_object('status', 'user_missing');
  end if;

  if p_kind = 'boost' then
    v_ends := greatest(now(), coalesce((select max(ends_at) from public.boosts where user_id = p_user_id), now()))
              + make_interval(days => greatest(p_boost_days, 1));
  end if;

  insert into public.payments (user_id, telegram_charge_id, payload, amount, currency, plan, market,
                               pricing_variant, duration_days, entitlement_until)
  values (p_user_id, p_charge_id, p_payload, p_amount, p_currency, p_kind, v_user.market, v_user.pricing_variant,
          case when p_kind = 'boost' then p_boost_days else 0 end, v_ends)
  on conflict (telegram_charge_id) do nothing
  returning id into v_pay_id;

  if v_pay_id is null then
    return jsonb_build_object('status', 'duplicate');
  end if;

  if p_kind = 'unlock' then
    if not exists (select 1 from public.profiles where id = p_profile_id) then
      v_status := 'review_profile_missing';
    else
      insert into public.chat_unlocks (user_id, profile_id, payment_id)
      values (p_user_id, p_profile_id, v_pay_id)
      on conflict (user_id, profile_id) do nothing;
      if not found then
        v_status := 'review_already_unlocked';
      end if;
      update public.users set sales_stage = 'chatting' where user_id = p_user_id;
    end if;
  elsif p_kind = 'boost' then
    insert into public.boosts (user_id, payment_id, starts_at, ends_at) values (p_user_id, v_pay_id, now(), v_ends);
  else
    v_status := 'review_unknown_kind';
  end if;

  update public.users set is_paid = true, last_payment_at = now(), updated_at = now() where user_id = p_user_id;

  if p_currency = 'XTR' then
    select * into v_partner from public.traffic_partners
      where code = lower(coalesce(v_user.ref, '')) and active limit 1;
    if found and v_partner.telegram_user_id <> p_user_id then
      v_comm := floor(p_amount * v_partner.commission_pct / 100)::integer;
      insert into public.traffic_commissions (partner_id, payment_id, user_id, gross_stars, commission_pct, commission_stars)
      values (v_partner.id, v_pay_id, p_user_id, p_amount, v_partner.commission_pct, v_comm)
      on conflict (payment_id) do nothing;
      v_code := v_partner.code;
    end if;
  end if;

  return jsonb_build_object('status', v_status, 'payment_id', v_pay_id, 'ends_at', v_ends,
                            'partner_code', v_code, 'commission_stars', v_comm,
                            'commission_pct', case when v_code is null then null else v_partner.commission_pct end);
end $$;

revoke all on function public.process_stars_payment(bigint, text, text, integer, text, text, bigint, integer) from public, anon, authenticated;
grant execute on function public.process_stars_payment(bigint, text, text, integer, text, text, bigint, integer) to service_role;

-- Legacy stage cleanup (old funnel stages -> new 'browsing'); old channel buyers keep is_paid but are just browsing now.
update public.users set sales_stage = 'browsing'
  where sales_stage in ('warm_1','warm_2','warm_3','pitched','expired','dm_handoff','paid');
update public.users set human_takeover_until = null
  where human_takeover_until is not null and automation_paused = false;
update public.automation_jobs set status = 'cancelled'
  where status = 'pending' and job_type = 'handoff_return';
