-- Apply once in Supabase SQL Editor. This function lets an authenticated
-- user delete only their own Auth account. Foreign-key cascades remove
-- public.user_app_data, public.kikki_profiles, and public.kikki_hall_wins.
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
