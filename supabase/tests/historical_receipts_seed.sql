-- Load only in a marked disposable database at migration 20261207000200.
begin;
insert into auth.users (id, email)
values ('00000000-0000-4000-8000-000000000010', 'receipt-upgrade@example.test');
insert into app_private.accounts (id) values ('00000000-0000-4000-8000-000000000010');
insert into app_private.patient_profiles (id, account_id, display_name, date_of_birth)
values ('00000000-0000-4000-9000-000000000010', '00000000-0000-4000-8000-000000000010',
    'Synthetic receipt history', date '2001-01-01');

insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
values ('00000000-0000-4000-9000-000000000010', '00000000-0000-4000-8000-000000000010',
    'synthetic_record_storage_and_access', 'grant', 'v1', '00000000-0000-4000-a000-000000000010');
insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version,
    operation_id, grant_event_id)
select patient_id, actor_account_id, scope, 'revoke', notice_version,
    '00000000-0000-4000-a000-000000000011', id
from app_private.consent_events where operation_id = '00000000-0000-4000-a000-000000000010';
commit;
