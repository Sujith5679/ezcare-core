"""Read-only fingerprint/checkpoint audit. No retrieval queries or index mutations."""

import argparse
import json
import sqlite3
import struct
import time
from pathlib import Path

from ezcare_core.knowledge import pilot_db
from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation.history import E31, original
from ezcare_core.knowledge.pipeline import _write
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.selection import execution_db as db


def run(label):
    root = Path("data").resolve()
    home = root / "corpus/evaluation-e4"
    initial = json.loads(pilot_db.docker(("inspect", "--type", "container", pilot_db.CONTAINER)))[0]
    was_running = initial["State"]["Running"]
    if not was_running:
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
        manifest = original(root)
        b2 = json.loads(
            pilot_db.sql((root / "corpus/selection-e31/amend-b2-query.sql").read_text())
        )
        baseline = json.loads((root / "corpus/selection-e31/b2-before.json").read_bytes())
        if b2 != baseline:
            raise ValueError("B2 fingerprints differ from the preserved baseline.")
        fields = [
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
        ]
        fingerprint = (
            "select jsonb_build_object("
            + ",".join(
                f"'{name}',(select jsonb_build_object('count',count(*),'sha256',encode(sha256(convert_to(coalesce(string_agg(payload,'' order by payload),''),'UTF8')),'hex')) from (select row_to_json(t)::text payload from selection_private.{name} t) s)"
                for name in fields
            )
            + ");"
        )
        state = json.loads(
            db.sql("begin read only;set local role ezcare_e31_owner;" + fingerprint + "rollback;")
        )
        rows = json.loads(
            db.sql("""begin read only;set local role ezcare_e31_owner;
          select jsonb_agg(jsonb_build_object('child',e.child,'input_sha',e.input_sha,
            'identity',b.identity_sha,'binary_sha',b.binary_sha,
            'binary',encode(substring(extensions.vector_send(e.value) from 5),'hex'),
            'valid_text',t.vector_sha=encode(sha256(convert_to(e.value::text,'UTF8')),'hex')) order by e.child)
          from selection_private.embeddings e
          join selection_private.e31_binary_vectors b on (b.config,b.child)=(e.config,e.child)
          join selection_private.e3_vector_checksums t on (t.config,t.child)=(e.config,e.child);
          rollback;""")
        )
        path = root / "corpus/selection-e31" / ("run-" + E31) / "vectors.sqlite3"
        with sqlite3.connect(path.as_uri() + "?mode=ro", uri=True) as checkpoint:
            checkpoint.row_factory = sqlite3.Row
            checkpoint.execute("pragma query_only=on")
            # Preserve schema-independent inspection of the existing checkpoint.
            names = [
                r[0]
                for r in checkpoint.execute("select name from sqlite_master where type='table'")
            ]
            vectors = {}
            for table in names:
                columns = {r[1] for r in checkpoint.execute(f'pragma table_info("{table}")')}
                if {"input_sha", "sha", "identity", "child", "data"}.issubset(columns):
                    for row in checkpoint.execute(f'select * from "{table}"'):
                        vectors[row["child"]] = dict(row) | {"binary_sha": row["sha"]}
            if len(rows) != 595 or len(vectors) != 595:
                raise ValueError("Incomplete experiment/checkpoint vector set.")
            for row in rows:
                saved = vectors[row["child"]]
                if not row["valid_text"] or any(
                    row[key] != saved[key] for key in ("input_sha", "binary_sha", "identity")
                ):
                    raise ValueError("Database/checkpoint identity mismatch.")
                binary = bytes.fromhex(row["binary"])
                if (
                    binary != saved["data"]
                    or digest(binary) != row["binary_sha"]
                    or len(struct.unpack(">384f", binary)) != 384
                ):
                    raise ValueError("Database vector bytes changed.")
        # Read source/context counts and unchanged deadlines as metadata only.
        if state["embeddings"]["count"] != len(manifest["children"]):
            raise ValueError("Experiment vector count changed.")
        report = {
            "label": label,
            "database": db.DATABASE,
            "b2": b2,
            "e31": state,
            "b2_matches_historical": True,
            "database_checkpoint_vectors_verified": len(rows),
            "checkpoint_sha256": digest(path.read_bytes()),
            "transaction_mode": "read_only",
            "medical_queries_executed": 0,
            "container_initially_running": was_running,
        }
        _write(home / ("database-" + label + ".json"), canonical(report))
        other = home / "database-before.json"
        if label == "after" and other.exists():
            previous = json.loads(other.read_bytes())
            if any(previous[key] != report[key] for key in ("b2", "e31", "checkpoint_sha256")):
                raise ValueError("Before/after fingerprints differ.")
        print(json.dumps({key: value for key, value in report.items() if key != "e31"}))
    finally:
        if not was_running:
            pilot_db.docker(("stop", pilot_db.CONTAINER))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("label", choices=("before", "after"))
    run(parser.parse_args().label)
