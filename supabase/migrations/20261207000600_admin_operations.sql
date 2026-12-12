set local role ezcare_schema_owner;
grant create on schema app_private to ezcare_admin_ops;
grant select (id, role, status, sessions_valid_after, updated_at),
    update (status, sessions_valid_after, updated_at) on app_private.accounts to ezcare_admin_ops;
create policy admin_operational_accounts on app_private.accounts for select to ezcare_admin_ops
    using (role in ('patient', 'doctor') and app_private.current_actor('admin') is not null);
create policy admin_operational_status on app_private.accounts for update to ezcare_admin_ops
    using (role in ('patient', 'doctor') and app_private.current_actor('admin', true) is not null)
    with check (role in ('patient', 'doctor') and app_private.current_actor('admin', true) is not null);

grant select (account_id, status, created_at, decided_at),
    update (status, decided_at, decided_by, decision_reason)
    on app_private.doctor_verifications to ezcare_admin_ops;
create policy admin_verification_read on app_private.doctor_verifications
    for select to ezcare_admin_ops using (app_private.current_actor('admin') is not null);
create policy admin_verification_decide on app_private.doctor_verifications
    for update to ezcare_admin_ops
    using (status = 'pending' and app_private.current_actor('admin', true) is not null)
    with check (
        status in ('verified_simulated', 'rejected') and decided_by = app_private.current_actor('admin', true)
        and exists (
            select 1 from app_private.accounts as account
            where account.id = account_id and account.role = 'doctor' and account.status = 'active'
        )
    );

grant select (id, occurred_at, event_type, outcome, reason_code, actor_kind, correlation_id)
    on app_private.security_audit_events to ezcare_admin_ops;
create policy admin_audit_projection on app_private.security_audit_events
    for select to ezcare_admin_ops using (app_private.current_actor('admin') is not null);
reset role;

set local role ezcare_admin_ops;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.verification_queue(p_before_id uuid, p_limit integer)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
begin
    perform app_private.current_actor('admin');
    if p_limit is null or p_limit not between 1 and 100 then
        raise exception 'Invalid page size' using errcode = '22023';
    end if;
    return (
        select coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(page) order by page.account_id), '[]')
        from (
            select verification.account_id, verification.status, verification.created_at
            from app_private.doctor_verifications as verification
            join app_private.accounts as account on account.id = verification.account_id
            where verification.status = 'pending' and account.role = 'doctor'
                and account.status = 'active'
                and (p_before_id is null or verification.account_id > p_before_id)
            order by verification.account_id limit p_limit
        ) as page
    );
end;
$$;

create function app_private.decide_verification(p_target uuid, p_decision text)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    selected_reason text;
    event_type text;
    decision_time timestamptz := pg_catalog.clock_timestamp();
    correlation uuid;
begin
    if p_target is null or p_target = actor or p_decision is null
        or p_decision not in ('verified_simulated', 'rejected')
    then
        raise exception 'Invalid verification input' using errcode = '22023';
    end if;
    perform app_private.current_actor('admin', true);
    perform app_private.lock_accounts(actor, p_target);
    perform app_private.current_actor('admin', true);

    if not exists (
        select 1 from app_private.accounts as account
        where account.id = p_target and account.role = 'doctor' and account.status = 'active'
    ) then
        raise exception 'Verification transition unavailable' using errcode = 'PT409';
    end if;
    decision_time := pg_catalog.clock_timestamp();
    if p_decision = 'verified_simulated' then
        selected_reason := 'synthetic_review_passed';
        event_type := 'doctor_verified_simulated';
    else
        selected_reason := 'synthetic_review_failed';
        event_type := 'doctor_verification_rejected';
    end if;
    update app_private.doctor_verifications as verification
    set status = p_decision, decided_at = decision_time, decided_by = actor,
        decision_reason = selected_reason
    where verification.account_id = p_target and verification.status = 'pending';
    if not found then
        raise exception 'Verification transition unavailable' using errcode = 'PT409';
    end if;
    correlation := app_private.write_audit(
        event_type, 'account', actor, p_target, null, null, selected_reason
    );
    return pg_catalog.jsonb_build_object(
        'account_id', p_target, 'status', p_decision, 'decided_at', decision_time,
        'correlation_id', correlation
    );
end;
$$;

create function app_private.operational_account(p_target uuid)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
begin
    perform app_private.current_actor('admin');
    return (
        select pg_catalog.jsonb_build_object(
            'account_id', account.id, 'role', account.role, 'status', account.status,
            'updated_at', account.updated_at
        )
        from app_private.accounts as account
        where account.id = p_target and account.role in ('patient', 'doctor')
    );
end;
$$;

create function app_private.change_account_status(p_target uuid, p_status text)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    correlation uuid;
    account_role text;
    changed_at timestamptz;
begin
    if p_target is null or p_target = actor or p_status is null
        or p_status not in ('active', 'suspended')
    then
        raise exception 'Invalid status input' using errcode = '22023';
    end if;
    perform app_private.current_actor('admin', true);
    perform app_private.lock_accounts(actor, p_target);
    perform app_private.current_actor('admin', true);

    if p_status = 'active' and app_private.recovery_pending(p_target) then
        raise exception 'Status transition unavailable' using errcode = 'PT409';
    end if;
    changed_at := pg_catalog.clock_timestamp();
    update app_private.accounts as account
    set status = p_status, sessions_valid_after = greatest(account.sessions_valid_after, changed_at),
        updated_at = changed_at
    where account.id = p_target and account.role in ('patient', 'doctor') and account.status <> p_status
    returning account.role into account_role;
    if not found then
        raise exception 'Status transition unavailable' using errcode = 'PT409';
    end if;
    correlation := app_private.write_audit(
        case when p_status = 'suspended' then 'account_suspended' else 'account_reinstated' end,
        'account', actor, p_target
    );
    return pg_catalog.jsonb_build_object(
        'account_id', p_target, 'role', account_role, 'status', p_status,
        'updated_at', changed_at, 'correlation_id', correlation
    );
end;
$$;

create function app_private.audit_summaries(p_before bigint, p_limit integer)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    events jsonb;
    correlation uuid;
begin
    if p_limit is null or p_limit not between 1 and 100 or (p_before is not null and p_before <= 0) then
        raise exception 'Invalid audit page' using errcode = '22023';
    end if;
    perform app_private.current_actor('admin');
    perform app_private.lock_accounts(actor);
    perform app_private.current_actor('admin');
    select coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(page) order by page.id desc), '[]')
    into events
    from (
        select event.id, event.occurred_at, event.event_type, event.outcome, event.reason_code,
            event.actor_kind, event.correlation_id
        from app_private.security_audit_events as event
        where p_before is null or event.id < p_before
        order by event.id desc limit p_limit
    ) as page;
    correlation := app_private.write_audit('audit_viewed', 'account', actor, actor);
    return pg_catalog.jsonb_build_object('events', events, 'correlation_id', correlation);
end;
$$;

reset role;
set local role ezcare_schema_owner;
revoke create on schema app_private from ezcare_admin_ops;
reset role;
