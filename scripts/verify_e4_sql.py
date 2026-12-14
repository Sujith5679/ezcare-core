"""Replay the 81 inherited synthetic SQL scenarios in two disposable databases.

Never install, migrate, write or run fixture SQL against B2 or E3.1 databases.
"""

import json
import time

from ezcare_core.knowledge import pilot_db
from ezcare_core.knowledge.documents import canonical
from ezcare_core.knowledge.evaluation.authorization import home
from ezcare_core.knowledge.pipeline import _write
from ezcare_core.knowledge.registry import PROJECT_ROOT, KnowledgeError


def sql(database, command):
    if database not in {"ezcare_e4_synthetic_e3", "ezcare_e4_synthetic_e31"}:
        raise KnowledgeError("Synthetic verification database is outside its exact namespace.")
    return pilot_db.docker(
        (*pilot_db.PSQL[:-1], database, "-f", "-"),
        (r"\set VERBOSITY sqlstate" + "\n" + command).encode(),
    )


def run():
    initial = json.loads(pilot_db.docker(("inspect", "--type", "container", pilot_db.CONTAINER)))[0]
    running = initial["State"]["Running"]
    if not running:
        pilot_db.docker(("start", pilot_db.CONTAINER))
    report = {}
    try:
        for attempt in range(60):
            try:
                pilot_db.verify_container()
                break
            except KnowledgeError:
                if attempt == 59:
                    raise
                time.sleep(0.25)
        for kind in ("e3", "e31"):
            database = "ezcare_e4_synthetic_" + kind
            prefix = "ezcare_e4_synthetic_" + kind + "_"
            if (
                pilot_db.sql(
                    f"select exists(select 1 from pg_database where datname='{database}');"
                ).strip()
                != b"f"
            ):
                raise KnowledgeError(
                    "Disposable verification namespace already exists; no reset permitted."
                )
            roles = [prefix + name for name in ("owner", "ingest", "read")]
            if (
                pilot_db.sql(
                    "select exists(select 1 from pg_roles where rolname in ('"
                    + "','".join(roles)
                    + "'));"
                ).strip()
                != b"f"
            ):
                raise KnowledgeError(
                    "Disposable role namespace already exists; no reuse permitted."
                )
            pilot_db.sql(f"create database {database} template template0;")
            try:
                sources = ["supabase/migrations/" + name for name in pilot_db.MIGRATIONS]
                sources += ["supabase/experiments/e3_selection.sql"]
                if kind == "e31":
                    sources += [
                        "supabase/experiments/e31_execution.sql",
                        "supabase/experiments/e31_budget_v1.sql",
                    ]

                def adapt(text, prefix=prefix):
                    return (
                        text.replace("knowledge_private", "selection_private")
                        .replace("ezcare_knowledge_", prefix)
                        .replace("ezcare_e31_", prefix)
                        .replace("ezcare_e3_", prefix)
                    )

                setup = (
                    "begin;create schema extensions;\n"
                    + "\n".join(
                        adapt((PROJECT_ROOT / name).read_text(encoding="utf-8")) for name in sources
                    )
                    + "\ncommit;"
                )
                sql(database, setup)
                tests = (
                    ["e3_selection.sql"]
                    if kind == "e3"
                    else ["e31_execution.sql", "e31_budget_v1.sql"]
                )
                for name in tests:
                    report[name] = json.loads(
                        sql(
                            database,
                            adapt(
                                (PROJECT_ROOT / "supabase/tests" / name).read_text(encoding="utf-8")
                            ),
                        )
                    )
                # Each inherited fixture performs its own complete rollback.
                remaining = sql(
                    database,
                    "begin read only;set local role " + prefix + "owner;"
                    "select jsonb_build_object('documents',(select count(*) from selection_private.document_versions),"
                    "'vectors',(select count(*) from selection_private.embeddings),"
                    "'active',(select count(*) from selection_private.active_indexes));rollback;",
                )
                if json.loads(remaining) != {"documents": 0, "vectors": 0, "active": 0}:
                    raise KnowledgeError("Synthetic SQL retained rows after rollback.")
            finally:
                # Only the exact database created by this invocation is removed.
                pilot_db.sql(f"drop database {database};")
                for role in roles:
                    pilot_db.sql(f"drop role if exists {role};")
    finally:
        if not running:
            pilot_db.docker(("stop", pilot_db.CONTAINER))
    _write(home(PROJECT_ROOT / "data") / "synthetic-sql.json", canonical(report))
    print(json.dumps(report))


if __name__ == "__main__":
    run()
