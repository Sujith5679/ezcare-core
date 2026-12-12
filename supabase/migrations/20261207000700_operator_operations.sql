create schema app_operator;
alter schema app_operator owner to ezcare_schema_owner;
set local role ezcare_schema_owner;
revoke all on schema app_operator from public, anon, authenticated, authenticator, service_role;
grant usage on schema app_operator to ezcare_operator;
grant create on schema app_private to ezcare_identity;
grant create on schema app_private to ezcare_operator_ops;
grant usage, create on schema app_operator to ezcare_operator_ops;
grant select (id, role, status, sessions_valid_after), insert (id),
    update (role, status, sessions_valid_after, updated_at)
    on app_private.accounts to ezcare_operator_ops;
grant select (account_id) on app_private.patient_profiles to ezcare_operator_ops;
grant insert (account_id) on app_private.doctor_verifications to ezcare_operator_ops;
grant select (id, event_type, subject_account_id) on app_private.security_audit_events
    to ezcare_operator_ops;
create policy operator_account_read on app_private.accounts
    for select to ezcare_operator_ops using (true);
create policy operator_account_initialize on app_private.accounts
    for insert to ezcare_operator_ops with check (role = 'patient' and status = 'active');
create policy operator_account_change on app_private.accounts
    for update to ezcare_operator_ops using (true) with check (role in ('doctor', 'admin'));
create policy operator_check_dedicated_identity on app_private.patient_profiles
    for select to ezcare_operator_ops using (true);
create policy operator_provision_verification on app_private.doctor_verifications
    for insert to ezcare_operator_ops with check (
        status = 'pending' and exists (
            select 1 from app_private.accounts as account
            where account.id = account_id and account.role = 'doctor' and account.status = 'active'
        )
    );
create policy operator_check_security_history on app_private.security_audit_events
    for select to ezcare_operator_ops using (
        event_type in ('admin_bootstrapped', 'mfa_recovery_started', 'mfa_recovery_completed')
    );
reset role;

set local role ezcare_identity;
create function app_private.verified_auth_account(p_account uuid)
returns boolean language sql volatile security definer set search_path = pg_catalog
return exists (
    select 1 from app_private.auth_account_metadata as auth_user where auth_user.id = p_account
        and auth_user.email_confirmed_at is not null and auth_user.deleted_at is null
        and (auth_user.banned_until is null or auth_user.banned_until <= pg_catalog.clock_timestamp())
);

create function app_private.recovery_ready(p_account uuid, p_cutoff timestamptz)
returns boolean language sql volatile security definer set search_path = pg_catalog
return p_cutoff is not null and not exists (
    select 1 from app_private.auth_session_metadata as session
    where session.user_id = p_account and session.created_at <= p_cutoff
) and not exists (
    select 1 from app_private.auth_factor_metadata as factor
    where factor.user_id = p_account and factor.status = 'verified' and factor.created_at <= p_cutoff
);

grant execute on function app_private.verified_auth_account(uuid),
    app_private.recovery_ready(uuid, timestamptz) to ezcare_operator_ops;
reset role;

set local role ezcare_operator_ops;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.recovery_pending(p_target uuid)
returns boolean language sql volatile security definer set search_path = pg_catalog
return coalesce((
    select event.event_type = 'mfa_recovery_started'
    from app_private.security_audit_events as event
    where event.subject_account_id = p_target
        and event.event_type in ('mfa_recovery_started', 'mfa_recovery_completed')
    order by event.id desc limit 1
), false);
grant execute on function app_private.recovery_pending(uuid) to ezcare_admin_ops, ezcare_schema_owner;

create function app_operator.operator_identity()
returns uuid language plpgsql stable set search_path = pg_catalog as $$
begin
    if not pg_catalog.pg_has_role(session_user, 'ezcare_operator', 'MEMBER') then
        raise exception 'Operator login required' using errcode = '42501';
    end if;
    -- Use one dedicated DB login per owner. PostgreSQL login names are supplied by the DB.
    return pg_catalog.md5('ezcare-operator/v1:' || session_user::text)::uuid;
end;
$$;

create function app_operator.provision_account(
    p_target uuid, p_role text, p_session uuid, p_aal text, p_totp_at bigint
)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    operator_id uuid := app_operator.operator_identity();
    existing_role text;
    existing_status text;
    cutoff timestamptz;
    changed_at timestamptz;
    correlation uuid;
begin
    if p_target is null or p_role is null or p_role not in ('admin', 'doctor') then
        raise exception 'Invalid provisioning input' using errcode = '22023';
    end if;
    if p_role = 'admin' then
        -- Reserve an advisory lock specifically for the one-time bootstrap.
        perform pg_catalog.pg_advisory_xact_lock(498250521, 1);
        if exists (
            select 1 from app_private.accounts as account where account.role = 'admin'
        ) or exists (
            select 1 from app_private.security_audit_events as event
            where event.event_type = 'admin_bootstrapped'
        ) then
            if exists (
                select 1 from app_private.accounts as account
                join app_private.security_audit_events as event on event.subject_account_id = account.id
                where account.id = p_target and account.role = 'admin'
                    and event.event_type = 'admin_bootstrapped'
            ) then
                return pg_catalog.jsonb_build_object('account_id', p_target, 'role', 'admin', 'changed', false);
            end if;
            raise exception 'Admin bootstrap unavailable' using errcode = 'PT409';
        end if;
    end if;

    if not app_private.verified_auth_account(p_target) then
        raise exception 'Verified Auth account required' using errcode = '42501';
    end if;
    insert into app_private.accounts (id) values (p_target) on conflict do nothing;
    perform app_private.lock_accounts(p_target);
    select account.role, account.status, account.sessions_valid_after
    into existing_role, existing_status, cutoff from app_private.accounts as account where account.id = p_target;
    if existing_role = 'doctor' and p_role = 'doctor' then
        return pg_catalog.jsonb_build_object('account_id', p_target, 'role', 'doctor', 'changed', false);
    end if;
    if existing_role is distinct from 'patient' or existing_status is distinct from 'active'
        or exists (
            select 1 from app_private.patient_profiles as profile where profile.account_id = p_target
        )
    then
        -- Every consent event and receipt references a nondeletable patient profile.
        raise exception 'Dedicated privileged identity required' using errcode = 'PT409';
    end if;
    if p_role = 'admin' and not app_private.valid_session(
        p_target, p_session, cutoff, true, p_aal, p_totp_at, true
    ) then
        raise exception 'Current TOTP session required' using errcode = '42501';
    end if;
    changed_at := pg_catalog.clock_timestamp();
    update app_private.accounts as account
    set role = p_role, sessions_valid_after = greatest(account.sessions_valid_after, changed_at),
        updated_at = changed_at
    where account.id = p_target;
    if p_role = 'doctor' then
        insert into app_private.doctor_verifications (account_id) values (p_target);
    end if;
    correlation := app_private.write_audit(
        case when p_role = 'admin' then 'admin_bootstrapped' else 'role_assigned' end,
        'operator', null, p_target, operator_id
    );
    return pg_catalog.jsonb_build_object(
        'account_id', p_target, 'role', p_role, 'changed', true, 'correlation_id', correlation
    );
end;
$$;

create function app_operator.start_recovery(p_target uuid)
returns uuid language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    operator_id uuid := app_operator.operator_identity();
    old_status text;
    changed_at timestamptz;
begin
    perform app_private.lock_accounts(p_target);
    select account.status into old_status
    from app_private.accounts as account where account.id = p_target and account.role in ('admin', 'doctor');
    if not found then
        raise exception 'Privileged account required' using errcode = 'PT409';
    end if;
    changed_at := pg_catalog.clock_timestamp();
    update app_private.accounts as account
    set status = 'suspended', sessions_valid_after = greatest(account.sessions_valid_after, changed_at),
        updated_at = changed_at
    where account.id = p_target;
    if old_status = 'active' then
        perform app_private.write_audit('account_suspended', 'operator', null, p_target, operator_id);
    end if;
    return app_private.write_audit(
        'mfa_recovery_started', 'operator', null, p_target, operator_id, null, 'operator_recovery'
    );
end;
$$;

create function app_operator.complete_recovery(
    p_target uuid, p_session uuid, p_aal text, p_totp_at bigint
)
returns uuid language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    operator_id uuid := app_operator.operator_identity();
    cutoff timestamptz;
    changed_at timestamptz;
begin
    perform app_private.lock_accounts(p_target);
    select account.sessions_valid_after into cutoff
    from app_private.accounts as account where account.id = p_target
        and account.role in ('admin', 'doctor') and account.status = 'suspended';
    if not app_private.recovery_pending(p_target)
        or not app_private.recovery_ready(p_target, cutoff)
        or not app_private.valid_session(p_target, p_session, cutoff, true, p_aal, p_totp_at, true)
    then
        raise exception 'Recovery evidence required' using errcode = '42501';
    end if;
    changed_at := pg_catalog.clock_timestamp();
    update app_private.accounts as account
    set status = 'active', sessions_valid_after = greatest(account.sessions_valid_after, changed_at),
        updated_at = changed_at
    where account.id = p_target;
    perform app_private.write_audit('account_reinstated', 'operator', null, p_target, operator_id);
    return app_private.write_audit(
        'mfa_recovery_completed', 'operator', null, p_target, operator_id, null, 'operator_recovery'
    );
end;
$$;

grant execute on function app_operator.provision_account(uuid, text, uuid, text, bigint),
    app_operator.start_recovery(uuid), app_operator.complete_recovery(uuid, uuid, text, bigint)
    to ezcare_operator;
reset role;

set local role ezcare_schema_owner;
alter policy admin_operational_status on app_private.accounts with check (
    role in ('patient', 'doctor') and app_private.current_actor('admin', true) is not null
    and (status <> 'active' or not app_private.recovery_pending(id))
);
revoke create on schema app_operator from ezcare_operator_ops;
revoke create on schema app_private from ezcare_identity, ezcare_operator_ops;
reset role;
