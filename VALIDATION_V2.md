# Victoria 2.0 — local validation results

Validation done on the uploaded source copy, without access to running Render or Supabase.

**Passed locally**
- Python parsing and `compileall` for all project Python modules.
- All nine language dictionaries have the required existing and new screen keys, including PL.
- Every country page produces unique codes; all configured countries are reachable.
- Country-market mapping tested with UA/DE/US/BR/OTHER.
- All seven new regional matrices have Trial priced at 250 Stars; VIP priced at 1500 or 2500 Stars.
- Every new `v4` signed invoice parses with the selected new price.
- Historical signed `simple1/simple2/simple3` invoice variants remain parseable with original prices.
- Checked that no bot token or Supabase credentials are added to the ZIP.
- English-channel fallback and channel-specific precedence verified across all nine languages.
- Direct-join blog invitation handler tested in isolation with a mocked Telegram bot; paid private links still require approval in source code.
- VIP call request now appears only within the paid access view (plus `/call`), never in the two-button top menu.

**Not verified in this environment**
- `aiogram` import and full pytest suite (package unavailable and external package installation blocked).
- Actual PostgreSQL migration execution (no test database configured).
- Telegram Bot API, actual Telegram Stars charge, invite-link creation and operator messages.
- Real-world delivery and VIP staffing arrangements.

**Before production**
- Back up database, apply `002_victoria_v2.sql`, deploy only one bot instance, run staging scenarios in `DEPLOY_V2.md`.
- Check `PRICE_MATRIX_JSON` overrides and set `FOLLOWUPS_ENABLED=false`, `VIP_PROMOS_ENABLED=false` for initial test.
