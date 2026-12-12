set local role ezcare_schema_owner;

create table app_private.consent_operation_receipts (
    patient_id uuid not null references app_private.patient_profiles (id) on delete restrict,
    scope text not null,
    operation_id uuid not null,
    revision bigint not null,
    previous_revision bigint generated always as (nullif(revision - 1, 0)) stored,
    action text not null,
    notice_version text not null,
    outcome text not null,
    consent_event_id bigint,
    occurred_at timestamptz not null default pg_catalog.clock_timestamp(),
    constraint consent_receipts_pkey primary key (patient_id, scope, operation_id),
    constraint consent_receipts_revision_key unique (patient_id, scope, revision),
    constraint consent_receipts_scope_check check (scope = 'synthetic_record_storage_and_access'),
    constraint consent_receipts_revision_check check (revision > 0),
    constraint consent_receipts_action_check check (action in ('grant', 'revoke')),
    constraint consent_receipts_notice_check check (notice_version ~ '^[a-z0-9][a-z0-9._-]{0,63}$'),
    constraint consent_receipts_outcome_check check (
        outcome = 'no_change' or (outcome = 'transitioned' and consent_event_id is not null)
    ),
    constraint consent_receipts_previous_fk foreign key (patient_id, scope, previous_revision)
        references app_private.consent_operation_receipts (patient_id, scope, revision)
        on delete restrict,
    constraint consent_receipts_event_fk foreign key (patient_id, scope, consent_event_id)
        references app_private.consent_events (patient_id, scope, id) on delete restrict
);

create unique index consent_receipts_transition_idx
    on app_private.consent_operation_receipts (consent_event_id) where outcome = 'transitioned';
create index consent_receipts_event_idx
    on app_private.consent_operation_receipts (patient_id, scope, consent_event_id)
    where consent_event_id is not null;

-- Preserve operation identities in older synthetic snapshots, in transition order.
create policy consent_receipts_migration_read on app_private.consent_events
    for select to ezcare_schema_owner using (true);
insert into app_private.consent_operation_receipts (
    patient_id, scope, operation_id, revision, action, notice_version, outcome, consent_event_id,
    occurred_at
)
select patient_id, scope, operation_id,
    pg_catalog.row_number() over (partition by patient_id, scope order by id),
    action, notice_version, 'transitioned', id, occurred_at
from app_private.consent_events;
drop policy consent_receipts_migration_read on app_private.consent_events;

revoke all on app_private.consent_operation_receipts
    from public, anon, authenticated, service_role, authenticator;
alter table app_private.consent_operation_receipts enable row level security;
alter table app_private.consent_operation_receipts force row level security;

reset role;
