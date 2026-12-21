-- Phase E's dedicated local Auth database only; not clinical deployment.
do $$ begin if to_regclass('ezcare_e_setup.migrations') is null then raise exception 'Phase E development database required'; end if; end $$;
set local role ezcare_schema_owner;
alter table app_private.accounts drop constraint accounts_role_check;
alter table app_private.accounts add constraint accounts_role_check check(role in ('patient','doctor','admin','caregiver'));
reset role;
create role ezcare_caregiver_ops nologin noinherit nobypassrls;
grant ezcare_caregiver_ops to current_user with inherit false,set true;
set local role ezcare_schema_owner;
grant usage,create on schema app_private to ezcare_caregiver_ops;
grant insert(id,role) on app_private.accounts to ezcare_caregiver_ops;
create policy caregiver_initialize on app_private.accounts for insert to ezcare_caregiver_ops with check(id=app_private.current_actor(null,false,true) and role='caregiver' and status='active' and sessions_valid_after is null);
reset role;
set local role ezcare_identity;
grant execute on function app_private.current_actor(text,boolean,boolean),app_private.own_account() to ezcare_caregiver_ops;
reset role;
set local role ezcare_audit_writer;
grant execute on function app_private.write_audit(text,text,uuid,uuid,uuid,bigint,text) to ezcare_caregiver_ops;
reset role;
set local role ezcare_caregiver_ops;
alter default privileges revoke execute on functions from public,anon,authenticated,service_role,authenticator;
create function app_private.initialize_caregiver() returns jsonb language plpgsql security definer set search_path=pg_catalog as $$
declare actor uuid:=app_private.current_actor(null,false,true); result jsonb;
begin
 insert into app_private.accounts(id,role) values(actor,'caregiver') on conflict do nothing;
 if found then perform app_private.write_audit('account_initialized','account',actor,actor); end if;
 result:=app_private.own_account();
 if result->>'role'<>'caregiver' then raise insufficient_privilege; end if;
 return result;
end $$;
grant execute on function app_private.initialize_caregiver() to authenticated;
reset role;
set local role ezcare_schema_owner;
create function app_api.initialize_caregiver_account() returns jsonb language sql volatile security invoker set search_path=pg_catalog return app_private.initialize_caregiver();
grant execute on function app_api.initialize_caregiver_account() to authenticated;
revoke create on schema app_private from ezcare_caregiver_ops;
reset role;
