"""Read-only selection of current A4 evidence for B1."""

import json
import re
import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass

from . import quality
from .documents import canonical, digest
from .inspection import EXPORTABLE
from .pipeline import _bounded
from .quality_rules import CASE_CONTEXT, INJECTION, MARKUP, PATIENT_CONTEXT, PRIVATE_CONTACT
from .registry import KnowledgeError, safe_path
from .research import PRIVATE_PATIENT_MARKER

BENCHMARK_VERSION = "b1.2"
ALLOWED = {"offline_synthetic_evaluation": set(), "restricted_sections": {"restricted_sections"}}
INDIVIDUAL_NARRATIVE = re.compile(
    r"\b(?:"
    r"(?:case|patient) (?:description|presentation|vignette)s?|"
    r"(?:our|this|the index) patient|"
    r"patient\s*(?:no\.?\s*|#\s*|number\s+)?[1-9]\d{0,2}\b|"
    r"(?:focus group (?:discussion|participant)|interview(?:ee)?|participant|respondent|FGD)"
    r"\s*(?:no\.?\s*|#\s*)?[1-9]\d{0,2}\b|"
    r"(?:[1-9]\d{0,2}|one|two|three|four|five)[\s\-‐‑–]+"
    r"(?:month|year)[\s\-‐‑–]+old(?:\b|s\b)|"
    r"(?:a|one|the) (?:patient|man|woman|child|infant|girl|boy|participant)"
    r"(?:\s*,\s*|\s+)(?:aged?\s*[:=]?|was)\s*[1-9]\d{0,2}\b|"
    r"(?:patient|participant|respondent) (?:reported|recalled|stated|said|presented)\b"
    r")",
    re.I,
)


@dataclass(frozen=True, slots=True)
class Passage:
    document: str
    version: str
    section: int
    text: str
    role: str
    heading: str
    title: str
    evidence_type: str
    scope: str


def _suspicious(text):
    return any(
        check.search(text) for check in (PRIVATE_PATIENT_MARKER, PATIENT_CONTEXT, INJECTION, MARKUP)
    ) or bool(CASE_CONTEXT.search(text) and PRIVATE_CONTACT.search(text) and "@" in text)


def allowed_sections(result):
    state = result.get("eligibility")
    if state not in ALLOWED:
        return None
    reasons = result.get("eligibility_reasons")
    evidence = result.get("evidence")
    flags = result.get("findings")
    if (
        not isinstance(reasons, list)
        or any(not isinstance(x, str) for x in reasons)
        or set(reasons) != ALLOWED[state]
        or not isinstance(evidence, dict)
        or not isinstance(flags, dict)
        or evidence.get("clinical_review") != "pending"
        or EXPORTABLE.fullmatch(evidence.get("license") or "") is None
        or evidence.get("retraction_status")
        not in {
            "unknown",
            "none",
            "not_reported",
            "not_retracted",
            "not_flagged_by_access_service",
        }
        or evidence.get("expression_of_concern_status") not in {"unknown", "none", "not_reported"}
        or evidence.get("correction_status")
        not in {"unknown", "none", "not_reported", "no_notice_observed"}
        or any(
            flags.get(x) is not False and flags.get(x) != 0
            for x in (
                "dated_over_decade",
                "future_publication_year",
                "correction_notice",
                "empty_text",
                "encoding_sections",
                "whole_document_privacy_marker",
            )
        )
    ):
        return None
    structure = result.get("normalized_structure")
    holds = result.get("section_holds")
    native = result.get("source_analysis")
    if (
        not isinstance(structure, list)
        or not structure
        or not isinstance(holds, list)
        or not isinstance(native, dict)
    ):
        return None
    if native.get("parse_error"):
        return None
    excluded = set()
    for item in holds:
        if not isinstance(item, dict) or item.get("reasons") != ["visual_fidelity_review"]:
            return None
        number = item.get("section")
        if type(number) is not int or number < 1 or number > len(structure) or number in excluded:
            return None
        excluded.add(number)
    declared = native.get("visual_sections")
    if (
        "visual_sections" not in native
        and native.get("format") == "book_archive_receipt"
        and native.get("source_availability") == "approved_normalized_scope_only"
        and state == "offline_synthetic_evaluation"
        and not holds
    ):
        # The archive-receipt quality schema covers approved normalized text only.
        declared = []
    if not isinstance(declared, list) or any(type(x) is not int for x in declared):
        return None
    if set(declared) != excluded or (state == "restricted_sections") != bool(excluded):
        return None
    allowed = []
    for index, item in enumerate(structure, 1):
        if not isinstance(item, dict) or item.get("section") != index:
            return None
        parent = item.get("parent")
        if parent is not None and (type(parent) is not int or not 1 <= parent < index):
            return None
        if parent in excluded:
            excluded.add(index)
        if index not in excluded:
            allowed.append(index)
    return allowed


def _stratum(result, allowed):
    evidence = result["evidence"]
    date = evidence.get("revised_on") or evidence.get("published_on") or ""
    corrected = result.get("metadata_transformations", [])
    if corrected and corrected[0].get("field") == "published_on":
        date = corrected[0]["value"]
    return {
        "publisher": result["source_publisher"],
        "source": result["reference"]["source"],
        "domain": next(iter(result["medical_domains"]), "unclassified"),
        "type": evidence["publication_type"],
        "audience": evidence["audience"],
        "format": result["source_analysis"]["format"],
        "date_band": ("2023+" if date[:4] >= "2023" else "2016–2022") if date else "unknown",
        "structure_band": "short"
        if len(allowed) <= 5
        else "medium"
        if len(allowed) <= 20
        else "long",
        "india": evidence.get("jurisdiction") == "IN"
        or "indian_healthcare" in result["medical_domains"],
        "tables": bool(result["source_analysis"].get("tables")),
        "restricted": result["eligibility"] == "restricted_sections",
    }


def _order(rows, seed):
    groups = defaultdict(list)
    for row in rows:
        strata = row["strata"]
        key = tuple(
            strata[x] for x in ("source", "type", "domain", "india", "restricted", "tables")
        )
        groups[key].append(row)
    for group in groups.values():
        group.sort(key=lambda row: digest(f"{seed}:{row['document']}".encode()))
    pending = deque(
        deque(groups[key])
        for key in sorted(groups, key=lambda key: (len(groups[key]), digest(canonical(key))))
    )
    while pending:
        group = pending.popleft()
        yield group.popleft()
        if group:
            pending.append(group)


def _passages(root, current, result, allowed, rejections=None):
    doc = quality._get_record(root, current, {})
    if (
        doc["document_id"] != current["document_id"]
        or doc["content_sha256"] != result["original_content_sha256"]
        or doc.get("license_id") != result["evidence"]["license"]
        or doc.get("clinical_review") != "pending"
        or len(doc["sections"]) != len(result["normalized_structure"])
    ):
        raise KnowledgeError("Benchmark evidence conflicts with its accepted source version.")
    sections = quality._edited_sections(doc, result)
    if INDIVIDUAL_NARRATIVE.search(doc["title"]) or any(
        INDIVIDUAL_NARRATIVE.search(sections[i - 1].get("heading") or "")
        or INDIVIDUAL_NARRATIVE.search(sections[i - 1]["text"])
        for i in allowed
    ):
        if rejections is not None:
            rejections["published_individual_narrative_or_quotation"] += 1
        return
    title = doc["title"] if result["eligibility"] == "offline_synthetic_evaluation" else ""
    if _suspicious(title):
        title = ""
    # Exact repeated held body text is blocked even in a second section.
    held_text = {
        sections[i - 1]["text"].strip()
        for i in range(1, len(sections) + 1)
        if i not in allowed and sections[i - 1]["text"].strip()
    }
    for i in allowed:
        part = sections[i - 1]
        text = part["text"]
        heading = part.get("heading") or ""
        role = result["normalized_structure"][i - 1].get("role")
        if (
            not text.strip()
            or role == "references"
            or any(value in text for value in held_text)
            or _suspicious(heading)
            or _suspicious(text)
        ):
            continue
        # Heading labels from a restricted record are kept out of encoder inputs.
        yield Passage(
            doc["document_id"],
            current["source_version"],
            i,
            text,
            role or "body",
            heading if title else "",
            title,
            result["evidence"]["publication_type"],
            result["eligibility"],
        )


@contextmanager
def audited_snapshot(root):
    db_path = safe_path(root, "corpus", "manifests", "quality.sqlite3")
    manifest = json.loads(_bounded(safe_path(root, "corpus", "manifests", "active.json"), 64_000))
    validation = json.loads(
        _bounded(safe_path(root, "corpus", "quality_reports", "validation.json"), 64_000)
    )
    if (
        manifest.get("complete") is not True
        or manifest.get("pipeline_version") != quality.VERSION
        or validation.get("state") != "validated"
        or validation.get("pipeline_version") != quality.VERSION
        or validation.get("records") != manifest.get("count")
        or validation.get("clinical_approval") is not False
    ):
        raise KnowledgeError("B1 requires the complete, validated A4 manifest.")
    with (
        closing(sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True)) as db,
        quality._source(root) as src,
    ):
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        current = {
            row["document_id"]: dict(row) for row in src.execute(quality.SOURCE_QUERY, (None,) * 4)
        }
        hashes = {
            row[0]: row[1]
            for row in db.execute(
                "SELECT f.document_id,f.payload_hash FROM active JOIN findings f USING(document_id,source_version,pipeline)"
            )
        }
        if len(hashes) != manifest["count"] or digest(canonical(hashes)) != manifest.get(
            "artifact_checksum"
        ):
            raise KnowledgeError("The current quality index does not match its A4 manifest.")
        yield manifest, db, current


def sample(root, count, seed, *, visit=None, committed=None):
    if not 1 <= count <= 1500:
        raise KnowledgeError("B1 samples are bounded to 1–1,500 documents.")
    profile, rejected = Counter(), Counter()
    candidates = []
    with audited_snapshot(root) as (manifest, db, current):
        eligible = db.execute("""
            SELECT f.* FROM active JOIN findings f USING(document_id,source_version,pipeline)
            WHERE f.eligibility IN ('offline_synthetic_evaluation','restricted_sections')
            ORDER BY f.document_id
        """)
        for row in eligible:
            ref = current.get(row["document_id"])
            result = quality._payload(row)
            if not ref or ref != result.get("reference") or row["pipeline"] != quality.VERSION:
                rejected["inactive_or_mismatched"] += 1
                continue
            allowed = allowed_sections(result)
            if not allowed:
                rejected["no_eligible_section_or_inconsistent_quality"] += 1
                continue
            strata = _stratum(result, allowed)
            profile[strata["type"]] += 1
            candidates.append(
                {
                    "document": ref["document_id"],
                    "version": ref["source_version"],
                    "quality_hash": row["payload_hash"],
                    "strata": strata,
                }
            )
        result_manifest, passages = [], []
        for chosen in _order(candidates, seed):
            if len(result_manifest) == count and visit is None:
                break
            if visit is not None and committed is not None and committed(chosen):
                continue
            result = quality.document_quality(db, chosen["document"])
            ref = current[chosen["document"]]
            parts = list(_passages(root, ref, result, allowed_sections(result), rejected))
            if visit is not None and visit(chosen, parts) is False:
                break
            if not parts:
                rejected["no_usable_payload_after_section_filter"] += 1
                continue
            if len(result_manifest) >= count:
                continue
            result_manifest.append(
                {
                    **chosen,
                    "sections": [
                        {"section": p.section, "sha256": digest(p.text.encode())} for p in parts
                    ],
                    "eligible_chars": sum(len(p.text) for p in parts),
                }
            )
            passages.extend(parts)
    if visit is not None:
        return {
            "metadata_eligible": sum(profile.values()),
            "quality_manifest_sha256": manifest["artifact_checksum"],
            "visit_rejections": dict(rejected),
        }
    if not passages:
        raise KnowledgeError("The verified corpus selection has no usable benchmark evidence.")
    dataset = {
        "version": BENCHMARK_VERSION,
        "seed": seed,
        "requested_documents": count,
        "quality_manifest_sha256": manifest["artifact_checksum"],
        "documents": result_manifest,
        "eligible_pool_by_type": dict(profile),
        "selection_rejections": dict(rejected),
        "coverage": {
            key: dict(Counter(str(row["strata"][key]) for row in result_manifest))
            for key in result_manifest[0]["strata"]
        },
        "clinical_review": "pending",
    }
    return dataset, passages


def passage_signature(items):
    return digest(
        canonical(
            [
                {
                    **asdict(item),
                    "text": digest(item.text.encode()),
                    "title": digest(item.title.encode()),
                    "heading": digest(item.heading.encode()),
                }
                for item in items
            ]
        )
    )
