"""Additive local Auth stack, cached pinned images only; never reset existing storage.

Dedicated development volumes. SQL/Auth/container logs are disabled before first boot.
Credentials stay in ignored local-data; API and inbox bind IPv4 loopback only.
"""

import hashlib
import ipaddress
import json
import secrets
import subprocess
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

from ezcare_core.local_environment import environment, local_auth_method
from ezcare_core.product_email import product_email

ROOT = Path(__file__).resolve().parents[1]
PROFILE = environment()
HOME = PROFILE.home
DOCKER = ("docker", "--context", "desktop-linux")
NETWORK = PROFILE.service("local")
DB = PROFILE.service("db")
PHASE_LABEL = PROFILE.prefix.removeprefix("ezcare-")
LABEL = f"org.ezcare.phase={PHASE_LABEL}"


def local_ports(binding):
    return [binding] if PROFILE.name == "development" else []


def run(*args, data=None):
    r = subprocess.run((*DOCKER, *args), input=data, capture_output=True, timeout=60)
    if r.returncode:
        raise RuntimeError(
            "Local Phase E operation failed; credential-bearing diagnostics suppressed."
        )
    return r.stdout


def check_images(pins, keys):
    try:
        engine = subprocess.run(
            (*DOCKER, "version", "--format", "{{.Server.Version}}"), capture_output=True, timeout=12
        )
        if engine.returncode or not engine.stdout.strip():
            raise RuntimeError(
                "Docker Desktop's Linux engine is unavailable. Start Docker Desktop and retry."
            )
        for key in keys:
            image = subprocess.run(
                (*DOCKER, "image", "inspect", "--format", "{{.Id}}", pins[key]),
                capture_output=True,
                timeout=12,
            )
            if image.returncode:
                raise RuntimeError(
                    f"Pinned Supabase image unavailable in desktop-linux: {pins[key]}. Check the local image cache."
                )
    except FileNotFoundError:
        raise RuntimeError(
            "The Docker CLI was not found. Make Docker Desktop available in this terminal."
        ) from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(
            "Docker Desktop did not answer the image preflight within 12 seconds."
        ) from None


def sql(text):
    return run(
        "exec",
        "-i",
        "--user",
        "postgres",
        DB,
        "psql",
        "-XqwAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "supabase_admin",
        "-d",
        "postgres",
        "-f",
        "-",
        data=text.encode(),
    )


def inspect(name):
    r = subprocess.run((*DOCKER, "container", "inspect", name), capture_output=True, timeout=10)
    return json.loads(r.stdout)[0] if not r.returncode else None


def address(name):
    value = inspect(name)
    if not value or value["Config"]["Labels"].get("org.ezcare.phase") != PHASE_LABEL:
        raise RuntimeError("Untrusted local service")
    ip = value["NetworkSettings"]["Networks"][NETWORK]["IPAddress"]
    if not ipaddress.ip_address(ip).is_private:
        raise RuntimeError("Private service required")
    return ip


def smtp_egress(enabled):
    name = PROFILE.service("smtp-egress")
    auth = PROFILE.service("auth")
    network = subprocess.run((*DOCKER, "network", "inspect", name), capture_output=True, timeout=10)
    if network.returncode:
        if not enabled:
            return
        run("network", "create", "--driver", "bridge", "--label", LABEL, name)
    else:
        info = json.loads(network.stdout)[0]
        if (
            info["Internal"]
            or info["Driver"] != "bridge"
            or (info.get("Labels") or {}).get("org.ezcare.phase") != PHASE_LABEL
            or any(c["Name"] != auth for c in (info.get("Containers") or {}).values())
        ):
            raise RuntimeError("Unexpected SMTP egress network retained.")
    connected = name in inspect(auth)["NetworkSettings"]["Networks"]
    if enabled and not connected:
        run("network", "connect", name, auth)
    elif connected and not enabled:
        run("network", "disconnect", name, auth)


def container(name, image, *, env=None, ports=(), volumes=(), command=(), entrypoint=None):
    old = inspect(name)
    if old:
        if (
            old["Config"]["Labels"].get("org.ezcare.phase") != PHASE_LABEL
            or old["Config"]["Image"] != image
            or old["HostConfig"]["LogConfig"]["Type"] != "none"
        ):
            raise RuntimeError("Unexpected existing container; retained without mutation.")
        for binding in (old["HostConfig"].get("PortBindings") or {}).values():
            if PROFILE.name != "development" or any(p["HostIp"] != "127.0.0.1" for p in binding):
                raise RuntimeError("Non-loopback binding rejected.")
        actual_env = dict(v.split("=", 1) for v in old["Config"]["Env"])
        if (
            old["HostConfig"]["NetworkMode"] != NETWORK
            or env
            and any(actual_env.get(k) != str(v) for k, v in env.items())
            or name == PROFILE.service("templates")
            and old["Config"]["Cmd"] != list(command)
        ):
            # Only this labelled container is replaced. Named volumes and every
            # database record remain; no -v, reset, prune or image download.
            run("stop", name)
            run("rm", name)
        else:
            if not old["State"]["Running"]:
                run("start", name)
            return
    args = [
        "run",
        "-d",
        "--pull=never",
        "--name",
        name,
        "--label",
        LABEL,
        "--network",
        NETWORK,
        "--log-driver",
        "none",
        "--restart",
        "unless-stopped",
    ]
    if env:
        path = HOME / f"{name}.env"
        path.write_text("".join(f"{k}={v}\n" for k, v in env.items()), encoding="utf-8")
        args += ["--env-file", str(path)]
    for port in ports:
        args += ["-p", port]
    for volume in volumes:
        args += ["-v", volume]
    if entrypoint:
        args += ["--entrypoint", entrypoint]
    run(*args, image, *command)


def main():
    password_mode = local_auth_method(PROFILE.name) == "password"
    test = PROFILE.name == "test" and not password_mode
    smtp = product_email() if PROFILE.name == "clean" and not password_mode else None
    live_mail = bool(smtp and smtp.enabled)
    pins = json.loads((ROOT / "supabase/images.lock.json").read_text())
    # Inspect every required image first: no automatic pull or package download.
    check_images(pins, ("db", "auth", "rest", "kong") + (("inbucket",) if test else ()))
    HOME.mkdir(parents=True, exist_ok=True)
    path = HOME / "credentials.json"
    if not path.exists():
        jwk = json.loads(ECAlgorithm.to_jwk(ec.generate_private_key(ec.SECP256R1())))
        jwk.update(kid=secrets.token_hex(16), alg="ES256", use="sig", key_ops=["sign", "verify"])
        path.write_text(
            json.dumps(
                {
                    "db": secrets.token_hex(32),
                    "auth": secrets.token_hex(32),
                    "rest": secrets.token_hex(32),
                    "legacy": secrets.token_hex(32),
                    "publishable": "sb_publishable_" + secrets.token_urlsafe(24),
                    "jwk": jwk,
                }
            ),
            encoding="utf-8",
        )
    cfg = json.loads(path.read_text())
    exists = subprocess.run(
        (*DOCKER, "network", "inspect", NETWORK), capture_output=True, timeout=10
    )
    if exists.returncode:
        run("network", "create", "--internal", "--label", LABEL, NETWORK)
    elif json.loads(exists.stdout)[0].get("Labels", {}).get(
        "org.ezcare.phase"
    ) != PHASE_LABEL or not json.loads(exists.stdout)[0].get("Internal"):
        raise RuntimeError("Unexpected network retained.")
    container(
        DB,
        pins["db"],
        env={"POSTGRES_PASSWORD": cfg["db"], "POSTGRES_DB": "postgres"},
        volumes=[f"{DB}:/var/lib/postgresql/data"],
        command=[
            "postgres",
            "-c",
            "listen_addresses=*",
            "-c",
            "log_statement=none",
            "-c",
            "log_min_error_statement=panic",
            "-c",
            "log_parameter_max_length=0",
            "-c",
            "log_parameter_max_length_on_error=0",
            "-c",
            "log_min_duration_statement=-1",
            "-c",
            "pg_stat_statements.track=none",
        ],
    )
    deadline = time.monotonic() + 45
    while True:
        try:
            sql("select 1;")
            break
        except RuntimeError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)
    sql(
        f"alter role supabase_auth_admin password '{cfg['auth']}'; alter role authenticator password '{cfg['rest']}'; alter database postgres set ezcare.auth_issuer = 'http://127.0.0.1:55325/auth/v1'; alter database postgres set pg_stat_statements.track = 'none';"
    )
    # Restrict the private bridge to SCRAM; local Docker administration is trusted.
    run(
        "exec",
        "--user",
        "postgres",
        DB,
        "sh",
        "-ec",
        "printf '%s\\n' 'local all /^ezcare_(operator|verifier)_ reject' 'local all all trust' 'host all all 0.0.0.0/0 scram-sha-256' 'host all all ::/0 scram-sha-256' > /var/lib/postgresql/data/pg_hba.conf",
    )
    sql("select pg_reload_conf();")
    if PROFILE.name in {"clean", "test"}:
        mode = "password" if password_mode else "otp"
        sql(
            f"alter role supabase_auth_admin in database postgres set ezcare.local_auth_mode = '{mode}';"
        )
    protect_legacy = (
        password_mode
        and sql(
            "select exists (select 1 from pg_trigger where tgrelid = to_regclass('auth.users') "
            "and tgname = 'ezcare_protect_legacy_identity' and tgenabled = 'O');"
        ).strip()
        != b"t"
    )
    mail = PROFILE.service("mail")
    if test:
        container(
            mail,
            pins["inbucket"],
            env={
                "MP_SMTP_BIND_ADDR": "0.0.0.0:1025",
                "MP_UI_BIND_ADDR": "0.0.0.0:8025",
                "MP_DATABASE": "/data/mail.db",
                "MP_MAX_MESSAGES": "100",
            },
            volumes=[f"{mail}:/data"],
        )
    else:
        previous = inspect(mail)
        if previous and previous["State"]["Running"]:
            if previous["Config"]["Image"] != pins["inbucket"] or (
                previous["Config"]["Labels"].get("org.ezcare.phase") != PHASE_LABEL
            ):
                raise RuntimeError("Unexpected inbox container retained.")
            run("stop", mail)
    templates = HOME / "templates"
    templates.mkdir(exist_ok=True)
    (templates / "otp.html").write_text(
        "<h1>EzCare</h1><p>Your verification code is <strong>{{ .Token }}</strong>.</p>"
        "<p>This code expires in 10 minutes. Keep it private. If you did not request it, ignore this message.</p>",
        encoding="utf-8",
    )
    (templates / "nginx.conf").write_text(
        "pid /tmp/nginx.pid; error_log /dev/null; events {} http { access_log off; server { listen 8080; location / { root /templates; } } }",
        encoding="utf-8",
    )
    container(
        PROFILE.service("templates"),
        pins["kong"],
        volumes=[f"{templates}:/templates:ro"],
        entrypoint="/usr/local/openresty/nginx/sbin/nginx",
        command=["-p", "/tmp/", "-c", "/templates/nginx.conf", "-g", "daemon off;"],
    )
    db_ip, template_ip = address(DB), address(PROFILE.service("templates"))
    env = {
        "GOTRUE_API_HOST": "0.0.0.0",
        "GOTRUE_API_PORT": "9999",
        "API_EXTERNAL_URL": "http://127.0.0.1:55325",
        "GOTRUE_DB_DRIVER": "postgres",
        "GOTRUE_DB_DATABASE_URL": f"postgres://supabase_auth_admin:{cfg['auth']}@{db_ip}:5432/postgres?sslmode=disable",
        "GOTRUE_SITE_URL": "http://127.0.0.1:5173",
        "GOTRUE_JWT_ISSUER": "http://127.0.0.1:55325/auth/v1",
        "GOTRUE_JWT_AUD": "authenticated",
        "GOTRUE_JWT_EXP": "600",
        "GOTRUE_JWT_SECRET": cfg["legacy"],
        "GOTRUE_JWT_KEYS": json.dumps([cfg["jwk"]], separators=(",", ":")),
        "GOTRUE_JWT_DEFAULT_GROUP_NAME": "authenticated",
        "GOTRUE_EXTERNAL_EMAIL_ENABLED": "true" if password_mode or test or live_mail else "false",
        "GOTRUE_MAILER_AUTOCONFIRM": "true" if password_mode else "false",
        "GOTRUE_DISABLE_SIGNUP": "true" if protect_legacy else "false",
        "GOTRUE_PASSWORD_MIN_LENGTH": "12",
        "GOTRUE_SECURITY_UPDATE_PASSWORD_REQUIRE_CURRENT_PASSWORD": "true",
        "GOTRUE_MAILER_NOTIFICATIONS_PASSWORD_CHANGED_ENABLED": "false",
        "GOTRUE_MAILER_OTP_LENGTH": "6",
        "GOTRUE_MAILER_OTP_EXP": "600",
        "GOTRUE_SMTP_HOST": smtp.host if live_mail else address(mail) if test else "127.0.0.1",
        "GOTRUE_SMTP_PORT": str(smtp.port) if live_mail else "1025",
        "GOTRUE_SMTP_USER": smtp.username if live_mail else "",
        "GOTRUE_SMTP_PASS": smtp.password.get_secret_value() if live_mail else "",
        "GOTRUE_SMTP_ADMIN_EMAIL": smtp.from_email if live_mail else "noreply@example.test",
        "GOTRUE_SMTP_SENDER_NAME": smtp.from_name if live_mail else "EzCare",
        "GOTRUE_SMTP_MAX_FREQUENCY": "1s" if test else "60s",
        "GOTRUE_LOG_LEVEL": "error",
        "GOTRUE_MFA_TOTP_ENROLL_ENABLED": "true",
        "GOTRUE_MFA_TOTP_VERIFY_ENABLED": "true",
        "GOTRUE_RATE_LIMIT_EMAIL_SENT": "100" if test else "10",
        "GOTRUE_MAILER_SUBJECTS_CONFIRMATION": "Your EzCare verification code",
        "GOTRUE_MAILER_SUBJECTS_MAGIC_LINK": "Your EzCare verification code",
        "GOTRUE_MAILER_TEMPLATES_CONFIRMATION": f"http://{template_ip}:8080/otp.html",
        "GOTRUE_MAILER_TEMPLATES_MAGIC_LINK": f"http://{template_ip}:8080/otp.html",
    }
    container(
        PROFILE.service("auth"), pins["auth"], env=env, ports=local_ports("127.0.0.1:55325:9999")
    )
    smtp_egress(live_mail)
    # Auth owns its migrations. Wait for actual schema readiness before Core's
    # original additive migrations; no direct Auth user/factor/session insertion.
    deadline = time.monotonic() + 45
    while sql("select to_regclass('auth.mfa_factors') is not null;").strip() != b"t":
        if time.monotonic() > deadline:
            raise RuntimeError("Auth schema unavailable; no synthetic success.")
        time.sleep(1)
    sql(
        "create schema if not exists ezcare_e_setup; create table if not exists ezcare_e_setup.migrations(name text primary key,sha text not null);"
    )
    migrations = [
        *sorted((ROOT / "supabase/migrations").glob("20261207*.sql")),
        ROOT / "supabase/development/accounts_e.sql",
    ]
    if PROFILE.name == "clean" or password_mode:
        migrations.append(ROOT / "supabase/development/accounts_password.sql")
        migrations.append(ROOT / "supabase/development/guest_import.sql")
    if PROFILE.name == "clean":
        migrations.append(ROOT / "supabase/development/doctor_credentials.sql")
        migrations.append(ROOT / "supabase/development/appointment_schedule.sql")
        migrations.append(ROOT / "supabase/development/appointment_schedule_actor.sql")
    for file in migrations:
        source = file.read_text(encoding="utf-8")
        sha = hashlib.sha256(source.encode()).hexdigest()
        old = (
            sql(f"select sha from ezcare_e_setup.migrations where name='{file.name}';")
            .strip()
            .decode()
        )
        if old and old != sha:
            raise RuntimeError("Historical migration changed; no reset.")
        if not old:
            sql(
                "begin;\n"
                + source
                + f"\ninsert into ezcare_e_setup.migrations values('{file.name}','{sha}'); commit;"
            )
    if protect_legacy:
        if (
            sql(
                "select exists (select 1 from pg_trigger where tgrelid = 'auth.users'::regclass "
                "and tgname = 'ezcare_protect_legacy_identity' and tgenabled = 'O');"
            ).strip()
            != b"t"
        ):
            raise RuntimeError("Identity protection is unavailable. Signup remains disabled.")
        env["GOTRUE_DISABLE_SIGNUP"] = "false"
        container(PROFILE.service("auth"), pins["auth"], env=env)
    operators = HOME / "operators.json"
    if not operators.exists():
        operators.write_text(
            json.dumps({"operator": secrets.token_hex(32), "verifier": secrets.token_hex(32)}),
            encoding="utf-8",
        )
    ops = json.loads(operators.read_text(encoding="utf-8"))
    sql(
        "do $$ begin if not exists(select 1 from pg_roles where rolname='ezcare_operator_phase_e') then create role ezcare_operator_phase_e login inherit nosuperuser nocreatedb nocreaterole noreplication nobypassrls; end if; if not exists(select 1 from pg_roles where rolname='ezcare_verifier_phase_e') then create role ezcare_verifier_phase_e login inherit nosuperuser nocreatedb nocreaterole noreplication nobypassrls; end if; end $$;"
        + f"alter role ezcare_operator_phase_e password '{ops['operator']}'; alter role ezcare_verifier_phase_e password '{ops['verifier']}'; grant ezcare_operator to ezcare_operator_phase_e; grant ezcare_proof_executor to ezcare_verifier_phase_e;"
    )
    public = {k: v for k, v in cfg["jwk"].items() if k != "d"}
    public["key_ops"] = ["verify"]
    container(
        PROFILE.service("rest"),
        pins["rest"],
        env={
            "PGRST_DB_URI": f"postgres://authenticator:{cfg['rest']}@{db_ip}:5432/postgres?sslmode=disable",
            "PGRST_DB_SCHEMAS": "app_api",
            "PGRST_DB_ANON_ROLE": "anon",
            "PGRST_JWT_SECRET": json.dumps({"keys": [public]}, separators=(",", ":")),
            "PGRST_DB_MAX_ROWS": "100",
            "PGRST_LOG_LEVEL": "crit",
        },
        ports=local_ports("127.0.0.1:55326:3000"),
    )
    if PROFILE.name == "clean" or password_mode:
        sql("notify pgrst, 'reload schema';")
    delivery = (
        "password sign-in, no email"
        if password_mode
        else (
            "isolated test inbox" if test else "SMTP configured" if live_mail else "email disabled"
        )
    )
    print(
        f"Local Auth/PostgreSQL ready for {PROFILE.name} ({delivery}). Existing volumes retained."
    )


if __name__ == "__main__":
    main()
