"""Exercise Stage 2B.2 using real Auth and PostgREST on a marked disposable project."""

import argparse
import base64
import hashlib
import hmac
import json
import re
import secrets
import struct
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

from operate_local_database import NoRedirects, owner_provision
from prepare_local_supabase import (
    CORE,
    SQL_TELEMETRY_DEFAULTS,
    disposable_project_config,
    docker_environment,
    local_cli,
    run,
    verify_running_containers,
)

SCOPE = "synthetic_record_storage_and_access"
DENIED = (401, 403, 404)
AUDIT_FIELDS = {
    "actor_id",
    "actor_via_sso",
    "actor_username",
    "action",
    "log_type",
    "traits",
}
AUDIT_OUTPUT_FIELDS = {"audit_log_id", "ip_address", "created_at", "request_id", "user_agent"}
AUDIT_TRAITS = {
    "challenge_id",
    "factor_id",
    "factor_status",
    "factor_type",
    "provider",
    "user_id",
}
SMTP_SMOKE_IDENTITY = re.compile(r"stack-smoke-[0-9a-f]{12}@example\.test")
EMAIL_ADDRESS = re.compile(rb"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+")


def claims(session: dict) -> dict:
    payload = session["access_token"].split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


class DisposableStack:
    def __init__(self, project: str):
        workdir, cfg = disposable_project_config(project)
        self.workdir = workdir
        self.config = cfg
        self.env = docker_environment()
        self.containers = verify_running_containers(cfg, self.env)
        self.base = f"http://127.0.0.1:{cfg['api']['port']}"
        self.mail = f"http://127.0.0.1:{cfg['local_smtp']['port']}"
        raw = (workdir / "supabase/.env").read_text(encoding="ascii")
        keys = dict(line.split("=", 1) for line in raw.splitlines())
        self.key = keys["EZCARE_LOCAL_PUBLISHABLE_KEY"]
        self.canaries = [keys["EZCARE_LOCAL_SECRET_KEY"], keys["EZCARE_LOCAL_JWT_SECRET"]]
        self.prefix = secrets.token_hex(5)
        self.operator = f"ezcare_operator_fixture_{self.prefix}"
        self.operator_password = secrets.token_urlsafe(32)
        self.canaries.append(self.operator_password)
        self.generated_emails = set()
        self.used_mail = set()
        self.otp_times = {}
        self.otp_canaries = set()
        self.fixture_signing_key = json.loads((workdir / "supabase/signing_keys.json").read_text())[
            0
        ]
        self.canaries.append(self.fixture_signing_key["d"])
        self.passed = 0

    def check(self, name: str, condition: bool = True) -> None:
        if not condition:
            raise AssertionError(name)
        self.passed += 1
        print(f"PASS {name}", flush=True)

    def http(
        self,
        path: str,
        data=None,
        session=None,
        statuses=(200,),
        *,
        method=None,
        headers=None,
        mail=False,
    ):
        request_headers = {"Content-Type": "application/json", **(headers or {})}
        if not mail:
            request_headers["apikey"] = self.key
        if session is not None:
            request_headers["Authorization"] = f"Bearer {session['access_token']}"
        request = Request(
            (self.mail if mail else self.base) + path,
            data=json.dumps(data).encode() if data is not None else None,
            headers=request_headers,
            method=method,
        )
        try:
            response = build_opener(ProxyHandler({}), NoRedirects()).open(request, timeout=10)
        except HTTPError as error:
            response = error
        with response:
            status = response.code
            if status not in statuses:
                resource = path.split("?")[0]
                failure = json.loads(response.read() or b"{}")
                code = failure.get("code", failure.get("error_code", ""))
                if not isinstance(code, str | int) or not re.fullmatch("[A-Z0-9_a-z]+", str(code)):
                    code = ""
                raise AssertionError(
                    f"{request.get_method()} {resource} got HTTP {status} ({code}), expected {statuses}"
                )
            raw = response.read()
            return json.loads(raw) if raw else None

    def rpc(self, name: str, session=None, data=None, statuses=(200,)):
        return self.http(
            f"/rest/v1/rpc/{name}",
            data or {},
            session,
            statuses,
            headers={"Content-Profile": "app_api"},
        )

    def scram_process(self, login):
        return [
            "docker.exe",
            "exec",
            "-i",
            self.containers["db"],
            "sh",
            "-c",
            "IFS= read -r PGPASSWORD || exit 1; export PGPASSWORD; "
            'exec psql -XqwAt -h 127.0.0.1 -U "$1" -d postgres -v ON_ERROR_STOP=1',
            "ezcare-test-operator",
            login,
        ]

    def sql_process(self, login="supabase_admin"):
        if login == self.operator:
            return self.scram_process(login)
        return [
            "docker.exe",
            "exec",
            "-i",
            self.containers["db"],
            "psql",
            "-XqAt",
            "-U",
            login,
            "-d",
            "postgres",
            "-v",
            "ON_ERROR_STOP=1",
        ]

    def sql(self, statement: str, login="supabase_admin", *, denied=False) -> str:
        if login == self.operator:
            statement = f"{self.operator_password}\n{statement}"
        result = subprocess.run(
            self.sql_process(login),
            env=self.env,
            input=statement.encode(),
            capture_output=True,
            timeout=20,
        )
        error = result.stderr.decode(errors="replace")
        if "FATAL:" in error or bool(result.returncode) != denied:
            diagnostic = re.search(r"(?:ERROR|FATAL):\s+([A-Za-z0-9_ ]{1,72})", error)
            raise AssertionError(
                "Disposable SQL verification failed"
                + (f" ({diagnostic[1].strip()})" if diagnostic else "")
            )
        return result.stdout.decode().strip()

    def login(self, label: str) -> dict:
        email = f"b2-{self.prefix}-{label}@example.test"
        self.generated_emails.add(email)
        self.canaries.append(email)
        wait = 30.2 - (time.monotonic() - self.otp_times.get(label, -1000))
        if wait > 0:
            time.sleep(wait)
        self.http("/auth/v1/otp", {"email": email, "create_user": True})
        self.otp_times[label] = time.monotonic()
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            messages = self.http("/api/v1/messages", mail=True)["messages"]
            for message in messages:
                if not any(recipient["Address"] == email for recipient in message["To"]):
                    continue
                captured = self.http(f"/api/v1/message/{message['ID']}", mail=True)
                code = re.search(r"<strong>([0-9]{6})</strong>", captured["HTML"])
                if code is not None and message["ID"] not in self.used_mail:
                    self.used_mail.add(message["ID"])
                    self.otp_canaries.add(code[1])
                    session = self.http(
                        "/auth/v1/verify", {"email": email, "token": code[1], "type": "email"}
                    )
                    self.canaries.extend((session["access_token"], session["refresh_token"]))
                    return session
            time.sleep(0.3)
        raise AssertionError("Synthetic email OTP did not arrive")

    def factor(self, session: dict, label: str) -> tuple[UUID, str]:
        result = self.http(
            "/auth/v1/factors", {"factor_type": "totp", "friendly_name": label}, session
        )
        secret = result["totp"]["secret"]
        self.canaries.append(secret)
        return UUID(result["id"]), secret

    def step_up(self, session: dict, factor: tuple[UUID, str]) -> dict:
        factor_id, secret = factor
        path = f"/auth/v1/factors/{factor_id}"
        challenge = self.http(f"{path}/challenge", {}, session)
        counter = struct.pack(">Q", int(time.time()) // 30)
        key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
        digest = hmac.new(key, counter, hashlib.sha1).digest()
        offset = digest[-1] & 15
        value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
        otp = f"{value % 1000000:06d}"
        self.otp_canaries.add(otp)
        result = self.http(
            f"{path}/verify",
            {"challenge_id": challenge["id"], "code": otp},
            session,
        )
        self.canaries.extend((result["access_token"], result["refresh_token"]))
        return result

    def refresh(self, session: dict, statuses=(200,)):
        result = self.http(
            "/auth/v1/token?grant_type=refresh_token",
            {"refresh_token": session["refresh_token"]},
            statuses=statuses,
        )
        if "access_token" in result:
            self.canaries.extend((result["access_token"], result["refresh_token"]))
        return result

    def provision(self, session: dict, role: str, *, denied=False):
        identity = UUID(claims(session)["sub"])
        sid = UUID(claims(session)["session_id"])
        method = next(
            (
                int(entry["timestamp"])
                for entry in claims(session)["amr"]
                if entry["method"] == "totp"
            ),
            0,
        )
        aal = "aal2" if claims(session)["aal"] == "aal2" else "aal1"
        return self.sql(
            f"select app_operator.provision_account('{identity}', '{role}', '{sid}', '{aal}', {method});",
            self.operator,
            denied=denied,
        )

    def prepare_operator(self):
        self.create_operator(self.operator, self.operator_password)

    def create_operator(self, login, password):
        self.create_fixture_login(login, password, "ezcare_operator")

    def create_fixture_login(self, login, password, group):
        prefix = {"ezcare_operator": "operator", "ezcare_proof_executor": "verifier"}[group]
        if not re.fullmatch(rf"ezcare_{prefix}_fixture_[0-9a-f]{{10}}(?:_alt)?", login):
            raise ValueError("Unexpected fixture login")
        if not re.fullmatch(r"[A-Za-z0-9_-]{43}", password):
            raise ValueError("Unexpected fixture password format")
        self.canaries.append(password)
        # psql encrypts the password locally. Turn off text capture in this session
        # before psql sends the SCRAM verifier as an ALTER ROLE statement.
        self.sql(
            "set password_encryption = 'scram-sha-256';\n"
            "set pg_stat_statements.track = 'none';\n"
            "set track_activities = off;\n"
            "set log_statement = 'none';\n"
            "set log_duration = off;\n"
            "set log_min_duration_statement = -1;\n"
            "set log_min_duration_sample = -1;\n"
            "set log_transaction_sample_rate = 0;\n"
            "set log_min_error_statement = 'panic';\n"
            "set log_error_verbosity = 'terse';\n"
            "set pgaudit.log = 'none';\n"
            "begin;\n"
            f"create role {login} login noinherit;\n"
            f"\\password {login}\n{password}\n{password}\n"
            f"grant {group} to {login} with inherit true, set false;\n"
            "commit;"
        )
        verifier = self.sql(f"select rolpassword from pg_authid where rolname = '{login}';")
        if not verifier.startswith("SCRAM-SHA-256$"):
            raise AssertionError("Fixture login did not receive a SCRAM verifier")
        self.canaries.append(verifier)


def consent_input(revision: int, operation_id=None, scope=SCOPE, notice="v1"):
    return {
        "p_scope": scope,
        "p_notice_version": notice,
        "p_expected_revision": revision,
        "p_operation_id": str(operation_id or uuid4()),
    }


def verify_patients(stack: DisposableStack):
    stack.rpc("get_account", statuses=DENIED)
    stack.check("anonymous RPC denial")
    first, second = stack.login("patient-a"), stack.login("patient-b")
    stack.rpc("get_account", first, statuses=DENIED)
    stack.check("missing account limits access to initialization")
    account = stack.rpc("initialize_patient_account", first)
    stack.check(
        "patient initialization and retry",
        account == stack.rpc("initialize_patient_account", first),
    )
    stack.rpc("initialize_patient_account", second)
    stack.http("/auth/v1/user", {"data": {"role": "admin"}}, first, method="PUT")
    stack.check(
        "untrusted user metadata cannot promote",
        stack.rpc("get_account", first)["role"] == "patient",
    )
    stack.rpc("list_doctor_verifications", first, statuses=DENIED)
    stack.check("patient denied admin and doctor operations")
    for schema, status in (("app_api", (404,)), ("app_private", (406,)), ("app_operator", (406,))):
        stack.http(
            "/rest/v1/accounts", session=first, statuses=status, headers={"Accept-Profile": schema}
        )
    stack.check("direct PostgREST table and schema denial")
    stack.rpc("current_actor", first, statuses=(404,))
    stack.rpc(
        "save_patient_profile",
        first,
        {"p_name": "Synthetic", "p_birth_date": "2999-01-01", "p_language": "en"},
        (400,),
    )
    stack.check("unknown RPC and invalid profile input denied")
    name_canary = f"Private profile canary {stack.prefix}"
    stack.canaries.append(name_canary)
    for session, name in ((first, name_canary), (second, "Other synthetic patient")):
        stack.rpc(
            "save_patient_profile",
            session,
            {"p_name": name, "p_birth_date": "2000-01-01", "p_language": "en"},
        )
    a = stack.rpc("get_patient_profile", first)
    b = stack.rpc("get_patient_profile", second)
    stack.check("own profiles isolated", a["id"] != b["id"] and a["display_name"] == name_canary)
    stack.provision(first, "doctor", denied=True)
    stack.check("operator cannot promote a patient with a profile")
    return first, second


def verify_consent(stack: DisposableStack, first: dict, second: dict):
    state = {"p_scope": SCOPE}
    grant = consent_input(0)
    noop = consent_input(1)
    revoke = consent_input(2)
    revoke_noop = consent_input(3)
    stack.rpc("test_fixture_access", first, {"p_write": True}, DENIED)
    stack.check("fixture write fails before grant")
    delayed_grant = consent_input(0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first_grant, retry = list(
            pool.map(lambda _: stack.rpc("grant_consent", first, grant), range(2))
        )
    stack.check(
        "concurrent identical grants return one receipt",
        first_grant == retry and first_grant["receipt"]["outcome"] == "transitioned",
    )
    stack.check(
        "fixture write and read with valid consent",
        stack.rpc("test_fixture_access", first, {"p_write": True})
        and stack.rpc("test_fixture_access", first, {"p_write": False}),
    )
    stack.rpc("test_fixture_access", second, {"p_write": False}, DENIED)
    stack.check("patient B cannot read patient A fixture")
    before = stack.rpc("grant_consent", first, noop)
    stack.check("duplicate grant recorded as a no-op", before["receipt"]["outcome"] == "no_change")
    stack.rpc("revoke_consent", first, revoke)
    initial_noop = stack.rpc("revoke_consent", first, revoke_noop)
    stack.check(
        "duplicate revocation recorded as a no-op",
        initial_noop["receipt"]["outcome"] == "no_change",
    )
    stack.rpc("test_fixture_access", first, {"p_write": False}, DENIED)
    stack.rpc("test_fixture_access", first, {"p_write": True}, DENIED)
    stack.check("revocation denies existing fixture reads and writes")
    stale_grant = stack.rpc("grant_consent", first, grant)
    stale_noop = stack.rpc("grant_consent", first, noop)
    stack.check(
        "old grants and no-op grants replay without restoring consent",
        stale_grant["receipt"] == first_grant["receipt"]
        and not stale_grant["state"]["granted"]
        and stale_noop["receipt"] == before["receipt"]
        and not stale_noop["state"]["granted"],
    )
    stack.rpc("grant_consent", first, delayed_grant, (409,))
    stack.rpc("grant_consent", first, {**noop, "p_notice_version": "other"}, (409,))
    stack.rpc("revoke_consent", first, noop, (409,))
    stack.check("delayed unseen grant and changed operation-ID semantics rejected")
    stack.rpc("grant_consent", first, {**grant, "p_scope": "other_scope"}, (400,))
    stack.rpc("grant_consent", second, grant)
    stack.check("unknown scope rejected and operation ID isolated by patient")
    stack.rpc("grant_consent", first, consent_input(4))
    old_revoke = stack.rpc("revoke_consent", first, revoke)
    old_revoke_noop = stack.rpc("revoke_consent", first, revoke_noop)
    stack.check(
        "old revocations replay after re-grant without changing it",
        old_revoke["state"]["granted"]
        and old_revoke_noop["state"]["granted"]
        and old_revoke_noop["receipt"] == initial_noop["receipt"],
    )
    history = stack.rpc("list_consent_history", first, state)
    stack.check("history contains transitions only", len(history["history"]) == 3)
    stack.check("accepted no-op increments revision", history["state"]["revision"] == 5)
    second_state = stack.rpc("get_consent_state", second, state)
    stack.check("patient B consent state is separate", second_state["revision"] == 1)

    stack.rpc("revoke_consent", second, consent_input(1))
    delayed = consent_input(2)
    stack.rpc("revoke_consent", second, consent_input(2))
    stack.rpc("grant_consent", second, delayed, (409,))
    stack.check("later no-op withdrawal invalidates an unseen grant against the previous revision")


def verify_effective_privileges(stack: DisposableStack):
    conditions = stack.sql("""
        select count(*) = 6 and bool_and(relrowsecurity and relforcerowsecurity)
        from pg_catalog.pg_class where relnamespace = 'app_private'::regnamespace and relkind = 'r';
        select count(*) = 15 and bool_and(not prosecdef and has_function_privilege(
            'authenticated', oid, 'EXECUTE'
        )) from pg_catalog.pg_proc where pronamespace = 'app_api'::regnamespace;
        select bool_and(
            not has_schema_privilege(roles.name, 'app_private', 'USAGE')
            and not has_schema_privilege(roles.name, 'app_operator', 'USAGE')
            and not has_table_privilege(roles.name, classes.oid, 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE')
        )
        from pg_catalog.pg_class as classes
        cross join (values ('authenticated'), ('anon'), ('authenticator'), ('service_role')) as roles(name)
        where classes.relnamespace = 'app_private'::regnamespace and classes.relkind in ('r', 'v');
        select not has_any_column_privilege('ezcare_identity', 'auth.mfa_factors', 'SELECT')
            and not has_any_column_privilege('ezcare_identity', 'auth.sessions', 'SELECT')
            and has_table_privilege('ezcare_identity', 'app_private.auth_factor_metadata', 'SELECT');
        select not has_function_privilege(
            'authenticated', 'app_private.valid_session(uuid,uuid,timestamptz,boolean,text,bigint,boolean)', 'EXECUTE'
        );
        select not pg_has_role('authenticated', 'ezcare_operator', 'MEMBER');
        """).splitlines()
    for label, state in zip(
        (
            "six private tables have forced RLS",
            "exactly fifteen invoker RPCs",
            "untrusted effective schema and table grants denied",
            "identity helper accesses only Auth projections",
            "internal identity helper execute denied",
            "application caller cannot assume operator role",
        ),
        conditions,
        strict=True,
    ):
        stack.check(label, state == "t")

    for statement, name in (
        ("select app_private.own_account()", "direct private RPC"),
        ("update app_private.accounts set role='admin'", "direct role modification"),
        (
            "update app_private.patient_profiles set account_id=gen_random_uuid()",
            "direct ownership modification",
        ),
        (
            "insert into app_private.security_audit_events(event_type) values ('authentication')",
            "direct audit insert",
        ),
        (
            "update app_private.security_audit_events set event_type='authentication'",
            "direct audit update",
        ),
        ("delete from app_private.security_audit_events", "direct audit delete"),
        ("truncate app_private.security_audit_events", "direct audit truncation"),
        ("select * from app_private.consent_operation_receipts", "direct receipt read"),
        (
            "insert into app_private.consent_operation_receipts(scope) values ('other')",
            "direct receipt insert",
        ),
        (
            "update app_private.consent_operation_receipts set scope='other'",
            "direct receipt update",
        ),
        ("delete from app_private.consent_operation_receipts", "direct receipt delete"),
        ("truncate app_private.consent_operation_receipts", "direct receipt truncation"),
        ("set role ezcare_patient_ops", "attempt to assume patient operation owner"),
    ):
        stack.sql(
            f"set session authorization authenticated; {statement};", "supabase_admin", denied=True
        )
        stack.check(f"{name} denied")


def verify_rollback(stack: DisposableStack, patient: dict):
    input_data = consent_input(5)
    for table, action in (
        ("consent_operation_receipts", "receipt"),
        ("security_audit_events", "audit"),
    ):
        stack.sql(f"""
            create function public.ezcare_inject_failure() returns trigger language plpgsql
            set search_path = pg_catalog as $$ begin
                raise exception 'Injected test failure' using errcode = 'PT503';
            end; $$;
            create trigger ezcare_inject_failure before insert on app_private.{table}
                for each row execute function public.ezcare_inject_failure();
        """)
        try:
            stack.rpc("revoke_consent", patient, input_data, (503,))
        finally:
            stack.sql(f"""
                drop trigger ezcare_inject_failure on app_private.{table};
                drop function public.ezcare_inject_failure();
            """)
        state = stack.rpc("get_consent_state", patient, {"p_scope": SCOPE})
        stack.check(
            f"{action} failure rolls back consent and revision",
            state["granted"] and state["revision"] == 5,
        )
    stack.check(
        "failed transaction did not consume operation ID",
        stack.rpc("revoke_consent", patient, input_data)["receipt"]["outcome"] == "transitioned",
    )


@contextmanager
def hold_account_lock(stack: DisposableStack, patient: dict):
    target = UUID(claims(patient)["sub"])
    with subprocess.Popen(
        stack.sql_process(),
        env=stack.env,
        text=True,
        encoding="utf-8",
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as process:
        try:
            process.stdin.write(f"""
                begin;
                select id from app_private.accounts where id='{target}' for no key update;
            """)
            process.stdin.flush()
            if process.stdout.readline().strip() != str(target):
                raise AssertionError("Disposable transaction could not hold the test account lock")
            yield
        finally:
            process.communicate("commit;\n", timeout=15)
            if process.returncode != 0:
                raise AssertionError("Disposable lock release failed")


def wait_for_blocked_rpc(stack: DisposableStack, name: str):
    if re.fullmatch("[a-z_]+", name) is None:
        raise AssertionError("Invalid test operation name")
    cutoff = time.monotonic() + 5
    while time.monotonic() < cutoff:
        waiting = stack.sql(f"""
            select exists (
                select 1 from pg_catalog.pg_stat_activity where wait_event_type='Lock'
                    and position('"app_api"."{name}"' in query) > 0
            );
        """)
        if waiting == "t":
            return
        time.sleep(0.05)
    raise AssertionError(f"Expected account lock wait for {name}")


def verify_consent_race(stack: DisposableStack, patient: dict):
    stack.rpc("grant_consent", patient, consent_input(6))
    with ThreadPoolExecutor(max_workers=2) as pool:
        with hold_account_lock(stack, patient):
            revoke = pool.submit(stack.rpc, "revoke_consent", patient, consent_input(7))
            wait_for_blocked_rpc(stack, "revoke_consent")
            read = pool.submit(
                stack.rpc, "test_fixture_access", patient, {"p_write": False}, DENIED
            )
            wait_for_blocked_rpc(stack, "test_fixture_access")
        revoke.result()
        read.result()
    stack.check("fixture read queued behind revocation rechecks consent")

    stack.rpc("grant_consent", patient, consent_input(8))
    for prior, revision in (("revoke_consent", 9), ("test_fixture_access", 11)):
        with ThreadPoolExecutor(max_workers=2) as pool:
            with hold_account_lock(stack, patient):
                if prior == "revoke_consent":
                    revoke = pool.submit(
                        stack.rpc, "revoke_consent", patient, consent_input(revision)
                    )
                    wait_for_blocked_rpc(stack, prior)
                    write = pool.submit(
                        stack.rpc, "test_fixture_access", patient, {"p_write": True}, DENIED
                    )
                    wait_for_blocked_rpc(stack, "test_fixture_access")
                else:
                    write = pool.submit(
                        stack.rpc, "test_fixture_access", patient, {"p_write": True}
                    )
                    wait_for_blocked_rpc(stack, prior)
                    revoke = pool.submit(
                        stack.rpc, "revoke_consent", patient, consent_input(revision)
                    )
                    wait_for_blocked_rpc(stack, "revoke_consent")
            write.result()
            revoke.result()
        if prior == "revoke_consent":
            stack.rpc("grant_consent", patient, consent_input(10))
    stack.check("fixture writes and revocation honor both queue orderings")


def verify_consent_read_consistency(stack: DisposableStack, patient: dict):
    baseline = stack.rpc("list_consent_history", patient, {"p_scope": SCOPE})
    no_ops = baseline["state"]["revision"] - len(baseline["history"])

    def read_history():
        for _ in range(10):
            result = stack.rpc("list_consent_history", patient, {"p_scope": SCOPE})
            state = result["state"]
            latest = result["history"][0]
            if (
                latest != state["latest_event"]
                or state["revision"] != len(result["history"]) + no_ops
            ):
                return False
        return True

    def change_state():
        for revision in range(12, 18):
            action = "grant" if revision % 2 == 0 else "revoke"
            stack.rpc(f"{action}_consent", patient, consent_input(revision))

    with ThreadPoolExecutor(max_workers=2) as pool:
        reader = pool.submit(read_history)
        writer = pool.submit(change_state)
        writer.result()
        stack.check("concurrent consent history and state agree in each response", reader.result())


def verify_additional_factor_denial(stack: DisposableStack, doctor: dict):
    identity = UUID(claims(doctor)["sub"])
    count_factors = f"select count(*) from auth.mfa_factors where user_id='{identity}';"
    if stack.sql(count_factors) != "1":
        raise AssertionError("The additional factor check requires one existing factor")
    stack.http(
        "/auth/v1/factors",
        {"factor_type": "totp", "friendly_name": "unapproved-extra"},
        doctor,
        (403, 422, 500),
    )
    stack.check(
        "direct extra enrollment denied below the Auth factor limit",
        stack.sql(count_factors) == "1",
    )


def verify_privileged(stack: DisposableStack, patient: dict, provision_with_owner=None):
    first, second, doctor = stack.login("admin-a"), stack.login("admin-b"), stack.login("doctor")
    provision = provision_with_owner or stack.provision
    provision(first, "admin", denied=True)
    stack.check("aal1 cannot bootstrap admin")
    first_factor, second_factor = stack.factor(first, "a"), stack.factor(second, "b")
    doctor_factor = stack.factor(doctor, "doctor")
    first, second = stack.step_up(first, first_factor), stack.step_up(second, second_factor)
    first_extra = second_extra = None
    doctor_proof = None
    if provision_with_owner:
        provision(doctor, "doctor", denied=True)
        stack.check("aal1 cannot provision a doctor with an unverified factor")
        doctor_proof = stack.step_up(doctor, doctor_factor)
        provision(doctor_proof, "doctor", target=UUID(claims(first)["sub"]), denied=True)
        stack.check("owner provisioner rejects a substituted target")
        header, payload, signature = doctor_proof["access_token"].split(".")
        invalid_signature = ("B" if signature.startswith("A") else "A") + signature[1:]
        for proof in (
            {"access_token": ".".join((header, payload, invalid_signature))},
            signed_fixture(stack, doctor_proof, {"exp": int(time.time()) - 5}),
            signed_fixture(
                stack, doctor_proof, {"iss": "https://wrong-project.example.test/auth/v1"}
            ),
            signed_fixture(stack, doctor_proof, {"session_id": claims(first)["session_id"]}),
        ):
            provision(proof, "doctor", denied=True)
        stack.check(
            "owner provisioner rejects invalid signatures, expiry, issuer and session substitution"
        )
    else:
        first_extra, second_extra = (
            stack.factor(first, "a backup"),
            stack.factor(second, "b backup"),
        )
        first, second = stack.step_up(first, first_extra), stack.step_up(second, second_extra)

    def bootstrap(session):
        try:
            return json.loads(provision(session, "admin"))
        except AssertionError as error:
            if "Admin bootstrap unavailable" not in str(error) and not provision_with_owner:
                raise
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(bootstrap, (first, second)))
    stack.check(
        "competing admin bootstrap has exactly one winner",
        sum(x is not None for x in outcomes) == 1,
    )
    label, admin_old, admin_factor, extra = (
        ("admin-a", first, first_factor, first_extra)
        if outcomes[0]
        else ("admin-b", second, second_factor, second_extra)
    )
    if provision_with_owner:
        provision(admin_old, "admin", denied=True)
        stack.check("owner bootstrap rejects replay of a consumed proof")
        unsuccessful = second if outcomes[0] else first
        stack.factor(unsuccessful, "pending second factor")
        provision(unsuccessful, "doctor", denied=True)
        stack.check("owner provisioning rejects an account with an additional pending factor")
    else:
        stack.check(
            "same-subject bootstrap retry is read-only",
            not json.loads(provision(admin_old, "admin"))["changed"],
        )
    stack.rpc("get_account", admin_old, statuses=DENIED)
    stack.check("bootstrap cutoff denies its proof session")
    if doctor_proof:
        stack.rpc("initialize_patient_account", doctor_proof)
        with ThreadPoolExecutor(max_workers=2) as pool:
            write = pool.submit(provision, doctor_proof, "doctor")
            read = pool.submit(stack.rpc, "get_account", doctor_proof, statuses=(200, *DENIED))
            stack.check(
                "account read during promotion returns patient state or denial",
                read.result().get("role") in (None, "patient"),
            )
            write.result()
        stack.rpc("get_account", doctor_proof, statuses=DENIED)
        stack.rpc("get_account", stack.refresh(doctor_proof), statuses=DENIED)
        provision(doctor_proof, "doctor", denied=True)
        stack.check("doctor promotion rejects prior session, refresh and proof replay")
    else:
        provision(doctor, "doctor")
    stack.rpc("get_doctor_verification", doctor, statuses=DENIED)
    stack.check("doctor denied at aal1")

    with ThreadPoolExecutor(max_workers=2) as pool:
        admin_future = pool.submit(stack.login, label)
        doctor_future = pool.submit(stack.login, "doctor")
        admin_aal1, doctor_aal1 = admin_future.result(), doctor_future.result()
    stack.rpc("get_account", admin_aal1, statuses=DENIED)
    stack.check("admin denied at aal1")
    stack.http(
        f"/auth/v1/factors/{admin_factor[0]}",
        session=admin_aal1,
        statuses=(401, 403, 422),
        method="DELETE",
    )
    stack.check("direct Auth factor removal denied for an aal1 session")
    admin = stack.step_up(admin_aal1, admin_factor)
    doctor = stack.step_up(doctor_aal1, doctor_factor)
    doctor_id = claims(doctor)["sub"]
    patient_id = claims(patient)["sub"]
    verify_additional_factor_denial(stack, doctor)
    stack.check(
        "doctor and admin allowed within scope at aal2",
        stack.rpc("get_account", admin)["role"] == "admin"
        and stack.rpc("get_doctor_verification", doctor)["status"] == "pending",
    )
    stack.rpc("get_patient_profile", doctor, statuses=DENIED)
    stack.rpc("get_patient_profile", admin, statuses=DENIED)
    stack.check("privileged accounts denied patient data")
    stack.check(
        "admin sees only operational verification projection",
        stack.rpc("list_doctor_verifications", admin)[0]["account_id"] == doctor_id,
    )
    stack.rpc(
        "decide_doctor_verification",
        admin,
        {"p_target": doctor_id, "p_decision": "verified_simulated"},
    )
    stack.check(
        "simulated verification decision recorded",
        stack.rpc("get_doctor_verification", doctor)["status"] == "verified_simulated",
    )
    stack.rpc(
        "decide_doctor_verification",
        admin,
        {"p_target": doctor_id, "p_decision": "rejected"},
        (409,),
    )
    stack.rpc("suspend_account", admin, {"p_target": claims(admin)["sub"]}, (400,))
    stack.check("completed verification and admin self-targeting denied")
    audit = stack.rpc("list_security_audit", admin)
    stack.check(
        "redacted audit projection and access event",
        not any(
            {"subject_account_id", "actor_account_id", "operator_ref", "consent_event_id"}
            & row.keys()
            for row in audit["events"]
        )
        and stack.sql(
            "select count(*) from app_private.security_audit_events where event_type='audit_viewed';"
        )
        == "1",
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        if provision_with_owner:
            with hold_account_lock(stack, patient):
                suspension = pool.submit(
                    stack.rpc, "suspend_account", admin, {"p_target": patient_id}
                )
                wait_for_blocked_rpc(stack, "suspend_account")
                read = pool.submit(stack.rpc, "get_account", patient)
                stack.check(
                    "account read during pending suspension returns coherent active state",
                    read.result()["status"] == "active",
                )
                mutation = pool.submit(
                    stack.rpc, "grant_consent", patient, consent_input(8), DENIED
                )
                wait_for_blocked_rpc(stack, "grant_consent")
        else:
            with hold_account_lock(stack, patient):
                suspension = pool.submit(
                    stack.rpc, "suspend_account", admin, {"p_target": patient_id}
                )
                wait_for_blocked_rpc(stack, "suspend_account")
                mutation = pool.submit(
                    stack.rpc, "grant_consent", patient, consent_input(8), DENIED
                )
                wait_for_blocked_rpc(stack, "grant_consent")
        suspension.result()
        mutation.result()
    stack.check("protected mutation queued behind suspension is denied")
    stack.rpc("get_account", patient, statuses=DENIED)
    stack.rpc("reinstate_account", admin, {"p_target": patient_id})
    stack.rpc("get_account", patient, statuses=DENIED)
    stack.rpc("get_account", stack.refresh(patient), statuses=DENIED)
    stack.check("suspension and reinstatement invalidate pre-cutoff sessions, including refresh")

    stack.sql(f"select app_operator.start_recovery('{doctor_id}');", stack.operator)
    stack.rpc("reinstate_account", admin, {"p_target": doctor_id}, (409,))
    stack.rpc("get_doctor_verification", doctor, statuses=DENIED)
    stack.check("admin reinstatement cannot bypass operator recovery")

    sid = UUID(claims(admin)["session_id"])
    stack.sql(f"""
        update auth.mfa_amr_claims set updated_at=clock_timestamp()-interval '16 minutes'
        where session_id='{sid}' and authentication_method='totp';
    """)
    aged = stack.refresh(admin)
    stack.rpc("get_account", aged)
    stack.rpc("suspend_account", aged, {"p_target": doctor_id}, DENIED)
    stack.check("refresh does not renew recent MFA for mutations")
    return label, aged, admin_factor, extra


def verify_factor_invalidation(stack: DisposableStack, label: str, admin: dict, factor, extra):
    other_factor_session = stack.step_up(admin, extra)
    removal_factor_session = stack.step_up(stack.login(label), factor)
    stack.rpc("get_account", other_factor_session)
    stack.rpc("get_account", removal_factor_session)
    stack.check("two verified TOTP factors and concurrent aal2 sessions")

    path = f"/auth/v1/factors/{factor[0]}"
    managed_denials = (403, 422, 500)
    stack.http(path, session=other_factor_session, statuses=managed_denials, method="DELETE")
    stack.http(
        "/auth/v1/factors",
        {"factor_type": "totp", "friendly_name": "unapproved"},
        other_factor_session,
        managed_denials,
    )
    stack.rpc("get_account", other_factor_session)
    stack.check("direct Auth cannot change privileged factors outside operator recovery")

    target = UUID(claims(admin)["sub"])
    remove_factor = f"delete from auth.mfa_factors where id='{factor[0]}';"
    stack.sql(f"select app_operator.start_recovery('{target}');", stack.operator)
    stack.rpc("get_account", removal_factor_session, statuses=DENIED)
    stack.rpc("get_account", other_factor_session, statuses=DENIED)
    stack.rpc("get_account", stack.refresh(other_factor_session), statuses=DENIED)
    stack.check("recovery cutoff invalidates both factor sessions and their refresh")
    stack.sql(remove_factor, denied=True)
    stack.check("a factor cannot be removed while prior Auth sessions still exist")
    # A genuine global Auth logout stands in for the Stage 2B.3 owner-admin session revocation.
    stack.http("/auth/v1/logout?scope=global", {}, session=other_factor_session, statuses=(204,))
    stack.sql(remove_factor)
    stack.check(
        "operator reset removes one verified factor while another remains",
        stack.sql(f"""
        select count(*) from auth.mfa_factors where user_id='{target}' and status='verified';
    """)
        == "1",
    )
    stack.rpc("get_account", removal_factor_session, statuses=DENIED)
    stack.refresh(removal_factor_session, (400, 401, 403))
    stack.check("old bearer and refresh remain denied after one factor is removed")
    stack.sql(
        f"select app_operator.complete_recovery('{target}', null, null, null);",
        stack.operator,
        denied=True,
    )
    stack.check("operator recovery requires fresh TOTP and cleared factors")

    stack.sql(f"delete from auth.mfa_factors where id='{extra[0]}';")
    new_login = stack.login(label)
    replacement = stack.factor(new_login, "replacement")
    proof = stack.step_up(new_login, replacement)
    sid = UUID(claims(proof)["session_id"])
    totp_at = next(
        entry["timestamp"] for entry in claims(proof)["amr"] if entry["method"] == "totp"
    )
    stack.sql(
        f"select app_operator.complete_recovery('{target}', '{sid}', 'aal2', {int(totp_at)});",
        stack.operator,
    )
    stack.rpc("get_account", proof, statuses=DENIED)
    stack.check("verified recovery reinstates and invalidates its proof session")
    final = stack.step_up(stack.login(label), replacement)
    stack.rpc("get_account", final)
    stack.check("new OTP and replacement TOTP can resume privileged access")


def verify_session_boundaries(stack: DisposableStack, patient: dict):
    account = UUID(claims(patient)["sub"])
    session = UUID(claims(patient)["session_id"])
    for adjustment, expected in (
        ("-interval '1 microsecond'", (200,)),
        ("", DENIED),
        ("+interval '1 microsecond'", DENIED),
    ):
        stack.sql(f"""
            update app_private.accounts set sessions_valid_after=(
                select created_at {adjustment} from auth.sessions where id='{session}'
            ) where id='{account}';
        """)
        stack.rpc("get_account", patient, statuses=expected)
    stack.check("cutoff accepts only session creation after the exact microsecond")
    stack.sql(f"update app_private.accounts set sessions_valid_after=null where id='{account}';")
    stack.sql(
        f"update auth.sessions set not_after=clock_timestamp()-interval '1 second' where id='{session}';"
    )
    stack.rpc("get_account", patient, statuses=DENIED)
    stack.sql(f"update auth.sessions set not_after=null where id='{session}';")
    stack.rpc("get_account", patient)
    stack.check("unexpired token cannot use an expired Auth session")
    stack.http("/auth/v1/logout?scope=local", {}, session=patient, statuses=(204,))
    stack.rpc("get_account", patient, statuses=DENIED)
    stack.check("Auth logout denies a previously issued access token")


def verify_log_redaction(stack: DisposableStack):
    contaminated = []
    for service in ("db", "auth", "rest", "kong", "inbucket"):
        result = subprocess.run(
            ["docker.exe", "logs", stack.containers[service]],
            env=stack.env,
            capture_output=True,
            timeout=10,
            check=True,
        )
        log = result.stdout + result.stderr
        if any(secret.encode() in log for secret in stack.canaries) or any(
            re.search(rb'"(?:code|otp|token)"\s*:\s*"?' + code.encode() + rb"(?![0-9])", log)
            for code in stack.otp_canaries
        ):
            contaminated.append(service)
    auth_rows = stack.sql(f"""
        select count(*) from auth.audit_log_entries
        where payload->>'actor_username' like 'b2-{stack.prefix}-%@example.test';
    """)
    if auth_rows != "0":
        contaminated.append(f"Auth persisted audit storage ({auth_rows} identifying rows)")
    if contaminated:
        raise AssertionError(
            "Sensitive synthetic canary appeared in logs of: " + ", ".join(contaminated)
        )
    stack.check(
        "private keys, session tokens and profile canaries absent from application service logs"
    )


def verify_sql_telemetry_settings(stack: DisposableStack):
    expected = list(SQL_TELEMETRY_DEFAULTS.items())
    expected_settings = ", ".join(f"('{name}={value}')" for name, value in expected)
    for role in ("supabase_auth_admin", "authenticator"):
        result = stack.sql(f"""
            select not exists (
                select setting from (values {expected_settings}) as required(setting)
                except
                select unnest(setconfig) from pg_db_role_setting
                where setrole=0 and setdatabase=(select oid from pg_database where datname=current_database())
            ) and exists (
                select 1 from pg_db_role_setting
                where setrole='{role}'::regrole and setdatabase=(select oid from pg_database where datname=current_database())
                    and setconfig @> array['pg_stat_statements.track=none']
            );
        """)
        if result != "t":
            raise AssertionError("Required disposable SQL telemetry settings are absent")
    settings = ", ".join(f"'{name}'" for name, _ in expected)
    effective = stack.sql(f"""
        select name || '=' || setting from pg_settings where name in ({settings})
        order by name;
    """).splitlines()
    stack.check(
        "disposable SQL telemetry suppresses sensitive statements and retains normalized statistics",
        set(effective) == {f"{name}={value}" for name, value in expected}
        and stack.sql("select current_setting('pg_stat_statements.track');") == "top",
    )
    stack.check(
        "PostgreSQL stderr is the only configured statement log sink",
        stack.sql(
            "select current_setting('logging_collector'), current_setting('log_destination');"
        )
        == "off|stderr",
    )


def service_log(stack: DisposableStack, service: str) -> bytes:
    result = subprocess.run(
        ["docker.exe", "logs", stack.containers[service]],
        env=stack.env,
        capture_output=True,
        timeout=10,
        check=True,
    )
    return result.stdout + result.stderr


def prohibited_canary(stack: DisposableStack, content: bytes) -> bool:
    return (
        any(
            value.encode() in content
            for value in stack.canaries
            if not value.endswith("@example.test")
        )
        or bool(re.search(rb"SCRAM-SHA-256\$[0-9]+:", content))
        or any(
            re.search(rb"(?<![0-9])" + code.encode() + rb"(?![0-9])", content)
            for code in stack.otp_canaries
        )
    )


def verify_sql_telemetry_canaries(stack: DisposableStack):
    catalogue = stack.sql("select id::text from auth.users;").splitlines()
    statements = stack.sql("""
        select query from extensions.pg_stat_statements where query is not null
        union all
        select query from pg_catalog.pg_stat_activity
        where pid <> pg_backend_pid() and query is not null;
    """).encode()
    stack.check(
        "SQL statistics and activity lack generated identities and sensitive canaries",
        not prohibited_canary(stack, statements)
        and not EMAIL_ADDRESS.search(statements)
        and not any(identity.encode() in statements for identity in catalogue),
    )
    db_output = service_log(stack, "db")
    stack.check(
        "PostgreSQL output contains no sensitive canaries or email addresses",
        not prohibited_canary(stack, db_output) and not EMAIL_ADDRESS.search(db_output),
    )


def approved_audit_event(event, identities, *, container_output=False):
    if not isinstance(event, dict):
        return False
    fields = AUDIT_FIELDS | (AUDIT_OUTPUT_FIELDS if container_output else set())
    traits = event.get("traits", {})
    if not set(event) <= fields or not isinstance(traits, dict) or not set(traits) <= AUDIT_TRAITS:
        return False
    username = event.get("actor_username")
    if username not in (None, "") and (not isinstance(username, str) or username not in identities):
        return False
    identifiers = [event["actor_id"]] if "actor_id" in event else []
    identifiers.extend(
        traits[field] for field in ("challenge_id", "factor_id", "user_id") if field in traits
    )
    return (
        all(
            isinstance(value, str)
            and re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value)
            for value in identifiers
        )
        and ("actor_via_sso" not in event or event["actor_via_sso"] is False)
        and ("factor_type" not in traits or traits["factor_type"] == "totp")
        and ("factor_status" not in traits or traits["factor_status"] in ("verified", "unverified"))
        and ("provider" not in traits or traits["provider"] == "email")
    )


def verify_amended_audit_content(stack: DisposableStack):
    stack.check(
        "ordinary request, operator and verifier roles lack Auth audit table access",
        stack.sql("""
            select coalesce(bool_and(not has_any_column_privilege(
                roles.name, 'auth.audit_log_entries', 'SELECT'
            )), false)
            from unnest(array['anon','authenticated','authenticator','service_role',
                'ezcare_operator','ezcare_proof_executor']) as roles(name);
        """)
        == "t",
    )
    # The only pre-suite identity is generated by verify_local_supabase's mail smoke test.
    identities = {
        value
        for value in stack.sql("select email from auth.users order by email;").splitlines()
        if value
    }
    stack.check(
        "Auth identities in the disposable stack are generated fixtures",
        all(
            value in stack.generated_emails or SMTP_SMOKE_IDENTITY.fullmatch(value)
            for value in identities
        ),
    )
    for service in ("auth", "rest", "kong", "inbucket"):
        raw = service_log(stack, service)
        if prohibited_canary(stack, raw):
            raise AssertionError(f"Prohibited credential or profile canary in {service} output")
        for line in raw.splitlines():
            if service == "auth":
                try:
                    record = json.loads(line)
                except (UnicodeError, ValueError):
                    record = None
                if isinstance(record, dict):
                    for field in ("auth_event", "auth_audit_event"):
                        if field not in record:
                            continue
                        event = record[field]
                        if not approved_audit_event(event, identities, container_output=True):
                            raise AssertionError("Unexpected field or identity in Auth output")
                        # The exception permits email in this single field of a structured event.
                        event.pop("actor_username", None)
                    line = json.dumps(record, ensure_ascii=False).encode()
            if EMAIL_ADDRESS.search(line):
                raise AssertionError(f"Email outside the amended audit field in {service} output")
    retained = stack.sql("select row_to_json(entry) from auth.audit_log_entries as entry;").encode()
    if prohibited_canary(stack, retained):
        raise AssertionError("Prohibited credential or profile canary in Auth audit records")
    for line in retained.splitlines():
        row = json.loads(line)
        event = row["payload"]
        if not approved_audit_event(event, identities):
            raise AssertionError("Unexpected field or identity in Auth audit records")
        event.pop("actor_username", None)
        if EMAIL_ADDRESS.search(json.dumps(row, ensure_ascii=False).encode()):
            raise AssertionError("Email outside the amended Auth audit field")
    stack.check("amended Auth audit content satisfies the field allowlist")


def verify_short_lived_bearer(stack: DisposableStack):
    session = stack.login("short-lived-access")
    token = claims(session)
    if not 1 <= token["exp"] - token["iat"] <= 10:
        raise AssertionError("The disposable fixture must issue short-lived access tokens")
    stack.rpc("initialize_patient_account", session)
    stack.rpc("get_account", session)
    time.sleep(max(0, token["exp"] - time.time() + 0.2))
    stack.rpc("get_account", session, statuses=DENIED)
    sid = UUID(token["session_id"])
    stack.check(
        "expired real access token denied while its Auth session still exists",
        stack.sql(f"select exists (select 1 from auth.sessions where id='{sid}');") == "t",
    )
    stack.rpc("get_account", {"access_token": "invalid.jwt.token"}, statuses=DENIED)
    stack.check("malformed bearer denied by the Data API")


def signed_fixture(stack: DisposableStack, session: dict, changes: dict) -> dict:
    # This signer uses only the freshly generated key in the verified disposable project.
    result = subprocess.run(
        [
            "node.exe",
            "--eval",
            """
const { createPrivateKey, sign } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { key, claims } = JSON.parse(readFileSync(0, 'utf8'));
const privateKey = createPrivateKey({ key, format: 'jwk' });
const encode = value => Buffer.from(JSON.stringify(value)).toString('base64url');
const body = encode({ alg: 'ES256', typ: 'JWT', kid: key.kid }) + '.' + encode(claims);
const signature = sign('sha256', Buffer.from(body), { key: privateKey, dsaEncoding: 'ieee-p1363' });
process.stdout.write(body + '.' + signature.toString('base64url'));
""",
        ],
        input=json.dumps(
            {"key": stack.fixture_signing_key, "claims": {**claims(session), **changes}}
        ),
        capture_output=True,
        text=True,
        timeout=5,
        env=stack.env,
    )
    if result.returncode or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", result.stdout):
        raise AssertionError("Disposable signed fixture could not be generated")
    stack.canaries.append(result.stdout)
    return {"access_token": result.stdout}


def verify_signed_claims_and_catalog(stack: DisposableStack, patient: dict):
    stack.rpc("get_account", signed_fixture(stack, patient, {}))
    expected = claims(patient)
    for field, value in (
        ("iss", "https://different-project.example.test/auth/v1"),
        ("aud", "other"),
        ("aud", ["authenticated"]),
        ("exp", str(expected["exp"])),
        ("is_anonymous", "false"),
        ("sub", 123),
        ("session_id", None),
        ("amr", {}),
        ("aal", "aal3"),
    ):
        stack.rpc("get_account", signed_fixture(stack, patient, {field: value}), statuses=DENIED)
        stack.check(f"Data API rejects locally signed token with invalid {field}")

    payload = json.dumps(expected).replace("'", "''")
    result = stack.sql(f"""
        begin;
        set local session authorization authenticated;
        set local request.jwt.claims = '{payload}';
        create domain pg_temp.uuid as pg_catalog.text;
        select app_api.get_account()->>'role';
        rollback;
    """)
    stack.check(
        "application role's temporary type does not change authorization", result == "patient"
    )
    privileges = stack.sql("""
        select bool_and(not has_schema_privilege(role, namespace, 'CREATE'))
        from unnest(array['anon','authenticated','service_role','authenticator','ezcare_identity',
            'ezcare_patient_ops','ezcare_admin_ops','ezcare_operator_ops','ezcare_operator',
            'ezcare_proof_executor','ezcare_audit_writer','ezcare_factor_guard']) as role
        cross join unnest(array['app_private','app_api','app_operator','public','auth','extensions']) as namespace;
        select bool_and(not pg_has_role(role, 'ezcare_proof_executor', 'MEMBER'))
        from unnest(array['anon','authenticated','service_role','authenticator','ezcare_operator']) as role;
        select bool_and(has_database_privilege(role, current_database(), 'TEMP'))
        from unnest(array['authenticated','ezcare_operator','ezcare_proof_executor']) as role;
        select coalesce(bool_and(proconfig @> array['search_path=pg_catalog, pg_temp']), false)
        from pg_catalog.pg_proc join pg_catalog.pg_namespace on pronamespace=pg_namespace.oid
        where prosecdef and nspname in ('app_private','app_api','app_operator')
            and proname <> 'test_fixture_access';
    """)
    stack.check(
        "effective CREATE, TEMP, executor membership and definer paths match policy",
        privileges.splitlines() == ["t"] * 4,
    )


def verify_owner_provisioning_and_recovery(stack: DisposableStack, patient: dict):
    verifier = f"ezcare_verifier_fixture_{stack.prefix}"
    password = secrets.token_urlsafe(32)
    stack.create_fixture_login(verifier, password, "ezcare_proof_executor")

    def execute(login, statement):
        secret = {stack.operator: stack.operator_password, verifier: password}[login]
        result = subprocess.run(
            stack.scram_process(login),
            env=stack.env,
            capture_output=True,
            input=f"{secret}\ncreate domain pg_temp.uuid as pg_catalog.text;\n{statement}\n".encode(),
            timeout=15,
        )
        if result.returncode:
            raise SystemExit("Disposable operator statement refused")
        return result.stdout.decode().strip()

    def provision(session, role, *, denied=False, target=None):
        try:
            result = owner_provision(
                stack.config,
                stack.key,
                {
                    field: stack.fixture_signing_key[field]
                    for field in ("kid", "kty", "crv", "x", "y")
                },
                "bootstrap-admin" if role == "admin" else "provision-doctor",
                target or UUID(claims(session)["sub"]),
                session["access_token"],
                stack.operator,
                verifier,
                execute,
            )
        except SystemExit:
            if denied:
                return None
            raise AssertionError("Owner provisioning failed") from None
        if denied:
            raise AssertionError("Owner provisioning unexpectedly succeeded")
        return result

    stack.sql(
        "select app_operator.provision_with_verified_proof(null,null,null,null,null,null);",
        stack.operator,
        denied=True,
    )
    stack.sql(
        "select app_operator.provision_account(null,null,null,null,null);",
        stack.operator,
        denied=True,
    )
    stack.check("ordinary named operator cannot invoke either proof execution entry point")

    label, admin, factor, _ = verify_privileged(stack, patient, provision)
    admin_id = UUID(claims(admin)["sub"])
    second_session = stack.step_up(stack.login(label), factor)
    auth_admin_token = json.loads(
        run(*local_cli(stack.workdir), "status", "-o", "json", env=stack.env)
    )["SERVICE_ROLE_KEY"]
    stack.canaries.append(auth_admin_token)
    remove = f"/auth/v1/admin/users/{admin_id}/factors/{factor[0]}"
    auth_admin = {"access_token": auth_admin_token}
    execute(stack.operator, f"select app_operator.start_recovery('{admin_id}');")
    stack.rpc("get_account", admin, statuses=DENIED)
    stack.rpc("get_account", second_session, statuses=DENIED)
    refreshed = stack.refresh(second_session)
    stack.rpc("get_account", refreshed, statuses=DENIED)
    stack.http(remove, session=auth_admin, statuses=(403, 422, 500), method="DELETE")
    stack.check("interrupted recovery denies both sessions and verified factor removal")
    stack.http("/auth/v1/logout?scope=global", {}, refreshed, statuses=(204,))
    stack.refresh(refreshed, (400, 401, 403))
    stack.http(remove, session=auth_admin, method="DELETE")
    fresh_otp = stack.login(label)
    for session in (second_session, fresh_otp):
        stack.http("/auth/v1/factors", {"factor_type": "totp"}, session, (401, 403, 422, 500))
    stack.sql(
        f"select app_operator.complete_recovery('{admin_id}',null,null,null);",
        stack.operator,
        denied=True,
    )
    stack.check(
        "recovery hold is attributed, removal is audited and account stays suspended",
        stack.sql(f"""
        select status='suspended' and exists (
            select 1 from app_private.security_audit_events
            where subject_account_id='{admin_id}' and event_type='mfa_factor_removed'
                and actor_kind='system'
        ) and exists (
            select 1 from app_private.security_audit_events
            where subject_account_id='{admin_id}' and event_type='mfa_recovery_started'
                and actor_kind='operator'
                and operator_ref=md5('ezcare-operator/v1:{stack.operator}')::uuid
        ) from app_private.accounts where id='{admin_id}';
    """)
        == "t",
    )


def verify_remediated_operator_boundary(stack: DisposableStack):
    admin, doctor = stack.login("existing-admin"), stack.login("existing-doctor")
    admin_proof = stack.step_up(admin, stack.factor(admin, "existing-admin"))
    admin_id, doctor_id = (UUID(claims(session)["sub"]) for session in (admin, doctor))
    # Trusted fixtures simulate existing privileged rows in an upgraded snapshot.
    stack.sql(f"""
        insert into app_private.accounts (id, role) values ('{admin_id}', 'admin'), ('{doctor_id}', 'doctor');
        insert into app_private.doctor_verifications (account_id) values ('{doctor_id}');
    """)
    stack.check(
        "existing privileged Auth session remains usable",
        stack.rpc("get_account", admin_proof)["role"] == "admin",
    )
    stack.rpc("get_account", doctor, statuses=DENIED)
    stack.http("/auth/v1/factors", {"factor_type": "totp"}, doctor, (403, 422, 500))
    stack.check(
        "privileged first enrollment with no verified factor is closed",
        stack.sql(f"select count(*) from auth.mfa_factors where user_id='{doctor_id}';") == "0",
    )

    alternate = f"{stack.operator}_alt"
    alternate_password = secrets.token_urlsafe(32)
    stack.canaries.append(alternate_password)
    stack.create_operator(alternate, alternate_password)

    def connect(login, password, sql, *, socket=False):
        command = stack.sql_process(stack.operator)
        if socket:
            command[6] = command[6].replace(" -h 127.0.0.1", "")
        command[-1] = login
        return subprocess.run(
            command,
            env=stack.env,
            input=f"{password}\n{sql}\n".encode(),
            capture_output=True,
            timeout=15,
        )

    for login, password, socket in (
        (stack.operator, "", False),
        (stack.operator, "wrong-password", False),
        (alternate, stack.operator_password, False),
        (stack.operator, stack.operator_password, True),
    ):
        result = connect(login, password, "select 1;", socket=socket)
        stack.check(
            "operator connection rejects invalid credentials or the socket path",
            result.returncode != 0
            and b"FATAL:" in result.stderr
            or b"no password supplied" in result.stderr,
        )

    for login, password, target in (
        (stack.operator, stack.operator_password, doctor_id),
        (alternate, alternate_password, admin_id),
    ):
        result = connect(
            login,
            password,
            f"create domain pg_temp.uuid as pg_catalog.text; "
            f"select app_operator.start_recovery('{target}');",
        )
        stack.check("SCRAM-authenticated operator starts recovery", result.returncode == 0)
    stack.check(
        "two authenticated operators have distinct recovery audit references",
        stack.sql(f"""
        select count(distinct operator_ref)=2 and count(*)=2
        from app_private.security_audit_events where event_type='mfa_recovery_started'
        and subject_account_id in ('{admin_id}','{doctor_id}');
    """)
        == "t",
    )
    stack.sql(
        f"select app_operator.complete_recovery('{doctor_id}', null, null, null);",
        stack.operator,
        denied=True,
    )
    stack.provision(admin_proof, "admin", denied=True)
    stack.provision(doctor, "doctor", denied=True)
    stack.check("named operator cannot invoke the three unbound proof paths")
    stack.rpc("get_account", admin_proof, statuses=DENIED)
    stack.http("/auth/v1/factors", {"factor_type": "totp"}, doctor, (403, 422, 500))
    stack.check("interrupted recovery stays suspended and direct replacement stays closed")

    paths = stack.sql("""
        select count(*)=0 from pg_catalog.pg_proc as routine
        join pg_catalog.pg_namespace as namespace on namespace.oid=routine.pronamespace
        where namespace.nspname in ('app_private','app_operator','app_api') and routine.prosecdef
            and routine.proname <> 'test_fixture_access'
            and not coalesce(routine.proconfig @> array['search_path=pg_catalog, pg_temp'], false);
    """)
    stack.check("all released definer functions put pg_temp last", paths == "t")

    for isolation in ("read committed", "repeatable read", "serializable"):
        with ThreadPoolExecutor(max_workers=2) as pool:

            def record_bootstrap(target, level=isolation):
                result = subprocess.run(
                    stack.sql_process(),
                    env=stack.env,
                    capture_output=True,
                    timeout=15,
                    input=f"""
                        begin isolation level {level};
                        select count(*) from app_private.security_audit_events
                        where event_type='admin_bootstrapped';
                        insert into app_private.security_audit_events (
                            event_type, outcome, actor_kind, subject_account_id
                        ) values ('admin_bootstrapped','succeeded','system','{target}');
                        commit;
                    """.encode(),
                )
                return result.returncode == 0

            winners = list(pool.map(record_bootstrap, (admin_id, doctor_id)))
        stack.check(
            f"bootstrap audit uniqueness permits one commit at {isolation}",
            sum(winners) == 1
            and stack.sql(
                "select count(*) from app_private.security_audit_events where event_type='admin_bootstrapped';"
            )
            == "1",
        )
        stack.sql(
            "delete from app_private.security_audit_events where event_type='admin_bootstrapped';"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="Marked disposable project with Stage 2B.2 migrations.")
    parser.add_argument(
        "--expiry-only",
        action="store_true",
        help="Use an isolated stack with a short JWT lifetime.",
    )
    parser.add_argument(
        "--amended-audit-policy",
        action="store_true",
        help="Also check the owner-approved disposable Auth audit field policy.",
    )
    args = parser.parse_args()
    stack = DisposableStack(args.project)
    if args.expiry_only:
        verify_short_lived_bearer(stack)
        print(f"{stack.passed} integration cases passed", flush=True)
        return
    verify_sql_telemetry_settings(stack)
    verify_effective_privileges(stack)
    stack.prepare_operator()
    stack.sql((CORE / "supabase/tests/fixture_access.sql").read_text(encoding="utf-8"))
    try:
        first, second = verify_patients(stack)
        verify_consent(stack, first, second)
        verify_rollback(stack, first)
        verify_consent_race(stack, first)
        verify_consent_read_consistency(stack, first)
        verify_session_boundaries(stack, second)
        latest = stack.sql("select max(version) from supabase_migrations.schema_migrations;")
        if latest >= "20261207001100":
            verify_signed_claims_and_catalog(stack, first)
            verify_owner_provisioning_and_recovery(stack, first)
        elif latest == "20261207001000":
            verify_remediated_operator_boundary(stack)
        else:
            label, admin, factor, extra = verify_privileged(stack, first)
            verify_factor_invalidation(stack, label, admin, factor, extra)
        if args.amended_audit_policy:
            try:
                verify_log_redaction(stack)
            except AssertionError as error:
                print(f"FAIL original privacy requirement: {error}", flush=True)
            verify_amended_audit_content(stack)
        else:
            verify_log_redaction(stack)
        verify_sql_telemetry_canaries(stack)
    finally:
        print(f"{stack.passed} integration cases passed", flush=True)


if __name__ == "__main__":
    main()
