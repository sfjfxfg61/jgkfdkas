-- 002 (optional, recommended): enable Row Level Security on every public table.
-- The bot uses the service_role key, which bypasses RLS, so it keeps working.
-- It blocks anything using the anon/authenticated keys. SKIP if another app of yours reads these tables with the anon key.
do $$ declare r record; begin
  for r in select tablename from pg_tables where schemaname = 'public' loop
    execute format('alter table public.%I enable row level security', r.tablename);
  end loop;
end $$;
