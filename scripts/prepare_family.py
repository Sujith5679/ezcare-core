"""Add V0.6.3 to isolated synthetic storage, retaining every earlier artifact."""

import hashlib

from prepare_appointments import main as prepare_appointments
from prepare_clinical_memory import run
from prepare_recovery import main as prepare_recovery

from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, ROOT


def main():
    prepare_recovery()
    prepare_appointments()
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
    # Keep the new schema receipt stable across Windows/Git newline conversion.
    source = (
        (ROOT / "supabase/development/family_v063.sql").read_text(encoding="utf-8").encode("utf-8")
    )
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('family_private.schema_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table family_private.schema_receipt(sha text); insert into family_private.schema_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from family_private.schema_receipt")).strip().decode() != sha:
        raise RuntimeError("Family schema changed; records retained, no reset.")
    print("Isolated synthetic family/caregiver storage ready; no external notifications.")


if __name__ == "__main__":
    main()
