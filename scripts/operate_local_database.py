"""Run the available EzCare security operation as a named PostgreSQL operator."""

import argparse
import base64
import getpass
import json
import os
import re
import shutil
import subprocess
import time
import warnings
from collections.abc import Callable
from urllib.error import URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID

from prepare_local_supabase import project_config


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, url):
        return None


PROVISION_ROLES = {"bootstrap-admin": "admin", "provision-doctor": "doctor"}
OPERATOR_LOGIN = re.compile(r"ezcare_operator_[a-z][a-z0-9_]{0,32}")
VERIFIER_LOGIN = re.compile(r"ezcare_verifier_[a-z][a-z0-9_]{0,32}")


def secret_prompt(prompt: str) -> str:
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except (getpass.GetPassWarning, EOFError):
            raise SystemExit("Use an interactive terminal for credentials.") from None


def decode_segment(segment: str) -> dict:
    value = json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))
    if not isinstance(value, dict):
        raise ValueError("Expected a JWT object")
    return value


def verify_signature(token: str, public_jwk: dict) -> None:
    node = shutil.which("node.exe")
    if not node:
        raise ValueError("The installed Core Node.js runtime is required")
    env = {
        name: value
        for name, value in os.environ.items()
        if name.upper() not in {"NODE_OPTIONS", "NODE_PATH"}
    }
    result = subprocess.run(
        [
            node,
            "--eval",
            """
const { createPublicKey, verify } = require('node:crypto');
const { readFileSync } = require('node:fs');
const { token, jwk } = JSON.parse(readFileSync(0, 'utf8'));
const [header, claims, encodedSignature] = token.split('.');
const signature = Buffer.from(encodedSignature, 'base64url');
const key = createPublicKey({ key: jwk, format: 'jwk' });
process.exitCode = signature.length === 64 && verify(
  'sha256', Buffer.from(header + '.' + claims), { key, dsaEncoding: 'ieee-p1363' }, signature
) ? 0 : 1;
""",
        ],
        input=json.dumps(
            {
                "token": token,
                "jwk": {field: public_jwk[field] for field in ("kty", "crv", "x", "y")},
            }
        ),
        env=env,
        text=True,
        capture_output=True,
        timeout=5,
    )
    if result.returncode:
        raise ValueError("Invalid bearer signature")


def verified_session(
    config: dict, publishable_key: str, public_jwk: dict, target: UUID, token: str
):
    issuer = f"http://127.0.0.1:{config['api']['port']}/auth/v1"
    try:
        if len(token) > 8192 or not re.fullmatch(
            r"[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", token
        ):
            raise ValueError("Invalid bearer format")
        encoded_header, encoded_claims, _ = token.split(".")
        header = decode_segment(encoded_header)
        if (
            header.get("alg") != "ES256"
            or header.get("kid") != public_jwk.get("kid")
            or not isinstance(header.get("kid"), str)
            or not header["kid"]
            or set(header) - {"alg", "kid", "typ"}
            or public_jwk.get("kty") != "EC"
            or public_jwk.get("crv") != "P-256"
        ):
            raise ValueError("Expected the local asymmetric token format")
        verify_signature(token, public_jwk)

        # GoTrue verifies this exact bearer with the project's configured signing key.
        # No redirect, proxy, caller-supplied endpoint, or signing secret is used here.
        request = Request(
            f"{issuer}/user",
            headers={
                "apikey": publishable_key,
                "Authorization": f"Bearer {token}",
            },
        )
        with build_opener(ProxyHandler({}), NoRedirects()).open(request, timeout=5) as response:
            auth_id = json.load(response)["id"]
        claims = decode_segment(encoded_claims)
        now = int(time.time())
        expiry = claims["exp"]
        if (
            auth_id != str(target)
            or claims["sub"] != str(target)
            or claims["iss"] != issuer
            or claims["aud"] != "authenticated"
            or claims["role"] != "authenticated"
            or claims["is_anonymous"] is not False
            or claims["aal"] != "aal2"
            or type(expiry) is not int
            or expiry <= now
            or type(claims["iat"]) is not int
            or not 0 < claims["iat"] <= now
            or not isinstance(claims["amr"], list)
        ):
            raise ValueError("Wrong session")
        session = UUID(claims["session_id"])
        totp = max(
            method["timestamp"]
            for method in claims["amr"]
            if isinstance(method, dict)
            and method.get("method") == "totp"
            and type(method.get("timestamp")) is int
        )
        if not now - 900 < totp <= now:
            raise ValueError("Recent TOTP required")
        return session, totp, min(expiry, now + 15)
    except (
        URLError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        subprocess.SubprocessError,
    ):
        raise SystemExit("Current signed TOTP proof was refused.") from None


def owner_provision(
    config: dict,
    publishable_key: str,
    public_jwk: dict,
    action: str,
    target: UUID,
    token: str,
    operator: str,
    verifier: str,
    execute: Callable[[str, str], str],
) -> str:
    if (
        action not in PROVISION_ROLES
        or not OPERATOR_LOGIN.fullmatch(operator)
        or not VERIFIER_LOGIN.fullmatch(verifier)
    ):
        raise SystemExit("Invalid owner provisioning request.")
    verified_operator = execute(operator, "select app_operator.operator_identity() is not null;")
    if verified_operator != "t":
        raise SystemExit("Named operator authentication was refused.")
    session, totp, deadline = verified_session(config, publishable_key, public_jwk, target, token)
    return execute(
        verifier,
        (
            "select app_operator.provision_with_verified_proof("
            f"'{operator}', '{target}', '{PROVISION_ROLES[action]}', '{session}', {totp}, {deadline});"
        ),
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("bootstrap-admin", "provision-doctor", "start-recovery", "complete-recovery"),
    )
    parser.add_argument("identity", type=UUID)
    parser.add_argument("--login", required=True, help="Dedicated PostgreSQL operator login.")
    parser.add_argument("--verifier-login", help="Owner-only PostgreSQL verifier login.")
    parser.add_argument("--project", help="Optional marked disposable project ID.")
    args = parser.parse_args()
    if not OPERATOR_LOGIN.fullmatch(args.login):
        parser.error("Use a named login with the ezcare_operator_ prefix.")
    if args.action == "complete-recovery":
        parser.error(
            "Recovery completion is closed while replacement enrollment cannot be bound to the authorized session."
        )
    if args.action in PROVISION_ROLES and not VERIFIER_LOGIN.fullmatch(args.verifier_login or ""):
        parser.error("Provisioning requires an owner-only ezcare_verifier_ login.")

    workdir, config = project_config(args.project)
    psql = shutil.which("psql.exe")
    if not psql:
        raise SystemExit("Install a supported PostgreSQL client and put psql.exe on PATH.")
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PG")}
    env.update(PGCONNECT_TIMEOUT="5", PGOPTIONS="-c statement_timeout=8000")

    def execute(login: str, statement: str) -> str:
        password = passwords[login]
        if not password:
            raise SystemExit("An authenticated PostgreSQL login is required.")
        try:
            result = subprocess.run(
                [
                    psql,
                    "-XqAtw",
                    "-h",
                    "127.0.0.1",
                    "-p",
                    str(config["db"]["port"]),
                    "-U",
                    login,
                    "-d",
                    "postgres",
                    "-v",
                    "ON_ERROR_STOP=1",
                ],
                env={**env, "PGPASSWORD": password},
                input=statement,
                text=True,
                capture_output=True,
                timeout=12,
                check=True,
            )
        except (subprocess.SubprocessError, OSError):
            raise SystemExit("The database refused the requested operator operation.") from None
        return result.stdout.strip()

    passwords = {args.login: secret_prompt("Named operator password (input hidden): ")}
    if args.action == "start-recovery":
        print(execute(args.login, f"select app_operator.start_recovery('{args.identity}'::uuid);"))
        return
    keys = (workdir / "supabase" / ".env").read_text(encoding="ascii").splitlines()
    publishable_key = next(
        (
            line.split("=", 1)[1]
            for line in keys
            if line.startswith("EZCARE_LOCAL_PUBLISHABLE_KEY=")
        ),
        "",
    )
    if not publishable_key.startswith("sb_publishable_"):
        raise SystemExit("Expected the local project publishable key.")
    try:
        registered = json.loads(
            (workdir / "supabase" / "signing_keys.json").read_text(encoding="utf-8")
        )
        if len(registered) != 1:
            raise ValueError("Expected one pinned local signing key")
        public_jwk = {field: registered[0][field] for field in ("kid", "kty", "crv", "x", "y")}
    except (OSError, KeyError, TypeError, ValueError):
        raise SystemExit("The pinned local Auth public key is unavailable.") from None
    passwords[args.verifier_login] = secret_prompt("Owner-only verifier password (input hidden): ")
    token = secret_prompt("Target's current signed Auth bearer (input hidden): ")
    print(
        owner_provision(
            config,
            publishable_key,
            public_jwk,
            args.action,
            args.identity,
            token,
            args.login,
            args.verifier_login,
            execute,
        )
    )


if __name__ == "__main__":
    main()
