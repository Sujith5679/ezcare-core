"""Create or inspect one unseeded local application environment using cached images."""

import argparse
import json
import os
from pathlib import Path


def census():
    from prepare_clinical_memory import run
    from prepare_phase_e import sql

    from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, verify_container

    verify_container()
    auth = json.loads(
        sql(
            "select jsonb_build_object('auth_users',(select count(*) from auth.users),'accounts',(select count(*) from app_private.accounts),'patient_profiles',(select count(*) from app_private.patient_profiles));"
        )
    )
    tables = {
        "conversations": "history_private.conversations",
        "medical_facts": "memory_private.facts",
        "record_sets": "memory_private.profiles",
        "family_profiles": "family_private.profiles",
        "family_records": "family_private.records",
        "notifications": "family_private.notifications",
        "doctor_profiles": "care_private.doctors",
        "case_assignments": "care_private.cases",
        "draft_revisions": "care_private.review_revisions",
        "report_source_packets": "source_private.packets",
        "appointments": "appointment_private.appointments",
        "followup_plans": "monitoring_private.plans",
        "checkins": "monitoring_private.observations",
    }
    counts = ",".join(f"'{name}',(select count(*) from {table})" for name, table in tables.items())
    clinical = json.loads(
        run(
            (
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
                "-c",
                f"select jsonb_build_object({counts});",
            )
        )
    )
    return auth | clinical


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--environment", choices=("clean", "test"), default="clean")
    parser.add_argument("--census-only", action="store_true")
    args = parser.parse_args()
    os.environ["EZCARE_LOCAL_ENVIRONMENT"] = args.environment
    from ezcare_core.local_environment import environment

    profile = environment()
    if not args.census_only:
        from prepare_conversations import main as clinical_schema
        from prepare_phase_e import main as auth_schema

        auth_schema()
        clinical_schema()
    counts = census()
    result = {
        "environment": profile.name,
        "rows": counts,
        "empty": all(count == 0 for count in counts.values()),
    }
    assert profile.home.is_relative_to(Path(__file__).resolve().parents[1] / "local-data")
    (profile.home / "last-census.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
