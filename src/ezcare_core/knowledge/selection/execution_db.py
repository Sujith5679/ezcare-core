"""Separate E3.1 experiment, using the existing pinned socket-only PostgreSQL."""

import base64
import json
import time

from .. import pilot_db
from ..documents import canonical, digest
from ..registry import PROJECT_ROOT, KnowledgeError

DATABASE = "ezcare_e3_experiment"


def sql(command, *, atomic=False, timeout=None):
    return pilot_db.docker(
        (*pilot_db.PSQL[:-1], DATABASE, *(("-1",) if atomic else ()), "-f", "-"),
        (r"\set VERBOSITY sqlstate" + "\n" + command).encode(),
        timeout=180 if timeout is None else timeout,
    )


def initialize():
    pilot_db.verify_container()
    if (
        pilot_db.sql(
            "select exists(select 1 from pg_database where datname='ezcare_e3_experiment');"
        ).strip()
        != b"t"
    ):
        pilot_db.sql("create database ezcare_e3_experiment template template0;")
    names = [("supabase/migrations/" + n) for n in pilot_db.MIGRATIONS] + [
        "supabase/experiments/e3_selection.sql",
        "supabase/experiments/e31_execution.sql",
    ]
    sources = {n: (PROJECT_ROOT / n).read_text(encoding="utf-8") for n in names}
    receipt = {n: digest(text.encode()) for n, text in sources.items()}
    if sql("select to_regclass('selection_private.e3_installation') is not null;").strip() == b"t":
        if (
            json.loads(
                sql(
                    "set role ezcare_e31_owner;select receipt from selection_private.e3_installation;"
                )
            )
            != receipt
        ):
            raise KnowledgeError(
                "Experimental database implementation receipt changed; no automatic migration or activation."
            )
        return receipt
    adapted = []
    for text in sources.values():
        adapted.append(
            text.replace("knowledge_private", "selection_private")
            .replace("ezcare_knowledge_", "ezcare_e31_")
            .replace("ezcare_e3_", "ezcare_e31_")
        )
    value = base64.b64encode(canonical(receipt)).decode()
    sql(
        "create schema extensions;\n"
        + "\n".join(adapted)
        + f"\nset local role ezcare_e31_owner;insert into selection_private.e3_installation values(convert_from(decode('{value}','base64'),'UTF8')::jsonb);reset role;",
        atomic=True,
    )
    return receipt


def call(operation, payloads, *, owner=False, deadline=None):
    if operation not in {"hybrid", "control", "stage", "approve_execution"} or (
        operation == "approve_execution" and not owner
    ):
        raise KnowledgeError("Unsupported execution database operation.")
    role = (
        "ezcare_e31_owner"
        if owner
        else ("ezcare_e31_read" if operation == "hybrid" else "ezcare_e31_ingest")
    )
    remaining = None if deadline is None else deadline - time.time()
    if remaining is not None and remaining <= 0:
        raise KnowledgeError("Database execution deadline exhausted.")
    statement_ms = 60000 if remaining is None else max(1, min(60000, int(remaining * 1000)))
    script = []
    for payload in payloads:
        encoded = base64.b64encode(canonical(payload)).decode()
        script.extend(
            (
                "begin;",
                f"set local role {role};",
                f"set local statement_timeout={statement_ms};",
                f"select selection_private.{operation}(convert_from(decode($1,'base64'),'UTF8')::jsonb)",
                "\\bind " + encoded,
                "\\g",
                "commit;",
            )
        )
    return [
        json.loads(row) for row in sql("\n".join(script) + "\n", timeout=remaining).splitlines()
    ]


def fixture():
    receipt = initialize()
    return {
        "database": DATABASE,
        "receipt_sha256": digest(canonical(receipt)),
        "synthetic_sql": json.loads(
            sql((PROJECT_ROOT / "supabase/tests/e31_execution.sql").read_text(encoding="utf-8"))
        ),
        "real_medical_embeddings": 0,
        "medical_activation": False,
    }
