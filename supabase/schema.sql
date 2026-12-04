-- Kkikki Pick account sync schema (Supabase / PostgreSQL)
-- Run in Supabase SQL Editor. All rows are isolated by authenticated user.
create table if not exists public.user_app_data (
  user_id uuid primary key references auth.users(id) on delete cascade,
  payload jsonb not null default '{}'::jsonb,
  schema_version integer not null default 1,
  updated_at timestamptz not null default now()
);

alter table public.user_app_data enable row level security;

drop policy if exists "Users can read own app data" on public.user_app_data;
create policy "Users can read own app data"
  on public.user_app_data for select
  to authenticated
  using (auth.uid() = user_id);

drop policy if exists "Users can insert own app data" on public.user_app_data;
create policy "Users can insert own app data"
  on public.user_app_data for insert
  to authenticated
  with check (auth.uid() = user_id);

drop policy if exists "Users can update own app data" on public.user_app_data;
create policy "Users can update own app data"
  on public.user_app_data for update
  to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

revoke all on public.user_app_data from anon;
grant select, insert, update on public.user_app_data to authenticated;

-- No public read access and no service-role key is ever placed in the browser.
