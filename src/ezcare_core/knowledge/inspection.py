"""Offline catalogue, readable export and non-destructive quality observations."""

import csv
import io
import json
import re
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import date

from .corpus import ARTIFACT_LIMIT, MIB, Corpus, write_report
from .pipeline import Pipeline, _bounded, _write
from .registry import APPROVED_ID, KnowledgeError, load_registry, safe_path
from .research import PRIVATE_PATIENT_MARKER

COMMANDS = {
    "list-documents",
    "show-document",
    "export-document",
    "document-inventory",
    "quality-audit",
}
FIELDS = (
    "document_id",
    "record_kind",
    "parent_document_id",
    "source_id",
    "publisher",
    "title",
    "domains",
    "publication_type",
    "license_id",
    "policy_url",
    "source_url",
    "published_on",
    "revised_on",
    "raw_path",
    "record_path",
    "line",
    "suspected_patient_details",
)
EXPORTABLE = re.compile(r"^(?:cc0_1_0|cc_by_[1-4]_0)$")
SHEET_FORMULA = re.compile(r"^\s*[=+\-@]")
CLUTTER = re.compile(
    r"\b(?:accept all cookies|skip to main content|sign up for our newsletter)\b", re.I
)


def add_commands(subcommands):
    for name in sorted(COMMANDS):
        command = subcommands.add_parser(name)
        if name in {"document-inventory", "quality-audit"}:
            command.add_argument("--refresh", action="store_true")
        if name == "list-documents":
            command.add_argument("--publisher")
            command.add_argument("--source")
            command.add_argument("--title")
            command.add_argument("--domain")
            command.add_argument(
                "--limit", type=int, default=25, choices=range(1, 251), metavar="1..250"
            )
        if name in {"show-document", "export-document"}:
            command.add_argument("document_id")
        if name == "show-document":
            command.add_argument(
                "--preview", type=int, default=0, choices=range(0, 4001), metavar="0..4000"
            )
        if name == "export-document":
            command.add_argument("--format", choices=("markdown", "text"), default="markdown")


def _legacy(root, registry):
    pipeline = Pipeline(root, registry)
    source = registry.source(APPROVED_ID)
    snapshot = next(
        item for item in pipeline.inventory()["datasets"] if item["source_id"] == APPROVED_ID
    )
    version = snapshot["current_candidate_version"]
    if not version:
        return None, None, ""
    path = pipeline.path(source, "processed", f"{version}.jsonl")
    download = next(item for item in pipeline._downloads(source) if item.version == version)
    return path, f"datasets/{source.directory}/raw/{download.sha256}.zip", version


def _records(corpus, legacy, legacy_raw):
    if legacy is not None:
        with legacy.open(encoding="utf-8") as file:
            for line_number, line in enumerate(file, 1):
                yield (
                    json.loads(line),
                    legacy.relative_to(corpus.root).as_posix(),
                    legacy_raw,
                    line_number,
                    "publication",
                )
    rows = corpus.db.execute("""SELECT v.record_path,v.raw_path,'publication' AS kind
        FROM items i JOIN versions v ON v.item=i.id AND v.hash=i.current_hash
        WHERE i.status='normalized'
        UNION ALL
        SELECT c.record_path,c.raw_path,'chapter' FROM book_chapters c
        JOIN items i ON i.id=c.item AND i.current_hash=c.version WHERE i.status='normalized'""")
    for row in rows:
        path = safe_path(corpus.root, *row["record_path"].split("/"))
        yield (
            json.loads(_bounded(path, ARTIFACT_LIMIT)),
            row["record_path"],
            row["raw_path"],
            1,
            row["kind"],
        )


def _risk(doc):
    if PRIVATE_PATIENT_MARKER.search(doc["title"]):
        return True
    return any(
        PRIVATE_PATIENT_MARKER.search(part.get("heading") or "")
        or PRIVATE_PATIENT_MARKER.search(part.get("text", ""))
        for part in doc.get("sections", ())
    )


def _audit(doc, quality, title_keys, content_hashes, seen_ids):
    sections = doc.get("sections", ())
    texts = [section.get("text", "") for section in sections]
    lines = [line.strip() for part in texts for line in part.splitlines() if line.strip()]
    quality["empty_text"] += not lines
    quality["short_extracted_text_under_80_characters"] += sum(map(len, lines)) < 80
    quality["missing_headings"] += not any(p.get("heading") for p in sections)
    quality["missing_publisher_date"] += not (doc.get("published_on") or doc.get("revised_on"))
    quality["missing_source_metadata"] += any(
        not doc.get(k) for k in ("title", "publisher", "source_url", "license_id")
    )
    quality["replacement_characters_or_disallowed_controls"] += any(
        "\ufffd" in part or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", part) for part in texts
    )
    quality["visual_or_table_review"] += any(
        any(word in flag for word in ("visual", "table", "non_text"))
        for flag in doc.get("flags", ())
    )
    quality["potential_boilerplate"] += any(CLUTTER.search(text) for text in texts) or (
        len(lines) >= 10 and (len(lines) - len(set(lines))) * 5 >= len(lines)
    )
    suspected = _risk(doc)
    quality["explicit_patient_identifier_markers"] += suspected
    quality["retraction_or_withdrawal_markers"] += any(
        doc.get(key) in {"retracted", "withdrawn", "notice_present"}
        for key in ("retraction_status", "expression_of_concern_status")
    )
    published = (doc.get("revised_on") or doc.get("published_on") or "")[:4]
    quality["last_recorded_year_over_a_decade_old"] += (
        published.isdecimal() and int(published) < date.today().year - 10
    )
    title = re.sub(r"[\W_]+", " ", doc.get("title", "").casefold()).strip()
    if len(title) >= 16:
        title_keys[title] += 1
    if value := doc.get("content_sha256"):
        content_hashes[value] += 1
    doc_id = doc["document_id"]
    quality["duplicate_document_ids"] += doc_id in seen_ids
    seen_ids.add(doc_id)
    return suspected


def _cell(value):
    text = "" if value is None else str(value)
    return "'" + text if SHEET_FORMULA.match(text) else text


def _catalogue(corpus, registry, *, refresh=False):
    legacy, raw, version = _legacy(corpus.root, registry)
    marker = [
        "a3.1",
        version,
        *corpus.db.execute(
            """SELECT count(*),max(checked), (SELECT count(*) FROM book_chapters),
                (SELECT count(*) FROM terminology_releases) FROM items"""
        ).fetchone(),
    ]
    inventory = safe_path(corpus.root, "reports", "inventory", "documents.csv")
    report_path = safe_path(corpus.root, "reports", "quality", "latest.json")
    if not refresh and inventory.is_file() and report_path.is_file():
        report = json.loads(report_path.read_bytes())
        if report.get("catalogue_revision") == marker:
            return inventory, report
    from .corpus_cli import NLM_DOMAIN_MAP

    quality, titles, hashes, structure = Counter(), Counter(), Counter(), Counter()
    counts = Counter()
    seen_ids = set()
    out = io.StringIO(newline="")
    writer = csv.DictWriter(out, FIELDS)
    writer.writeheader()
    for doc, processed, original, line_number, kind in _records(corpus, legacy, raw):
        metadata = doc.get("source_metadata") or {}
        if metadata.get("record_kind") == "book":
            kind = "book"
        tagged = doc.get("medical_domains", ())
        if doc["source_id"] == APPROVED_ID:
            tagged = tuple(
                dict.fromkeys(
                    NLM_DOMAIN_MAP[name]
                    for name in metadata.get("groups", ())
                    if name in NLM_DOMAIN_MAP
                )
            )
        suspected = _audit(doc, quality, titles, hashes, seen_ids)
        structure[f"{kind}/schema-{doc.get('schema_version', 'unknown')}"] += 1
        counts[kind] += 1
        entry = dict(
            document_id=doc["document_id"],
            record_kind=kind,
            parent_document_id=metadata.get("parent_document_id", ""),
            source_id=doc["source_id"],
            publisher=doc["publisher"],
            title="[withheld]" if suspected else doc["title"],
            domains=";".join(tagged),
            publication_type=doc.get("publication_type", "patient_education"),
            license_id=doc["license_id"],
            policy_url=doc.get("license_url") or doc.get("policy_url"),
            source_url=doc.get("source_url"),
            published_on=doc.get("published_on"),
            revised_on=doc.get("revised_on"),
            raw_path=original,
            record_path=processed,
            line=line_number,
            suspected_patient_details=suspected,
        )
        writer.writerow({key: _cell(value) for key, value in entry.items()})
    if quality["duplicate_document_ids"]:
        raise KnowledgeError("The catalogue contains duplicate stable document identifiers.")
    quality["repeated_normalized_title_candidates"] = sum(n - 1 for n in titles.values() if n > 1)
    quality["repeated_exact_content_hashes"] = sum(n - 1 for n in hashes.values() if n > 1)
    corpus_report = corpus.report()
    report = {
        "catalogue_revision": marker,
        "path": inventory.relative_to(corpus.root).as_posix(),
        "publications": counts["publication"] + counts["book"],
        "books": counts["book"],
        "chapters": counts["chapter"],
        "normalized_document_records": sum(counts.values()),
        "structures": dict(structure),
        "observations": dict(quality),
        "held_or_failed_acquisitions": [
            row
            for row in corpus_report["reasons"]
            if row["status"] in {"failed", "quarantined", "withdrawn"}
        ],
        "terminology_releases": corpus_report["terminology"],
        "method": "Local heuristics and journal states; approved source artifacts remain unchanged.",
    }
    _write(inventory, out.getvalue().encode("utf-8"))
    write_report(corpus.root, "quality", "latest", report)
    return inventory, report


def _record(corpus, row):
    path = safe_path(corpus.root, *row["record_path"].split("/"))
    if row["line"] == "1" and row["source_id"] != APPROVED_ID:
        return json.loads(_bounded(path, ARTIFACT_LIMIT))
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            if number == int(row["line"]):
                return json.loads(line)
    raise KnowledgeError("The verified document cannot be located.")


def _text_sections(doc):
    return "\n\n".join(
        "\n".join(filter(None, (p.get("heading"), p.get("text")))) for p in doc.get("sections", ())
    )


def _a4_holds(root):
    path = safe_path(root, "corpus", "manifests", "quality.sqlite3")
    if not path.is_file():
        return set()
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            return {
                identity
                for (identity,) in db.execute(
                    """SELECT a.document_id FROM active a JOIN findings f
                    USING(document_id,source_version,pipeline)
                    WHERE f.eligibility IN ('privacy_review_required','untrusted_content_review')"""
                )
            }
    except sqlite3.Error:
        raise KnowledgeError("The local quality hold index is unavailable.") from None


def run_command(options):
    registry = load_registry()
    with Corpus(options.data_root, 2_000_000 * MIB) as corpus:
        path, report = _catalogue(corpus, registry, refresh=getattr(options, "refresh", False))
        if options.command in {"document-inventory", "quality-audit"}:
            return report
        quality_holds = _a4_holds(corpus.root)
        with path.open(encoding="utf-8", newline="") as handle:
            rows = csv.DictReader(handle)
            if options.command == "list-documents":
                matches = []
                for row in rows:
                    if row["document_id"] in quality_holds:
                        row["title"] = "[withheld]"
                    if (
                        (not options.source or row["source_id"] == options.source)
                        and (
                            not options.publisher
                            or options.publisher.casefold() in row["publisher"].casefold()
                        )
                        and (
                            not options.title or options.title.casefold() in row["title"].casefold()
                        )
                        and (not options.domain or options.domain in row["domains"].split(";"))
                    ):
                        matches.append(row)
                        if len(matches) == options.limit:
                            break
                return {"documents": matches, "catalogue": report["path"]}
            row = next((item for item in rows if item["document_id"] == options.document_id), None)
        if row is None:
            raise KnowledgeError(
                "Unknown document identifier. Use list-documents to locate an item."
            )
        doc = _record(corpus, row)
        if doc["document_id"] != options.document_id:
            raise KnowledgeError("The catalogue and document identity disagree.")
        withheld = _risk(doc) or doc["document_id"] in quality_holds
        if withheld:
            row["title"] = "[withheld]"
        if options.command == "export-document":
            if withheld or not EXPORTABLE.fullmatch(doc["license_id"]):
                raise KnowledgeError(
                    "Export requires a cleared, globally reusable CC BY or CC0 text and a clear privacy check."
                )
            metadata = f"{doc['attribution']}\n{doc['source_url']}\n{doc.get('license_url', '')}\nClinical review pending."
            if options.format == "text":
                return f"{doc['title']}\n\n{metadata}\n\n{_text_sections(doc)}"
            sections = "\n\n".join(
                "\n\n".join(
                    filter(
                        None,
                        ("## " + part["heading"] if part.get("heading") else "", part.get("text")),
                    )
                )
                for part in doc.get("sections", ())
            )
            return f"# {doc['title']}\n\n{metadata}\n\n{sections}"
        details = {key: value for key, value in doc.items() if key != "sections"}
        if withheld:
            details = {"document_id": doc["document_id"], "clinical_review": "pending"}
        if options.preview and not withheld:
            details["preview"] = _text_sections(doc)[: options.preview]
        return {"catalogue_entry": row, "document": details, "preview_withheld": withheld}
