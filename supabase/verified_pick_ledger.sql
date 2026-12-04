-- Verified pick ledger for Kkikki Pick.
-- Apply only after reviewing in a Supabase project. This file does not alter the
-- existing localStorage app. Existing browser-only records are not retroactively verifiable.

create extension if not exists pgcrypto with schema extensions;

create or replace function public.valid_pick_numbers(p_numbers smallint[])
returns boolean
language sql
immutable
parallel safe
set search_path = pg_catalog
as $fn$
  select coalesce(
    cardinality(p_numbers) = 6
    and count(distinct n) = 6
    and min(n) >= 1
    and max(n) <= 45,
    false
  )
  from unnest(p_numbers) as t(n);
$fn$;

create table if not exists public.draw_rounds (
  round_no integer primary key check (round_no > 0),
  draw_at timestamptz not null,
  status text not null default 'open'
    check (status in ('open', 'locked', 'settled')),
  winning_numbers smallint[],
  bonus_number smallint,
  official_source_url text,
  verified_at timestamptz,
  created_at timestamptz not null default now(),
  check (
    (winning_numbers is null and bonus_number is null and verified_at is null)
    or
    (public.valid_pick_numbers(winning_numbers)
      and bonus_number between 1 and 45
      and not (bonus_number = any(winning_numbers))
      and verified_at is not null)
  )
);

create table if not exists public.user_profiles (
  user_id uuid primary key references auth.users(id) on delete restrict,
  nickname text not null check (
    char_length(btrim(nickname)) between 2 and 20
    and nickname = btrim(nickname)
    and nickname !~ '[[:cntrl:]]'
  ),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create unique index if not exists user_profiles_nickname_lower_idx
  on public.user_profiles(lower(nickname));

create table if not exists public.pick_submissions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete restrict,
  round_no integer not null references public.draw_rounds(round_no) on delete restrict,
  numbers smallint[] not null,
  display_nickname text not null,
  submitted_at timestamptz not null default now(),
  commitment_hash text not null,
  result_rank smallint check (result_rank between 1 and 5),
  settled_at timestamptz,
  constraint pick_six_numbers check (public.valid_pick_numbers(numbers)),
  constraint pick_hash_format check (commitment_hash ~ '^[0-9a-f]{64}$')
);

create index if not exists pick_submissions_round_idx
  on public.pick_submissions(round_no);
create index if not exists pick_submissions_user_round_idx
  on public.pick_submissions(user_id, round_no);
create index if not exists pick_submissions_winners_idx
  on public.pick_submissions(round_no, result_rank)
  where result_rank between 1 and 5;

create table if not exists public.pick_audit_events (
  event_id bigint generated always as identity primary key,
  pick_id uuid not null references public.pick_submissions(id) on delete restrict,
  event_type text not null check (event_type in ('submitted', 'settled', 'settlement_corrected')),
  event_at timestamptz not null default now(),
  event_payload jsonb not null,
  event_hash text not null check (event_hash ~ '^[0-9a-f]{64}$')
);

create index if not exists pick_audit_events_pick_idx
  on public.pick_audit_events(pick_id, event_id);

-- Nicknames are private profile data. A pick stores a server-copied snapshot so later
-- nickname edits cannot rewrite the historical public winner list.
create or replace function public.guard_user_profile()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public, auth
as $profile$
begin
  if tg_op = 'INSERT' then
    if auth.uid() is null or auth.role() <> 'authenticated' then
      raise exception 'Authentication required';
    end if;
    new.user_id := auth.uid();
    new.nickname := btrim(new.nickname);
    new.created_at := clock_timestamp();
    new.updated_at := new.created_at;
    return new;
  elsif tg_op = 'UPDATE' then
    if auth.uid() is null or auth.uid() <> old.user_id then
      raise exception 'Cannot edit another user profile';
    end if;
    if new.user_id is distinct from old.user_id
      or new.created_at is distinct from old.created_at then
      raise exception 'Profile identity and creation time are immutable';
    end if;
    new.nickname := btrim(new.nickname);
    new.updated_at := clock_timestamp();
    return new;
  else
    raise exception 'Profiles cannot be deleted';
  end if;
end;
$profile$;

drop trigger if exists user_profile_guard on public.user_profiles;
create trigger user_profile_guard
before insert or update or delete on public.user_profiles
for each row execute function public.guard_user_profile();

-- Client inserts are accepted only while the round is open and before its draw time.
-- User ID, nickname snapshot, and timestamp are always assigned by PostgreSQL.
create or replace function public.guard_pick_submission()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public, auth, extensions
as $$
declare
  v_draw_at timestamptz;
  v_status text;
  v_payload jsonb;
  v_nickname text;
begin
  if tg_op = 'INSERT' then
    if auth.uid() is null or auth.role() <> 'authenticated' then
      raise exception 'Authentication required';
    end if;

    select draw_at, status into v_draw_at, v_status
      from public.draw_rounds where round_no = new.round_no;
    if not found then
      raise exception 'Unknown draw round';
    end if;
    if v_status <> 'open' or clock_timestamp() >= v_draw_at then
      raise exception 'Pick submission window is closed';
    end if;

    new.user_id := auth.uid();
    select nickname into v_nickname
      from public.user_profiles where user_id = auth.uid();
    if not found then
      raise exception 'Create a nickname before submitting picks';
    end if;
    new.display_nickname := v_nickname;
    new.submitted_at := clock_timestamp();
    new.result_rank := null;
    new.settled_at := null;

    v_payload := jsonb_build_object(
      'user_id', new.user_id,
      'round_no', new.round_no,
      'numbers', new.numbers,
      'display_nickname', new.display_nickname,
      'submitted_at', new.submitted_at
    );
    new.commitment_hash := encode(extensions.digest(convert_to(v_payload::text, 'UTF8'), 'sha256'), 'hex');
    return new;
  elsif tg_op = 'UPDATE' then
    if auth.role() <> 'service_role' then
      raise exception 'Pick records are immutable to clients';
    end if;
    if new.id is distinct from old.id
      or new.user_id is distinct from old.user_id
      or new.round_no is distinct from old.round_no
      or new.numbers is distinct from old.numbers
      or new.display_nickname is distinct from old.display_nickname
      or new.submitted_at is distinct from old.submitted_at
      or new.commitment_hash is distinct from old.commitment_hash then
      raise exception 'Original pick fields are immutable';
    end if;
    if new.result_rank is not distinct from old.result_rank
      and new.settled_at is not distinct from old.settled_at then
      raise exception 'No settlement change supplied';
    end if;
    if new.result_rank is not null and new.settled_at is null then
      raise exception 'Settlement timestamp required';
    end if;
    return new;
  else
    raise exception 'Pick records cannot be deleted';
  end if;
end;
$$;

drop trigger if exists pick_submission_guard on public.pick_submissions;
create trigger pick_submission_guard
before insert or update or delete on public.pick_submissions
for each row execute function public.guard_pick_submission();

-- Every accepted submission and server-side settlement produces an append-only audit event.
create or replace function public.write_pick_audit_event()
returns trigger
language plpgsql
security definer
set search_path = pg_catalog, public, extensions
as $$
declare
  v_type text;
  v_payload jsonb;
begin
  if tg_op = 'INSERT' then
    v_type := 'submitted';
  elsif old.result_rank is null and new.result_rank is not null then
    v_type := 'settled';
  else
    v_type := 'settlement_corrected';
  end if;

  v_payload := jsonb_build_object(
    'pick_id', new.id,
    'round_no', new.round_no,
    'user_id', new.user_id,
    'numbers', new.numbers,
    'display_nickname', new.display_nickname,
    'submitted_at', new.submitted_at,
    'result_rank', new.result_rank,
    'settled_at', new.settled_at,
    'event_type', v_type
  );

  insert into public.pick_audit_events(pick_id, event_type, event_payload, event_hash)
  values (
    new.id,
    v_type,
    v_payload,
    encode(extensions.digest(convert_to(v_payload::text, 'UTF8'), 'sha256'), 'hex')
  );
  return new;
end;
$$;

drop trigger if exists pick_submission_audit on public.pick_submissions;
create trigger pick_submission_audit
after insert or update of result_rank, settled_at on public.pick_submissions
for each row execute function public.write_pick_audit_event();

create or replace function public.prevent_audit_mutation()
returns trigger
language plpgsql
set search_path = pg_catalog
as $$
begin
  raise exception 'Audit events are append-only';
end;
$$;

drop trigger if exists pick_audit_no_change on public.pick_audit_events;
create trigger pick_audit_no_change
before update or delete on public.pick_audit_events
for each row execute function public.prevent_audit_mutation();

alter table public.draw_rounds enable row level security;
alter table public.user_profiles enable row level security;
alter table public.pick_submissions enable row level security;
alter table public.pick_audit_events enable row level security;

drop policy if exists profile_select_own on public.user_profiles;
create policy profile_select_own on public.user_profiles
  for select to authenticated using (auth.uid() = user_id);

drop policy if exists profile_insert_own on public.user_profiles;
create policy profile_insert_own on public.user_profiles
  for insert to authenticated with check (auth.uid() = user_id);

drop policy if exists profile_update_own on public.user_profiles;
create policy profile_update_own on public.user_profiles
  for update to authenticated using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

drop policy if exists pick_select_own on public.pick_submissions;
create policy pick_select_own on public.pick_submissions
  for select to authenticated using (auth.uid() = user_id);

drop policy if exists pick_insert_own on public.pick_submissions;
create policy pick_insert_own on public.pick_submissions
  for insert to authenticated with check (auth.uid() = user_id);

revoke all on public.draw_rounds from anon, authenticated;
revoke all on public.user_profiles from anon, authenticated;
revoke all on public.pick_submissions from anon, authenticated;
revoke all on public.pick_audit_events from anon, authenticated;
grant select, insert, update on public.user_profiles to authenticated;
grant select, insert on public.pick_submissions to authenticated;
grant select, insert, update on public.draw_rounds to service_role;
grant update on public.pick_submissions to service_role;
grant select, insert on public.pick_audit_events to service_role;
grant usage, select on sequence public.pick_audit_events_event_id_seq to service_role;

-- Only masked nicknames are exposed. Two-character nicknames show first character + '*'
-- because showing both characters would reveal the complete nickname.
create or replace function public.mask_public_nickname(p_nickname text)
returns text
language sql
immutable
parallel safe
set search_path = pg_catalog
as $mask$
  select case
    when p_nickname is null or char_length(p_nickname) = 0 then ''
    when char_length(p_nickname) = 1 then '*'
    when char_length(p_nickname) = 2 then left(p_nickname, 1) || '*'
    else left(p_nickname, 1)
      || repeat('*', char_length(p_nickname) - 2)
      || right(p_nickname, 1)
  end;
$mask$;

revoke all on function public.mask_public_nickname(text) from public;
grant execute on function public.mask_public_nickname(text) to anon, authenticated;

-- One row per user, round, and rank. No raw nickname, user ID, email, or pick numbers.
create or replace view public.pick_public_winners as
select distinct on (round_no, result_rank, user_id)
  round_no,
  result_rank,
  public.mask_public_nickname(display_nickname) as masked_nickname
from public.pick_submissions
where result_rank between 1 and 5
  and settled_at is not null
order by round_no, result_rank, user_id, submitted_at;

grant select on public.pick_public_winners to anon, authenticated;

-- Rank-specific totals distinguish unique people from winning pick tickets.
create or replace view public.pick_public_rank_stats as
select
  result_rank,
  count(distinct user_id)::bigint as unique_winner_count,
  count(*)::bigint as winning_pick_count
from public.pick_submissions
where result_rank between 1 and 5
  and settled_at is not null
group by result_rank
order by result_rank;

grant select on public.pick_public_rank_stats to anon, authenticated;

-- Aggregate-only public view: no names, user IDs, individual picks, or account identifiers.
create or replace view public.pick_public_stats as
select
  count(*) filter (where result_rank between 1 and 5)::bigint as winning_pick_count,
  count(distinct user_id) filter (where result_rank between 1 and 5)::bigint as unique_winner_count,
  count(*) filter (where result_rank = 1)::bigint as rank1_pick_count,
  count(*) filter (where result_rank = 2)::bigint as rank2_pick_count,
  count(*) filter (where result_rank = 3)::bigint as rank3_pick_count,
  count(*) filter (where result_rank = 4)::bigint as rank4_pick_count,
  count(*) filter (where result_rank = 5)::bigint as rank5_pick_count,
  count(distinct user_id)::bigint as participating_user_count,
  count(*)::bigint as submitted_pick_count
from public.pick_submissions;

grant select on public.pick_public_stats to anon, authenticated;

comment on table public.pick_submissions is
  'Immutable user pick submissions. Original pick fields cannot be edited or deleted; result settlement is service-role-only.';
comment on table public.pick_audit_events is
  'Append-only audit events with SHA-256 event hashes. A database owner can still alter the database; publish external checkpoints for stronger tamper evidence.';
comment on view public.pick_public_stats is
  'Aggregate-only public statistics. Does not expose individual users or picks.';
comment on table public.user_profiles is
  'Private user profile data. Raw nicknames are not publicly readable; winner views expose masked snapshots only.';
comment on view public.pick_public_winners is
  'Public per-rank winner list containing only round number, rank, and masked nickname.';
comment on view public.pick_public_rank_stats is
  'Public per-rank counts of unique winner accounts and winning pick tickets.';

-- Lightweight migration-time checks for nickname masking edge cases.
do $mask_test$
begin
  if public.mask_public_nickname('강민회') <> '강*회' then
    raise exception 'Nickname masking test failed for 3-character nickname';
  end if;
  if public.mask_public_nickname('강회') <> '강*' then
    raise exception 'Nickname masking test failed for 2-character nickname';
  end if;
  if public.mask_public_nickname('강') <> '*' then
    raise exception 'Nickname masking test failed for 1-character nickname';
  end if;
end;
$mask_test$;
