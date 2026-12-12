do $migration$
begin
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_identity') then
        create role ezcare_identity nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_audit_writer') then
        create role ezcare_audit_writer nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_factor_guard') then
        create role ezcare_factor_guard nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_patient_ops') then
        create role ezcare_patient_ops nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_admin_ops') then
        create role ezcare_admin_ops nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_operator_ops') then
        create role ezcare_operator_ops nologin noinherit nobypassrls;
    end if;
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_operator') then
        create role ezcare_operator nologin noinherit nobypassrls;
    end if;
    if exists (
        select 1 from pg_catalog.pg_roles as role
        where role.rolname in (
            'ezcare_identity', 'ezcare_audit_writer', 'ezcare_factor_guard', 'ezcare_patient_ops',
            'ezcare_admin_ops', 'ezcare_operator_ops', 'ezcare_operator'
        ) and (
            role.rolcanlogin or role.rolinherit or role.rolsuper or role.rolcreatedb
            or role.rolcreaterole or role.rolreplication or role.rolbypassrls
            or exists (select 1 from pg_catalog.pg_auth_members as membership where membership.member = role.oid)
        )
    ) then
        raise exception 'An EzCare runtime role has unexpected capabilities';
    end if;
end;
$migration$;

grant ezcare_identity, ezcare_audit_writer, ezcare_factor_guard, ezcare_patient_ops,
    ezcare_admin_ops, ezcare_operator_ops to current_user with inherit false, set true;

-- The pinned Auth tables have RLS and are owned by Supabase Auth. Keep their policies and
-- ownership intact. These static projections use the migration login's Auth read rights.
-- Only the restricted identity helper can select them, and no credentials are projected.
set local role ezcare_schema_owner;
grant usage, create on schema app_private to session_user;
reset role;
create view app_private.auth_account_metadata with (security_barrier = true) as
select id, email_confirmed_at, banned_until, deleted_at from auth.users;
create view app_private.auth_session_metadata with (security_barrier = true) as
select id, user_id, created_at, not_after, aal, factor_id, oauth_client_id from auth.sessions;
create view app_private.auth_factor_metadata with (security_barrier = true) as
select id, user_id, status, factor_type, created_at from auth.mfa_factors;
create view app_private.auth_amr_metadata with (security_barrier = true) as
select session_id, authentication_method, updated_at from auth.mfa_amr_claims
where authentication_method in ('otp', 'totp');
revoke all on app_private.auth_account_metadata, app_private.auth_session_metadata,
    app_private.auth_factor_metadata, app_private.auth_amr_metadata
    from public, anon, authenticated, authenticator, service_role;
grant select on app_private.auth_account_metadata, app_private.auth_session_metadata,
    app_private.auth_factor_metadata, app_private.auth_amr_metadata to ezcare_identity;

set local role ezcare_schema_owner;

grant usage on schema app_private to ezcare_identity, ezcare_audit_writer, ezcare_factor_guard,
    ezcare_patient_ops, ezcare_admin_ops, ezcare_operator_ops;
grant select (id, role, status, sessions_valid_after) on app_private.accounts to ezcare_identity;
-- PostgreSQL also requires a column UPDATE grant to take a row lock.
grant update (updated_at) on app_private.accounts to ezcare_identity;
create policy identity_account_read on app_private.accounts for select to ezcare_identity
    using (true);
create policy identity_account_lock on app_private.accounts for update to ezcare_identity
    using (true) with check (false);

grant insert (event_type, actor_kind, actor_account_id, operator_ref, subject_account_id,
    consent_event_id, reason_code, outcome, correlation_id)
    on app_private.security_audit_events to ezcare_audit_writer;
create policy audit_writer_append on app_private.security_audit_events
    for insert to ezcare_audit_writer with check (outcome = 'succeeded');

grant select (id, role, sessions_valid_after) on app_private.accounts to ezcare_factor_guard;
grant update (sessions_valid_after) on app_private.accounts to ezcare_factor_guard;
create policy factor_guard_read on app_private.accounts for select to ezcare_factor_guard
    using (role in ('doctor', 'admin'));
create policy factor_guard_cutoff on app_private.accounts for update to ezcare_factor_guard
    using (role in ('doctor', 'admin')) with check (role in ('doctor', 'admin'));

grant create on schema app_private to ezcare_identity, ezcare_audit_writer, ezcare_factor_guard;
reset role;

set local role ezcare_identity;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.lock_accounts(p_actor uuid, p_target uuid default null)
returns void language plpgsql security definer set search_path = pg_catalog as $$
begin
    perform account.id
    from app_private.accounts as account
    where account.id in (p_actor, p_target)
    order by account.id
    for no key update;
end;
$$;

create function app_private.token_totp_at(p_claims jsonb)
returns bigint language sql immutable set search_path = pg_catalog
return (
    select max((entry.value ->> 'timestamp')::bigint)
    from pg_catalog.jsonb_array_elements(case
        when pg_catalog.jsonb_typeof(p_claims -> 'amr') = 'array' then p_claims -> 'amr'
        else '[]'::jsonb
    end) as entry
    where entry.value ->> 'method' = 'totp'
        and entry.value ->> 'timestamp' ~ '^[0-9]{1,12}$'
);

-- PostgREST populates this transaction-local value only after verifying the bearer.
create function app_private.request_claims()
returns jsonb language sql stable set search_path = pg_catalog
return coalesce(nullif(pg_catalog.current_setting('request.jwt.claims', true), ''), '{}')::jsonb;

create function app_private.valid_session(
    p_account uuid, p_session uuid, p_cutoff timestamptz, p_privileged boolean,
    p_aal text, p_totp_at bigint, p_recent boolean
)
returns boolean language sql volatile security definer set search_path = pg_catalog
return exists (
    select 1
    from app_private.auth_session_metadata as session
    join app_private.auth_account_metadata as auth_user on auth_user.id = session.user_id
    where session.id = p_session and session.user_id = p_account
        and auth_user.email_confirmed_at is not null and auth_user.deleted_at is null
        and (auth_user.banned_until is null or auth_user.banned_until <= pg_catalog.clock_timestamp())
        and session.oauth_client_id is null
        and (session.not_after is null or session.not_after > pg_catalog.clock_timestamp())
        and (p_cutoff is null or session.created_at > p_cutoff)
        and exists (
            select 1 from app_private.auth_amr_metadata as amr
            where amr.session_id = session.id and amr.authentication_method = 'otp'
        )
        and (
            not p_privileged
            or (
                p_aal = 'aal2' and session.aal = 'aal2'
                and exists (
                    select 1
                    from app_private.auth_factor_metadata as factor
                    join app_private.auth_amr_metadata as amr on amr.session_id = session.id
                    where factor.id = session.factor_id and factor.user_id = session.user_id
                        and factor.factor_type = 'totp' and factor.status = 'verified'
                        and amr.authentication_method = 'totp'
                        and pg_catalog.floor(extract(epoch from amr.updated_at)) = p_totp_at
                        and amr.updated_at <= pg_catalog.clock_timestamp()
                        and (not p_recent
                            or amr.updated_at > pg_catalog.clock_timestamp() - interval '15 minutes')
                )
            )
        )
);

create function app_private.caller_id()
returns uuid language plpgsql stable security definer set search_path = pg_catalog as $$
declare
    claims jsonb := app_private.request_claims();
    epoch numeric := extract(epoch from pg_catalog.clock_timestamp());
begin
    if coalesce(claims ->> 'sub', '') !~ '^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$'
        or claims ->> 'role' is distinct from 'authenticated'
        or claims ->> 'aud' is distinct from 'authenticated'
        or claims ->> 'is_anonymous' is distinct from 'false'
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

create function app_private.current_actor(
    p_role text default null, p_recent boolean default false, p_allow_missing boolean default false
)
returns uuid language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    subject uuid := app_private.caller_id();
    claims jsonb := app_private.request_claims();
    account_role text;
    account_status text;
    cutoff timestamptz;
begin
    select account.role, account.status, account.sessions_valid_after
    into account_role, account_status, cutoff
    from app_private.accounts as account
    where account.id = subject;
    if (account_role is null and not p_allow_missing)
        or (account_role is not null and account_status <> 'active')
        or (p_role is not null and account_role is distinct from p_role)
        or not app_private.valid_session(
            subject, (claims ->> 'session_id')::uuid, cutoff,
            coalesce(account_role in ('doctor', 'admin'), false), claims ->> 'aal',
            app_private.token_totp_at(claims), p_recent
        )
    then
        raise exception 'Authorization required' using errcode = '42501';
    end if;
    return subject;
end;
$$;

grant execute on function app_private.caller_id(), app_private.current_actor(text, boolean, boolean),
    app_private.lock_accounts(uuid, uuid) to ezcare_patient_ops, ezcare_admin_ops;
grant execute on function app_private.valid_session(uuid, uuid, timestamptz, boolean, text, bigint, boolean),
    app_private.lock_accounts(uuid, uuid) to ezcare_operator_ops;
reset role;

set local role ezcare_audit_writer;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.write_audit(
    p_event text, p_kind text, p_actor uuid, p_subject uuid, p_operator uuid default null,
    p_consent_event bigint default null, p_reason text default null
)
returns uuid language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    correlation uuid := pg_catalog.gen_random_uuid();
begin
    insert into app_private.security_audit_events (
        event_type, outcome, actor_kind, actor_account_id, subject_account_id, operator_ref,
        consent_event_id, reason_code, correlation_id
    ) values (
        p_event, 'succeeded', p_kind, p_actor, p_subject, p_operator, p_consent_event,
        p_reason, correlation
    );
    return correlation;
end;
$$;
grant execute on function app_private.write_audit(text, text, uuid, uuid, uuid, bigint, text)
    to ezcare_factor_guard, ezcare_patient_ops, ezcare_admin_ops, ezcare_operator_ops;
reset role;

set local role ezcare_factor_guard;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.invalidate_on_factor_removal()
returns trigger language plpgsql security definer set search_path = pg_catalog as $$
begin
    update app_private.accounts as account
    set sessions_valid_after = greatest(account.sessions_valid_after, pg_catalog.clock_timestamp())
    where account.id = old.user_id and account.role in ('doctor', 'admin');
    if found then
        perform app_private.write_audit('mfa_factor_removed', 'system', null, old.user_id);
    end if;
    return null; -- AFTER trigger
end;
$$;
grant execute on function app_private.invalidate_on_factor_removal() to session_user, supabase_auth_admin;
reset role;

-- Observe both the public Auth route and isolated Auth administration in their own transaction.
create trigger ezcare_verified_factor_deleted
    after delete on auth.mfa_factors for each row
    when (old.status = 'verified')
    execute function app_private.invalidate_on_factor_removal();
create trigger ezcare_verified_factor_changed
    after update of status, user_id, factor_type, id on auth.mfa_factors for each row
    when (old.status = 'verified' and (
        new.status is distinct from old.status or new.user_id is distinct from old.user_id
        or new.factor_type is distinct from old.factor_type or new.id is distinct from old.id
    ))
    execute function app_private.invalidate_on_factor_removal();

set local role ezcare_schema_owner;
revoke create on schema app_private from ezcare_identity, ezcare_audit_writer, ezcare_factor_guard;
revoke create on schema app_private from session_user;
reset role;
