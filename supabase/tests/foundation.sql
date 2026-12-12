\set ON_ERROR_STOP on
begin;

do $test$
declare
    caller text;
    relation regclass;
    namespace text;
    expected_tables constant text[] := array[
        'accounts', 'consent_events', 'doctor_verifications', 'patient_profiles', 'security_audit_events'
    ];
begin
    assert current_setting('server_version_num')::integer / 10000 = 17, 'expected PostgreSQL 17';
    assert exists (
        select 1 from pg_extension
        where extname = 'vector' and extversion = '0.8.2' and extnamespace = 'extensions'::regnamespace
    ), 'expected vector 0.8.2 in extensions';
    assert ('[0,0]'::extensions.vector operator(extensions.<->) '[3,4]'::extensions.vector) = 5,
        'vector distance';
    assert (
        select array_agg(relname::text order by relname)
        from pg_class where relnamespace = 'app_private'::regnamespace and relkind = 'r'
    ) = expected_tables, 'exactly the five Core tables';
    assert not exists (
        select 1 from pg_class as relation
        where relation.relnamespace in ('app_api'::regnamespace, 'app_private'::regnamespace)
          and relation.relkind in ('v', 'm', 'f', 'p')
    ), 'no alternate Core relation exposure';
    assert not exists (
        select 1 from pg_class where relnamespace = 'app_api'::regnamespace
    ), 'API schema has no relations';
    assert not exists (
        select 1 from pg_proc
        where pronamespace in ('app_api'::regnamespace, 'app_private'::regnamespace)
    ), 'no Core functions';
    assert not exists (
        select 1 from pg_policies where schemaname in ('app_private', 'app_api')
    ), 'no partial policies';
    assert not exists (
        select 1 from pg_attribute as attribute
        join pg_class as relation on relation.oid = attribute.attrelid
        where relation.relnamespace in ('app_private'::regnamespace, 'app_api'::regnamespace)
          and attribute.atttypid in ('extensions.vector'::regtype, 'extensions.halfvec'::regtype)
    ), 'no Core embedding columns';
    assert exists (
        select 1 from pg_roles where rolname = 'ezcare_schema_owner'
          and not (rolcanlogin or rolinherit or rolsuper or rolbypassrls or rolcreaterole
            or rolcreatedb or rolreplication)
    ), 'restricted owner';
    assert not exists (
        select 1 from pg_namespace
        where nspname in ('app_api', 'app_private') and nspowner <> 'ezcare_schema_owner'::regrole
    ), 'dedicated schema ownership';

    foreach caller in array array['anon', 'authenticated', 'service_role', 'authenticator'] loop
        assert not pg_has_role(caller, 'ezcare_schema_owner', 'MEMBER'), caller || ' is an owner member';
        foreach namespace in array array['app_private', 'app_api'] loop
            assert not has_schema_privilege(caller, namespace, 'USAGE, CREATE'),
                caller || ' can use ' || namespace;
        end loop;
        for relation in
            select c.oid::regclass from pg_class as c
            where c.relnamespace = 'app_private'::regnamespace and c.relkind in ('r', 'S')
        loop
            assert (
                select relowner = 'ezcare_schema_owner'::regrole from pg_class where oid = relation
            ), 'Core object owner';
            if (select relkind from pg_class where oid = relation) = 'S' then
                assert not has_sequence_privilege(caller, relation, 'USAGE, SELECT, UPDATE'),
                    caller || ' has sequence privileges';
            else
                assert (select relrowsecurity and relforcerowsecurity from pg_class where oid = relation),
                    'RLS enabled and forced';
                assert not has_table_privilege(
                    caller, relation, 'SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER, MAINTAIN'
                ) and not has_any_column_privilege(caller, relation, 'SELECT, INSERT, UPDATE, REFERENCES'),
                    caller || ' has table or column privileges';
            end if;
        end loop;
        execute format('set local role %I', caller);
        begin
            perform id from app_private.accounts;
            raise exception '% unexpectedly read private data', caller;
        exception when insufficient_privilege then
            null;
        end;
        execute 'reset role';
    end loop;
end;
$test$;

-- These fixtures run only in the disposable test database and are rolled back below.
insert into auth.users (id, email) values
    ('00000000-0000-4000-8000-000000000001', 'patient-a@example.test'),
    ('00000000-0000-4000-8000-000000000002', 'patient-b@example.test'),
    ('00000000-0000-4000-8000-000000000003', 'doctor@example.test'),
    ('00000000-0000-4000-8000-000000000004', 'admin@example.test');
insert into app_private.accounts (id)
    select id from auth.users where email in ('patient-a@example.test', 'patient-b@example.test');
insert into app_private.accounts (id, role) values
    ('00000000-0000-4000-8000-000000000003', 'doctor'),
    ('00000000-0000-4000-8000-000000000004', 'admin');
insert into app_private.patient_profiles (id, account_id, display_name, date_of_birth) values
    ('00000000-0000-4000-9000-000000000001', '00000000-0000-4000-8000-000000000001', 'Synthetic A', '2000-01-01'),
    ('00000000-0000-4000-9000-000000000002', '00000000-0000-4000-8000-000000000002', 'Synthetic B', '2000-01-01');
insert into app_private.doctor_verifications (account_id)
    values ('00000000-0000-4000-8000-000000000003');

do $test$
declare
    event_id bigint;
    revoke_id bigint;
    operation uuid := gen_random_uuid();
    patient_a constant uuid := '00000000-0000-4000-9000-000000000001';
    patient_b constant uuid := '00000000-0000-4000-9000-000000000002';
    actor_a constant uuid := '00000000-0000-4000-8000-000000000001';
    actor_b constant uuid := '00000000-0000-4000-8000-000000000002';
    doctor constant uuid := '00000000-0000-4000-8000-000000000003';
    admin constant uuid := '00000000-0000-4000-8000-000000000004';
    fixture_scope constant text := 'synthetic_record_storage_and_access';
begin
    assert (select role = 'patient' and status = 'active' from app_private.accounts where id = actor_a),
        'account default values';
    assert (select status = 'pending' from app_private.doctor_verifications where account_id = doctor),
        'verification default';

    begin
        insert into app_private.accounts (id) values (gen_random_uuid());
        raise exception 'accepted account without Auth identity';
    exception when foreign_key_violation then null;
    end;
    begin
        update app_private.accounts set role = 'superuser' where id = actor_a;
        raise exception 'accepted unknown account role';
    exception when check_violation then null;
    end;
    begin
        update app_private.accounts set status = 'unknown' where id = actor_a;
        raise exception 'accepted unknown account status';
    exception when check_violation then null;
    end;
    begin
        delete from auth.users where id = actor_a;
        raise exception 'cascaded Auth identity deletion';
    exception when foreign_key_violation then null;
    end;
    begin
        insert into app_private.patient_profiles (account_id, display_name, date_of_birth)
        values (actor_a, 'Duplicate', '2000-01-01');
        raise exception 'accepted duplicate patient profile';
    exception when unique_violation then null;
    end;
    begin
        update app_private.patient_profiles set display_name = E'\t ' where id = patient_a;
        raise exception 'accepted blank display name';
    exception when check_violation then null;
    end;
    begin
        update app_private.patient_profiles set preferred_language = 'unknown' where id = patient_a;
        raise exception 'accepted unsupported language';
    exception when check_violation then null;
    end;
    begin
        update app_private.doctor_verifications set status = 'verified_simulated' where account_id = doctor;
        raise exception 'accepted verification without a decision';
    exception when check_violation then null;
    end;
    begin
        update app_private.doctor_verifications
        set status = 'verified_simulated', decided_at = now(), decided_by = doctor,
            decision_reason = 'synthetic_review_passed'
        where account_id = doctor;
        raise exception 'accepted self-review';
    exception when check_violation then null;
    end;
    update app_private.doctor_verifications
    set status = 'verified_simulated', decided_at = now(), decided_by = admin,
        decision_reason = 'synthetic_review_passed'
    where account_id = doctor;

    insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
    values (patient_a, actor_a, fixture_scope, 'grant', 'v1', operation) returning id into event_id;
    begin
        insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
        values (patient_a, actor_a, 'other_purpose', 'grant', 'v1', gen_random_uuid());
        raise exception 'accepted an unknown consent purpose';
    exception when check_violation then null;
    end;
    begin
        insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
        values (patient_a, actor_a, fixture_scope, 'grant', 'free text', gen_random_uuid());
        raise exception 'accepted invalid notice version';
    exception when check_violation then null;
    end;
    begin
        insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
        values (patient_a, actor_a, fixture_scope, 'revoke', 'v1', gen_random_uuid());
        raise exception 'accepted revocation without a grant reference';
    exception when check_violation then null;
    end;
    begin
        insert into app_private.consent_events (patient_id, actor_account_id, scope, action, notice_version, operation_id)
        values (patient_a, actor_a, fixture_scope, 'grant', 'v1', operation);
        raise exception 'accepted duplicate consent operation';
    exception when unique_violation then null;
    end;
    begin
        insert into app_private.consent_events (
            patient_id, actor_account_id, scope, action, notice_version, operation_id, grant_event_id
        ) values (patient_b, actor_b, fixture_scope, 'revoke', 'v1', gen_random_uuid(), event_id);
        raise exception 'accepted cross-patient revocation reference';
    exception when foreign_key_violation then null;
    end;
    insert into app_private.consent_events (
        patient_id, actor_account_id, scope, action, notice_version, operation_id, grant_event_id
    ) values (patient_a, actor_a, fixture_scope, 'revoke', 'v1', gen_random_uuid(), event_id)
    returning id into revoke_id;
    begin
        insert into app_private.consent_events (
            patient_id, actor_account_id, scope, action, notice_version, operation_id, grant_event_id
        ) values (patient_a, actor_a, fixture_scope, 'revoke', 'v1', gen_random_uuid(), event_id);
        raise exception 'accepted a second revocation for the same grant';
    exception when unique_violation then null;
    end;

    begin
        insert into app_private.security_audit_events (event_type, outcome, actor_kind)
        values ('authorization', 'denied', 'account');
        raise exception 'accepted an audit account actor without an identity';
    exception when check_violation then null;
    end;
    begin
        insert into app_private.security_audit_events (event_type, outcome, actor_kind, reason_code)
        values ('authorization', 'denied', 'unauthenticated', 'arbitrary payload');
        raise exception 'accepted free-text audit reason';
    exception when check_violation then null;
    end;
    insert into app_private.security_audit_events (
        event_type, outcome, actor_kind, actor_account_id, consent_event_id
    ) values
        ('consent_granted', 'succeeded', 'account', actor_a, event_id),
        ('consent_revoked', 'succeeded', 'account', actor_a, revoke_id);
    begin
        insert into app_private.security_audit_events (
            event_type, outcome, actor_kind, actor_account_id, consent_event_id
        ) values ('consent_granted', 'succeeded', 'account', actor_a, event_id);
        raise exception 'accepted duplicate consent mutation audit';
    exception when unique_violation then null;
    end;
end;
$test$;

set local role ezcare_schema_owner;
do $test$
begin
    assert not exists (select 1 from app_private.accounts), 'forced RLS applies to the table owner';
end;
$test$;
-- Simulate a future accidental table grant without persisting it. RLS remains default-deny.
grant usage on schema app_private to authenticated;
grant select on app_private.accounts to authenticated;
create function app_api.test_default_execution() returns integer language sql as 'select 1';
reset role;

do $test$
begin
    assert not has_function_privilege('authenticated', 'app_api.test_default_execution()', 'EXECUTE'),
        'owner functions must not default to public execute';
end;
$test$;
set local role authenticated;
do $test$
begin
    assert not exists (select 1 from app_private.accounts), 'RLS must deny even with a table grant';
end;
$test$;
reset role;

rollback;
\echo 'Core foundation checks passed'
