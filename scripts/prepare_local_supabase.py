"""Prepare and manage the pinned, loopback-only Supabase stack on Windows."""

import argparse
import ipaddress
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
LOCAL_DATA = CORE / "local-data"
CLI = LOCAL_DATA / "supabase-cli-3.5.0" / "supabase.exe"
DISPOSABLE_ID = re.compile(r"ezcare-core-test-[0-9a-f]{10}")
PROJECT_LABEL = "com.supabase.cli.project"
SQL_TELEMETRY_DEFAULTS = {
    "pg_stat_statements.track_utility": "off",
    "log_statement": "none",
    "log_duration": "off",
    "log_min_error_statement": "panic",
    "log_error_verbosity": "terse",
    "log_min_duration_statement": "-1",
    "log_min_duration_sample": "-1",
    "log_transaction_sample_rate": "0",
    "log_parameter_max_length": "0",
    "log_parameter_max_length_on_error": "0",
    "pgaudit.log": "none",
}
LOCAL_ENV = {
    **{
        name: value
        for name, value in os.environ.items()
        if not name.upper().startswith(("SUPABASE_", "EZCARE_LOCAL_", "EZCARE_DISPOSABLE_"))
    },
    "SUPABASE_HOME": str(LOCAL_DATA / "supabase-home"),
    "SUPABASE_TELEMETRY_DISABLED": "1",
    "DO_NOT_TRACK": "1",
    "SUPABASE_EXPERIMENTAL_STACK": "0",
}


def run(*args: str, input_text: str | None = None, env: dict | None = None) -> str:
    result = subprocess.run(
        args,
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=LOCAL_ENV if env is None else env,
    )
    if result.returncode:
        # Supabase CLI diagnostics can include connection credentials.
        if Path(args[0]).name != "supabase.exe":
            print(result.stderr, end="")
        raise SystemExit(f"{Path(args[0]).name} exited with status {result.returncode}.")
    return result.stdout.strip()


def project_config(project: str | None) -> tuple[Path, dict]:
    workdir = CORE
    if project is not None:
        if not DISPOSABLE_ID.fullmatch(project):
            raise SystemExit("Expected a disposable project ID.")
        expected = LOCAL_DATA / project
        workdir = expected.resolve()
        marker = workdir / ".ezcare-disposable"
        if (
            workdir != expected
            or not marker.is_file()
            or marker.read_text(encoding="ascii") != project
        ):
            raise SystemExit(
                "Expected a marked disposable project directly inside Core local-data."
            )
    config_dir = workdir / "supabase"
    if project is not None and config_dir.resolve() != config_dir:
        raise SystemExit("Disposable Supabase configuration must be inside the marked project.")
    config = json.loads((config_dir / "config.jsonc").read_text(encoding="utf-8"))
    expected_id = project if project else "ezcare-core-local"
    base_port = 56320 if project else 55320
    if (
        config["project_id"] != expected_id
        or config["api"]["port"] != base_port + 1
        or config["db"]["port"] != base_port + 2
        or config["db"]["shadow_port"] != base_port
        or config["local_smtp"]["port"] != base_port + 4
    ):
        raise SystemExit("The Supabase configuration does not match the expected local project.")
    if (config_dir / ".link.json").exists() or (config_dir / ".temp" / "project-ref").exists():
        raise SystemExit("The Supabase project must be unlinked.")
    return workdir, config


def disposable_project_config(project: str | None) -> tuple[Path, dict]:
    if project is None:
        raise SystemExit("A marked disposable project ID is required.")
    return project_config(project)


def docker_environment() -> dict:
    docker = shutil.which("docker.exe")
    if not docker or os.environ.get("DOCKER_HOST"):
        raise SystemExit("Start Docker Desktop in Linux mode and unset DOCKER_HOST.")
    env = {**LOCAL_ENV, "DOCKER_CONTEXT": "desktop-linux"}
    endpoint = run(docker, "context", "inspect", "--format", "{{.Endpoints.docker.Host}}", env=env)
    if endpoint != "npipe:////./pipe/dockerDesktopLinuxEngine":
        raise SystemExit("Expected the local Docker Desktop Linux named pipe.")
    if run(docker, "version", "--format", "{{.Server.Os}}", env=env) != "linux":
        raise SystemExit("Docker Desktop must run Linux containers.")
    source = CORE / "scripts" / "LoopbackDocker.cs"
    directory = LOCAL_DATA / "loopback-docker"
    directory.mkdir(parents=True, exist_ok=True)
    wrapper = directory / "docker.exe"
    if not wrapper.is_file() or wrapper.stat().st_mtime < source.stat().st_mtime:
        compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        run(str(compiler), "/nologo", "/optimize+", f"/out:{wrapper}", str(source), env=env)
    return {**env, "EZCARE_REAL_DOCKER": docker, "PATH": f"{directory}{os.pathsep}{env['PATH']}"}


def local_cli(workdir: Path) -> tuple[str, ...]:
    if not CLI.is_file() or run(str(CLI), "--version") != "3.5.0":
        raise SystemExit("Install the pinned CLI 3.5.0 into local-data as documented in README.md.")
    return str(CLI), "--workdir", str(workdir), "--agent", "yes"


def image_lock() -> dict[str, str]:
    return json.loads((CORE / "supabase" / "images.lock.json").read_text(encoding="utf-8"))


def check_image(image_id: str, image: str, env: dict) -> None:
    tag, digest = image.split("@")
    expected = f"{tag.rsplit(':', 1)[0]}@{digest}"
    digests = run(
        "docker.exe", "image", "inspect", "--format", "{{json .RepoDigests}}", image_id, env=env
    )
    if expected not in json.loads(digests):
        raise SystemExit(f"{tag} does not match the recorded image digest.")


def prepare_images(env: dict) -> None:
    docker = ("docker.exe", "image")
    images = set(run(*docker, "ls", "--format", "{{.Repository}}:{{.Tag}}", env=env).splitlines())
    for image in image_lock().values():
        tag, digest = image.split("@")
        if tag not in images:
            run(*docker, "pull", image, env=env)
            run(*docker, "tag", f"{tag.rsplit(':', 1)[0]}@{digest}", tag, env=env)
        check_image(tag, image, env)


def verify_running_containers(config: dict, env: dict) -> dict[str, str]:
    project = config["project_id"]
    expected = {
        "kong": config["api"]["port"],
        "db": config["db"]["port"],
        "inbucket": config["local_smtp"]["port"],
    }
    image_pins = image_lock()
    names = run(
        "docker.exe", "ps", "--filter", f"name={project}", "--format", "{{.Names}}", env=env
    )
    containers = {}
    for name in names.splitlines():
        service = name.removeprefix("supabase_").removesuffix(f"_{project}")
        if name != f"supabase_{service}_{project}" or service not in image_pins:
            raise SystemExit(f"Unexpected container for {project}: {name}.")
        label = run(
            "docker.exe",
            "inspect",
            "--format",
            '{{index .Config.Labels "com.supabase.cli.project"}}',
            name,
            env=env,
        )
        if label != project:
            raise SystemExit("Unexpected local container project label.")
        image_id = run("docker.exe", "inspect", "--format", "{{.Image}}", name, env=env)
        check_image(image_id, image_pins[service], env)
        bindings = run(
            "docker.exe", "inspect", "--format", "{{json .NetworkSettings.Ports}}", name, env=env
        )
        published = set()
        for port_bindings in (json.loads(bindings) or {}).values():
            for binding in port_bindings or []:
                if not ipaddress.ip_address(binding["HostIp"]).is_loopback:
                    raise SystemExit(f"{name} has a non-loopback published port.")
                published.add(int(binding["HostPort"]))
        required = {expected[service]} if service in expected else set()
        if published != required:
            raise SystemExit(f"{name} has unexpected host ports.")
        containers[service] = name
    if containers.keys() != image_pins.keys():
        raise SystemExit("The local stack does not have exactly the five expected containers.")
    if DISPOSABLE_ID.fullmatch(project):
        verify_disposable_volume(project, env, containers["db"])

    # The Windows sockets must also be checked. CLI URLs and Docker-internal bindings are distinct.
    ports = set(expected.values())
    listeners = set()
    for line in run("netstat.exe", "-ano", env=env).splitlines():
        fields = line.split()
        if len(fields) < 5 or fields[0] != "TCP" or fields[3] != "LISTENING":
            continue
        address, port = fields[1].rsplit(":", 1)
        if int(port) not in ports:
            continue
        if not ipaddress.ip_address(address.strip("[]")).is_loopback:
            raise SystemExit(f"Windows is listening on non-loopback address {address}:{port}.")
        listeners.add(int(port))
    if listeners != ports:
        raise SystemExit("Expected all three Supabase ports to listen on Windows loopback.")
    return containers


def verify_disposable_volume(project: str, env: dict, database: str | None = None) -> bool:
    if not DISPOSABLE_ID.fullmatch(project):
        raise SystemExit("Disposal requires a marked disposable project ID.")
    expected = f"supabase_db_{project}"
    volumes = run("docker.exe", "volume", "ls", "--format", "{{.Name}}", env=env).splitlines()
    labeled = run(
        "docker.exe",
        "volume",
        "ls",
        "--filter",
        f"label={PROJECT_LABEL}={project}",
        "--format",
        "{{.Name}}",
        env=env,
    ).splitlines()
    if labeled != ([expected] if expected in volumes else []):
        raise SystemExit("Unexpected disposable volume identity or label.")
    if database is not None:
        mounts = json.loads(
            run(
                "docker.exe",
                "inspect",
                "--format",
                "{{json .Mounts}}",
                database,
                env=env,
            )
        )
        if not labeled or {m["Name"] for m in mounts if m["Type"] == "volume"} != {expected}:
            raise SystemExit("The disposable database does not mount its expected volume.")
    return bool(labeled)


def configure_database_boundary(containers: dict[str, str], config: dict, env: dict) -> None:
    database = containers["db"]
    issuer = f"http://127.0.0.1:{config['api']['port']}/auth/v1"
    psql = (
        "docker.exe",
        "exec",
        "-i",
        database,
        "psql",
        "-XAt",
        "-U",
        "supabase_admin",
        "-d",
        "postgres",
        "-v",
        "ON_ERROR_STOP=1",
    )
    configure_named_login_scram(database, psql, env)
    telemetry_changed = bool(
        DISPOSABLE_ID.fullmatch(config["project_id"])
    ) and configure_sql_telemetry(psql, env)
    setting = run(*psql, "-c", "select current_setting('ezcare.auth_issuer', true)", env=env)
    if setting != issuer:
        run(*psql, "-c", f"alter database postgres set ezcare.auth_issuer = '{issuer}'", env=env)
    if telemetry_changed:
        run("docker.exe", "restart", containers["auth"], env=env)
    if telemetry_changed or setting != issuer:
        run("docker.exe", "restart", containers["rest"], env=env)


def configure_named_login_scram(database: str, psql: tuple[str, ...], env: dict) -> None:
    hba = run(*psql, "-c", "show hba_file", env=env)
    run(
        "docker.exe",
        "exec",
        "-u",
        "postgres",
        database,
        "sh",
        "-ec",
        '''umask 077
file=$1
tmp=$(mktemp "$file.XXXXXX")
trap 'rm -f -- "$tmp"' EXIT
{
    printf '%s\\n' 'local all /^ezcare_(operator|verifier)_ reject # ezcare-managed' \\
        'host all /^ezcare_(operator|verifier)_ all scram-sha-256 # ezcare-managed'
    sed '/ # ezcare-managed$/d' "$file"
} > "$tmp"
mv -- "$tmp" "$file"''',
        "ezcare-hba",
        hba,
        env=env,
    )
    actual_rules = run(
        *psql,
        "-c",
        "select type || ':' || auth_method from pg_catalog.pg_hba_file_rules "
        "where rule_number in (1,2) and user_name = array['/^ezcare_(operator|verifier)_'] order by rule_number",
        env=env,
    )
    if actual_rules.splitlines() != ["local:reject", "host:scram-sha-256"]:
        raise SystemExit("Operator authentication rules could not be verified.")
    run(*psql, "-c", "select pg_catalog.pg_reload_conf()", env=env)


def configure_sql_telemetry(psql: tuple[str, ...], env: dict) -> bool:
    expected = [
        *(f"{name}={value}" for name, value in SQL_TELEMETRY_DEFAULTS.items()),
        "supabase_auth_admin:pg_stat_statements.track=none",
        "authenticator:pg_stat_statements.track=none",
    ]
    actual = run(
        *psql,
        "-c",
        """
        select (case when setrole = 0 then '' else pg_get_userbyid(setrole) || ':' end) || setting
        from pg_db_role_setting cross join lateral unnest(setconfig) as setting
        where setdatabase = (select oid from pg_database where datname = current_database());
        """,
        env=env,
    ).splitlines()
    if set(expected) <= set(actual):
        return False
    statements = [
        *(
            f"alter database postgres set {name} = '{value}';"
            for name, value in SQL_TELEMETRY_DEFAULTS.items()
        ),
        "alter role supabase_auth_admin in database postgres set pg_stat_statements.track = none;",
        "alter role authenticator in database postgres set pg_stat_statements.track = none;",
    ]
    run(*psql, input_text="\n".join(statements), env=env)
    return True


def ready_auth_mail(containers: dict[str, str], env: dict) -> None:
    # Auth can cache its default templates if it starts before Kong serves the custom ones.
    auth = containers["auth"]
    kong = containers["kong"]
    for template in ("confirmation", "magic_link"):
        url = f"http://{kong}:8088/email/{template}.html"
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            fetched = subprocess.run(
                ("docker.exe", "exec", auth, "wget", "-T", "3", "-q", "-O", "-", url),
                capture_output=True,
                text=True,
                encoding="utf-8",
                env=env,
            )
            if not fetched.returncode and "{{ .Token }}" in fetched.stdout:
                break
            time.sleep(0.5)
        else:
            raise SystemExit(f"The internal Auth {template} OTP template did not become available.")

    run("docker.exe", "restart", auth, env=env)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        health = run("docker.exe", "inspect", "--format", "{{.State.Health.Status}}", auth, env=env)
        if health == "healthy":
            return
        time.sleep(0.5)
    raise SystemExit(
        "Local Auth did not return to a healthy state after loading the OTP templates."
    )


def write_credentials(config_dir: Path) -> None:
    dotenv = config_dir / ".env"
    signing_keys = config_dir / "signing_keys.json"
    if dotenv.exists() and signing_keys.exists():
        return
    if dotenv.exists() or signing_keys.exists():
        raise SystemExit("Incomplete local credentials. Restore the missing file or rotate both.")

    # Generate outside the configured project so the CLI does not try to read an existing key.
    with tempfile.TemporaryDirectory(dir=LOCAL_DATA) as scratch:
        result = subprocess.run(
            [
                str(CLI),
                "--workdir",
                scratch,
                "gen",
                "signing-key",
                "--algorithm",
                "ES256",
                "--agent",
                "yes",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=LOCAL_ENV,
        )
    if result.returncode:
        raise SystemExit("The pinned CLI could not generate a local signing key.")
    key = json.loads(result.stdout)
    if key.get("kty") != "EC" or key.get("alg") != "ES256" or not key.get("d"):
        raise SystemExit("The pinned CLI returned an unexpected signing key format.")

    with signing_keys.open("x", encoding="utf-8") as file:
        json.dump([key], file)
    with dotenv.open("x", encoding="ascii") as file:
        file.write(f"EZCARE_LOCAL_JWT_SECRET={secrets.token_hex(32)}\n")
        file.write(f"EZCARE_LOCAL_PUBLISHABLE_KEY=sb_publishable_{secrets.token_urlsafe(32)}\n")
        file.write(f"EZCARE_LOCAL_SECRET_KEY=sb_secret_{secrets.token_urlsafe(32)}\n")


def prepare_disposable_project() -> Path:
    project_id = f"ezcare-core-test-{secrets.token_hex(5)}"
    workdir = LOCAL_DATA / project_id
    config_dir = workdir / "supabase"
    config_dir.mkdir(parents=True)
    config = json.loads((CORE / "supabase" / "config.jsonc").read_text(encoding="utf-8"))
    config["project_id"] = project_id
    config["api"]["port"] = 56321
    config["db"].update(port=56322, shadow_port=56320)
    config["local_smtp"]["port"] = 56324
    (config_dir / "config.jsonc").write_text(json.dumps(config, indent=2), encoding="utf-8")
    for directory in ("migrations", "templates"):
        shutil.copytree(CORE / "supabase" / directory, config_dir / directory)
    (workdir / ".ezcare-disposable").write_text(project_id, encoding="ascii")
    return workdir


def stop_project(cli: tuple[str, ...], project: str, env: dict, *, disposable: bool) -> None:
    if disposable:
        verify_disposable_volume(project, env)
        names = run(
            "docker.exe",
            "ps",
            "-a",
            "--filter",
            f"label={PROJECT_LABEL}={project}",
            "--format",
            "{{.Names}}",
            env=env,
        ).splitlines()
        if not set(names) <= {f"supabase_{service}_{project}" for service in image_lock()}:
            raise SystemExit("Unexpected containers labeled with the disposable project.")
    run(*cli, "stop", "--project-id", project, env=env)
    if disposable and verify_disposable_volume(project, env):
        run("docker.exe", "volume", "rm", f"supabase_db_{project}", env=env)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "prepare-test", "start", "migrate", "stop"))
    parser.add_argument("project", nargs="?", help="Optional disposable project ID.")
    args = parser.parse_args()
    if args.action in {"prepare", "prepare-test"}:
        if args.project:
            parser.error("Preparation takes no project argument.")
        local_cli(CORE)
        workdir = prepare_disposable_project() if args.action == "prepare-test" else CORE
        write_credentials(workdir / "supabase")
        print(workdir.name if args.action == "prepare-test" else "Local Auth credentials ready.")
        return

    workdir, config = project_config(args.project)
    cli = local_cli(workdir)
    env = docker_environment()
    if args.action == "start":
        prepare_images(env)
        auth_name = f"supabase_auth_{config['project_id']}"
        running_auth = run(
            "docker.exe",
            "ps",
            "--filter",
            f"name=^/?{auth_name}$",
            "--format",
            "{{.Names}}",
            env=env,
        )
        try:
            run(*cli, "start", "--exclude", "imgproxy,postgres-meta,supavisor", env=env)
            containers = verify_running_containers(config, env)
            configure_database_boundary(containers, config, env)
            if not running_auth:
                ready_auth_mail(containers, env)
        except (Exception, SystemExit, KeyboardInterrupt):
            stop_project(cli, config["project_id"], env, disposable=bool(args.project))
            raise
        print(f"Started {config['project_id']} with verified Windows and Docker loopback bindings.")
    elif args.action == "migrate":
        verify_running_containers(config, env)
        run(*cli, "migration", "up", env=env)
        print(run(*cli, "migration", "list", env=env))
    else:
        stop_project(cli, config["project_id"], env, disposable=bool(args.project))
        print(f"Stopped {config['project_id']}.")


if __name__ == "__main__":
    main()
