"""Owner-only local staff provisioning through the existing signed-proof contract.

Requires genuine email/TOTP Auth proof and separate SCRAM-authenticated operator
and verifier. No API route calls this tool; no patient profile can become staff.
"""

import argparse
import asyncio
import getpass
import json
import subprocess
import time
from uuid import UUID

from prepare_phase_e import DB, DOCKER, HOME

from ezcare_core.local_auth import LocalSupabase
from ezcare_core.local_transport import DockerLocalTransport
from ezcare_core.supabase import client_for_supabase


async def provision(token, role):
    if role not in {"doctor", "admin"}:
        raise ValueError("Unsupported role")
    cfg = json.loads((HOME / "credentials.json").read_text(encoding="utf-8"))
    ops = json.loads((HOME / "operators.json").read_text(encoding="utf-8"))
    public = {k: cfg["jwk"][k] for k in ("kid", "kty", "crv", "x", "y")}

    def execute(kind, statement):
        name = "ezcare_" + kind + "_phase_e"
        command = f"IFS= read -r PGPASSWORD; export PGPASSWORD; exec psql -XqwAt -h 127.0.0.1 -U {name} -d postgres -v ON_ERROR_STOP=1 -f -"
        result = subprocess.run(
            (*DOCKER, "exec", "-i", "--user", "postgres", DB, "sh", "-ec", command),
            input=(ops[kind] + "\n" + statement + "\n").encode(),
            capture_output=True,
            timeout=8,
        )
        if result.returncode:
            raise RuntimeError("Owner provisioning refused; no raw SQL diagnostics retained.")
        return result.stdout.strip().decode()

    if execute("operator", "select app_operator.operator_identity() is not null;") != "t":
        raise RuntimeError("Named operator authentication refused")
    from operate_local_database import verify_signature

    verify_signature(token, public)
    async with client_for_supabase(DockerLocalTransport()) as client:
        service = LocalSupabase(client, "http://127.0.0.1:55325", cfg["publishable"])
        caller = await service.verify_token(token)
        if caller.claims.aal != "aal2":
            raise ValueError("Actual TOTP proof required")
        user = await service._request("GET", "/auth/v1/user", caller=caller)
        if user.status_code != 200 or user.json().get("id") != caller.claims.sub:
            raise ValueError("Current Auth proof refused")
        totp = max(x.timestamp for x in caller.claims.amr if x.method == "totp")
        if not int(time.time()) - 900 < totp <= int(time.time()):
            raise ValueError("Recent TOTP proof required")
        target, session = UUID(caller.claims.sub), UUID(caller.claims.session_id)
        deadline = min(caller.claims.exp, int(time.time()) + 15)
        return execute(
            "verifier",
            f"select app_operator.provision_with_verified_proof('ezcare_operator_phase_e','{target}','{role}','{session}',{totp},{deadline});",
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("role", choices=("doctor", "admin"))
    args = p.parse_args()
    token = getpass.getpass("Current fictional identity's signed MFA proof (hidden): ")
    asyncio.run(provision(token, args.role))
    print(
        "Local role provisioned using the existing exact signed-proof checks. Sign in again and complete MFA. Doctor verification remains simulated and requires an administrator."
    )


if __name__ == "__main__":
    main()
