set local role ezcare_schema_owner;
grant create on schema app_private to ezcare_identity, ezcare_factor_guard;
grant select (status) on app_private.accounts to ezcare_factor_guard;
reset role;

set local role ezcare_identity;
create function app_private.factor_management_state(p_account uuid)
returns table (has_session boolean, has_verified_factor boolean)
language sql volatile security definer set search_path = pg_catalog
begin atomic
    select exists (
        select 1 from app_private.auth_session_metadata as session where session.user_id = p_account
    ), exists (
        select 1 from app_private.auth_factor_metadata as factor
        where factor.user_id = p_account and factor.status = 'verified'
    );
end;
grant execute on function app_private.factor_management_state(uuid), app_private.lock_accounts(uuid, uuid)
    to ezcare_factor_guard;
reset role;

set local role ezcare_operator_ops;
grant execute on function app_private.recovery_pending(uuid) to ezcare_factor_guard;
reset role;

set local role ezcare_factor_guard;
create function app_private.guard_privileged_factor_management()
returns trigger language plpgsql security definer set search_path = pg_catalog as $$
declare
    subject uuid := case when tg_op = 'INSERT' then new.user_id else old.user_id end;
    account_status text;
    has_session boolean;
    has_verified_factor boolean;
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

    select state.has_session, state.has_verified_factor
    into has_session, has_verified_factor
    from app_private.factor_management_state(subject) as state;
    if tg_op = 'DELETE' or (tg_op = 'UPDATE' and old.status = 'verified') then
        if account_status <> 'suspended' or has_session or not app_private.recovery_pending(subject) then
            raise exception 'Operator-managed factor reset required' using errcode = '42501';
        end if;
    elsif has_verified_factor then
        -- The pinned Auth handler checks session AAL during enrollment and does not pass the
        -- request bearer to PostgreSQL. Keep additional enrollment closed for privileged accounts.
        raise exception 'Additional factor enrollment is unavailable' using errcode = '42501';
    end if;
    if tg_op = 'DELETE' then
        return old;
    end if;
    return new;
end;
$$;
grant execute on function app_private.guard_privileged_factor_management()
    to session_user, supabase_auth_admin;
reset role;

create trigger ezcare_privileged_factor_insert
    before insert on auth.mfa_factors for each row
    execute function app_private.guard_privileged_factor_management();
create trigger ezcare_privileged_verified_factor_delete
    before delete on auth.mfa_factors for each row when (old.status = 'verified')
    execute function app_private.guard_privileged_factor_management();
create trigger ezcare_privileged_factor_change
    before update of status, user_id, factor_type, id on auth.mfa_factors for each row
    when (
        (new.status is distinct from old.status and (old.status = 'verified' or new.status = 'verified'))
        or (old.status = 'verified' and (
            new.user_id is distinct from old.user_id or new.factor_type is distinct from old.factor_type
            or new.id is distinct from old.id
        ))
    )
    execute function app_private.guard_privileged_factor_management();

set local role ezcare_schema_owner;
revoke create on schema app_private from ezcare_identity, ezcare_factor_guard;
reset role;
