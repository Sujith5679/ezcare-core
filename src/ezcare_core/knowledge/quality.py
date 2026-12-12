"""Versioned local audit index for the immutable acquisition corpus."""

import json
import sqlite3
import sys
import time
import zlib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from itertools import batched
from pathlib import Path

from filelock import FileLock
from pypdf.errors import PyPdfError

from .acquisition import GENETICS, genetics_records
from .corpus import ARTIFACT_LIMIT
from .documents import canonical, digest
from .medlineplus import archive_topics, eligible_language, record_key
from .pipeline import MAX_PROCESSED, Pipeline, _bounded, _write
from .quality_formats import source_analysis
from .quality_rules import _line_clean, assess, signatures
from .registry import APPROVED_ID, KnowledgeError, load_registry, safe_path
from .terminology import normalized_terms, validate_terminology_artifact

VERSION = "a4.1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS findings (
  document_id TEXT NOT NULL, source TEXT NOT NULL, source_version TEXT NOT NULL,
  normalized_path TEXT NOT NULL, normalized_hash TEXT NOT NULL, raw_path TEXT NOT NULL,
  raw_hash TEXT NOT NULL, line INTEGER NOT NULL, pipeline TEXT NOT NULL,
  eligibility TEXT NOT NULL, visual TEXT NOT NULL, changed INTEGER NOT NULL,
  payload BLOB NOT NULL, payload_hash TEXT NOT NULL,
  PRIMARY KEY(document_id,source_version,pipeline)
);
CREATE TABLE IF NOT EXISTS active (
  document_id TEXT PRIMARY KEY, source_version TEXT NOT NULL, pipeline TEXT NOT NULL,
  FOREIGN KEY(document_id,source_version,pipeline) REFERENCES findings
);
CREATE TABLE IF NOT EXISTS signatures (
  kind TEXT NOT NULL, value TEXT NOT NULL, document_id TEXT NOT NULL,
  PRIMARY KEY(kind,value,document_id), FOREIGN KEY(document_id) REFERENCES active ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS signature_document ON signatures(document_id);
CREATE TABLE IF NOT EXISTS sketches (
  document_id TEXT PRIMARY KEY, minima TEXT NOT NULL,
  FOREIGN KEY(document_id) REFERENCES active ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS corpus_snapshot (name TEXT PRIMARY KEY,value TEXT NOT NULL);
"""
SOURCE_QUERY = """
SELECT i.source||':'||i.key AS document_id, i.source, v.hash AS source_version,
       v.record_path AS normalized_path, p.hash AS normalized_hash,
       v.raw_path AS raw_path, a.hash AS raw_hash, 1 AS line
FROM items i JOIN versions v ON v.item=i.id AND v.hash=i.current_hash
JOIN artifacts a ON a.path=v.raw_path JOIN artifacts p ON p.path=v.record_path
WHERE i.status='normalized' AND (? IS NULL OR i.source=?)
UNION ALL
SELECT c.document_id, i.source, c.version||':'||p.hash, c.record_path, p.hash, c.raw_path, a.hash, 1
FROM book_chapters c JOIN items i ON i.id=c.item AND i.current_hash=c.version
JOIN artifacts a ON a.path=c.raw_path JOIN artifacts p ON p.path=c.record_path
WHERE i.status='normalized' AND (? IS NULL OR i.source=?)
ORDER BY 2,1
"""


def _file(root, relative, expected, limit=ARTIFACT_LIMIT):
    data = _bounded(safe_path(root, *relative.split("/")), limit)
    if digest(data) != expected:
        raise KnowledgeError("A canonical acquisition artifact differs from its pinned hash.")
    return data


def _legacy(root, enabled):
    pipeline = Pipeline(root, load_registry())
    source = pipeline.registry.source(APPROVED_ID)
    manifests = pipeline._processed(source, pipeline._downloads(source))
    if not manifests:
        return {}, {}, ""
    current = manifests[-1]
    entry = current.acquisition
    if not enabled:
        return {}, {}, entry.version
    directory = source.directory
    raw_path = f"datasets/{directory}/raw/{entry.sha256}.zip"
    relative = f"datasets/{directory}/processed/{entry.version}.jsonl"
    topics = {
        topic.get("id"): topic
        for topic in archive_topics(pipeline._raw(source, entry), entry.publisher_date)
        if eligible_language(topic)
    }
    data = _file(root, relative, current.document_sha256, MAX_PROCESSED)
    docs = {}
    for line, raw in enumerate(data.splitlines(), 1):
        doc = json.loads(raw)
        reference = {
            "document_id": doc["document_id"],
            "source": APPROVED_ID,
            "source_version": entry.version + ":" + digest(raw),
            "normalized_path": relative,
            "normalized_hash": current.document_sha256,
            "raw_path": raw_path,
            "raw_hash": entry.sha256,
            "line": line,
        }
        if current.documents.get(doc["document_id"]) != doc["content_sha256"]:
            raise KnowledgeError("The Health Topics record disagrees with its manifest.")
        docs[doc["document_id"]] = (reference, doc)
    return docs, topics, entry.version


@contextmanager
def _source(root):
    path = safe_path(root, "registry", "corpus.sqlite3")
    if not path.is_file():
        raise KnowledgeError("The acquisition journal is required for A4.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute("PRAGMA query_only=ON")
        source.execute("BEGIN")
        yield source


@contextmanager
def _index(root):
    home = safe_path(root, "corpus")
    for name in (
        "cleaned",
        "manifests",
        "review_required",
        "quality_reports",
        "duplicate_reports",
        "terminology",
    ):
        safe_path(home, name).mkdir(parents=True, exist_ok=True)
    with FileLock(safe_path(home, "manifests", "quality.lock"), timeout=0):
        with closing(sqlite3.connect(safe_path(home, "manifests", "quality.sqlite3"))) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript(SCHEMA)
            yield db


def _get_record(root, ref, legacy):
    if ref["source"] == APPROVED_ID:
        return legacy[ref["document_id"]][1]
    return json.loads(_file(root, ref["normalized_path"], ref["normalized_hash"]))


def _shared_genetics(root, source):
    rows = source.execute(
        """
        SELECT v.raw_path AS path,a.hash FROM versions v JOIN items i ON i.id=v.item
        JOIN artifacts a ON a.path=v.raw_path
        WHERE i.source=? AND i.status='normalized' AND i.current_hash=v.hash
        GROUP BY 1,2 HAVING count(*)>1
    """,
        (GENETICS,),
    )
    return {
        row["path"]: {
            c.key: node for c, node, _ in genetics_records(_file(root, row["path"], row["hash"]))
        }
        for row in rows
    }


def _inspect(root, ref, legacy, topics, genetics):
    doc = _get_record(root, ref, legacy)
    if doc["document_id"] != ref["document_id"]:
        raise KnowledgeError("A normalized artifact disagrees with the journal identity.")
    suffix = Path(ref["raw_path"]).suffix
    topic = topics.get(doc.get("source_metadata", {}).get("upstream_id"))
    if ref["source"] == APPROVED_ID:
        if topic is None or record_key(topic)[1] != doc["source_record_sha256"]:
            raise KnowledgeError(
                "The Health Topics original is missing from the verified snapshot."
            )
        original = b""
        genetics_node = None
    else:
        bulk = genetics.get(ref["raw_path"])
        genetics_node = bulk.get(ref["document_id"].split(":", 1)[1]) if bulk is not None else None
        if bulk is not None and genetics_node is None:
            raise KnowledgeError("A Genetics record is missing from the verified source release.")
        original = b"" if bulk is not None else _file(root, ref["raw_path"], ref["raw_hash"])
    try:
        analysis = source_analysis(doc, original, suffix, topic, genetics_node)
    except (
        KnowledgeError,
        UnicodeError,
        ValueError,
        RecursionError,
        KeyError,
        TypeError,
        PyPdfError,
    ):
        analysis = {"format": suffix.lstrip("."), "parse_error": "source_structure_unavailable"}
    result = assess(doc, analysis)
    exact, sketch, bands = signatures(doc, result)
    doc_meta = doc.get("source_metadata", {})
    result.update(
        reference=dict(ref),
        pipeline_version=VERSION,
        parent_document_id=doc_meta.get("parent_document_id"),
        document_kind="chapter"
        if doc_meta.get("parent_document_id")
        else doc_meta.get("record_kind", "publication"),
        source_publisher=doc["publisher"],
        source_url=doc["source_url"],
        medical_domains=doc.get("medical_domains", []),
        edition=doc_meta.get("edition"),
    )
    return result, [*exact, *bands], sketch


def _store(db, result, keys, sketch):
    ref = result["reference"]
    identity = ref["document_id"]
    payload = canonical(result)
    db.execute(
        """
        INSERT OR IGNORE INTO findings VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """,
        (
            identity,
            ref["source"],
            ref["source_version"],
            ref["normalized_path"],
            ref["normalized_hash"],
            ref["raw_path"],
            ref["raw_hash"],
            ref["line"],
            VERSION,
            result["eligibility"],
            result["visual_classification"],
            bool(result["metadata_transformations"] or result["section_transformations"]),
            zlib.compress(payload, level=3),
            digest(payload),
        ),
    )
    db.execute("DELETE FROM active WHERE document_id=?", (identity,))
    db.execute("INSERT INTO active VALUES (?,?,?)", (identity, ref["source_version"], VERSION))
    db.executemany(
        "INSERT INTO signatures VALUES (?,?,?)", [(kind, value, identity) for kind, value in keys]
    )
    if sketch:
        db.execute("INSERT INTO sketches VALUES (?,?)", (identity, json.dumps(sketch)))


def _payload(row):
    data = zlib.decompress(row["payload"])
    if digest(data) != row["payload_hash"]:
        raise KnowledgeError("A quality finding failed its stored checksum.")
    return json.loads(data)


def _findings(db):
    return db.execute("""
        SELECT f.* FROM active a JOIN findings f USING(document_id,source_version,pipeline)
        ORDER BY f.document_id
    """)


def _pending(refs, db, selected_document):
    for ref in refs:
        if selected_document and ref["document_id"] != selected_document:
            continue
        if not db.execute(
            "SELECT 1 FROM active WHERE document_id=? AND source_version=? AND pipeline=?",
            (ref["document_id"], ref["source_version"], VERSION),
        ).fetchone():
            yield ref


def run_batch(
    root, db, source, *, selected_source=None, selected_document=None, batch=64, limit=0, workers=4
):
    should_legacy = selected_source in {None, APPROVED_ID} and (
        not selected_document or selected_document.startswith(APPROVED_ID + ":")
    )
    started = time.monotonic()
    legacy, topics, _ = _legacy(root, should_legacy)
    if should_legacy and selected_document and selected_document.startswith(APPROVED_ID + ":"):
        if selected_document not in legacy:
            raise KnowledgeError("That Health Topics ID is absent.")
    source_refs = source.execute(SOURCE_QUERY, (selected_source,) * 4)
    if selected_document and not selected_document.startswith(APPROVED_ID + ":"):
        source_refs = (r for r in source_refs if r["document_id"] == selected_document)
    refs = _combine((pair[0] for pair in legacy.values()), source_refs)
    genetics = (
        _shared_genetics(root, source)
        if selected_source in {None, GENETICS}
        and (not selected_document or selected_document.startswith(GENETICS + ":"))
        else {}
    )
    planned = _pending(refs, db, selected_document)
    if limit:
        from itertools import islice

        planned = islice(planned, limit)

    def inspect(ref):
        return _inspect(root, ref, legacy, topics, genetics)

    completed = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        for group in batched(planned, batch, strict=False):
            with db:
                for result, keys, sketch in executor.map(inspect, group):
                    _store(db, result, keys, sketch)
            completed += len(group)
            if completed == len(group) or completed % 1024 < len(group):
                print(f"A4 committed {completed} records in this run.", file=sys.stderr, flush=True)
    if selected_document and not (
        completed
        or db.execute("SELECT 1 FROM active WHERE document_id=?", (selected_document,)).fetchone()
    ):
        raise KnowledgeError(
            "The requested document is absent from the current acquisition cohort."
        )
    elapsed = round(time.monotonic() - started, 3)
    with db:
        if not (selected_source or selected_document or limit):
            current_ids = {
                row["document_id"] for row in source.execute(SOURCE_QUERY, (None,) * 4)
            } | set(legacy)
            inactive_ids = [
                (row["document_id"],)
                for row in db.execute("SELECT document_id FROM active")
                if row["document_id"] not in current_ids
            ]
            db.executemany("DELETE FROM active WHERE document_id=?", inactive_ids)
        if completed:
            previous = db.execute(
                "SELECT value FROM corpus_snapshot WHERE name='processing_seconds'"
            ).fetchone()
            total = (float(previous[0]) if previous else 0) + elapsed
            db.execute(
                "INSERT OR REPLACE INTO corpus_snapshot VALUES ('processing_seconds',?)",
                (str(total),),
            )
    return {
        "processed": completed,
        "seconds": elapsed,
        "records_per_second": round(completed / max(elapsed, 0.001), 2),
    }


def _combine(left, right):
    yield from left
    yield from right


def _check_terms(root, source):
    releases = []
    for row in source.execute("SELECT * FROM terminology_releases ORDER BY source,category,hash"):
        refs = (row["raw_path"], row["record_path"], row["manifest_path"])
        hashes = [
            source.execute("SELECT hash FROM artifacts WHERE path=?", (path,)).fetchone()[0]
            for path in refs
        ]
        original, normalized, receipt = (
            _file(root, path, h) for path, h in zip(refs, hashes, strict=True)
        )
        info = json.loads(receipt)
        if row["hash"] != digest(original) or info["sha256"] != row["hash"]:
            raise KnowledgeError("A terminology release disagrees with its receipt.")
        validate_terminology_artifact(row["record_path"], normalized)
        if len(normalized.splitlines()) != row["records"] + row["relationships"]:
            raise KnowledgeError("The terminology counts disagree with the release.")
        release, rebuilt = normalized_terms(row["category"], original)
        expected = b"".join(canonical(item.model_dump(mode="json")) + b"\n" for item in rebuilt)
        if release != info["release"] or expected != normalized:
            raise KnowledgeError("The canonical terminology release could not be reproduced.")
        releases.append(
            {
                "category": row["category"],
                "records": row["records"],
                "relationships": row["relationships"],
                "reference": dict(row),
                "provenance": info,
            }
        )
    return releases


def orpha_mapping(root, source, identifier):
    import re

    if not re.fullmatch(r"ORPHA:[1-9][0-9]{0,8}", identifier):
        raise KnowledgeError("Use an exact ORPHA code such as ORPHA:123.")
    entries = []
    for release in _check_terms(root, source):
        ref = release["reference"]
        path = ref["record_path"]
        expected = source.execute("SELECT hash FROM artifacts WHERE path=?", (path,)).fetchone()[0]
        for line in _file(root, path, expected).splitlines():
            record = json.loads(line)
            if identifier in {record.get("orpha_code"), record.get("parent"), record.get("child")}:
                entries.append(
                    {"value": record, "provenance": release["provenance"], "record_path": path}
                )
    return {"identifier": identifier, "exact_matches": entries}


def _store_report(root, folder, name, value):
    _write(safe_path(root, "corpus", folder, name), canonical(value) + b"\n")


def reports(root, db, source, *, write=True):
    counts, flags, eligibility, reasons, visual, formats, headings = (Counter() for _ in range(7))
    terms, oldest_by_type, sample_groups = Counter(), Counter(), {}
    manifest_hashes = {}
    invalidated = []
    refs = {
        r["document_id"]: r["source_version"] for r in source.execute(SOURCE_QUERY, (None,) * 4)
    }
    legacy, _, legacy_version = _legacy(root, True)
    refs.update({key: ref["source_version"] for key, (ref, _) in legacy.items()})
    # The manifest describes current acquisition state. Historical derived versions remain stored.
    for row in _findings(db):
        result = _payload(row)
        identity = row["document_id"]
        if refs.get(identity) != row["source_version"] or row["pipeline"] != VERSION:
            invalidated.append(identity)
            continue
        ref = result["reference"]
        counts["audited"] += 1
        counts["corrected"] += row["changed"]
        counts["text_corrected"] += bool(result["section_transformations"])
        counts["metadata_corrected"] += bool(result["metadata_transformations"])
        counts["sections_held"] += len(result["section_holds"])
        counts["documents_with_held_sections"] += bool(result["section_holds"])
        for fix in result["section_transformations"]:
            counts.update(fix["transformations"])
        eligibility[result["eligibility"]] += 1
        reasons.update(result["eligibility_reasons"])
        visual[result["visual_classification"]] += 1
        format_name = result["source_analysis"]["format"]
        formats[format_name] += 1
        findings = result["findings"]
        headings[findings["heading_state"]] += 1
        if findings["dated_over_decade"]:
            oldest_by_type[result["evidence"]["publication_type"]] += 1
        flags.update(
            {name: int(value) for name, value in findings.items() if isinstance(value, (bool, int))}
        )
        for group, values in result["terminology"].items():
            terms[group] += len(values)
        category = result["evidence"]["publication_type"]
        group = (ref["source"], format_name, category)
        evidence = {
            "document_id": identity,
            "source": ref["source"],
            "format": format_name,
            "type": category,
            "eligibility": result["eligibility"],
            "visual": result["visual_classification"],
            "domains": result.get("medical_domains", []),
            "original_sha256": ref["raw_hash"],
            "source_version": row["source_version"],
            "sections": len(result["normalized_structure"]),
            "section_holds": len(result["section_holds"]),
        }
        if group not in sample_groups or digest(identity.encode()) < sample_groups[group][0]:
            sample_groups[group] = (digest(identity.encode()), evidence)
        manifest_hashes[identity] = row["payload_hash"]
    counts["unchanged"] = counts["audited"] - counts["corrected"]
    quarantined = [
        dict(row)
        for row in source.execute("""
        SELECT source||':'||key AS document_id, source,status,reason FROM items
        WHERE status IN ('quarantined','withdrawn','failed') ORDER BY 1
    """)
    ]
    publisher_exclusions = [
        dict(row)
        for row in source.execute("""
        SELECT source,status,reason,count(*) AS records FROM items WHERE status IN ('rejected','duplicate')
        GROUP BY source,status,reason ORDER BY source,status,reason
    """)
    ]
    releases = _check_terms(root, source)
    seconds = db.execute(
        "SELECT value FROM corpus_snapshot WHERE name='processing_seconds'"
    ).fetchone()
    seconds = float(seconds[0]) if seconds else 0
    report = {
        "pipeline_version": VERSION,
        "complete": counts["audited"] == len(refs) and not invalidated,
        "expected": len(refs),
        "counts": dict(counts),
        "eligibility": dict(eligibility),
        "eligibility_reasons": dict(reasons),
        "visual": dict(visual),
        "formats": dict(formats),
        "heading_states": dict(headings),
        "flags": dict(flags),
        "older_by_publication_type": dict(oldest_by_type),
        "terminology": dict(terms),
        "terminology_releases": releases,
        "source_findings_pending_or_withdrawn": quarantined,
        "source_exclusion_summary": publisher_exclusions,
        "stale_findings": len(invalidated),
        "legacy_version": legacy_version,
        "processing_seconds": round(seconds, 3),
        "records_per_second": round(counts["audited"] / max(seconds, 0.001), 2),
        "sampling_method": "One deterministic lowest ID digest per source, format and evidence type. Automated structural trace sample.",
        "automated_sample_size": len(sample_groups),
        "clinical_review": "pending",
    }
    if write:
        _store_report(root, "quality_reports", "summary.json", report)
        _store_report(root, "review_required", "source_dispositions.json", quarantined)
        _store_report(
            root,
            "quality_reports",
            "stratified_sample.json",
            [entry for _, entry in sorted(sample_groups.values())],
        )
        _store_report(root, "terminology", "releases.json", releases)
        _store_report(
            root,
            "manifests",
            "active.json",
            {
                "pipeline_version": VERSION,
                "count": counts["audited"],
                "complete": report["complete"],
                "artifact_checksum": digest(canonical(manifest_hashes)),
            },
        )
    return report


def document_quality(db, identity):
    row = db.execute(
        """
        SELECT f.* FROM active a JOIN findings f USING(document_id,source_version,pipeline)
        WHERE document_id=?
    """,
        (identity,),
    ).fetchone()
    if row is None:
        raise KnowledgeError("No A4 finding exists for that document.")
    return _payload(row)


def _edited_sections(doc, result):
    edits = {entry["section"]: entry for entry in result["section_transformations"]}
    output = []
    for index, section in enumerate(doc["sections"], 1):
        if entry := edits.get(index):
            new, _ = _line_clean(section, result["source_analysis"]["format"], True)
            if digest(section["text"].encode()) != entry["original_text_sha256"] or (
                digest(new.encode()) != entry["cleaned_text_sha256"]
            ):
                raise KnowledgeError(
                    "A derived correction no longer reproduces its pinned section."
                )
            output.append({**section, "text": new})
        else:
            output.append(section)
    if edits and digest(canonical([doc["title"], output])) != result["cleaned_content_sha256"]:
        raise KnowledgeError("The reproduced cleaned content hash differs.")
    return output


def differences(root, result, *, include_text=False):
    ref = result["reference"]
    blocked = {
        "privacy_review_required",
        "untrusted_content_review",
        "license_restricted",
        "withdrawn_or_superseded",
    }
    if include_text and blocked.intersection(result["eligibility_reasons"]):
        raise KnowledgeError("This A4 scope permits correction metadata only.")
    output = {
        key: result[key]
        for key in (
            "original_content_sha256",
            "cleaned_content_sha256",
            "section_transformations",
            "metadata_transformations",
        )
    }
    if include_text and result["section_transformations"]:
        legacy, _, _ = _legacy(root, ref["source"] == APPROVED_ID)
        doc = _get_record(root, ref, legacy)
        sections = _edited_sections(doc, result)
        holds = {h["section"] for h in result["section_holds"]}
        output["bounded_differences"] = [
            {
                "section": index,
                "original": doc["sections"][index - 1]["text"][:500],
                "cleaned": sections[index - 1]["text"][:500],
            }
            for change in result["section_transformations"]
            if (index := change["section"]) not in holds
        ][:10]
    return output
