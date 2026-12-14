"""Read-only checks of the existing database; never initialize or mutate it."""

import json
import time
import zipfile
from contextlib import contextmanager

from .. import pilot_db
from ..documents import digest
from ..registry import KnowledgeError
from ..selection import execution_db as db
from .history import original

TABLES = (
    "document_versions",
    "sections",
    "parents",
    "children",
    "embeddings",
    "e3_bindings",
    "e31_contexts",
    "e31_manifests",
    "e31_approvals",
    "e31_indexes",
    "e31_binary_vectors",
    "e3_vector_checksums",
    "active_indexes",
    "authority",
)


@contextmanager
def running_database():
    initial = json.loads(pilot_db.docker(("inspect", "--type", "container", pilot_db.CONTAINER)))[0]
    running = initial["State"]["Running"]
    if not running:
        pilot_db.docker(("start", pilot_db.CONTAINER))
    try:
        for attempt in range(60):
            try:
                pilot_db.verify_container()
                break
            except KnowledgeError:
                if attempt == 59:
                    raise
                time.sleep(0.25)
        yield
    finally:
        if not running:
            pilot_db.docker(("stop", pilot_db.CONTAINER))


def inspect_database(root):
    pilot_db.verify_container()
    old = original(root)
    reference = json.loads((root / "evaluation/e4/e31-reference.json").read_bytes())
    names = ["supabase/migrations/" + n for n in pilot_db.MIGRATIONS] + [
        "supabase/experiments/e3_selection.sql",
        "supabase/experiments/e31_execution.sql",
        "supabase/experiments/e31_budget_v1.sql",
    ]
    with zipfile.ZipFile(root / reference["archive_path"]) as archive:
        installation = {
            name: digest(archive.read(name).decode().replace("\r\n", "\n").encode())
            for name in names
        }
    actual = json.loads(
        db.sql(
            "begin read only;set local role ezcare_e31_owner;"
            "select receipt from selection_private.e3_installation;rollback;"
        )
    )
    if actual != installation:
        raise KnowledgeError("Installed database receipt differs from the completed experiment.")
    fingerprint = (
        "select jsonb_build_object("
        + ",".join(
            f"'{name}',(select jsonb_build_object('count',count(*),'sha256',encode(sha256(convert_to(coalesce(string_agg(payload,'' order by payload),''),'UTF8')),'hex')) from (select row_to_json(t)::text payload from selection_private.{name} t) s)"
            for name in TABLES
        )
        + ");"
    )
    state = json.loads(
        db.sql("begin read only;set local role ezcare_e31_owner;" + fingerprint + "rollback;")
    )
    baseline = json.loads((root / "corpus/evaluation-e4/database-before.json").read_bytes())
    if state != baseline["e31"]:
        raise KnowledgeError("The completed index/vector/binding/approval fingerprints changed.")
    checkpoint = (
        root
        / "corpus/selection-e31"
        / ("run-" + reference["executable_sha256"])
        / "vectors.sqlite3"
    )
    if digest(checkpoint.read_bytes()) != baseline["checkpoint_sha256"]:
        raise KnowledgeError("Historical passage checkpoint changed.")
    b2 = json.loads(pilot_db.sql((root / "corpus/selection-e31/amend-b2-query.sql").read_text()))
    if b2 != baseline["b2"] or state["embeddings"]["count"] != len(old["children"]):
        raise KnowledgeError("B2 or the completed experimental cohort changed.")
    catalog = db.sql(
        "begin read only;select coalesce(string_agg(pg_get_functiondef(p.oid),'' order by p.oid),'') "
        "from pg_proc p join pg_namespace n on n.oid=p.pronamespace where n.nspname='selection_private';rollback;"
    )
    return {
        "tables": state,
        "installation": installation,
        "functions_sha256": digest(catalog),
        "checkpoint_sha256": baseline["checkpoint_sha256"],
        "b2": b2,
    }


def verify_database(root, manifest):
    actual = inspect_database(root)
    if actual != manifest["database_proof"]:
        raise KnowledgeError("Database code, isolation or immutable index proof changed.")
    return {
        "read_only": True,
        "vectors": actual["tables"]["embeddings"]["count"],
        "tables": len(TABLES),
        "functions_sha256": actual["functions_sha256"],
    }
