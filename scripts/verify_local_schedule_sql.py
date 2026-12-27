"""Check scheduling with genuine test Auth sessions and roll back the fixture."""

import base64
import os
import re
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from setup_demo_accounts import EMAILS, JOURNEY_EMAILS, ORIGIN, RoleClient, load_secret_file, login

ROOT = Path(__file__).resolve().parents[1]


def claims(role, credentials, audience):
    from ezcare_core.local_auth import application

    with TestClient(application(), headers=ORIGIN) as client:
        browser = RoleClient(client)
        account = str(UUID(login(browser, role, credentials[role], lambda: None, audience)))
        token = browser.headers["Authorization"].split(" ", 1)[1]
        payload = token.split(".")[1]
        return account, base64.urlsafe_b64decode(
            payload + "=" * (-len(payload) % 4)
        ).decode().replace("'", "''")


def main():
    os.environ.update(EZCARE_LOCAL_ENVIRONMENT="test", EZCARE_LOCAL_AUTH_MODE="password")
    from prepare_phase_e import DB, DOCKER

    from ezcare_core.local_environment import environment

    if DB != "ezcare-test-db":
        raise RuntimeError("The scheduling fixture requires isolated test Auth storage.")
    home = environment().home
    baseline = load_secret_file(home / "demo-accounts.json")
    second = load_secret_file(home / "journey-accounts.json")
    doctor, doctor_claims = claims("doctor", baseline, EMAILS)
    _, patient_claims = claims("patient", baseline, EMAILS)
    _, outsider_claims = claims("patient", second, JOURNEY_EMAILS)
    credentials, schedule, correction = [
        (ROOT / "supabase/development" / file).read_text(encoding="utf-8")
        for file in (
            "doctor_credentials.sql",
            "appointment_schedule.sql",
            "appointment_schedule_actor.sql",
        )
    ]
    operation = str(uuid4())
    source = f"""
\\set VERBOSITY verbose
begin;
{credentials}
{schedule}
{correction}
insert into app_private.doctor_credentials(applicant,details,status,revision,reverify_at)
values('{doctor}','{{"full_name":"Isolated Schedule Test", "number":"QA-001", "council":"Delhi", "specialization":"Fixture"}}',
       'verified',1,now()+interval '1 day');
set local role authenticated;
do $verify$
declare
    first_slot text;
    second_slot text;
    booking text;
    reserved jsonb;
    confirmation jsonb := jsonb_build_object('operation','{operation}','confirmed',true);
begin
    perform set_config('request.jwt.claims','{doctor_claims}',true);
    perform app_api.appointment_schedule('doctor','publish',confirmation || '{{"published":true}}');
    for hour_offset in 1..2 loop
        perform app_api.appointment_schedule('doctor','add_slot',jsonb_build_object('operation',gen_random_uuid(),
          'confirmed',true,'starts_at', now()+make_interval(hours=>hour_offset),
          'ends_at',now()+make_interval(hours=>hour_offset,mins=>30)));
    end loop;
    perform set_config('request.jwt.claims','{patient_claims}',true);
    reserved := app_api.appointment_schedule('patient','read');
    first_slot := reserved #>> '{{slots,0,id}}';
    second_slot := reserved #>> '{{slots,1,id}}';
    if first_slot is null or second_slot is null or jsonb_array_length(reserved->'bookings')<>0
        then raise exception 'Published slots or empty patient history were unavailable'; end if;
    confirmation := jsonb_build_object('operation',gen_random_uuid(),'confirmed',true,'slot',first_slot);
    perform app_api.appointment_schedule('patient','book',confirmation);
    perform app_api.appointment_schedule('patient','book',confirmation);
    reserved := app_api.appointment_schedule('patient','read');
    if jsonb_array_length(reserved->'bookings')<>1 then raise exception 'Booking replay duplicated a reservation'; end if;
    booking := reserved #>> '{{bookings,0,id}}';
    perform set_config('request.jwt.claims','{outsider_claims}',true);
    if jsonb_array_length(app_api.appointment_schedule('patient','read')->'bookings')<>0
        then raise exception 'Another patient can list the reservation'; end if;
    begin
        perform app_api.appointment_schedule('patient','cancel',jsonb_build_object('operation',gen_random_uuid(),
            'confirmed',true,'booking',booking,'revision',1));
        raise exception 'Another patient cancelled the reservation';
    exception when insufficient_privilege then null; end;
    begin
        perform app_api.appointment_schedule('patient','book',jsonb_build_object('operation',gen_random_uuid(),
            'confirmed',true,'slot',first_slot));
        raise exception 'The same slot was booked twice';
    exception when sqlstate 'PT409' then null; end;
    perform set_config('request.jwt.claims','{patient_claims}',true);
    perform app_api.appointment_schedule('patient','reschedule',jsonb_build_object('operation',gen_random_uuid(),
        'confirmed',true,'booking',booking,'revision',1,'slot',second_slot));
    perform set_config('request.jwt.claims','{doctor_claims}',true);
    reserved := app_api.appointment_schedule('doctor','read');
    if reserved #>> '{{bookings,0,slot}}' is distinct from second_slot then raise exception 'Doctor saw stale time'; end if;
    perform app_api.appointment_schedule('doctor','cancel',jsonb_build_object('operation',gen_random_uuid(),
        'confirmed',true,'booking',booking,'revision',2));
    if app_api.appointment_schedule('doctor','read') #>> '{{bookings,0,state}}' is distinct from 'cancelled'
        then raise exception 'Cancellation did not persist'; end if;
end $verify$;
rollback;
"""
    result = subprocess.run(
        (
            *DOCKER,
            "exec",
            "-i",
            "--user",
            "postgres",
            DB,
            "psql",
            "-XqAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "supabase_admin",
            "-d",
            "postgres",
            "-f",
            "-",
        ),
        input=source.encode(),
        capture_output=True,
        timeout=30,
    )
    if result.returncode:
        match = re.search(rb":(\d+): ERROR:\s+([0-9A-Z]{5})", result.stderr)
        location = (match[1].decode(), match[2].decode()) if match else ("unknown", "unknown")
        ambiguous = re.search(rb'column reference "([a-z_]{1,50})" is ambiguous', result.stderr)
        context = re.search(
            rb"PL/pgSQL function (app_api\.[a-z_]{1,70})\([^\n]*?\) line (\d+)", result.stderr
        )
        details = (" Column " + ambiguous[1].decode() + ".") if ambiguous else ""
        if context:
            details += f" Function {context[1].decode()}, line {context[2].decode()}."
        raise RuntimeError(
            f"Rolled-back scheduling check stopped at script line {location[0]}, SQLSTATE {location[1]}."
            + details
        )
    print(
        "PostgreSQL publish, book, replay, isolation, reschedule and doctor cancellation passed. Fixture rolled back."
    )


if __name__ == "__main__":
    main()
