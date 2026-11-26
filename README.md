# Vika bot (Telegram Stars)

Telegram bot (aiogram 3 + Supabase/PostgreSQL) for the 18+ dating / chat niche, monetized **only** with Telegram Stars (`XTR`).

## Product

| What | Price | How it works |
|---|---|---|
| **Unlock chat** | `UNLOCK_PRICE` (100 ⭐) | One-time, per profile. After payment the user gets an "Open chat" button to the profile's chatter (`profiles.chatter_username`, fallback `OPERATOR_DM_USERNAME`); the admin gets a card with the details. |
| **Profile boost** | `BOOST_PRICE` (1000 ⭐) | One-time, `BOOST_DAYS` days (default 7) of priority in matching. Only one active boost at a time. |

* Vika (`profiles.is_anchor = true`) is the hook: she "liked" the user's profile. More profiles can be browsed with "Next profile".
* **18+ stories / photo packs are NOT sold in this bot.** That is a separate product with its own in-channel payments. The bot only shows a passive link on browse cards and sends **one** gentle promo per user (`stories_promo` job).
* No refunds and no access revocation are implemented (by design).
* Copy never calls the persona or the service an AI / assistant / bot.

## Flow

`/start` → 18+ confirmation → Vika's card (photo + like) → Unlock chat / Next profile / Boost / Report.
Languages: full copy in **en, de, uk, ru**; es/fr/it/pl/pt fall back to English as a whole screen (no mixing). `/lang` switches language.

## Environment variables

| Var | Required | Notes |
|---|---|---|
| `BOT_TOKEN`, `SUPABASE_URL`, `SUPABASE_KEY` (service_role), `ADMIN_ID` | yes | |
| `OPERATOR_DM_USERNAME` | recommended | Default chatter for profiles without `chatter_username` |
| `STORIES_CHANNEL_URL` | optional | 18+ stories channel link (promo only). Falls back to the old `PRIVATE_CHANNEL_URL` |
| `UNLOCK_PRICE` / `BOOST_PRICE` / `BOOST_DAYS` | optional | 100 / 1000 / 7 |
| `FOLLOWUPS_ENABLED`, `REMINDER_TIME`, `REMINDER_TIMEZONE` | optional | Reminders only inside an 11h window; defaults `true`, `10:00`, `Europe/Berlin` |
| `PROMO_DELAY_HOURS`, `PROMO_MIN_GAP_DAYS` | optional | 72h after 18+ confirmation; ≥3 days after the last proactive message |
| `REPORT_PER_HOUR`, `REPORT_PER_DAY` | optional | 3 / 5 per user |
| `DAILY_MESSAGE_LIMIT`, `RATE_BURST`, `RATE_WINDOW_SEC`, `PORT`, `PERSONA_NAME` | optional | `PERSONA_NAME` is only a fallback; names live in `profiles.names` |

Deprecated and ignored (safe to delete in Render): `PRIVATE_CHANNEL_ID`, `STARS_PRICE`, `ACCESS_DAYS`, `PLANS_JSON`, `PITCH_PLANS`, `EXPIRED_PLAN`, `WARMUP_QUESTIONS`, `HANDOFF_HOURS`, `HANDOFF_RETURN_ENABLED`, `PUB_LINK_*`, `CHATTER_IDS`.

## Deploy order

1. Run `migrations/001_vika_unlock_boost.sql` in the Supabase SQL editor (idempotent). Optional: `002_rls_optional.sql`.
2. Update env vars in Render (see above), deploy.
3. Send each profile photo to the bot from the admin account (see below).

## Admin

* Send a **photo** to the bot: it replies with the `file_id`. Caption = profile slug (e.g. `vika`) attaches it at once; without a caption tap the profile button to attach it.
* `/profiles` list profiles (photo ✅/❌, chatter) · `/reports` open reports · `/stats [days]` · `/sources [days]` · `/partners` · `/user <id>`.
* Change a chatter / name / bio / activity directly in the `profiles` table, e.g. `update profiles set chatter_username='vika_chat' where slug='vika';` (cache refreshes within 60 s).
* Each payment, boost, unlock and report notifies `ADMIN_ID`. Anything odd (unknown payload, double unlock, DB down) is flagged **NEEDS MANUAL REVIEW** with the charge id.

## Reliability

* Payments: `pre_checkout` validates payload/currency/amount/payer/availability; `process_stars_payment` (Postgres RPC) records payment + unlock/boost + partner commission in **one transaction**, idempotent per `telegram_charge_id`; the handler retries transient DB errors.
* Reminders (`automation_jobs`): respect `blocked`, `automation_paused`, `human_takeover_until`, `FOLLOWUPS_ENABLED`, the time window, a 20 h minimum gap between any two proactive messages, and max 3 reminders per chain.
* Reports: reason picker, rate-limited per user, stored in `reports`, admin notified with a "Reviewed" button.
