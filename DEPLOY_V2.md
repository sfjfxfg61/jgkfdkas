# Victoria 2.0 — deployment checklist (reviewed copy, NOT deployed)

This archive is a modified copy of the uploaded `jgkfdkas-main (7).zip` project. The live Render/Supabase environments have **not** been changed.

## Confirmed from the supplied configuration screenshot

- `BOT_TOKEN`, `ADMIN_ID`, `SUPABASE_KEY`, `SUPABASE_URL` are present but hidden on the screenshot. **Never add these secrets to the ZIP, chat or GitHub.**
- `PRIVATE_CHANNEL_URL` has a numeric negative Telegram chat ID, which is the format this app expects. Its name is historical: it is **not** a public URL.
- Configured public channel keys: `PUB_LINK_RU`, `PUB_LINK_UK`, `PUB_LINK_EN`, `PUB_LINK_DE`, `PUB_LINK_ES`, `PUB_LINK_FR`.
- English, French and Spanish currently point to the same channel ID. That is **not** three separate translated channels.
- `VIP_PROMOS_ENABLED` defaults to **false**, so old automatic 50%-off VIP offers cannot undo the newly raised prices. Keep it false unless you intentionally restart promotional pricing.
- `PUB_LINK_IT`, `PUB_LINK_PL`, `PUB_LINK_PT` are absent. **Now they automatically use `PUB_LINK_EN`**. Any of the nine languages with an unset or empty `PUB_LINK_<LANG>` falls back to English. A specific channel always takes precedence. If `PUB_LINK_EN` itself is missing, the bot skips the optional channel prompt and goes to the home screen; it never fabricates a link.
- For numerical public channel IDs, the bot now creates ordinary **direct-join invitations** (no admin review). Existing configured literal `https://t.me/...` invitation URLs keep their previously defined Telegram join settings. The *paid private channel* continues using purchase-checked join requests.
- The screenshot has `FOLLOWUPS_ENABLED=true`. Set it to **`false`** during the first test: 1,607 historical reminders and a high block rate argue against promotional automation until measured. The new `render.yaml` uses `false`, but an existing Render environment value can override it.

## Important product semantics

The v4 source internally uses `secret`, `mistress`, `daddy` for products, with price keys `trial`, `forever`, `vip`.

- `secret` = 30-day private-channel access (not a 7-day legacy `trial`).
- `mistress` = 30-day channel access **and personal chat**; despite the pricing key `forever`, it is **not lifetime**. Do not advertise it as lifetime access.
- `daddy` = 30-day access to channel, personal messaging and calls under agreed terms.
- Historical `forever` purchases retain their original legacy grants. The new matrix does not modify any existing purchase.
- Personal messages and calls must actually be offered by the real model with her consent; don't promise unlimited or immediate availability without an operational arrangement.

## Price defaults for new offers

| Market | secret (Trial) | mistress (personal chat) | daddy (VIP + calls) |
| --- | ---: | ---: | ---: |
| UA/CIS/LATAM/Asia/Global | 250 | 500 | 1500 |
| EU/US | 250 | 1000 | 2500 |

**Check for existing `PRICE_MATRIX_JSON` in Render**. If defined, it overrides code defaults and may silently restore old prices. Remove/update the override intentionally; do not guess.

## Safe deployment order

1. Back up the Supabase database and take a snapshot of the live bot version. Ensure no other process polls the same token during deployment.
2. Leave the existing `migrations/001_victoria_v4.sql` intact. In Supabase SQL Editor apply **only the new** `migrations/002_victoria_v2.sql` to an existing v4 database. It adds `users.country_code`, enables Polish UI and adds `v2_start`; it does not alter payments, access grants or personal messages.
3. Update the Render code from this ZIP, retaining *existing secrets only on Render*.
4. Verify `FOLLOWUPS_ENABLED=false`, `VIP_PROMOS_ENABLED=false`, `PRIVATE_CHANNEL_URL` numeric ID and admin permissions. `PUB_LINK_*` values must be valid IDs/URLs for channels the bot administers.
5. Optional: configure `OPERATOR_ID` to the **Telegram ID of the real model**, if she will answer through this bot. She must open/start the bot first. The admin gets all inbound messages; operator gets an additional copy and can reply using `/send USER_ID message`. Operator has **no other admin permissions** by default. Access to sensitive user messages must be consensual and restricted.
6. Deploy a **single instance**. Check `/health` and `/metrics`.
7. With an unused test account: `/start` → confirm detected language → choose a country → optional public blog → two-button home. Repeat `/start`: no onboarding replay. Check `/settings` and Polish.
8. In prices, verify new Stars values for all markets. Verify that the HTML invoice descriptions match the actual access duration and VIP obligations.
9. Complete a test purchase of `secret`/`daddy` as appropriate, verify `successful_payment`, personal invite link, join-request approval and the access page. Validate duplicate payments do not duplicate grants, refunds/expiry respect other active rights, and VIP operator notification arrives.
10. Only then grow organic traffic and track completed checkouts, Stars per 100 entrants, block rate, and real workload for VIP.

## Technical differences

- `onboarding.py`: country ordering, pagination, country-to-market mapping.
- `v2_strings.py`: new flow translations for RU/EN/UK/DE/ES/FR/IT/PL/PT, plus Polish translations of legacy texts.
- `words.py`: nine supported languages.
- `main.py`: language confirmation, country selection, optional **direct-join** blog (with English fallback), two-button menu, `/settings`, post-purchase access instructions; VIP call request button within **My Access** (never in main menu) and `/call`; no automatic auto-reply to ordinary chat messages.
- `inbox.py`: all incoming messages still go to admin; optional `OPERATOR_ID` mirrors to the model.
- `config.py`: English blog fallback when a dedicated channel is unavailable; followups default false when not explicitly set.
- `catalog.py`: new price defaults; signed old invoices remain valid with their original amount and duration.
- `migrations/002_victoria_v2.sql`: additive migration required before deploying new code.

## Testing limitations

Source files were Python-syntax-checked and the standalone pricing, translations, country-page and signed-invoice compatibility logic was executed locally. The full aiogram/Telegram/PostgREST integration suite was **not** run here because `aiogram` is not installed and package downloads are unavailable. PostgreSQL migration, channel permissions, invoice checkout and actual Telegram message delivery require staging tests. Never call this a production-verified deployment until those pass.
