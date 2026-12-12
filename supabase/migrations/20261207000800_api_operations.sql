set local role ezcare_identity;
grant execute on function app_private.own_account() to authenticated;
reset role;

set local role ezcare_patient_ops;
grant execute on function app_private.initialize_patient(), app_private.patient_profile(),
    app_private.save_patient_profile(text, date, text), app_private.own_doctor_verification(),
    app_private.consent_details(text, bigint, integer),
    app_private.change_consent(text, text, text, uuid, bigint)
    to authenticated;
reset role;

set local role ezcare_admin_ops;
grant execute on function app_private.verification_queue(uuid, integer),
    app_private.decide_verification(uuid, text), app_private.operational_account(uuid),
    app_private.change_account_status(uuid, text), app_private.audit_summaries(bigint, integer)
    to authenticated;
reset role;

set local role ezcare_schema_owner;

-- Parsed SQL bodies resolve private callees at migration time. Callers receive no private
-- schema USAGE. They can execute the bound, independently authorized callee through the wrapper.
create function app_api.initialize_patient_account()
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.initialize_patient();

create function app_api.get_account()
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.own_account();

create function app_api.get_patient_profile()
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.patient_profile();

create function app_api.save_patient_profile(p_name text, p_birth_date date, p_language text)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.save_patient_profile(p_name, p_birth_date, p_language);

create function app_api.get_consent_state(p_scope text)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.consent_details(p_scope, null, 0) -> 'state';

create function app_api.list_consent_history(p_scope text, p_before bigint default null, p_limit integer default 25)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.consent_details(p_scope, p_before, p_limit);

create function app_api.grant_consent(
    p_scope text, p_notice_version text, p_operation_id uuid, p_expected_revision bigint
)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.change_consent('grant', p_scope, p_notice_version, p_operation_id, p_expected_revision);

create function app_api.revoke_consent(
    p_scope text, p_notice_version text, p_operation_id uuid, p_expected_revision bigint
)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.change_consent('revoke', p_scope, p_notice_version, p_operation_id, p_expected_revision);

create function app_api.get_doctor_verification()
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.own_doctor_verification();

create function app_api.list_doctor_verifications(p_after_id uuid default null, p_limit integer default 25)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.verification_queue(p_after_id, p_limit);

create function app_api.decide_doctor_verification(p_target uuid, p_decision text)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.decide_verification(p_target, p_decision);

create function app_api.get_operational_account(p_target uuid)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.operational_account(p_target);

create function app_api.suspend_account(p_target uuid)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.change_account_status(p_target, 'suspended');

create function app_api.reinstate_account(p_target uuid)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.change_account_status(p_target, 'active');

create function app_api.list_security_audit(p_before bigint default null, p_limit integer default 25)
returns jsonb language sql volatile security invoker set search_path = pg_catalog
return app_private.audit_summaries(p_before, p_limit);

grant usage on schema app_api to authenticated;
grant execute on all functions in schema app_api to authenticated;
reset role;
notify pgrst, 'reload schema';
