"""Verify and activate the existing staged educational vectors without re-embedding."""

import json
import math
import sqlite3
import struct
from collections import Counter
from contextlib import closing

from filelock import FileLock

from .documents import canonical, digest
from .integrated_index import DATA, HOME, PIN, PRETRAINING, eligible, read_generation
from .integrated_policy import authorized_local
from .integrated_reference import source_section
from .product_index import readonly, write_atomic
from .registry import PROJECT_ROOT
from .selection.execution_manifest import file_hash

STAGE_PIN = "b9e0c13b0d6308f219580e920912a3a9d41509a3c8e2f009ffd7fc21763603d4"
STAGE_GENERATION = "b4ef30284b4de28058fabab38bc335d78fd4d74dece31edb93cc57157f8ba389"
STAGE_HASH = "625e8efce0657c6dcc1e225929bca37af4e37f86d95c5a558df23ee3abd1eaba"
STAGE_COUNTS = (2033, 1798)
APPROVAL = {
    "revision": "66f3ea0ea72c23e6e1d90978cfffd35d0027179b",
    "owner_scope": "Verify and activate 2033 staged vectors for local educational retrieval",
    "staged_generation": STAGE_GENERATION,
    "staged_sha256": STAGE_HASH,
    "provider_sharing": False,
    "training": False,
}
SCHEMA = """
    CREATE TABLE passages(id TEXT PRIMARY KEY, document TEXT NOT NULL,
        record TEXT NOT NULL, vector BLOB NOT NULL CHECK(length(vector)=1536));
    CREATE INDEX passages_document ON passages(document);
    CREATE VIRTUAL TABLE fts USING fts5(id UNINDEXED, title, body);
"""


def activation_policy():
    scope = json.loads((PROJECT_ROOT / "docs/application-knowledge-002.json").read_bytes())
    if digest(canonical(scope)) != STAGE_PIN:
        raise PermissionError("The staged generation's source policy changed.")
    return digest(canonical(APPROVAL)), scope["knowledge"]


def copy_generation(path, output, registry, scope=None):
    stats = Counter()
    seen_documents, seen_spans = set(), set()
    with readonly(path) as source:
        if source.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise ValueError("The source index failed its integrity check.")
        fts = {key: (title, body) for key, title, body in source.execute("SELECT * FROM fts")}
        if source.execute("SELECT count(*) FROM fts").fetchone()[0] != len(fts):
            raise ValueError("The source FTS index contains duplicate identifiers.")
        for key, document, raw, vector in source.execute("SELECT * FROM passages ORDER BY id"):
            row = json.loads(raw)
            span = row["span_sha256"]
            if (
                (key, document) != (row["id"], row["document_id"])
                or fts.pop(key, None) != (row["title"], row["text"])
                or digest(row["text"].encode()) != span
                or span in seen_spans
                or len(vector) != 1536
                or not math.isclose(math.hypot(*struct.unpack("<384f", vector)), 1, rel_tol=0.01)
            ):
                stats["invalid_passage"] += 1
                continue
            if scope is not None:
                retained = registry.execute(
                    """SELECT 1 FROM versions v JOIN items i ON i.id=v.item
                       WHERE v.hash=? AND v.record_path=? AND i.current_hash=v.hash
                         AND i.status='normalized' AND v.license=?""",
                    (row["version"], row["path"], row["license_id"]),
                ).fetchone()
                if not retained or not source_section(row):
                    stats["stale_or_untraceable"] += 1
                    continue
                original = json.loads((DATA / row["path"]).read_bytes())
                if not eligible(original, scope) or any(
                    row[field] != original[field]
                    for field in (
                        "document_id",
                        "title",
                        "source_url",
                        "license_id",
                        "license_url",
                        "attribution",
                        "publisher",
                        "publication_type",
                        "published_on",
                        "revised_on",
                    )
                ):
                    stats["rights_or_provenance_held"] += 1
                    continue
            output.execute("INSERT INTO passages VALUES (?,?,?,?)", (key, document, raw, vector))
            output.execute("INSERT INTO fts VALUES (?,?,?)", (key, row["title"], row["text"]))
            seen_documents.add(document)
            seen_spans.add(span)
            stats["vectors"] += 1
    if fts:
        stats["unmatched_fts"] = len(fts)
    stats["documents"] = len(seen_documents)
    return dict(stats), seen_spans


def activate_staged():
    from .integrated_policy import policy

    authorization, scope = activation_policy()
    if not authorized_local() or scope["model"] != policy()["knowledge"]["model"]:
        raise PermissionError("Local educational retrieval and a compatible encoder are required.")
    prior, prior_receipt = read_generation(HOME, "reference-active.json", PIN)
    stage_folder = PROJECT_ROOT / "local-data/application-knowledge-002" / STAGE_GENERATION
    stage = stage_folder / "education.sqlite3"
    receipt = json.loads((stage_folder / "result.json").read_bytes())
    if (
        receipt["authorization"] != STAGE_PIN
        or receipt["generation"] != STAGE_GENERATION
        or receipt["sha256"] != STAGE_HASH
        or (receipt["vectors"], receipt["documents"]) != STAGE_COUNTS
        or file_hash(stage) != STAGE_HASH
    ):
        raise ValueError("The approved staging fingerprint or counts changed.")
    generation = digest(canonical([authorization, STAGE_HASH, prior_receipt["sha256"]]))
    folder = PRETRAINING / generation
    folder.mkdir(parents=True, exist_ok=True)
    pointer = {"authorization": authorization, "generation": generation}
    target = folder / "education.sqlite3"
    result_path = folder / "result.json"
    with FileLock(PRETRAINING / "activation.lock", timeout=0):
        if result_path.is_file() and target.is_file():
            result = json.loads(result_path.read_bytes())
            if result["sha256"] != file_hash(target) or any(
                result[field] != value for field, value in pointer.items()
            ):
                raise ValueError("Existing activation artifact changed.")
        else:
            temporary = target.with_suffix(".building")
            with (
                closing(sqlite3.connect(temporary)) as output,
                readonly(PROJECT_ROOT / scope["registry"]) as registry,
            ):
                output.executescript(
                    "DROP TABLE IF EXISTS fts; DROP TABLE IF EXISTS passages;" + SCHEMA
                )
                with output:
                    prior_stats, prior_spans = copy_generation(prior, output, registry)
                    staged_stats, staged_spans = copy_generation(stage, output, registry, scope)
                    if (
                        prior_stats
                        != {
                            "vectors": prior_receipt["vectors"],
                            "documents": prior_receipt["documents"],
                        }
                        or staged_stats
                        != {"vectors": STAGE_COUNTS[0], "documents": STAGE_COUNTS[1]}
                        or prior_spans & staged_spans
                        or output.execute("PRAGMA quick_check").fetchone() != ("ok",)
                    ):
                        raise ValueError(
                            f"Activation held. Prior {prior_stats}, staged {staged_stats}."
                        )
                    counts = output.execute(
                        "SELECT count(*), count(DISTINCT document) FROM passages"
                    ).fetchone()
            temporary.replace(target)
            result = {
                **pointer,
                "scope": APPROVAL,
                "sha256": file_hash(target),
                "passages": counts[0],
                "vectors": counts[0],
                "documents": counts[1],
                "previous": prior_stats,
                "staged": staged_stats,
            }
            write_atomic(result_path, result)
        write_atomic(PRETRAINING / "reference-active.json", pointer)
    return result


if __name__ == "__main__":
    print(json.dumps(activate_staged()))
