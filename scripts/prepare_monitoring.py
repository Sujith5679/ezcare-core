"""Add isolated V0.6.1 scheduling, preserving all previous schema receipts/records."""

import hashlib

from prepare_care import main as prepare_care
from prepare_clinical_memory import run

from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, ROOT


def main():
    prepare_care()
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
        "-d",
        DATABASE,
    )
    source = (ROOT / "supabase/development/monitoring_v061.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('monitoring_private.schema_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table monitoring_private.schema_receipt(sha text); insert into monitoring_private.schema_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from monitoring_private.schema_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Monitoring schema differs; existing data retained, no reset.")
    patch = (ROOT / "supabase/development/monitoring_v061_lifecycle.sql").read_bytes()
    patch_sha = hashlib.sha256(patch).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('monitoring_private.lifecycle_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            patch
            + f"\ncreate table monitoring_private.lifecycle_receipt(sha text); insert into monitoring_private.lifecycle_receipt values('{patch_sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from monitoring_private.lifecycle_receipt")).strip().decode()
        != patch_sha
    ):
        raise RuntimeError("Monitoring lifecycle differs; records retained.")
    patch = (ROOT / "supabase/development/monitoring_v061_expiry.sql").read_bytes()
    patch_sha = hashlib.sha256(patch).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('monitoring_private.expiry_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            patch
            + f"\ncreate table monitoring_private.expiry_receipt(sha text); insert into monitoring_private.expiry_receipt values('{patch_sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from monitoring_private.expiry_receipt")).strip().decode()
        != patch_sha
    ):
        raise RuntimeError("Monitoring expiry differs; records retained.")
    print("Isolated synthetic follow-ups ready; no downloads, external notifications or reset.")


if __name__ == "__main__":
    main()
