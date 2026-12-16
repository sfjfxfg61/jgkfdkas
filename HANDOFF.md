# Vika bot: handoff (revision 3)

Telegram Stars (XTR) bot, aiogram 3 + Supabase (supabase-py, service_role) + aiohttp health endpoint, free Render + external pinger on `/health`.
Archive layout and commands: `README.md`. Release steps: `RELEASE_CHECKLIST.md`. All user-facing screens: `SCREENS.md` (generated).
Nothing has been applied to production. `003_release.sql`, `tests/sql/*.sql` and the real Telegram API were never executed (no Postgres / network where this was built).

## Decisions in force (from the owner)
1. **18+:** "No" -> warning + the question again, forever; never closed. 18+ is a self-declaration.
2. **Profile:** only like / next / leave a message / report. No prices, boost or channel buttons on it.
3. **Like -> admin approves -> match -> DM for `UNLOCK_PRICE` (100 ⭐) per profile**; the DM invoice exists only after an approved like. Declined = silent. The chat itself is outside the bot, on the profile's own account (`profiles.chatter_username`, else `OPERATOR_DM_USERNAME`).
4. **Messages in the bot** go to the admin, who answers by replying to the card; no chat history is stored (the bot stopped writing to `messages`; old rows stay).
5. **Boost:** `BOOST_TIERS` (default 250 ⭐/1 day, 1000 ⭐/7 days), one active at a time, offered as its own message after the first like and then every `BOOST_PROMO_EVERY` (5) profiles. Priority = ordering and labels in the admin's queue (`/likes`, cards). The dialog side must read `boosts` (`ends_at > now() and revoked_at is null`) if it needs the priority elsewhere.
6. **Admin panel:** `/admin` lists profile CRUD (`/newprofile`, `/pset`, `/pshow`, `/pdel`, photo by caption), `/block` `/unblock`, `/grant unlock|boost` (no payment row, no revenue), `/likes`.
7. **Languages:** en, de, uk, ru; one language per screen; a profile without full copy in the user's language shows entirely in English; without English copy it is hidden.
8. **Stats:** `/audience` (total / active / inactive / blocked the bot; history never reset); no "groups" metric (private chats only).
9. **Stories channel:** separate product; the bot only promotes it (first `PROMO_DELAY_MINUTES` = 15 after 18+, then every `PROMO_REPEAT_DAYS` = 2), only with `STORIES_CHANNEL_URL` and `STORIES_CHANNEL_LANGS`; no old fallbacks.
10. **Money:** refunds manual only; `/paysupport` promises nothing; partner commission only for valid `ok` payments; payments are never lost (inbox, retries, reconcile).

## Database (one migration: `migrations/003_release.sql`, idempotent, additive; legacy tables moved to schema `legacy`)
Sections P preflight · A0 snapshot · A users · B payments · C invoices · D payment_inbox · E support_tickets · F constraints/columns/indexes · G RPCs · **K likes, admin ban, manual grants** · H permissions · I legacy move · J RLS.
Revision 3 fixed section F (columns before the partial unique index) and checked 003 against the live schema dump.
New in K: `profile_likes`, `users.banned_at`, `chat_unlocks/boosts.payment_id` NULLable + `source` ('paid'|'admin').

## Not verified / limits
- Never executed: 003, self_test (now with a likes / ban / grants block), schema_assumptions, Telegram calls (refund, ledger, invoices, `my_chat_member`, ForceReply, photo send), PostgREST behaviour of `.or_()`, `.is_("null")`, `.not_.is_()`, `upsert(ignore_duplicates)` (used for likes and jobs).
- The "leave a message" state lives in memory (15 min): a restart of the free Render instance forgets which profile the next text was for; the user is then told how to leave a message again.
- Several admins are not supported (every card goes to `ADMIN_ID`). One reminder time zone. Payouts are manual. Stats read whole period tables in Python (fine at current size).
- Free Render: spin-down without the pinger, restarts at any time, 750 shared hours/month, `/tmp` WAL is not a backup.
- `/terms` text is the owner's to approve (see README / SCREENS.md section 13).

## Open for the owner
Real Vika photo + bio in 4 languages + contact; `SUPPORT_CONTACT`; `STORIES_CHANNEL_URL` / `LANGS`; approve the Terms text; the dialog side's use of `boosts`; a retention rule for `events`.

## Revision 4 (entry gate, Boost-first)
- Apply `migrations/004_gate.sql` before deploying. New env (all optional): `UNLOCK_ENABLED` (false), `GATE_ENABLED` (true), `GATE_CHECK_DELAY_SEC` (1.5), `FIRST_LIKE_DELAY_SEC` (120), `GATE_MIN_SAMPLES` (30), `GATE_EXPLORE_PCT` (20), `STORIES_PROMO_ENABLED` (false). `BOOST_TIERS` default is now `250:1,500:7,1000:30`; `OPENER_ENABLED` default is now false.
- "Check access" does not verify membership (private join-request link). Real signal: `channel_join_request` events, only if the bot is an admin of the channel with the invite right.
- Open owner decisions: the copy says "she has many incoming messages" (unverifiable) and promises content/photos outside the public profile: the chatter must deliver them. Existing users also pass the gate once (no back-fill).
- Not executed against a real Telegram / Supabase: first live run on small traffic, test the whole path with `/adminstart`.

## Revision 4.1
- `mirror.py`: outer middleware after the throttle, every private user message is copied to the admin (paused users, pre-18+, daily cap, media included); `matching.admin_reply` answers with any content type. `/adminreset` replays the real /start for a test account.
- Fixed: `/stats` and the A/B stats paged `funnel_progress` by a non-unique key (rows lost or repeated above 1000 rows): `fetch_all` now takes a composite key.
- Boost bought while no chat link is configured: the buyer is told the link is coming and an `auto_nolink` ticket is opened.
- SQL migrations 001/003/004 and the payment functions were run on a real local Postgres (`tests/sql_smoke`).

## Revision 4.2 (no silent /start)
- `/start` answers even when bookkeeping (track / promo scheduling) fails; a paused user still gets no bot answer, but the admin account is never locked out by a pause.
- `flows._send_text`: a Telegram "can't parse entities" error is retried as plain text instead of ending in silence.
- Global `@router.errors()` handler in main.py: any handler crash gives the user a short "try again" and sends the admin one alert per minute per error kind (full traceback stays in the Render logs).

## Revision 4.3 (hotfix: legacy users could not be updated)
- Production error `users_experiment_variant_chk` (23514): the first 004 put a CHECK on `users.experiment_variant`, but existing users hold `'legacy'` there and Postgres re-checks a CHECK on every UPDATE (NOT VALID only skips old rows at creation). Every update of such a user failed (/start, last_active). The new 004 drops that constraint and adds `users.gate_variant` for the welcome-text variant; the code uses `gate_variant`. `experiment_variant` is untouched.
- Lesson: the SQL smoke test now has to include a legacy-shaped user (`tests/sql_smoke/legacy_user.sql`).
