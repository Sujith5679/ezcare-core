"""Install isolated V0.4 care schemas, preserving existing database/artifacts."""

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
    source = (ROOT / "supabase/development/care_v041.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('care_private.schema_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table care_private.schema_receipt(sha text); insert into care_private.schema_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from care_private.schema_receipt")).strip().decode() != sha:
        raise RuntimeError("Care schema changed; do not reset or overwrite existing data.")
    print("Isolated synthetic onboarding/assignment schema ready; existing records retained.")
    source = (ROOT / "supabase/development/care_v042.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('care_private.review_schema_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table care_private.review_schema_receipt(sha text); insert into care_private.review_schema_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from care_private.review_schema_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Review schema changed; existing records retained, no reset performed.")
    print("Isolated fictional review/consultation schema ready.")
    source = (ROOT / "supabase/development/care_v043.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    installed = run(
        (*psql, "-c", "select to_regclass('care_private.delivery_schema_receipt') is not null")
    ).strip()
    if installed == b"f":
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table care_private.delivery_schema_receipt(sha text); insert into care_private.delivery_schema_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from care_private.delivery_schema_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError(
            "Delivery schema changed; existing records retained, no reset performed."
        )
    print("Isolated simulated delivery ready; actual clinical execution remains disabled.")


if __name__ == "__main__":
    main()
