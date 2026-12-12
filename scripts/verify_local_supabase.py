"""Verify the local Core foundation and optionally reset a marked disposable project."""

import argparse
import json
import re
import secrets
import time
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener

from prepare_local_supabase import (
    CORE,
    configure_database_boundary,
    disposable_project_config,
    docker_environment,
    image_lock,
    local_cli,
    project_config,
    ready_auth_mail,
    run,
    stop_project,
    verify_running_containers,
)


def verify_http(config: dict, publishable_key: str, signing_key_id: str) -> None:
    opener = build_opener(ProxyHandler({}))
    api = f"http://127.0.0.1:{config['api']['port']}"
    mail = f"http://127.0.0.1:{config['local_smtp']['port']}"
    headers = {"apikey": publishable_key}
    with opener.open(Request(f"{api}/auth/v1/health", headers=headers), timeout=5) as response:
        print(f"Auth health version: {json.load(response)['version']}")
    jwks_request = Request(f"{api}/auth/v1/.well-known/jwks.json", headers=headers)
    with opener.open(jwks_request, timeout=5) as response:
        keys = json.load(response)["keys"]
        if not any(key["kid"] == signing_key_id and key["alg"] == "ES256" for key in keys):
            raise SystemExit("Auth JWKS did not include the generated project signing key.")
        if any("d" in key for key in keys):
            raise SystemExit("Auth JWKS exposed private key material.")
    with opener.open(f"{mail}/", timeout=5) as response:
        if response.status != 200:
            raise SystemExit("Mailpit is unavailable.")
    for schema, expected_status in (("app_api", 404), ("app_private", 406)):
        request = Request(f"{api}/rest/v1/accounts", headers={**headers, "Accept-Profile": schema})
        try:
            with opener.open(request, timeout=5):
                raise SystemExit(f"PostgREST unexpectedly exposed accounts through {schema}.")
        except HTTPError as error:
            if error.code != expected_status:
                raise SystemExit(
                    f"PostgREST {schema}: expected {expected_status}, got {error.code}."
                ) from None
        print(f"PostgREST accounts through {schema}: HTTP {expected_status} as expected.")


def verify_mail_capture(config: dict, publishable_key: str) -> None:
    opener = build_opener(ProxyHandler({}))
    api = f"http://127.0.0.1:{config['api']['port']}"
    mail = f"http://127.0.0.1:{config['local_smtp']['port']}"
    receiver = f"stack-smoke-{secrets.token_hex(6)}@example.test"
    request = Request(
        f"{api}/auth/v1/otp",
        data=json.dumps({"email": receiver, "create_user": True}).encode(),
        headers={"apikey": publishable_key, "Content-Type": "application/json"},
    )
    with opener.open(request, timeout=5) as response:
        if response.status != 200:
            raise SystemExit("The disposable Auth instance rejected the mail-capture request.")

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with opener.open(f"{mail}/api/v1/messages", timeout=5) as response:
            messages = json.load(response)["messages"]
        for message in messages:
            if not any(address["Address"] == receiver for address in message["To"]):
                continue
            with opener.open(f"{mail}/api/v1/message/{message['ID']}", timeout=5) as response:
                captured = json.load(response)
            if not re.search(r"<strong>[0-9]{6}</strong>", captured["HTML"]):
                raise SystemExit("Mailpit received mail without the configured OTP template.")
            print("Mailpit captured a synthetic Auth email with a six-digit code.")
            return
        time.sleep(0.25)
    raise SystemExit("The synthetic Auth email did not appear in local Mailpit.")


def verify_local_status(status: dict, config: dict, local_keys: dict) -> None:
    for key, port in (
        ("API_URL", config["api"]["port"]),
        ("DB_URL", config["db"]["port"]),
        ("MAILPIT_URL", config["local_smtp"]["port"]),
    ):
        endpoint = urlsplit(status[key])
        if endpoint.hostname != "127.0.0.1" or endpoint.port != port:
            raise SystemExit(f"{key} does not match the expected loopback endpoint.")
        print(f"{key}: 127.0.0.1:{port}")
    if urlsplit(status["DB_URL"]).path != "/postgres":
        raise SystemExit("Expected the local postgres database.")
    for key in ("PUBLISHABLE_KEY", "SECRET_KEY", "JWT_SECRET"):
        if status[key] != local_keys[f"EZCARE_LOCAL_{key}"]:
            raise SystemExit(f"Supabase did not use the generated local {key}.")


def verify_credential_isolation(local_keys: dict, signing_key: dict, status: dict) -> None:
    canaries = [
        local_keys["EZCARE_LOCAL_SECRET_KEY"].encode(),
        local_keys["EZCARE_LOCAL_JWT_SECRET"].encode(),
        signing_key["d"].encode(),
        status["SERVICE_ROLE_KEY"].encode(),
        status["DB_URL"].encode(),
    ]
    paths = [CORE / ".env.example", CORE / "frontend/.env.example"]
    for directory in ("src", "frontend/src", "frontend/dist"):
        paths.extend(path for path in (CORE / directory).rglob("*") if path.is_file())
    for path in paths:
        content = path.read_bytes()
        if any(canary in content for canary in canaries):
            raise SystemExit(f"Local privileged credentials appeared in {path.relative_to(CORE)}.")
    print("Generated privileged credentials absent from runtime source, templates and build files.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "project", nargs="?", help="Disposable ID. Omit for a read-only development check."
    )
    parser.add_argument(
        "--reset", action="store_true", help="Replay migrations on this disposable project."
    )
    args = parser.parse_args()
    resolve = disposable_project_config if args.reset else project_config
    workdir, config = resolve(args.project)
    cli = local_cli(workdir)
    env = docker_environment()
    config_dir = workdir / "supabase"
    local_keys = dict(line.split("=", 1) for line in (config_dir / ".env").read_text().splitlines())
    status = json.loads(run(*cli, "status", "-o", "json", env=env))
    verify_local_status(status, config, local_keys)
    containers = verify_running_containers(config, env)

    if args.reset:
        project = config["project_id"]
        try:
            run(
                *cli,
                "db",
                "reset",
                "--no-seed",
                env={**env, "EZCARE_DISPOSABLE_RESET_PROJECT": project},
            )
            status = json.loads(run(*cli, "status", "-o", "json", env=env))
            verify_local_status(status, config, local_keys)
            containers = verify_running_containers(config, env)
            configure_database_boundary(containers, config, env)
            ready_auth_mail(containers, env)
        except (Exception, SystemExit, KeyboardInterrupt):
            stop_project(cli, project, env, disposable=True)
            raise
        print("Disposable database reset and migrations replayed.")

    for service, image in image_lock().items():
        print(f"{service}: {image}")
    psql = (
        "docker.exe",
        "exec",
        "-i",
        containers["db"],
        "psql",
        "-X",
        "-d",
        "postgres",
        "-v",
        "ON_ERROR_STOP=1",
    )
    print("PostgreSQL:", run(*psql, "-U", "postgres", "-Atc", "show server_version", env=env))
    print(
        "pgvector:",
        run(
            *psql,
            "-U",
            "postgres",
            "-Atc",
            "select extversion from pg_extension where extname = 'vector'",
            env=env,
        ),
    )
    actual = run(
        *psql,
        "-U",
        "postgres",
        "-Atc",
        "select version from supabase_migrations.schema_migrations order by version",
        env=env,
    ).splitlines()
    expected = sorted(
        path.name.split("_", 1)[0] for path in (config_dir / "migrations").glob("*.sql")
    )
    if actual != expected:
        raise SystemExit("Migration history does not match the local migration files.")
    print("Applied migrations:", ", ".join(actual))
    print(run("docker.exe", "exec", containers["rest"], "postgrest", "--version", env=env))
    if args.project and expected == ["20261207000100", "20261207000200"]:
        sql = (CORE / "supabase" / "tests" / "foundation.sql").read_text(encoding="utf-8")
        print(run(*psql, "-U", "supabase_admin", "-q", input_text=sql, env=env))

    signing_key = json.loads((config_dir / "signing_keys.json").read_text())[0]
    verify_credential_isolation(local_keys, signing_key, status)
    verify_http(config, local_keys["EZCARE_LOCAL_PUBLISHABLE_KEY"], signing_key["kid"])
    if args.project:
        verify_mail_capture(config, local_keys["EZCARE_LOCAL_PUBLISHABLE_KEY"])


if __name__ == "__main__":
    main()
