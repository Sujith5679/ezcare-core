"""Create/start only the labelled socket-only synthetic memory database. No pulls/reset.

Run from Core: .venv/Scripts/python.exe scripts/prepare_clinical_memory.py
Persistent isolated volume is retained. Existing Auth/knowledge stacks are untouched.
"""

import hashlib
import json
import subprocess
import time

from ezcare_core.clinical_memory.postgres import (
    CONTAINER,
    DATABASE,
    DOCKER,
    LABEL,
    ROOT,
    verify_container,
)
from ezcare_core.local_environment import environment


def run(args, data=None):
    result = subprocess.run((*DOCKER, *args), input=data, capture_output=True, timeout=30)
    if result.returncode:
        raise RuntimeError("Isolated memory setup failed; raw database output was suppressed.")
    return result.stdout


def main():
    restart_clean = environment().name == "clean"
    existing = subprocess.run(
        (*DOCKER, "inspect", "--type", "container", CONTAINER), capture_output=True, timeout=10
    )
    if not existing.returncode:
        verify_container()
        old = json.loads(existing.stdout)[0]
        # Repair only this labelled, stopped development container. Retain its
        # named volume and every record; the previous boot command reset mode 0700.
        if "install -d -o postgres" in " ".join(old["Config"]["Cmd"]):
            if old["State"]["Running"]:
                raise RuntimeError(
                    "Stop the isolated memory container before updating its boot command."
                )
            run(("rm", CONTAINER))
            existing = subprocess.CompletedProcess([], 1)
    if existing.returncode:
        image = json.loads((ROOT / "supabase/images.lock.json").read_text())["db"]
        startup = """
set -eu
install -d -m 0700 -o postgres -g postgres /var/lib/postgresql/data/memory
install -d -m 0755 -o postgres -g postgres /var/run/postgresql
if [ ! -s /var/lib/postgresql/data/memory/PG_VERSION ]; then
 su postgres -s /bin/sh -c '/nix/var/nix/profiles/default/bin/initdb -D /var/lib/postgresql/data/memory --auth-local=peer --auth-host=scram-sha-256 --no-instructions' >/dev/null
fi
exec su postgres -s /bin/sh -c "/nix/var/nix/profiles/default/bin/postgres -D /var/lib/postgresql/data/memory -c listen_addresses='' -c log_statement=none -c log_min_error_statement=panic -c log_min_messages=fatal -c log_connections=off -c log_disconnections=off -c log_parameter_max_length=0 -c log_parameter_max_length_on_error=0 -c shared_preload_libraries=''"
"""
        run(
            (
                "run",
                "--pull=never",
                "-d",
                "--name",
                CONTAINER,
                "--network",
                "none",
                *(("--restart", "unless-stopped") if restart_clean else ()),
                "--label",
                "org.ezcare.scope=" + LABEL,
                "--mount",
                f"type=volume,source={CONTAINER},target=/var/lib/postgresql/data",
                "--tmpfs",
                "/var/run/postgresql",
                "--entrypoint",
                "/bin/sh",
                image,
                "-c",
                startup,
            )
        )
    else:
        verify_container()
        if restart_clean and old["HostConfig"]["RestartPolicy"]["Name"] != "unless-stopped":
            run(("update", "--restart", "unless-stopped", CONTAINER))
        run(("start", CONTAINER))
    verify_container()
    psql = (
        "exec",
        "-i",
        "--user",
        "postgres",
        CONTAINER,
        "psql",
        "-XqwAt",
        "-v",
        "ON_ERROR_STOP=1",
        "-U",
        "postgres",
    )
    for attempt in range(40):
        try:
            run((*psql, "-d", "postgres", "-c", "select 1"))
            break
        except RuntimeError:
            if attempt == 39:
                raise
            time.sleep(0.25)
    exists = run(
        (
            *psql,
            "-d",
            "postgres",
            "-c",
            f"select count(*) from pg_database where datname='{DATABASE}'",
        )
    ).strip()
    source = (ROOT / "supabase/development/clinical_memory_v032.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if exists == b"0":
        run((*psql, "-d", "postgres", "-c", f"create database {DATABASE}"))
        install = (
            source
            + f"\ncreate table memory_private.schema_receipt(sha text); insert into memory_private.schema_receipt values('{sha}');".encode()
        )
        run((*psql, "-d", DATABASE, "-1", "-f", "-"), install)
    recorded = (
        run((*psql, "-d", DATABASE, "-c", "select sha from memory_private.schema_receipt"))
        .strip()
        .decode()
    )
    if recorded != sha:
        raise RuntimeError("Memory schema differs; do not reset or overwrite persistent data.")
    patch = (ROOT / "supabase/development/clinical_memory_v032_lifecycle.sql").read_bytes()
    patch_sha = hashlib.sha256(patch).hexdigest()
    installed = run(
        (
            *psql,
            "-d",
            DATABASE,
            "-c",
            "select to_regclass('memory_private.lifecycle_receipt') is not null",
        )
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-d", DATABASE, "-1", "-f", "-"),
            patch
            + f"\ncreate table memory_private.lifecycle_receipt(sha text); insert into memory_private.lifecycle_receipt values('{patch_sha}');".encode(),
        )
    if (
        run((*psql, "-d", DATABASE, "-c", "select sha from memory_private.lifecycle_receipt"))
        .strip()
        .decode()
        != patch_sha
    ):
        raise RuntimeError("Memory lifecycle migration differs; persistent data was retained.")
    print(
        "Isolated synthetic PostgreSQL memory ready; no TCP listener, no downloads, volume retained."
    )


if __name__ == "__main__":
    main()
