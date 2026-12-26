"""Exercise credential transitions in one rolled-back isolated test DB transaction."""

import base64
import json
import os
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from setup_demo_accounts import ORIGIN, RoleClient, login


def main():
    os.environ.update(EZCARE_LOCAL_ENVIRONMENT="test", EZCARE_LOCAL_AUTH_MODE="password")
    from prepare_phase_e import DB, sql

    from ezcare_core.local_auth import application
    from ezcare_core.local_environment import environment

    if DB != "ezcare-test-db":
        raise RuntimeError("Credential verification fixtures require isolated test Auth storage.")
    with (environment().home / "demo-accounts.json").open(encoding="utf-8") as stream:
        credentials = json.load(stream)
    with TestClient(application(), headers=ORIGIN) as client:
        doctor = RoleClient(client)
        reviewer = login(doctor, "doctor", credentials["doctor"], lambda: None)
        access_token = doctor.headers["Authorization"].removeprefix("Bearer ")
        encoded = access_token.split(".")[1]
        claims = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
    reviewer = str(UUID(reviewer))
    applicant, duplicate = str(uuid4()), str(uuid4())
    migration = Path(__file__).resolve().parents[1] / "supabase/development/doctor_credentials.sql"
    # The reviewer has a real password/TOTP session. The temporary SQL role and
    # fictional evidence below live only in this transaction, in the test DB.
    script = f"""
begin;
{migration.read_text(encoding="utf-8")}
update app_private.accounts set role='admin' where id='{reviewer}';
insert into app_private.doctor_credentials(applicant,details,status,revision)
select id, '{{"full_name":"Fictional Test", "number":"DEMO-123", "council":"Delhi", "qualifications":"MBBS"}}',
       'pending',1 from (values ('{applicant}'::uuid),('{duplicate}'::uuid)) entries(id);
set local role authenticated;
select set_config('request.jwt.claims','{claims.replace("'", "''")}',true) is not null;
do $verify$
declare
    a uuid := '{applicant}';
    b uuid := '{duplicate}';
    review jsonb := '{{"revision":2,"decision":"verified","reason":"Isolated test only",
        "source":"nmr","reference":"Fictional test reference","registry_state":"active",
        "registry_number":"demo 123","registry_name":"Fictional Test","registry_council":"Delhi",
        "registry_qualifications":"MBBS","identity_method":"in_person","identity_reference":"Fictional check"}}';
    result jsonb;
begin
    result:=app_api.doctor_credential_queue(null);
    if not (result->'applications' @> '[{{"duplicate":true}}]') then
        raise exception 'Duplicate registration was not surfaced';
    end if;
    perform app_api.doctor_credential_review(a,'{{"revision":1,"decision":"under_review","reason":"Begin test review"}}');
    begin
        perform app_api.doctor_credential_review(a,review-'identity_reference');
        raise exception 'Missing independent identity proof was accepted';
    exception when invalid_parameter_value then null; end;
    begin
        perform app_api.doctor_credential_review(a,review || '{{"registry_council":"Goa"}}');
        raise exception 'Conflicting council was accepted';
    exception when invalid_parameter_value then null; end;
    result:=app_api.doctor_credential_review(a,review);
    if result #>> '{{application,status}}' is distinct from 'verified'
        or result #>> '{{application,reverify_at}}' is null then
        raise exception 'Verification did not set its status and due date';
    end if;
    perform app_api.doctor_credential_review(b,'{{"revision":1,"decision":"under_review","reason":"Check duplicate"}}');
    begin
        perform app_api.doctor_credential_review(b,review);
        raise exception 'A duplicate registration was approved';
    exception when sqlstate 'PT409' then null; end;
    result:=app_api.doctor_credential_review(a,'{{"revision":3,"decision":"suspended","reason":"Isolated suspension check"}}');
    if result #>> '{{application,status}}' is distinct from 'suspended'
       or result #>> '{{application,reverify_at}}' is not null then
        raise exception 'Suspension did not close credential freshness';
    end if;
    result:=app_api.doctor_credential_history(a);
    if jsonb_array_length(result->'events')<>3 then
        raise exception 'Revisioned review history was incomplete';
    end if;
end $verify$;
rollback;
"""
    sql(script)
    print(
        "Credential matching, identity proof, duplicate denial, recheck date, suspension and audit passed. Test transaction rolled back."
    )


if __name__ == "__main__":
    main()
