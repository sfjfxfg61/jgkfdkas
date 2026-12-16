# Vika bot (Telegram Stars)

Telegram bot (aiogram 3, Supabase/PostgreSQL, aiohttp health endpoint, Render) for an 18+ dating / chat niche, monetized **only** with Telegram Stars (`XTR`).
Release package, revision 4 (entry gate + Boost-first monetization; needs `migrations/004_gate.sql`). Release steps: `RELEASE_CHECKLIST.md`. Current state and open items: `HANDOFF.md`.

## Product

**Profile.** Photo + name + bio. Buttons: ❤️ Like · Next · ✉️ Leave a message · ⚠️ Report. No prices, no boost button, no channel link on it. A profile without copy in the user's language is shown completely in English; without English copy (or contact / photo) it is hidden.
**Start.** `/start` -> 18+ question -> welcome text (A/B/C, `users.experiment_variant`) with [Subscribe] (`STORIES_CHANNEL_URL`) and [Check access]. The first tap on Check shows "Checking..." for `GATE_CHECK_DELAY_SEC` and opens the feed; it is a soft check (the channel link is a join-request link, membership cannot be verified). `FIRST_LIKE_DELAY_SEC` (120) later the worker sends the "new crush" message: *<profile> viewed your profile and liked it* with [Like back] [Write a message] [Next]. Nothing says "liked" before that.
**Like -> match -> Boost.** A like goes to the admin (Approve / Decline). Approve = the user gets the profile with the Boost text and three tiers (`BOOST_TIERS`, default `250:1,500:7,1000:30`), "Leave a message", Report. Decline is silent. An active Boost is not tied to a profile: any approved like then shows "Open chat" (the profile's `chatter_username`, else `OPERATOR_DM_USERNAME`). The old per-profile DM (`UNLOCK_PRICE`) is only sold with `UNLOCK_ENABLED=true`.
**Message in the bot.** "Leave a message" -> the user types once -> the admin gets a card (with DM / BOOST priority lines) -> the admin replies to that card and the text reaches the user as the profile. The bot stores no chat history; it only remembers for a few minutes which profile the next text is for.
**Boost.** Perks promised in the copy: messages always on top, access to content and photos outside the public profile, priority in matching. The first two must be delivered by the chatter / admin (`boosts`: `ends_at > now() and revoked_at is null`). Also offered as its own message after every `BOOST_PROMO_EVERY`-th profile. One boost at a time. `/likes` lists pending likes boosted-first.
**18+.** Asked on `/start`. "No" -> a warning and the question again, as often as needed (nothing is closed). Self-declaration.
**Stories channel (separate product, own payments).** Promoted only through the entry gate (the old periodic promo is off: `STORIES_PROMO_ENABLED=false`). Gate skipped when `GATE_ENABLED=false`, no link is set, or the user's language is not in `STORIES_CHANNEL_LANGS`.
**Every message a user sends reaches the admin** (`mirror.py`): texts, photos, voice, stickers, files; also those of paused users, users before 18+ / the gate, and over the daily cap. Only commands (/start ...) and throttled spam are not mirrored. Reply to the card (or to the copied media) with text, photo, voice, sticker... to answer as the profile.
**Refunds** are manual only (`/refund`, two steps), `/paysupport` promises nothing. Copy never calls the persona or the service a bot / AI / assistant, never states unverifiable facts, never shows `/commands` on funnel screens (tests enforce it).

User commands: `/start`, `/lang`, `/paysupport`, `/terms` (menu), `/stop`, `/help`. Languages: full copy in **en, de, uk, ru**; any other client language gets a whole English screen.

## Environment variables

See `.env.example` (single source) and section 2 of `HANDOFF.md`. Required: `BOT_TOKEN`, `SUPABASE_URL`, `SUPABASE_KEY` (service_role), `ADMIN_ID`.
Set in practice: `OPERATOR_DM_USERNAME`, `SUPPORT_CONTACT`, `STORIES_CHANNEL_URL`, `STORIES_CHANNEL_LANGS`. Prices: `UNLOCK_PRICE`, `BOOST_TIERS`, `BOOST_PROMO_EVERY`; promo: `PROMO_DELAY_MINUTES`, `PROMO_REPEAT_DAYS`, `PROMO_MIN_GAP_DAYS`.
Deprecated and ignored with a warning (delete them in Render): `PRIVATE_CHANNEL_ID`, `PRIVATE_CHANNEL_URL`, `PUB_LINK_*`, `VIP_PROMOS_ENABLED`, `CHATTER_IDS`, `STARS_PRICE`, `ACCESS_DAYS`, `PLANS_JSON`, `PITCH_PLANS`, `EXPIRED_PLAN`, `WARMUP_QUESTIONS`, `HANDOFF_HOURS`, `HANDOFF_RETURN_ENABLED`, `AGE_RETRY_COOLDOWN_HOURS`, `BOOST_PRICE`, `BOOST_DAYS`, `PROMO_DELAY_HOURS`.

## Hosting on the free Render plan

* The service is a web service: `main.py` starts the aiohttp health endpoint (`/` and `/health`, GET and HEAD) on `$PORT` and runs aiogram long polling in the same process.
* Render spins a free web service down after 15 minutes without inbound HTTP traffic; long polling is outbound and does not count. Keep it awake with an external pinger (UptimeRobot, interval 5 min) on `https://<service>.onrender.com/health`.
* The 750 free instance hours per month are shared by the whole Render workspace: one always-on service fits, two do not.
* The filesystem is ephemeral and Render may restart the service at any time: the payment WAL file in `/tmp` is only a last resort; the real safety nets are the `payment_inbox` table, `retry_pending` and the reconcile against Telegram's Stars ledger.
* Telegram holds undelivered updates for up to 24 hours while the bot is down, so a short restart delays messages but does not lose them. A payment started while the process is down fails at `pre_checkout` (no money moves).

## Admin (`ADMIN_ID` only; `/admin` prints this list)

* Profiles: `/profiles` · `/newprofile <slug>` · `/pset <slug> name|bio <lang> <text>` · `/pset <slug> contact <username|->` · `order <n>` · `active on|off` · `/pshow <slug> [lang]` · `/pdel <slug>` (hidden instead of deleted when it has history). Photo: send it with the slug as caption (or tap the profile button).
* Users: `/block <id>` · `/unblock <id>` (the bot ignores a blocked user) · `/grant unlock <id> <slug>` · `/grant boost <id> <days>` (no payment is created, so no revenue / commission) · `/user <id>` (with pause / resume buttons).
* Start and money: `/adminreset [id]` (replay the real /start from zero; payments stay) · `/adminstart [en|de|uk|ru] [a|b|c]` (the start as a new user sees it, nothing saved; Boost buttons open a REAL invoice, refund it) · `/adminexit` · `/gatestats` (welcome texts A/B) · `/payments [n]`.
* Queue: `/likes` (pending, boosted first) · reply to a message card to answer as the profile · `/tickets` · `/reply <id> <text>` · `/reports`.
* Money and stats: `/stats [days]` · `/sources` · `/partners` · `/payout <code> <stars>` · `/audience` (total, active, inactive, blocked the bot; history never reset) · `/refund <payment_id>`.
* Anything odd (unknown payload, double unlock, DB down) is flagged **NEEDS MANUAL REVIEW** with the charge id.

## Reliability

* `pre_checkout` is one RPC (`reserve_checkout`): validates payload, currency, amount, payer, availability and blocks a parallel invoice for the same item.
* A receipt is written to `payment_inbox` BEFORE processing; `process_stars_payment_v2` records payment + unlock/boost + invoice + partner commission in one transaction, idempotent per charge id.
* Delivery (user message + admin note) is flagged and leased; `retry_pending`, `redeliver` and the Stars-ledger reconcile repair anything missed.
* Reminders (`automation_jobs`): at most 3, inside a time window, 20 h minimum gap between any two proactive messages, skipped for blocked / paused / opted-out users.
* Partner commission only for valid `ok` payments; never for review / refunded / self-referral.

## Database

`migrations/001_vika_unlock_boost.sql` and `003_release.sql` (already applied) and **`migrations/004_gate.sql`** (new: `users.gate_passed_at`, variant constraint; run BEFORE deploying this revision). Earlier: `003_release.sql` (the one release migration: idempotent, additive, nothing deleted; legacy tables are MOVED to schema `legacy`; the pre-release user stages are frozen in `legacy.users_stage_before_release`; section K adds `profile_likes`, `users.banned_at` and nullable `payment_id` + `source` for manual grants). Old rows in `messages` stay untouched; the bot no longer writes there.
`002_rls_optional.sql.superseded` is history only (RLS is section J of 003).

## Tests (no network, no database)

`python -m unittest discover -s tests` (122) · `python tests/step2_behaviour.py` (5 checks) · `python tests/check_references.py` · `python tests/check_names.py` · `python tests/render_screens.py` (writes `SCREENS.md`).
SQL, run on a COPY only: `tests/sql/schema_assumptions.sql` (read-only, BEFORE 003) and `tests/sql/self_test.sql` (AFTER 003, rolls back).
