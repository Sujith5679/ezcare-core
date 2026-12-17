"""Add V0.6.2 only to the existing isolated synthetic database; no reset/download."""

import hashlib

from prepare_clinical_memory import run
from prepare_monitoring import main as prepare_monitoring

from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, ROOT


def main():
    prepare_monitoring()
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
    source = (ROOT / "supabase/development/recovery_v062.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('monitoring_private.recovery_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table monitoring_private.recovery_receipt(sha text); insert into monitoring_private.recovery_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from monitoring_private.recovery_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Recovery schema differs; records retained, no reset.")
    print("Isolated synthetic recovery/alerts ready; no external execution or notifications.")


if __name__ == "__main__":
    main()
