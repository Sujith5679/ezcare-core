do $migration$
begin
    if not exists (select 1 from pg_catalog.pg_roles where rolname = 'ezcare_schema_owner') then
        create role ezcare_schema_owner nologin noinherit nosuperuser
            nocreatedb nocreaterole noreplication nobypassrls;
    end if;

    if exists (
        select 1
        from pg_catalog.pg_roles
        where rolname = 'ezcare_schema_owner'
          and (rolcanlogin or rolinherit or rolsuper or rolcreatedb
            or rolcreaterole or rolreplication or rolbypassrls)
    ) or exists (
        select 1
        from pg_catalog.pg_auth_members as membership
        join pg_catalog.pg_roles as owner_role on owner_role.oid = membership.member
        where owner_role.rolname = 'ezcare_schema_owner'
    ) then
        raise exception 'EzCare schema owner has unexpected role capabilities';
    end if;
end;
$migration$;

grant ezcare_schema_owner to current_user with inherit false, set true;

-- Default grants belong to the role that creates the object, not the schema owner.
-- Future Core objects must be created as the restricted owner and granted deliberately.
set local role ezcare_schema_owner;
alter default privileges
    revoke all on tables from public, anon, authenticated, service_role, authenticator;
alter default privileges
    revoke all on sequences from public, anon, authenticated, service_role, authenticator;
alter default privileges
    revoke execute on functions from public, anon, authenticated, service_role, authenticator;
reset role;

create schema app_private;
create schema app_api;
revoke all on schema app_private, app_api from public, anon, authenticated, service_role, authenticator;

create table app_private.accounts (
    id uuid primary key references auth.users (id) on delete restrict,
    role text not null default 'patient',
    status text not null default 'active',
    sessions_valid_after timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint accounts_role_check check (role in ('patient', 'doctor', 'admin')),
    constraint accounts_status_check check (status in ('active', 'suspended'))
);
create index accounts_role_status_idx on app_private.accounts (role, status, id);

create table app_private.patient_profiles (
    id uuid primary key default gen_random_uuid(),
    account_id uuid not null unique references app_private.accounts (id) on delete restrict,
    display_name text not null,
    date_of_birth date not null,
    preferred_language text not null default 'en',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint patient_profiles_display_name_check check (
        char_length(display_name) between 1 and 120
        and display_name !~ '^[[:space:]]|[[:space:]]$'
    ),
    constraint patient_profiles_date_of_birth_check check (isfinite(date_of_birth)),
    constraint patient_profiles_language_check check (preferred_language = 'en')
);

create table app_private.doctor_verifications (
    account_id uuid primary key references app_private.accounts (id) on delete restrict,
    status text not null default 'pending',
    created_at timestamptz not null default now(),
    decided_at timestamptz,
    decided_by uuid references app_private.accounts (id) on delete restrict,
    decision_reason text,
    constraint doctor_verifications_status_check check (
        status in ('pending', 'verified_simulated', 'rejected')
    ),
    constraint doctor_verifications_decision_check check (
        (status = 'pending' and decided_at is null and decided_by is null and decision_reason is null)
        or (
            status in ('verified_simulated', 'rejected')
            and decided_at is not null and decided_at >= created_at
            and decided_by is not null and decided_by <> account_id
            and decision_reason is not null
            and (
                (status = 'verified_simulated' and decision_reason = 'synthetic_review_passed')
                or (status = 'rejected' and decision_reason = 'synthetic_review_failed')
            )
        )
    )
);
create index doctor_verifications_queue_idx
    on app_private.doctor_verifications (status, created_at, account_id);
create index doctor_verifications_reviewer_idx
    on app_private.doctor_verifications (decided_by) where decided_by is not null;

create table app_private.consent_events (
    id bigint generated always as identity primary key,
    patient_id uuid not null references app_private.patient_profiles (id) on delete restrict,
    actor_account_id uuid not null references app_private.accounts (id) on delete restrict,
    scope text not null,
    action text not null,
    notice_version text not null,
    operation_id uuid not null,
    grant_event_id bigint,
    occurred_at timestamptz not null default now(),
    constraint consent_events_scope_check check (scope = 'synthetic_record_storage_and_access'),
    constraint consent_events_notice_version_check check (
        notice_version ~ '^[a-z0-9][a-z0-9._-]{0,63}$'
    ),
    constraint consent_events_action_check check (
        (action = 'grant' and grant_event_id is null)
        or (action = 'revoke' and grant_event_id is not null and grant_event_id < id)
    ),
    constraint consent_events_operation_key unique (patient_id, scope, operation_id),
    constraint consent_events_patient_scope_event_key unique (patient_id, scope, id),
    constraint consent_events_grant_fk foreign key (patient_id, scope, grant_event_id)
        references app_private.consent_events (patient_id, scope, id) on delete restrict
);
create unique index consent_events_one_revocation_idx
    on app_private.consent_events (grant_event_id) where grant_event_id is not null;
create index consent_events_current_idx on app_private.consent_events (patient_id, scope, id desc);
create index consent_events_actor_idx on app_private.consent_events (actor_account_id);

create table app_private.security_audit_events (
    id bigint generated always as identity primary key,
    occurred_at timestamptz not null default now(),
    event_type text not null,
    outcome text not null,
    reason_code text,
    actor_kind text not null,
    actor_account_id uuid references app_private.accounts (id) on delete restrict,
    operator_ref uuid,
    subject_account_id uuid references app_private.accounts (id) on delete restrict,
    consent_event_id bigint references app_private.consent_events (id) on delete restrict,
    correlation_id uuid not null default gen_random_uuid(),
    constraint security_audit_events_type_check check (event_type in (
        'account_initialized', 'role_assigned', 'admin_bootstrapped', 'account_suspended',
        'account_reinstated', 'doctor_verified_simulated', 'doctor_verification_rejected',
        'consent_granted', 'consent_revoked', 'mfa_enrolled', 'mfa_factor_removed',
        'mfa_recovery_started', 'mfa_recovery_completed', 'sessions_revoked', 'audit_viewed',
        'fixture_accessed', 'authentication', 'authorization'
    )),
    constraint security_audit_events_outcome_check check (outcome in ('succeeded', 'denied', 'failed')),
    constraint security_audit_events_reason_check check (reason_code in (
        'policy_denied', 'invalid_session', 'mfa_required', 'account_inactive', 'consent_required',
        'invalid_transition', 'rate_limited', 'dependency_unavailable', 'operator_recovery',
        'synthetic_review_passed', 'synthetic_review_failed'
    )),
    constraint security_audit_events_actor_check check (
        (actor_kind = 'account' and actor_account_id is not null and operator_ref is null)
        or (actor_kind = 'operator' and actor_account_id is null and operator_ref is not null)
        or (actor_kind in ('system', 'unauthenticated') and actor_account_id is null and operator_ref is null)
    ),
    constraint security_audit_events_consent_check check (
        (consent_event_id is not null) = (
            event_type in ('consent_granted', 'consent_revoked') and outcome = 'succeeded'
        )
    )
);
create unique index security_audit_events_consent_idx
    on app_private.security_audit_events (consent_event_id) where consent_event_id is not null;
create index security_audit_events_time_idx on app_private.security_audit_events (occurred_at desc, id desc);
create index security_audit_events_type_idx on app_private.security_audit_events (event_type, occurred_at desc);
create index security_audit_events_actor_idx
    on app_private.security_audit_events (actor_account_id, occurred_at desc);
create index security_audit_events_subject_idx
    on app_private.security_audit_events (subject_account_id, occurred_at desc);
create index security_audit_events_correlation_idx on app_private.security_audit_events (correlation_id);

-- All private relations have default-deny RLS. Stage 2B.2 owns policies and RPCs.
alter table app_private.accounts enable row level security;
alter table app_private.accounts force row level security;
alter table app_private.patient_profiles enable row level security;
alter table app_private.patient_profiles force row level security;
alter table app_private.doctor_verifications enable row level security;
alter table app_private.doctor_verifications force row level security;
alter table app_private.consent_events enable row level security;
alter table app_private.consent_events force row level security;
alter table app_private.security_audit_events enable row level security;
alter table app_private.security_audit_events force row level security;

revoke all on all tables in schema app_private, app_api
    from public, anon, authenticated, service_role, authenticator;
revoke all on all sequences in schema app_private, app_api
    from public, anon, authenticated, service_role, authenticator;

grant create on schema app_private to ezcare_schema_owner;
alter table app_private.accounts owner to ezcare_schema_owner;
alter table app_private.patient_profiles owner to ezcare_schema_owner;
alter table app_private.doctor_verifications owner to ezcare_schema_owner;
alter table app_private.consent_events owner to ezcare_schema_owner;
alter table app_private.security_audit_events owner to ezcare_schema_owner;
alter schema app_private owner to ezcare_schema_owner;
alter schema app_api owner to ezcare_schema_owner;
