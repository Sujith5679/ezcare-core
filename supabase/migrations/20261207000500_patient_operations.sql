set local role ezcare_schema_owner;

grant create on schema app_private to ezcare_identity, ezcare_patient_ops;
grant insert (id) on app_private.accounts to ezcare_patient_ops;
create policy patient_account_initialize on app_private.accounts
    for insert to ezcare_patient_ops with check (
        id = app_private.current_actor(null, false, true) and role = 'patient'
        and status = 'active' and sessions_valid_after is null
    );

grant select on app_private.patient_profiles to ezcare_patient_ops;
grant insert (account_id, display_name, date_of_birth, preferred_language)
    on app_private.patient_profiles to ezcare_patient_ops;
grant update (display_name, date_of_birth, preferred_language, updated_at)
    on app_private.patient_profiles to ezcare_patient_ops;
create policy patient_profile_read on app_private.patient_profiles for select to ezcare_patient_ops
    using (account_id = app_private.current_actor('patient'));
create policy patient_profile_create on app_private.patient_profiles for insert to ezcare_patient_ops
    with check (account_id = app_private.current_actor('patient'));
create policy patient_profile_update on app_private.patient_profiles for update to ezcare_patient_ops
    using (account_id = app_private.current_actor('patient'))
    with check (account_id = app_private.current_actor('patient'));

grant select on app_private.consent_events, app_private.consent_operation_receipts
    to ezcare_patient_ops;
grant insert (patient_id, actor_account_id, scope, action, notice_version, operation_id,
    grant_event_id, occurred_at) on app_private.consent_events to ezcare_patient_ops;
grant insert (patient_id, scope, operation_id, revision, action, notice_version, outcome,
    consent_event_id) on app_private.consent_operation_receipts to ezcare_patient_ops;
create policy patient_consent_read on app_private.consent_events for select to ezcare_patient_ops
    using (exists (
        select 1 from app_private.patient_profiles as profile where profile.id = patient_id
    ));
create policy patient_consent_append on app_private.consent_events for insert to ezcare_patient_ops
    with check (
        actor_account_id = app_private.current_actor('patient')
        and scope = 'synthetic_record_storage_and_access'
        and exists (
            select 1 from app_private.patient_profiles as profile where profile.id = patient_id
        )
    );
create policy patient_receipt_read on app_private.consent_operation_receipts
    for select to ezcare_patient_ops using (exists (
        select 1 from app_private.patient_profiles as profile where profile.id = patient_id
    ));
create policy patient_receipt_append on app_private.consent_operation_receipts
    for insert to ezcare_patient_ops with check (
        scope = 'synthetic_record_storage_and_access'
        and exists (
            select 1 from app_private.patient_profiles as profile where profile.id = patient_id
        )
    );

grant select (account_id, status, created_at, decided_at) on app_private.doctor_verifications
    to ezcare_patient_ops;
create policy doctor_verification_self on app_private.doctor_verifications
    for select to ezcare_patient_ops using (account_id = app_private.current_actor('doctor'));
reset role;

set local role ezcare_identity;

create function app_private.own_account()
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.current_actor();
begin
    return (
        select pg_catalog.jsonb_build_object(
            'account_id', account.id, 'role', account.role, 'status', account.status,
            'assurance_level', app_private.request_claims() ->> 'aal'
        )
        from app_private.accounts as account where account.id = actor
    );
end;
$$;
grant execute on function app_private.own_account() to ezcare_patient_ops;
reset role;

set local role ezcare_patient_ops;
alter default privileges revoke execute on functions from public, anon, authenticated,
    service_role, authenticator;

create function app_private.initialize_patient()
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.current_actor(null, false, true);
begin
    insert into app_private.accounts (id) values (actor) on conflict do nothing;
    if found then
        perform app_private.write_audit('account_initialized', 'account', actor, actor);
    end if;
    return app_private.own_account();
end;
$$;

create function app_private.patient_profile()
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.current_actor('patient');
begin
    return (
        select pg_catalog.to_jsonb(profile) - 'account_id'
        from app_private.patient_profiles as profile where profile.account_id = actor
    );
end;
$$;

create function app_private.save_patient_profile(p_name text, p_birth_date date, p_language text)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    name text;
begin
    if p_name is null or char_length(p_name) > 240
        or p_birth_date is null or not pg_catalog.isfinite(p_birth_date)
        or p_birth_date > (pg_catalog.clock_timestamp() at time zone 'Asia/Kolkata')::date
        or p_language is distinct from 'en'
    then
        raise exception 'Invalid profile input' using errcode = '22023';
    end if;
    name := pg_catalog.regexp_replace(p_name, '^[[:space:]]+|[[:space:]]+$', '', 'g');
    if char_length(name) not between 1 and 120 then
        raise exception 'Invalid profile input' using errcode = '22023';
    end if;
    perform app_private.lock_accounts(actor);
    perform app_private.current_actor('patient');
    insert into app_private.patient_profiles (account_id, display_name, date_of_birth, preferred_language)
    values (actor, name, p_birth_date, p_language)
    on conflict (account_id) do update set
        display_name = excluded.display_name, date_of_birth = excluded.date_of_birth,
        preferred_language = excluded.preferred_language, updated_at = pg_catalog.clock_timestamp();
    return app_private.patient_profile();
end;
$$;

create function app_private.own_doctor_verification()
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.current_actor('doctor');
begin
    return (
        select pg_catalog.jsonb_build_object(
            'status', verification.status, 'created_at', verification.created_at,
            'decided_at', verification.decided_at
        )
        from app_private.doctor_verifications as verification where verification.account_id = actor
    );
end;
$$;

create function app_private.consent_state_for_profile(p_patient uuid, p_scope text)
returns jsonb language sql volatile set search_path = pg_catalog
return pg_catalog.jsonb_build_object(
    'scope', p_scope,
    'revision', coalesce((
        select max(receipt.revision) from app_private.consent_operation_receipts as receipt
        where receipt.patient_id = p_patient and receipt.scope = p_scope
    ), 0),
    'granted', coalesce((
        select event.action = 'grant' and event.notice_version = 'v1'
        from app_private.consent_events as event
        where event.patient_id = p_patient and event.scope = p_scope order by event.id desc limit 1
    ), false),
    'current_notice_version', 'v1',
    'latest_event', (
        select pg_catalog.jsonb_build_object(
            'id', event.id, 'action', event.action, 'notice_version', event.notice_version,
            'grant_event_id', event.grant_event_id, 'occurred_at', event.occurred_at
        )
        from app_private.consent_events as event
        where event.patient_id = p_patient and event.scope = p_scope order by event.id desc limit 1
    )
);

create function app_private.consent_details(p_scope text, p_before bigint, p_limit integer)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.current_actor('patient');
    patient uuid;
    history jsonb;
begin
    if p_scope is distinct from 'synthetic_record_storage_and_access'
        or p_limit is null or p_limit not between 0 and 100
        or (p_before is not null and (p_before <= 0 or p_limit = 0))
    then
        raise exception 'Invalid consent input' using errcode = '22023';
    end if;
    select profile.id into patient
    from app_private.patient_profiles as profile where profile.account_id = actor;
    if patient is null then
        raise exception 'Profile required' using errcode = '42501';
    end if;
    select coalesce(pg_catalog.jsonb_agg(pg_catalog.to_jsonb(page) order by page.id desc), '[]')
    into history
    from (
        select event.id, event.action, event.notice_version, event.grant_event_id, event.occurred_at
        from app_private.consent_events as event
        where event.patient_id = patient and event.scope = p_scope
            and (p_before is null or event.id < p_before)
        order by event.id desc limit p_limit
    ) as page;
    return pg_catalog.jsonb_build_object(
        'state', app_private.consent_state_for_profile(patient, p_scope), 'history', history
    );
end;
$$;

create function app_private.change_consent(
    p_action text, p_scope text, p_notice_version text, p_operation_id uuid, p_expected_revision bigint
)
returns jsonb language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    patient uuid;
    current_revision bigint;
    previous_event app_private.consent_events%rowtype;
    receipt app_private.consent_operation_receipts%rowtype;
    event_id bigint;
    outcome text := 'no_change';
begin
    if p_action is null or p_action not in ('grant', 'revoke')
        or p_scope is distinct from 'synthetic_record_storage_and_access'
        or p_operation_id is null or p_expected_revision is null or p_expected_revision < 0
        or p_notice_version is null or p_notice_version !~ '^[a-z0-9][a-z0-9._-]{0,63}$'
    then
        raise exception 'Invalid consent input' using errcode = '22023';
    end if;

    perform app_private.lock_accounts(actor);
    perform app_private.current_actor('patient');
    select profile.id into patient
    from app_private.patient_profiles as profile where profile.account_id = actor for no key update;
    if patient is null then
        raise exception 'Profile required' using errcode = '42501';
    end if;

    select existing.* into receipt
    from app_private.consent_operation_receipts as existing
    where existing.patient_id = patient and existing.scope = p_scope
        and existing.operation_id = p_operation_id;
    if found then
        if receipt.action <> p_action or receipt.notice_version <> p_notice_version
            or receipt.revision - 1 <> p_expected_revision
        then
            raise exception 'Consent operation ID conflict' using errcode = 'PT409';
        end if;
    else
        select coalesce(max(existing.revision), 0) into current_revision
        from app_private.consent_operation_receipts as existing
        where existing.patient_id = patient and existing.scope = p_scope;
        if p_expected_revision <> current_revision then
            raise exception 'Consent revision changed' using errcode = 'PT409';
        end if;
        select event.* into previous_event
        from app_private.consent_events as event
        where event.patient_id = patient and event.scope = p_scope order by event.id desc limit 1;
        if p_notice_version <> 'v1' and (
            p_action = 'grant' or p_notice_version is distinct from previous_event.notice_version
        ) then
            raise exception 'Invalid consent notice' using errcode = '22023';
        end if;

        event_id := previous_event.id;
        if (p_action = 'grant' and (
                previous_event.action is distinct from 'grant' or previous_event.notice_version <> 'v1'
            )) or (p_action = 'revoke' and previous_event.action = 'grant')
        then
            insert into app_private.consent_events as event (
                patient_id, actor_account_id, scope, action, notice_version, operation_id,
                grant_event_id, occurred_at
            ) values (
                patient, actor, p_scope, p_action,
                case when p_action = 'revoke' then previous_event.notice_version else p_notice_version end,
                p_operation_id, case when p_action = 'revoke' then previous_event.id end,
                pg_catalog.clock_timestamp()
            )
            returning event.id into event_id;
            outcome := 'transitioned';
            perform app_private.write_audit(
                case when p_action = 'grant' then 'consent_granted' else 'consent_revoked' end,
                'account', actor, actor, null, event_id
            );
        end if;

        insert into app_private.consent_operation_receipts as new_receipt (
            patient_id, scope, operation_id, revision, action, notice_version, outcome, consent_event_id
        ) values (
            patient, p_scope, p_operation_id, current_revision + 1, p_action, p_notice_version,
            outcome, event_id
        )
        returning new_receipt.* into receipt;
    end if;
    return pg_catalog.jsonb_build_object(
        'receipt', pg_catalog.to_jsonb(receipt) - 'patient_id' - 'previous_revision',
        'state', app_private.consent_state_for_profile(patient, p_scope)
    );
end;
$$;

reset role;
set local role ezcare_schema_owner;
revoke create on schema app_private from ezcare_identity, ezcare_patient_ops;
reset role;
