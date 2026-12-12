-- Pin search paths on every existing Core routine, including caller-visible invokers.
do $migration$
declare
    routine record;
begin
    for routine in
        select ns.nspname, proc.proname, pg_catalog.pg_get_function_identity_arguments(proc.oid) as arguments,
            owner.rolname
        from pg_catalog.pg_proc as proc
        join pg_catalog.pg_namespace as ns on ns.oid = proc.pronamespace
        join pg_catalog.pg_roles as owner on owner.oid = proc.proowner
        where ns.nspname in ('app_private', 'app_api', 'app_operator')
        order by ns.nspname, proc.proname
    loop
        execute pg_catalog.format('set local role %I', routine.rolname);
        execute pg_catalog.format('alter function %I.%I(%s) set search_path = pg_catalog, pg_temp',
            routine.nspname, routine.proname, routine.arguments);
        reset role;
    end loop;
end;
$migration$;

set local role ezcare_schema_owner;
create unique index security_audit_events_single_bootstrap_idx
    on app_private.security_audit_events (event_type)
    where event_type = 'admin_bootstrapped';
grant create on schema app_operator to ezcare_operator_ops;
grant create on schema app_private to ezcare_identity, ezcare_factor_guard;
reset role;

set local role ezcare_operator_ops;
-- Session metadata is a prerequisite and cannot substitute for a signed operation authorization.
revoke execute on function app_operator.provision_account(uuid, text, uuid, text, bigint),
    app_operator.complete_recovery(uuid, uuid, text, bigint) from ezcare_operator;

create or replace function app_operator.operator_identity()
returns uuid language plpgsql stable set search_path = pg_catalog, pg_temp as $$
begin
    if session_user::pg_catalog.text !~ '^ezcare_operator_[a-z][a-z0-9_]{0,32}$'
        or system_user is distinct from ('scram-sha-256:' || session_user::pg_catalog.text)
        or not pg_catalog.pg_has_role(session_user, 'ezcare_operator', 'MEMBER')
    then
        raise exception 'Operator login required' using errcode = '42501';
    end if;
    -- Use one dedicated DB login per owner. PostgreSQL login names are supplied by the DB.
    return pg_catalog.md5('ezcare-operator/v1:' || session_user::pg_catalog.text)::pg_catalog.uuid;
end;
$$;
reset role;

set local role ezcare_factor_guard;
create or replace function app_private.guard_privileged_factor_management()
returns trigger language plpgsql security definer set search_path = pg_catalog, pg_temp as $$
declare
    subject uuid := case when tg_op = 'INSERT' then new.user_id else old.user_id end;
    account_status text;
    has_session boolean;
begin
    perform app_private.lock_accounts(subject);
    select account.status into account_status
    from app_private.accounts as account where account.id = subject;
    if not found then
        if tg_op = 'DELETE' then
            return old;
        end if;
        return new;
    end if;

    if tg_op = 'DELETE' or (tg_op = 'UPDATE' and old.status = 'verified') then
        select state.has_session into has_session
        from app_private.factor_management_state(subject) as state;
        if account_status <> 'suspended' or has_session or not app_private.recovery_pending(subject) then
            raise exception 'Operator-managed factor reset required' using errcode = '42501';
        end if;
    else
        -- Auth does not bind this row change to the signed request session or Core cutoff.
        raise exception 'Privileged factor enrollment is unavailable' using errcode = '42501';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;
reset role;

set local role ezcare_identity;
create or replace function app_private.caller_id()
returns uuid language plpgsql stable security definer set search_path = pg_catalog, pg_temp as $$
declare
    claims jsonb := app_private.request_claims();
    epoch numeric := extract(epoch from pg_catalog.clock_timestamp());
begin
    if pg_catalog.jsonb_typeof(claims) is distinct from 'object'
        or pg_catalog.jsonb_typeof(claims -> 'sub') is distinct from 'string'
        or pg_catalog.jsonb_typeof(claims -> 'session_id') is distinct from 'string'
        or pg_catalog.jsonb_typeof(claims -> 'exp') is distinct from 'number'
        or claims -> 'is_anonymous' is distinct from 'false'::pg_catalog.jsonb
        or coalesce(claims ->> 'aal', '') not in ('aal1', 'aal2')
        or pg_catalog.jsonb_typeof(claims -> 'amr') is distinct from 'array'
        or nullif(pg_catalog.current_setting('ezcare.auth_issuer', true), '') is null
        or claims ->> 'iss' is distinct from pg_catalog.current_setting('ezcare.auth_issuer', true)
        or coalesce(claims ->> 'sub', '') !~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        or claims ->> 'role' is distinct from 'authenticated'
        or claims ->> 'aud' is distinct from 'authenticated'
        or coalesce(claims ->> 'session_id', '') !~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        or coalesce(claims ->> 'exp', '') !~ '^[0-9]{1,12}$'
    then
        raise exception 'Authorization required' using errcode = '42501';
    end if;
    if (claims ->> 'exp')::bigint <= epoch then
        raise exception 'Authorization required' using errcode = '42501';
    end if;
    return (claims ->> 'sub')::uuid;
end;
$$;

-- These helpers use their caller statement's snapshot. Mutations call them again in a fresh
-- statement after acquiring their account locks.
alter function app_private.valid_session(uuid, uuid, timestamptz, boolean, text, bigint, boolean) stable;
alter function app_private.current_actor(text, boolean, boolean) stable;
alter function app_private.own_account() stable;
reset role;

set local role ezcare_patient_ops;
alter function app_private.consent_state_for_profile(uuid, text) stable;
alter function app_private.consent_details(text, bigint, integer) stable;
reset role;

set local role ezcare_schema_owner;
revoke create on schema app_operator from ezcare_operator_ops;
revoke create on schema app_private from ezcare_identity, ezcare_factor_guard;
reset role;
