-- Rows written by older versions must stay updatable after 004 (this is what broke production on 2026-12-16).
insert into users(user_id, experiment_variant) values (500, 'legacy');
update users set last_active_at = now() where user_id = 500;                         -- must succeed
update users set gate_variant = 'b', gate_passed_at = now() where user_id = 500;     -- must succeed
update users set gate_variant = 'z' where user_id = 500;                             -- must be rejected
