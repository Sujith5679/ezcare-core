-- The owner-run verifier is the only caller permitted to submit signed-proof metadata.
create role ezcare_proof_executor nologin noinherit nosuperuser nocreaterole
    nocreatedb noreplication nobypassrls;

set local role ezcare_schema_owner;
grant usage on schema app_operator to ezcare_proof_executor;
grant create on schema app_operator to ezcare_operator_ops;
grant create on schema app_private to ezcare_identity, ezcare_factor_guard;
reset role;

set local role ezcare_identity;

create function app_private.lock_factor_subject(p_subject pg_catalog.uuid)
returns void language sql volatile set search_path = pg_catalog, pg_temp
return pg_catalog.pg_advisory_xact_lock(
    pg_catalog.hashtextextended(p_subject::pg_catalog.text, 498250522)
);

create function app_private.has_single_totp(p_subject pg_catalog.uuid)
returns boolean language sql stable security definer set search_path = pg_catalog, pg_temp
return (
    select count(*) = 1 and bool_and(factor_type = 'totp' and status = 'verified')
    from app_private.auth_factor_metadata where user_id = p_subject
);

grant execute on function app_private.lock_factor_subject(uuid)
    to ezcare_factor_guard, ezcare_operator_ops;
grant execute on function app_private.has_single_totp(uuid) to ezcare_operator_ops;
reset role;

set local role ezcare_factor_guard;
create or replace function app_private.guard_privileged_factor_management()
returns trigger language plpgsql security definer set search_path = pg_catalog, pg_temp as $guard$
declare
    subject pg_catalog.uuid := case when tg_op = 'INSERT' then new.user_id else old.user_id end;
    account_status pg_catalog.text;
    has_session pg_catalog.bool;
begin
    perform app_private.lock_factor_subject(subject);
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
        raise exception 'Privileged factor enrollment is unavailable' using errcode = '42501';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$guard$;
reset role;

set local role ezcare_operator_ops;

-- Called on the independently SCRAM-authenticated operator connection.
grant execute on function app_operator.operator_identity() to ezcare_operator;

create function app_operator.provision_with_verified_proof(
    p_operator pg_catalog.name, p_target pg_catalog.uuid, p_role pg_catalog.text,
    p_session pg_catalog.uuid, p_totp_at pg_catalog.int8, p_deadline pg_catalog.int8
)
returns pg_catalog.jsonb language plpgsql volatile security definer
set search_path = pg_catalog, pg_temp as $provision$
declare
    target_role pg_catalog.text;
    target_status pg_catalog.text;
    cutoff pg_catalog.timestamptz;
    changed_at pg_catalog.timestamptz;
    operator_ref pg_catalog.uuid;
    correlation pg_catalog.uuid;
begin
    if session_user::pg_catalog.text !~ '^ezcare_verifier_[a-z][a-z0-9_]{0,32}$'
        or system_user is distinct from ('scram-sha-256:' || session_user::pg_catalog.text)
        or not pg_catalog.pg_has_role(session_user, 'ezcare_proof_executor', 'MEMBER')
        or pg_catalog.pg_has_role(session_user, 'ezcare_operator', 'MEMBER')
    then
        raise exception 'Trusted verifier required' using errcode = '42501';
    end if;
    if p_operator is null or p_operator::pg_catalog.text !~ '^ezcare_operator_[a-z][a-z0-9_]{0,32}$'
        or p_target is null or p_session is null or p_totp_at is null or p_deadline is null
        or p_role is null or p_role not in ('admin', 'doctor')
    then
        raise exception 'Invalid operation proof' using errcode = '42501';
    end if;
    -- A fresh statement snapshot after both locks is required for the Auth reads.
    if pg_catalog.current_setting('transaction_isolation') <> 'read committed' then
        raise exception 'READ COMMITTED is required' using errcode = '25000';
    end if;
    if p_role = 'admin' then
        perform pg_catalog.pg_advisory_xact_lock(498250521, 1);
        if exists (select 1 from app_private.accounts where role = 'admin')
            or exists (select 1 from app_private.security_audit_events where event_type = 'admin_bootstrapped')
        then
            raise exception 'Admin bootstrap unavailable' using errcode = 'PT409';
        end if;
    end if;

    perform app_private.lock_factor_subject(p_target);
    insert into app_private.accounts (id) values (p_target) on conflict do nothing;
    perform app_private.lock_accounts(p_target);
    select account.role, account.status, account.sessions_valid_after
        into target_role, target_status, cutoff from app_private.accounts as account where account.id = p_target;
    if target_role is distinct from 'patient' or target_status is distinct from 'active'
        or exists (select 1 from app_private.patient_profiles as profile where profile.account_id = p_target)
    then
        raise exception 'Dedicated privileged identity required' using errcode = 'PT409';
    end if;
    if not exists (
            select 1 from pg_catalog.pg_roles as operator
            where operator.rolname = p_operator and operator.rolcanlogin
                and pg_catalog.pg_has_role(operator.oid, 'ezcare_operator', 'MEMBER')
                and not pg_catalog.pg_has_role(operator.oid, 'ezcare_proof_executor', 'MEMBER')
        ) or not app_private.has_single_totp(p_target)
        or not app_private.valid_session(p_target, p_session, cutoff, true, 'aal2', p_totp_at, true)
    then
        raise exception 'Current TOTP proof and dedicated operator required' using errcode = '42501';
    end if;
    changed_at := pg_catalog.clock_timestamp();
    if p_deadline <= extract(epoch from changed_at)
        or p_deadline > extract(epoch from changed_at) + 20
    then
        raise exception 'Operation proof expired' using errcode = '42501';
    end if;

    operator_ref := pg_catalog.md5('ezcare-operator/v1:' || p_operator::pg_catalog.text)::pg_catalog.uuid;
    update app_private.accounts as account
    set role = p_role, sessions_valid_after = greatest(account.sessions_valid_after, changed_at),
        updated_at = changed_at
    where account.id = p_target;
    if p_role = 'doctor' then
        insert into app_private.doctor_verifications (account_id) values (p_target);
    end if;
    correlation := app_private.write_audit(
        case when p_role = 'admin' then 'admin_bootstrapped' else 'role_assigned' end,
        'operator', null, p_target, operator_ref
    );
    return pg_catalog.jsonb_build_object(
        'account_id', p_target, 'role', p_role, 'correlation_id', correlation
    );
end;
$provision$;

grant execute on function app_operator.provision_with_verified_proof(name, uuid, text, uuid, bigint, bigint)
    to ezcare_proof_executor;
reset role;

set local role ezcare_schema_owner;
revoke create on schema app_operator from ezcare_operator_ops;
revoke create on schema app_private from ezcare_identity, ezcare_factor_guard;
reset role;
