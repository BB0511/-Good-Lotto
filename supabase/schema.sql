-- Kkikki Pick account sync + verified public Hall of Fame
-- Run once in Supabase SQL Editor. Safe to re-run.
create table if not exists public.user_app_data (
  user_id uuid primary key references auth.users(id) on delete cascade,
  payload jsonb not null default '{}'::jsonb,
  schema_version integer not null default 1,
  updated_at timestamptz not null default now()
);
alter table public.user_app_data enable row level security;
drop policy if exists "Users can read own app data" on public.user_app_data;
create policy "Users can read own app data" on public.user_app_data for select to authenticated using (auth.uid() = user_id);
drop policy if exists "Users can insert own app data" on public.user_app_data;
create policy "Users can insert own app data" on public.user_app_data for insert to authenticated with check (auth.uid() = user_id);
drop policy if exists "Users can update own app data" on public.user_app_data;
create policy "Users can update own app data" on public.user_app_data for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);
revoke all on public.user_app_data from anon;
grant select, insert, update on public.user_app_data to authenticated;

create table if not exists public.kikki_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  nickname text not null check (char_length(nickname) between 2 and 12),
  updated_at timestamptz not null default now()
);
create table if not exists public.kikki_lottery_draws (
  round integer primary key check (round > 0),
  numbers integer[] not null check (cardinality(numbers) = 6),
  bonus integer not null check (bonus between 1 and 45)
);
insert into public.kikki_lottery_draws(round,numbers,bonus) values
  (1202, ARRAY[5,12,21,33,37,40]::integer[], 7),
  (1203, ARRAY[3,6,18,29,35,39]::integer[], 24),
  (1204, ARRAY[8,16,28,30,31,44]::integer[], 27),
  (1205, ARRAY[1,4,16,23,31,41]::integer[], 2),
  (1206, ARRAY[1,3,17,26,27,42]::integer[], 23),
  (1207, ARRAY[10,22,24,27,38,45]::integer[], 11),
  (1208, ARRAY[6,27,30,36,38,42]::integer[], 25),
  (1209, ARRAY[2,17,20,35,37,39]::integer[], 24),
  (1210, ARRAY[1,7,9,17,27,38]::integer[], 31),
  (1211, ARRAY[23,26,27,35,38,40]::integer[], 10),
  (1212, ARRAY[5,8,25,31,41,44]::integer[], 45),
  (1213, ARRAY[5,11,25,27,36,38]::integer[], 2),
  (1214, ARRAY[10,15,19,27,30,33]::integer[], 14),
  (1215, ARRAY[13,15,19,21,44,45]::integer[], 39),
  (1216, ARRAY[3,10,14,15,23,24]::integer[], 25),
  (1217, ARRAY[8,10,15,20,29,31]::integer[], 41),
  (1218, ARRAY[3,28,31,32,42,45]::integer[], 25),
  (1219, ARRAY[1,2,15,28,39,45]::integer[], 31),
  (1220, ARRAY[2,22,25,28,34,43]::integer[], 16),
  (1221, ARRAY[6,13,18,28,30,36]::integer[], 9),
  (1222, ARRAY[4,11,17,22,32,41]::integer[], 34),
  (1223, ARRAY[16,18,20,32,33,39]::integer[], 26),
  (1224, ARRAY[9,18,21,27,44,45]::integer[], 28),
  (1225, ARRAY[8,9,19,25,41,42]::integer[], 33),
  (1226, ARRAY[4,6,13,17,26,28]::integer[], 41),
  (1227, ARRAY[1,14,16,34,41,44]::integer[], 13),
  (1228, ARRAY[24,29,30,31,35,44]::integer[], 1),
  (1229, ARRAY[12,13,29,34,37,42]::integer[], 16),
  (1230, ARRAY[3,8,9,22,28,42]::integer[], 45),
  (1231, ARRAY[4,13,14,18,31,38]::integer[], 15),
  (1232, ARRAY[12,15,19,22,24,36]::integer[], 3),
  (1233, ARRAY[2,7,20,25,37,40]::integer[], 29),
  (1234, ARRAY[1,15,19,31,35,43]::integer[], 27),
  (1235, ARRAY[6,7,11,15,39,43]::integer[], 20),
  (1236, ARRAY[12,18,21,29,34,38]::integer[], 10),
  (1237, ARRAY[10,20,23,34,37,40]::integer[], 36),
  (1238, ARRAY[2,13,18,32,38,42]::integer[], 22),
  (1239, ARRAY[11,13,22,32,33,36]::integer[], 8),
  (1240, ARRAY[11,13,19,20,31,44]::integer[], 27),
  (1241, ARRAY[7,13,16,23,24,43]::integer[], 9),
  (1242, ARRAY[2,4,10,16,31,41]::integer[], 9),
  (1243, ARRAY[9,18,24,38,43,44]::integer[], 35),
  (1244, ARRAY[1,13,18,26,34,38]::integer[], 25),
  (1245, ARRAY[4,5,25,28,32,42]::integer[], 12),
  (1246, ARRAY[16,22,23,24,27,28]::integer[], 6),
  (1247, ARRAY[8,14,21,22,42,45]::integer[], 24),
  (1248, ARRAY[16,18,27,36,38,42]::integer[], 22),
  (1249, ARRAY[2,11,16,25,34,35]::integer[], 14),
  (1250, ARRAY[1,5,18,23,27,28]::integer[], 8),
  (1251, ARRAY[14,18,19,29,40,45]::integer[], 1),
  (1252, ARRAY[9,19,23,28,33,44]::integer[], 43)
on conflict (round) do update set numbers=excluded.numbers,bonus=excluded.bonus;

create table if not exists public.kikki_hall_wins (
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  round integer not null references public.kikki_lottery_draws(round),
  rank smallint not null check (rank between 1 and 5),
  ticket_numbers integer[] not null check (cardinality(ticket_numbers)=6),
  created_at timestamptz not null default now(),
  unique(user_id,round,ticket_numbers)
);
alter table public.kikki_profiles enable row level security;
alter table public.kikki_hall_wins enable row level security;
revoke all on public.kikki_profiles, public.kikki_hall_wins, public.kikki_lottery_draws from anon, authenticated;

create or replace function public.sync_kikki_hall(p_nickname text, p_records jsonb)
returns integer
language plpgsql
security definer
set search_path = public, auth
as $$
declare
  v_user uuid := auth.uid();
  v_record jsonb;
  v_round integer;
  v_nums integer[];
  v_draw public.kikki_lottery_draws%rowtype;
  v_hits integer;
  v_rank smallint;
  v_count integer := 0;
  v_nickname text := btrim(coalesce(p_nickname,''));
begin
  if v_user is null then raise exception '로그인이 필요합니다.'; end if;
  if char_length(v_nickname) < 2 or char_length(v_nickname) > 12 or v_nickname !~ '^[가-힣A-Za-z0-9_]+$' then
    raise exception '닉네임은 한글·영문·숫자·밑줄 2~12자로 입력해 주세요.';
  end if;
  insert into public.kikki_profiles(user_id,nickname,updated_at)
  values(v_user,v_nickname,now())
  on conflict(user_id) do update set nickname=excluded.nickname,updated_at=now();

  if jsonb_typeof(p_records) <> 'array' then return 0; end if;
  for v_record in select value from jsonb_array_elements(p_records)
  loop
    begin
      v_round := (v_record->>'round')::integer;
      select array_agg(value::integer order by value::integer) into v_nums
      from jsonb_array_elements_text(v_record->'nums');
      if cardinality(v_nums) <> 6 or (select count(distinct n) from unnest(v_nums) n) <> 6 then continue; end if;
      select * into v_draw from public.kikki_lottery_draws where round=v_round;
      if not found then continue; end if;
      select count(*) into v_hits from unnest(v_nums) n where n=any(v_draw.numbers);
      v_rank := case
        when v_hits=6 then 1
        when v_hits=5 and v_draw.bonus=any(v_nums) then 2
        when v_hits=5 then 3
        when v_hits=4 then 4
        when v_hits=3 then 5
        else null end;
      if v_rank is not null then
        insert into public.kikki_hall_wins(user_id,round,rank,ticket_numbers)
        values(v_user,v_round,v_rank,v_nums)
        on conflict(user_id,round,ticket_numbers) do update set rank=excluded.rank;
        v_count := v_count + 1;
      end if;
    exception when others then
      continue;
    end;
  end loop;
  return v_count;
end;
$$;

create or replace function public.get_kikki_hall()
returns table(rank smallint,nickname text,win_count bigint,rounds integer[])
language sql
security definer
set search_path = public
stable
as $$
  select w.rank,p.nickname,count(*)::bigint,array_agg(w.round order by w.round desc)
  from public.kikki_hall_wins w
  join public.kikki_profiles p on p.user_id=w.user_id
  group by w.rank,p.nickname
  order by w.rank,count(*) desc,p.nickname;
$$;
revoke all on function public.sync_kikki_hall(text,jsonb) from public,anon;
grant execute on function public.sync_kikki_hall(text,jsonb) to authenticated;
revoke all on function public.get_kikki_hall() from public;
grant execute on function public.get_kikki_hall() to anon,authenticated;

-- Only these RPCs expose data: a user can submit their own tickets, and the
-- public Hall of Fame returns nickname + verified rank/count, never account IDs.


-- Authenticated users may delete only their own account. Foreign-key cascades
-- remove user_app_data, kikki_profiles, and kikki_hall_wins for this user.
create or replace function public.delete_my_kikki_account()
returns void
language plpgsql
security definer
set search_path = public, auth
as $$
declare
  v_user uuid := auth.uid();
begin
  if v_user is null then
    raise exception '로그인이 필요합니다.';
  end if;
  delete from auth.users where id = v_user;
end;
$$;
revoke all on function public.delete_my_kikki_account() from public, anon;
grant execute on function public.delete_my_kikki_account() to authenticated;
