-- This script is applied only to the marked disposable database by the integration runner.
set role ezcare_schema_owner;
create table app_private.test_synthetic_records (
    patient_id uuid primary key references app_private.patient_profiles (id),
    marker text not null check (marker = 'sandbox integration fixture')
);
alter table app_private.test_synthetic_records enable row level security;
alter table app_private.test_synthetic_records force row level security;
grant select, insert on app_private.test_synthetic_records to ezcare_patient_ops;
grant create on schema app_private to ezcare_patient_ops;
create policy synthetic_fixture_read on app_private.test_synthetic_records
    for select to ezcare_patient_ops using (
        exists (select 1 from app_private.patient_profiles as profile where profile.id = patient_id)
        and (app_private.consent_state_for_profile(
            patient_id, 'synthetic_record_storage_and_access'
        ) ->> 'granted')::boolean
    );
create policy synthetic_fixture_write on app_private.test_synthetic_records
    for insert to ezcare_patient_ops with check (
        exists (select 1 from app_private.patient_profiles as profile where profile.id = patient_id)
        and (app_private.consent_state_for_profile(
            patient_id, 'synthetic_record_storage_and_access'
        ) ->> 'granted')::boolean
    );
reset role;

set role ezcare_patient_ops;
create function app_private.test_fixture_access(p_write boolean)
returns boolean language plpgsql volatile security definer set search_path = pg_catalog as $$
declare
    actor uuid := app_private.caller_id();
    patient uuid;
begin
    perform app_private.lock_accounts(actor);
    perform app_private.current_actor('patient');
    select profile.id into patient from app_private.patient_profiles as profile
    where profile.account_id = actor for no key update;
    if patient is null or not (app_private.consent_state_for_profile(
        patient, 'synthetic_record_storage_and_access'
    ) ->> 'granted')::boolean then
        raise exception 'Consent required' using errcode = '42501';
    end if;
    if p_write then
        insert into app_private.test_synthetic_records (patient_id, marker)
        values (patient, 'sandbox integration fixture') on conflict do nothing;
    end if;
    perform app_private.write_audit('fixture_accessed', 'account', actor, actor);
    return exists (
        select 1 from app_private.test_synthetic_records as fixture where fixture.patient_id = patient
    );
end;
$$;
grant execute on function app_private.test_fixture_access(boolean) to authenticated;
reset role;

set role ezcare_schema_owner;
create function app_api.test_fixture_access(p_write boolean)
returns boolean language sql volatile security invoker set search_path = pg_catalog
return app_private.test_fixture_access(p_write);
grant execute on function app_api.test_fixture_access(boolean) to authenticated;
revoke create on schema app_private from ezcare_patient_ops;
reset role;
notify pgrst, 'reload schema';
