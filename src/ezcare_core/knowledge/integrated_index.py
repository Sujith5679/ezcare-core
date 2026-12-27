"""Bounded resumable indexing of already acquired, explicitly cleared evidence text."""

import json
import re
import shutil
import sqlite3
import time
from collections import Counter
from contextlib import closing

from filelock import FileLock

from .answers.grounding import SOURCE_CONTROL, TREATMENT
from .benchmark_corpus import INDIVIDUAL_NARRATIVE, _suspicious
from .documents import canonical, digest
from .integrated_policy import HOME, PIN, policy
from .product_index import DATA, readonly, write_atomic
from .registry import PROJECT_ROOT
from .selection.execution_manifest import file_hash

# General-reference excerpts preserve complete paragraphs and their qualifiers.
# Tables, methods, personal narratives and treatment instructions are held.
SECTION = re.compile(r"^(?:abstract\b|background\b|introduction\b|overview\b|definition\b)", re.I)
HOLD = re.compile(
    r"\b(?:patient presented|case report|patient was|clinical trial registration|retracted|\d\s?(?:mg|mcg|iu)/|inoculat\w*|viral engineering)\b",
    re.I,
)
LICENSES = {
    "cc_by_4_0": "https://creativecommons.org/licenses/by/4.0/",
    "cc0_1_0": "https://creativecommons.org/publicdomain/zero/1.0/",
}
RELEASE = "education-archive-v1"
PRETRAINING = PROJECT_ROOT / "local-data/pretraining-education"
ABSTRACT_METHODS = re.compile(
    r"^(?:methods?|materials and methods|results?|conclusions?|findings)\b[.:]", re.I
)


def paragraphs(record, section, layout):
    part = record["sections"][section]
    if layout == "jats-abstract-lines":
        if record["source_id"] != "pubmed_central" or part["heading"] != "Abstract":
            return []
        # The JATS normalizer emits one line per original abstract child.
        # Do not apply this interpretation to body text, lists or tables.
        return part["text"].split("\n")
    return re.split(r"\n\s*\n", part["text"])


def usable_paragraph(text):
    return (
        110 <= len(text) <= 1250
        and " | " not in text
        and not any(
            pattern.search(text)
            for pattern in (HOLD, TREATMENT, SOURCE_CONTROL, INDIVIDUAL_NARRATIVE)
        )
        and not _suspicious(text)
    )


def read_generation(home, pointer, authorization):
    value = json.loads((home / pointer).read_bytes())
    generation = value["generation"]
    if value["authorization"] != authorization or not re.fullmatch(r"[a-f0-9]{64}", generation):
        raise ValueError("Integrated reference pointer is invalid.")
    folder = home / generation
    result = json.loads((folder / "result.json").read_bytes())
    path = folder / "education.sqlite3"
    if (
        result["generation"] != generation
        or result["authorization"] != authorization
        or file_hash(path) != result["sha256"]
    ):
        raise ValueError("Integrated evidence fingerprint changed.")
    return path, result


def eligible(record, scope):
    return (
        record["source_review"] == "scope_and_rights_checked"
        and record["processing_status"] == "normalized"
        and record["retraction_status"] in {"not_flagged_by_access_service", "unknown"}
        and all(
            record[field] in {"unknown", "none", "not_flagged_by_access_service"}
            for field in ("correction_status", "expression_of_concern_status")
        )
        and record["license_id"] in scope["licenses"]
        and record["license_url"].strip().rstrip("/") == LICENSES[record["license_id"]].rstrip("/")
        and record["language"] == "en"
        and record["source_url"].startswith("https://")
        and record["published_on"]
        and record["published_on"] >= scope["min_publication_date"]
        and record["publication_type"] in scope["publication_types"]
        and not _suspicious(record["title"])
    )


def choose(scope, *, exclude=None, expiry=None):
    db = PROJECT_ROOT / scope["registry"]
    molds = ",".join("?" for _ in scope["publication_types"])
    terms = ",".join("?" for _ in scope["licenses"])
    with readonly(db) as source:
        matches = list(
            source.execute(
                f"""
            SELECT record_path, hash FROM (
                SELECT v.record_path, v.hash, i.id,
                    row_number() OVER (PARTITION BY v.publication_type, i.domain ORDER BY v.published DESC, i.id) AS priority
                FROM versions v JOIN items i ON i.id=v.item AND i.current_hash=v.hash
                WHERE i.status='normalized' AND v.license IN ({terms})
                    AND v.publication_type IN ({molds}) AND v.published>=?
            ) ORDER BY priority, id LIMIT ?
            """,
                (
                    *scope["licenses"],
                    *scope["publication_types"],
                    scope["min_publication_date"],
                    scope["max_records_inspected"],
                ),
            )
        )
    known_documents, seen = exclude or (set(), set())
    documents, chosen = set(), []
    dispositions = Counter()
    for relative, version in matches:
        if expiry is not None and time.time() >= expiry:
            raise TimeoutError("The staging lease elapsed during source selection.")
        dispositions["inspected"] += 1
        path = (DATA / relative).resolve()
        if (
            not path.is_relative_to(DATA.resolve())
            or not path.is_file()
            or path.stat().st_size > 2_000_000
        ):
            dispositions["missing_or_oversize"] += 1
            continue
        raw = path.read_bytes()
        record = json.loads(raw)
        if record["document_id"] in known_documents:
            dispositions["already_indexed"] += 1
            continue
        if not eligible(record, scope) or record["document_id"] in documents:
            dispositions["held_record"] += 1
            continue
        passages = 0
        for section, part in enumerate(record["sections"]):
            if not SECTION.search(part["heading"] or ""):
                continue
            layouts = ["paragraphs"]
            if scope.get("repair_jats_abstracts"):
                layouts.append("jats-abstract-lines")
            for layout, ordinal, paragraph in (
                (candidate_layout, offset, candidate)
                for candidate_layout in layouts
                for offset, candidate in enumerate(paragraphs(record, section, candidate_layout))
            ):
                body = " ".join(paragraph.split())
                if not usable_paragraph(body) or (
                    layout == "jats-abstract-lines" and ABSTRACT_METHODS.search(body)
                ):
                    continue
                body_hash = digest(body.encode())
                if body_hash in seen:
                    continue
                item = {
                    field: record[field]
                    for field in (
                        "document_id",
                        "title",
                        "publisher",
                        "license_id",
                        "license_url",
                        "source_url",
                        "attribution",
                        "jurisdiction",
                        "publication_type",
                        "published_on",
                        "revised_on",
                    )
                }
                item.update(
                    id=digest(
                        canonical([record["document_id"], version, section, ordinal, body_hash])
                    ),
                    version=version,
                    section=f"{part['heading']} · passage {ordinal + 1}"[:120],
                    path=relative,
                    file_sha256=digest(raw),
                    span_sha256=body_hash,
                    text=body,
                )
                if scope.get("repair_jats_abstracts"):
                    item["locator"] = [section, ordinal, layout]
                seen.add(body_hash)
                documents.add(record["document_id"])
                chosen.append(item)
                passages += 1
                if passages >= 4 or len(chosen) >= scope["max_passages"]:
                    break
            if passages >= 4 or len(chosen) >= scope["max_passages"]:
                break
        dispositions["eligible_record" if passages else "no_eligible_paragraph"] += 1
        if len(documents) >= scope["max_documents"] or len(chosen) >= scope["max_passages"]:
            break
    return chosen, dict(dispositions)


def prepare(authorization, *, activate):
    return _prepare(
        authorization, activate=activate, pin=PIN, home=HOME, scope=policy()["knowledge"]
    )


def prepare_completion(authorization, *, activate):
    pin = "b9e0c13b0d6308f219580e920912a3a9d41509a3c8e2f009ffd7fc21763603d4"
    spec = json.loads((PROJECT_ROOT / "docs/application-knowledge-002.json").read_bytes())
    if authorization != pin or digest(canonical(spec)) != pin or activate:
        raise PermissionError("The approved expansion scope is for local staging only.")
    scope = spec["knowledge"]
    path = HOME / scope["excluded_generation"] / "education.sqlite3"
    if file_hash(path) != scope["excluded_sha256"]:
        raise PermissionError("The previous generation changed. No passages were processed.")
    with readonly(path) as db:
        excluded = (
            {row[0] for row in db.execute("SELECT DISTINCT document FROM passages")},
            {
                row[0]
                for row in db.execute("SELECT json_extract(record, '$.span_sha256') FROM passages")
            },
        )
    return _prepare(
        authorization,
        activate=False,
        pin=pin,
        home=PROJECT_ROOT / "local-data/application-knowledge-002",
        scope=scope,
        exclude=excluded,
    )


def stage_pretraining(authorization):
    pin = "0d13442bebc68ed3303de9d015eea56b9850e826520d74bbccae770ea20b3863"
    spec = json.loads((PROJECT_ROOT / "docs/pretraining-education-001.json").read_bytes())
    if authorization != pin or digest(canonical(spec)) != pin:
        raise PermissionError("The exact approved pre-training staging scope is required.")
    path, existing = active()
    if (existing["generation"], existing["sha256"]) != (
        spec["excluded_generation"],
        spec["excluded_sha256"],
    ):
        raise PermissionError("The active educational generation changed.")
    with readonly(path) as db:
        excluded = (
            {row[0] for row in db.execute("SELECT DISTINCT document FROM passages")},
            {
                row[0]
                for row in db.execute("SELECT json_extract(record, '$.span_sha256') FROM passages")
            },
        )
    return _prepare(
        authorization,
        activate=False,
        pin=pin,
        home=PROJECT_ROOT / "local-data/pretraining-education-001",
        scope=spec["knowledge"],
        exclude=excluded,
    )


def _prepare(authorization, *, activate, pin, home, scope, exclude=None):
    from .benchmark_dense import DenseEncoder

    if authorization != pin:
        raise PermissionError("The exact authorized integrated index scope is required.")
    home.mkdir(parents=True, exist_ok=True)
    with FileLock(home / "build.lock", timeout=0):
        expiry = None
        if exclude:
            lease_path = home / "lease.json"
            if not lease_path.is_file():
                write_atomic(
                    lease_path,
                    {"authorization": pin, "expires": time.time() + scope["max_seconds"]},
                )
            lease = json.loads(lease_path.read_bytes())
            if lease["authorization"] != pin:
                raise PermissionError("The existing staging lease is for another scope.")
            expiry = lease["expires"]
        plan_path = home / "build-plan.json"
        if shutil.disk_usage(home).free < scope["max_output_bytes"] * 2:
            raise OSError("Insufficient disk space for the education index.")
        if not plan_path.is_file():
            passages, dispositions = choose(scope, exclude=exclude, expiry=expiry)
            if not passages:
                raise ValueError("No acquired paragraphs passed the local eligibility check.")
            write_atomic(
                plan_path,
                {
                    "authorization": pin,
                    "version": RELEASE,
                    "records": passages,
                    "dispositions": dispositions,
                },
            )
        plan = json.loads(plan_path.read_bytes())
        passages = plan["records"]
        if (plan["authorization"], plan["version"]) != (pin, RELEASE) or not 0 < len(
            passages
        ) <= scope["max_passages"]:
            raise ValueError("Invalid integrated index build plan.")
        encoder = DenseEncoder(DATA, scope["model"], 4)
        identifier = digest(canonical([pin, file_hash(plan_path), encoder.identity]))
        folder = home / identifier
        folder.mkdir(exist_ok=True)
        db_path = folder / "education.sqlite3"
        receipt = folder / "result.json"
        if receipt.is_file():
            result = json.loads(receipt.read_bytes())
            if result["sha256"] != file_hash(db_path):
                raise ValueError("The completed education index has changed.")
        else:
            start = time.monotonic()
            checked = set()
            try:
                with closing(sqlite3.connect(db_path)) as db:
                    db.executescript("""
                        CREATE TABLE IF NOT EXISTS passages(id TEXT PRIMARY KEY, document TEXT NOT NULL, record TEXT NOT NULL, vector BLOB NOT NULL CHECK(length(vector)=1536));
                        CREATE VIRTUAL TABLE IF NOT EXISTS fts USING fts5(id UNINDEXED, title, body);
                        CREATE TABLE IF NOT EXISTS issued(id TEXT PRIMARY KEY);
                    """)
                    done = {key for (key,) in db.execute("SELECT id FROM passages")}
                    issued = {key for (key,) in db.execute("SELECT id FROM issued")}
                    pending = [
                        item for item in passages if item["id"] not in (done if exclude else issued)
                    ]
                    for offset in range(0, len(pending), 8):
                        if (
                            time.monotonic() - start >= scope["max_seconds"]
                            or (expiry is not None and time.time() >= expiry)
                            or db_path.stat().st_size > scope["max_output_bytes"]
                        ):
                            raise TimeoutError(
                                "Build limit reached. Previously committed passages are preserved."
                            )
                        batch = pending[offset : offset + 8]
                        for item in batch:
                            if item["path"] not in checked:
                                source = (DATA / item["path"]).resolve()
                                if (
                                    not source.is_relative_to(DATA.resolve())
                                    or file_hash(source) != item["file_sha256"]
                                ):
                                    raise ValueError(
                                        "A selected source file changed before embedding."
                                    )
                                checked.add(item["path"])
                        pairs = [(item["text"], "") for item in batch]
                        lengths = encoder.lengths(pairs, "passage")
                        batch = [
                            item
                            for item, tokens in zip(batch, lengths, strict=True)
                            if tokens <= 384
                        ]
                        if not batch:
                            continue
                        with db:
                            db.executemany(
                                "INSERT OR IGNORE INTO issued VALUES (?)",
                                [(item["id"],) for item in batch],
                            )
                        vectors = encoder.encode([(item["text"], "") for item in batch], "passage")
                        if (
                            vectors.shape != (len(batch), 384)
                            or not encoder.np.isfinite(vectors).all()
                        ):
                            raise ValueError("Invalid local BGE batch.")
                        with db:
                            db.executemany(
                                "INSERT INTO passages VALUES (?,?,?,?)",
                                [
                                    (
                                        item["id"],
                                        item["document_id"],
                                        json.dumps(item),
                                        vector.astype("<f4").tobytes(),
                                    )
                                    for item, vector in zip(batch, vectors, strict=True)
                                ],
                            )
                            db.executemany(
                                "INSERT INTO fts VALUES (?,?,?)",
                                [(item["id"], item["title"], item["text"]) for item in batch],
                            )
                        done.update(item["id"] for item in batch)
                        if offset % 80 == 0 or offset + 8 >= len(pending):
                            print(
                                f"Committed {len(done)}/{len(passages)} approved evidence passages",
                                flush=True,
                            )
                    counts = db.execute(
                        "SELECT count(*), count(DISTINCT document) FROM passages"
                    ).fetchone()
                    groups = dict(
                        db.execute(
                            "SELECT json_extract(record, '$.publication_type'), count(DISTINCT document) FROM passages GROUP BY 1"
                        )
                    )
                    if (
                        db.execute("PRAGMA quick_check").fetchone() != ("ok",)
                        or db.execute("SELECT count(*) FROM fts").fetchone()[0] != counts[0]
                        or not counts[0]
                    ):
                        raise ValueError("Education index integrity check failed.")
            finally:
                encoder.release()
            result = {
                "authorization": pin,
                "generation": identifier,
                "sha256": file_hash(db_path),
                "bytes": db_path.stat().st_size,
                "passages": counts[0],
                "documents": counts[1],
                "vectors": counts[0],
                "publication_types": groups,
                "selection": plan["dispositions"],
                "uncommitted_reserved": len(issued - done),
                "seconds": round(time.monotonic() - start, 3),
            }
            write_atomic(receipt, result)
        if activate:
            write_atomic(
                home / "reference-active.json", {"authorization": pin, "generation": identifier}
            )
            write_atomic(
                home / "local-activation.json",
                {"authorization": pin, "local_educational_reference": True},
            )
        return result


def active():
    pointer = "reference-active.json"
    if (PRETRAINING / pointer).is_file():
        from .pretraining_activation import activation_policy

        return read_generation(PRETRAINING, pointer, activation_policy()[0])
    return read_generation(HOME, pointer, PIN)
