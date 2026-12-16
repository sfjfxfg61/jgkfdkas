# SQL smoke test (real Postgres, no Supabase needed)
`pip install pgserver`, then run `base_schema.sql` (the tables that exist before 001), `migrations/001`, `003`, `004` in that order,
and call `process_stars_payment_v2`, `reserve_checkout`, `refund_payment_db` as in `payments_scenario.sql`.
Checked on 2026-12-16: all migrations apply cleanly; a 30-day boost (1000 ⭐) is granted for 30 days; a repeated charge is a duplicate; a second
boost while one is active is recorded as `review` (never silently stacked); refund revokes the boost and voids the 30 % partner commission.
