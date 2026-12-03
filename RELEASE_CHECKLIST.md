# Release checklist: one maintenance window

Nothing below touches the production Supabase until section B. Section A is rehearsal on a COPY.
SQL and the real Telegram API could not be executed while this was written: A.5 and C exist to cover exactly that.
Revision 3 (this one): `003_release.sql` section F was reordered (the columns `revoked_at` / `voided_at` are added BEFORE the partial unique index that uses them; rev. 1 would have failed there) and a new section K was added (likes, admin ban, manual grants). The funnel follows the product rules: 18+ is asked again after every "No"; a profile shows like / next / leave a message / report; a like is approved by the admin = match; DM costs `UNLOCK_PRICE` and only exists after a match; boost tiers (`BOOST_TIERS`); the bot keeps no chat history; periodic stories promo; admin panel for profiles / block / grants (`/admin`); `/terms` and `/help`.

## A. Before the window (no production changes)
1. **Render env** (see `.env.example`): BOT_TOKEN, SUPABASE_URL, SUPABASE_KEY (service_role), ADMIN_ID, OPERATOR_DM_USERNAME or
   `profiles.chatter_username` for Vika, SUPPORT_CONTACT, STORIES_CHANNEL_URL (non-expiring private invite link, no member limit),
   STORIES_CHANNEL_LANGS (empty = promo for ALL languages: set it on purpose), prices, `BOOST_TIERS`. Delete PRIVATE_CHANNEL_ID, PRIVATE_CHANNEL_URL, PUB_LINK_*, AGE_RETRY_COOLDOWN_HOURS, BOOST_PRICE, BOOST_DAYS.
   Free Render: create an UptimeRobot monitor (HTTP, 5 min) on `https://<service>.onrender.com/health` and make sure this is the ONLY free service in the Render workspace (750 free hours/month are shared).
2. **Content:** after deploy, in the admin chat: `/admin` shows every command. Vika: send her photo with the caption `vika`, then `/pset vika name <lang> …`, `/pset vika bio <lang> …` for en/de/uk/ru and `/pset vika contact <username>`. New models: `/newprofile <slug>` and the same `/pset` + photo. A profile is shown only with a contact, a photo and English name + bio; a language without full copy shows the whole card in English. `/pshow <slug> <lang>` previews it.
3. **Dependencies:** `requirements.txt` pins `aiogram>=3.13.1,<4` (has refund_star_payment, get_star_transactions, is_recurring).
4. **Local checks, all must pass:**
   `python -m unittest discover -s tests` (105 tests) · `python tests/step2_behaviour.py` · `python tests/check_references.py` ·
   `python tests/check_names.py` · `python tests/render_screens.py` (read `SCREENS.md` once, all four languages).
5. **Rehearsal on a copy:** restore a fresh backup into a NEW Supabase project, then
   0) run `tests/sql/schema_assumptions.sql` (read-only) and read every block: unique constraints, NOT NULL columns, key types, what depends on the tables that move to `legacy`;
   a) run `migrations/003_release.sql`, read the `PREFLIGHT` notices (users, payments, live subscriptions, payments that will be flagged review);
   b) run `tests/sql/self_test.sql` -> must end with `ALL SQL SELF-TESTS PASSED` (it rolls everything back);
   c) run the verification queries at the bottom of 003 and check by eye what `self_test.sql` does not cover: the back-fills of sections A and B (`age_denied_at`, `marketing_opt_out_at`, legacy payments flagged `review`) and the move to schema `legacy`; d) run the bot against the copy with a TEST bot token and walk through section C.
   Fix anything found, re-run from a fresh restore (a failed 003 must leave the copy unchanged: if it does not, say so before going on). Do not continue until a full clean pass.
6. Pick a low-traffic hour. Payments cannot be made while the service is stopped (pre_checkout is unanswered): that is why it is one short window.

## B. Window, production (about 15-30 minutes; only after A passed cleanly)
1. Stop the Render service. Take a FRESH backup / snapshot of the production database (note its name).
2. SQL editor: run `migrations/003_release.sql` once. Read the PREFLIGHT notices and make sure there is no error.
   If it stops with an error: do NOT deploy. The script is re-runnable; fix the cause and run it again.
3. Run the verification queries at the bottom of the file. Do not run `self_test.sql` on production.
4. Deploy this code with the env from A.1. Start the service. Watch the log: no `aiogram lacks ...` warning, no `no active profiles`,
   no exception at start-up. The admin receives no warning message.

## C. Smoke test (first on the rehearsal copy with a TEST token, then in production with small refundable Stars; use a second Telegram account)
1. `/start` -> 18+ question. Press "No" three times: every time the warning + the question come again, nothing is closed. Press "Yes" -> intro (5 buttons) -> the profile: like / next / leave a message / report, no prices anywhere.
2. Like: the admin receives the like card (Approve / Decline); the user's button becomes "Like sent"; the boost offer arrives as its own message after the FIRST like only. Pressing like again does nothing.
3. Before approval the DM cannot be bought (no invoice). Admin presses Approve -> the user gets "It's a match" with the profile, "Write in DM · 100 ⭐", "Leave a message", Report. Decline on another like: the user gets nothing.
4. DM: pay 100 ⭐ -> "<profile>: chat unlocked" + "Open chat · <profile>" opening the right @username; the admin note starts with MAX PRIORITY and has the context line. `/user <id>` shows payment `ok`.
5. Message: "Leave a message" -> type text -> the admin gets a card (with BOOST / MAX PRIORITY lines when true) -> reply to that card -> the text reaches the user as the profile, with a "Leave a message" button. Nothing is written to `messages` (`select count(*) from messages where created_at > now() - interval '1 hour'` stays 0).
6. Boost: offers appear after every 5th profile (needs 2+ visible profiles); tap a tier -> invoice with that price -> "Boost is on until ..."; with an active boost no more offers and a second purchase says it is active. `/likes` lists pending likes boosted-first.
7. Double payment: two invoices for the same profile, pay one, try the other: Telegram shows the busy/already error. No second charge.
8. `/paysupport` -> request is created; admin sees a card with the payments; `/reply <id> text` reaches the user.
9. `/refund <payment_id>` -> confirm -> Stars come back; `/user` shows `refunded`, the unlock is gone; after a refund the DM can be bought again (the like stays approved).
10. Partner: insert a partner row, open `/start?ref=<code>` with a new account, pay -> `/partners` shows earned (30%); refund -> earned drops to 0 and the commission is voided, not deleted; `/payout <code> 999` is refused.
11. Admin panel: `/newprofile test1` + `/pset` + photo -> `/profiles` shows it hidden until complete, then visible; `/pshow test1 ru` shows the English fallback when ru is missing; `/pdel test1` deletes it (or hides it if it has history). `/block <id>` -> the user gets no answers, `/unblock` -> works again. `/grant unlock <id> <slug>` -> the user gets "chat unlocked" and no revenue appears in `/stats`; `/grant boost <id> 3` works once (no stacking).
12. Block the bot from the test account -> `/audience` blocked +1 immediately; unblock -> -1; total never drops.
13. `/lang`: ru, uk, de, en, and a Telegram client set to Spanish: English whole screen, no mixed languages. Under a reminder: "Stop reminders" works. The stories promo (set `PROMO_DELAY_MINUTES=1` on the copy) arrives, and the next one is scheduled `PROMO_REPEAT_DAYS` later (`select dedupe_key, scheduled_at from automation_jobs where job_type='stories_promo'`).
14. `/terms` and `/help` answer in the user's language and `/terms` is in the command menu. `/stats` and `/sources` answer without error.

## D. After start-up (first 30 minutes, then daily for 2 days)
- After ~30 min the log shows a reconcile pass without warnings.
- `select count(*) from public.payment_inbox where status <> 'processed';` -> 0
- `select count(*) from public.payments where delivery_expected and (delivered_at is null or admin_notified_at is null);` -> 0
- `select count(*) from public.support_tickets where status = 'open';` -> only tickets you know about.
- `/stats 1`, `/audience`, `/partners` each morning; any `NEEDS MANUAL REVIEW` alert is handled the same day (refund or explain).

## E. Rollback
The release drops the old payment RPC and moves legacy tables, so old code does NOT run on the migrated database.
Rollback = restore the backup taken in B.1 + redeploy the previous code. Payments made after the window are in Telegram's ledger
(`getStarTransactions`): reconcile them by hand before restoring, or accept the manual booking.

## F. Free Render notes
- Pinger must be running before the window ends; after the deploy check `/health` answers 200 from outside.
- A redeploy briefly overlaps old and new instances: a `Conflict ... getUpdates` line in the log for a few seconds is normal; if it repeats for minutes, two instances are running.
- Render may restart the service at any time: after any restart look for the reconcile pass and `payment_inbox` open = 0.
- No `/tmp` file is relied upon for money: do not treat the WAL as a backup.

## G. Known limits (not defects)
- Reminders use ONE time zone (REMINDER_TIMEZONE) for everyone. - Stars are reported as recorded in the bot; Telegram's own fee / payout rate is not modelled.
- Partner payouts are recorded by `/payout`, the Stars are sent by you. - Telegram policies for 18+ content and Stars should be re-checked periodically.
- 18+ is a self-declaration. - The payment WAL file on Render's free disk does not survive a restart: the database inbox and the reconcile are the real safety nets.
- Priority is real where the bot controls it: pending likes are listed boosted-first (`/likes`), every admin card (like, message, payment) shows the DM / BOOST facts. How fast the model answers inside her own DM is outside the bot.
- A declined like is silent (the user keeps seeing "Like sent"). Manual grants (`/grant`) create no payment: they never count as revenue or commission.
- Several admins are not supported: every card goes to `ADMIN_ID`.
