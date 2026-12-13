"""Reuse the B2 migrations/transport in one separate, synthetic-only E3 database."""

import base64
import json

from .. import pilot_db
from ..documents import canonical, digest
from ..registry import PROJECT_ROOT, KnowledgeError

DATABASE = "ezcare_e3_fixture"
SCHEMA = "selection_private"
OVERLAY = PROJECT_ROOT / "supabase/experiments/e3_selection.sql"


def sql(command, *, atomic=False):
    args = (*pilot_db.PSQL[:-1], DATABASE, *(("-1",) if atomic else ()), "-f", "-")
    return pilot_db.docker(args, (r"\set VERBOSITY sqlstate" + "\n" + command).encode())


def initialize():
    pilot_db.verify_container()
    exists = pilot_db.sql(
        "select exists(select 1 from pg_database where datname='ezcare_e3_fixture');\n"
    )
    if exists.strip() != b"t":
        pilot_db.sql("create database ezcare_e3_fixture template template0;\n")
    sources = {
        name: (PROJECT_ROOT / "supabase/migrations" / name).read_text(encoding="utf-8")
        for name in pilot_db.MIGRATIONS
    }
    transformed = {
        name: source.replace("knowledge_private", SCHEMA).replace("ezcare_knowledge_", "ezcare_e3_")
        for name, source in sources.items()
    }
    overlay = OVERLAY.read_text(encoding="utf-8")
    receipt = {
        "source_migrations": {name: digest(text.encode()) for name, text in sources.items()},
        "adapted_migrations": {name: digest(text.encode()) for name, text in transformed.items()},
        "overlay": digest(overlay.encode()),
        "database": DATABASE,
        "adaptation": "schema and NOLOGIN role names only; original B2 files unchanged",
    }
    exists = sql("select to_regclass('selection_private.e3_installation') is not null;\n")
    if exists.strip() == b"t":
        deployed = json.loads(
            sql(
                "set role ezcare_e3_owner; select receipt from selection_private.e3_installation;\n"
            )
        )
        if deployed != receipt:
            raise KnowledgeError(
                "E3 experimental migration receipts changed; owner review is required."
            )
        return receipt
    script = "create schema extensions;\n" + "\n".join(transformed.values()) + "\n" + overlay
    body = base64.b64encode(canonical(receipt)).decode()
    script += f"\nset local role ezcare_e3_owner; insert into selection_private.e3_installation values (convert_from(decode('{body}','base64'),'UTF8')::jsonb); reset role;\n"
    sql(script, atomic=True)
    return receipt


def call(operation, payloads):
    if operation not in {"hybrid", "control", "stage"}:
        raise KnowledgeError("Unknown experimental index operation.")
    role = "ezcare_e3_read" if operation == "hybrid" else "ezcare_e3_ingest"
    script = []
    for payload in payloads:
        value = base64.b64encode(canonical(payload)).decode()
        script.extend(
            (
                "begin;",
                f"set local role {role};",
                "set local statement_timeout=60000;",
                f"select selection_private.{operation}(convert_from(decode($1,'base64'),'UTF8')::jsonb)",
                "\\bind " + value,
                "\\g",
                "commit;",
            )
        )
    return [json.loads(line) for line in sql("\n".join(script) + "\n").splitlines()]


def fixture():
    receipt = initialize()
    source = (PROJECT_ROOT / "supabase/tests/e3_selection.sql").read_text(encoding="utf-8")
    result = sql(source)
    return {
        "database": DATABASE,
        "migration_receipt_sha256": digest(canonical(receipt)),
        "synthetic_sql": json.loads(result),
        "new_medical_vectors": 0,
        "active_b2_changes": 0,
    }
