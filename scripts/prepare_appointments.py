"""Add only V0.5.2 tables to the existing isolated synthetic database. No pulls/reset."""

import hashlib

from prepare_clinical_memory import main as prepare_memory
from prepare_clinical_memory import run

from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, ROOT


def main():
    prepare_memory()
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
    source = (ROOT / "supabase/development/appointments_v052.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('appointment_private.schema_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table appointment_private.schema_receipt(sha text); insert into appointment_private.schema_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from appointment_private.schema_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Appointment schema changed; persistent data retained, no reset.")
    patch = (ROOT / "supabase/development/appointments_v052_conflicts.sql").read_bytes()
    patch_sha = hashlib.sha256(patch).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('appointment_private.conflicts_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            patch
            + f"\ncreate table appointment_private.conflicts_receipt(sha text); insert into appointment_private.conflicts_receipt values('{patch_sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from appointment_private.conflicts_receipt")).strip().decode()
        != patch_sha
    ):
        raise RuntimeError("Appointment conflict migration changed; existing records retained.")
    print("Isolated synthetic appointments ready; no external actions, downloads or reset.")


if __name__ == "__main__":
    main()
