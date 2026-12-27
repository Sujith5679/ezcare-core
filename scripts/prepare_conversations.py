"""Apply the additive consented history schema to existing isolated storage."""

import hashlib

from prepare_clinical_memory import run
from prepare_family import main as family

from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, ROOT
from ezcare_core.local_environment import environment


def main():
    family()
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
    if environment().name == "test":
        for filename, ledger in (
            ("care_notes.sql", "note_schema_receipt"),
            ("care_notes_actor.sql", "note_actor_receipt"),
            ("care_reconfirm.sql", "reconfirm_schema_receipt"),
            ("care_message_delivery.sql", "message_delivery_schema_receipt"),
        ):
            case_source = (ROOT / "supabase/development" / filename).read_bytes()
            case_sha = hashlib.sha256(case_source).hexdigest()
            exists = run(
                (*psql, "-c", f"select to_regclass('care_private.{ledger}') is not null")
            ).strip()
            if exists == b"f":
                run(
                    (*psql, "-1", "-f", "-"),
                    case_source
                    + (
                        f"\ncreate table care_private.{ledger}(sha text); insert into care_private.{ledger} values('{case_sha}');"
                    ).encode(),
                )
            if (
                run((*psql, "-c", f"select sha from care_private.{ledger}")).strip().decode()
                != case_sha
            ):
                raise RuntimeError("Case migration changed; retained records were not reset.")
    source = (
        (ROOT / "supabase/development/conversations_e.sql").read_text(encoding="utf-8").encode()
    )
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('history_private.schema_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table history_private.schema_receipt(sha text); insert into history_private.schema_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from history_private.schema_receipt")).strip().decode() != sha:
        raise RuntimeError("History migration changed; retained records were not reset.")
    print(
        "Consented synthetic conversation storage ready; original clinical capabilities unchanged."
    )
    source = (
        (ROOT / "supabase/development/patient_memory_e.sql").read_text(encoding="utf-8").encode()
    )
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('memory_private.phase_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table memory_private.phase_e_receipt(sha text); insert into memory_private.phase_e_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from memory_private.phase_e_receipt")).strip().decode() != sha:
        raise RuntimeError("Patient memory schema changed; retained records were not reset.")
    print("Patient memory scopes ready; no clinical delivery permission.")
    source = (ROOT / "supabase/development/appointments_e.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('appointment_private.phase_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table appointment_private.phase_e_receipt(sha text); insert into appointment_private.phase_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from appointment_private.phase_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError(
            "Appointment resumption schema changed; retained records were not reset."
        )
    print("Explicit same-profile appointment resumption ready.")
    source = (ROOT / "supabase/development/care_sources_e.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('source_private.phase_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table source_private.phase_e_receipt(sha text); insert into source_private.phase_e_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from source_private.phase_e_receipt")).strip().decode() != sha:
        raise RuntimeError("Retained source schema changed; records were not reset.")
    print("Explicit retained synthetic intake packets ready.")
    source = (ROOT / "supabase/development/care_sources_e_lifecycle.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('source_private.lifecycle_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table source_private.lifecycle_e_receipt(sha text); insert into source_private.lifecycle_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from source_private.lifecycle_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Retained source lifecycle changed; records were not reset.")
    source = (ROOT / "supabase/development/monitoring_history_e.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('monitoring_private.history_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table monitoring_private.history_e_receipt(sha text); insert into monitoring_private.history_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from monitoring_private.history_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Monitoring history schema changed; records were not reset.")
    source = (ROOT / "supabase/development/care_sources_e_offer.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('source_private.offer_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table source_private.offer_e_receipt(sha text); insert into source_private.offer_e_receipt values('{sha}');".encode(),
        )
    if run((*psql, "-c", "select sha from source_private.offer_e_receipt")).strip().decode() != sha:
        raise RuntimeError("Retained offer schema changed; records were not reset.")
    source = (ROOT / "supabase/development/care_sources_e_expiry.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('source_private.expiry_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table source_private.expiry_e_receipt(sha text); insert into source_private.expiry_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from source_private.expiry_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Retained expiry schema changed; records were not reset.")
    source = (ROOT / "supabase/development/care_sources_e_bounds.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('source_private.bounds_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table source_private.bounds_e_receipt(sha text); insert into source_private.bounds_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from source_private.bounds_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Retained source bounds changed; records were not reset.")
    source = (ROOT / "supabase/development/conversations_e_merge.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('history_private.merge_e_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table history_private.merge_e_receipt(sha text); insert into history_private.merge_e_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from history_private.merge_e_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Saved history merge changed; records were not reset.")
    source = (ROOT / "supabase/development/conversations_f.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('history_private.phase_f_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table history_private.phase_f_receipt(sha text); insert into history_private.phase_f_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from history_private.phase_f_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("History autosave schema changed; records were not reset.")
    source = (ROOT / "supabase/development/conversations_f_family.sql").read_bytes()
    sha = hashlib.sha256(source).hexdigest()
    if (
        run(
            (*psql, "-c", "select to_regclass('history_private.parent_f_receipt') is not null")
        ).strip()
        == b"f"
    ):
        run(
            (*psql, "-1", "-f", "-"),
            source
            + f"\ncreate table history_private.parent_f_receipt(sha text); insert into history_private.parent_f_receipt values('{sha}');".encode(),
        )
    if (
        run((*psql, "-c", "select sha from history_private.parent_f_receipt")).strip().decode()
        != sha
    ):
        raise RuntimeError("Parent archive consent schema changed; records were not reset.")


if __name__ == "__main__":
    main()
