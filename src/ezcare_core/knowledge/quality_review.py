"""Bounded duplicate review and validation of the local quality layer."""

import csv
import json
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import batched, combinations

from . import quality
from .books import BOOK_DTD
from .documents import digest, safe_xml
from .inspection import CLUTTER
from .pipeline import MAX_PROCESSED
from .quality_formats import table_layout
from .quality_rules import (
    CASE_CONTEXT,
    CONTROL,
    INJECTION,
    MARKUP,
    PATIENT_CONTEXT,
    PRIVATE_CONTACT,
)
from .registry import APPROVED_ID, KnowledgeError, safe_path
from .research import JATS_DTD, PRIVATE_PATIENT_MARKER

MAX_BUCKET = 48
MAX_PAIR_PROBES = 200_000


def _baseline_titles(root, db):
    path = safe_path(root, "reports", "inventory", "documents.csv")
    if not path.is_file():
        return {"available": False, "candidate_records": 0, "groups": []}
    groups = {}
    with path.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            key = re.sub(r"[\W_]+", " ", row["title"].casefold()).strip()
            if len(key) >= 16:
                groups.setdefault(key, []).append(row["document_id"])
    repeated = []
    for identifiers in groups.values():
        if len(identifiers) < 2:
            continue
        records = []
        for identity in identifiers:
            active = db.execute("SELECT 1 FROM active WHERE document_id=?", (identity,)).fetchone()
            if not active:
                records.append(
                    {"document_id": identity, "disposition": "quality_result_unavailable"}
                )
                continue
            result = quality.document_quality(db, identity)
            held = result["eligibility"] in {"privacy_review_required", "untrusted_content_review"}
            source_meta = result["source_analysis"].get("source_metadata", {})
            records.append(
                {
                    "document_id": identity,
                    "disposition": "withheld_from_text_comparison" if held else "candidate_review",
                    "source": result["reference"]["source"],
                    "published_on": result["evidence"]["published_on"],
                    "source_identifiers": source_meta.get("source_identifiers", {}),
                    "edition": result.get("edition"),
                }
            )
        repeated.append(records)
    return {
        "available": True,
        "candidate_records": sum(len(group) - 1 for group in repeated),
        "groups": repeated,
    }


def duplicate_report(root, db, limit):
    pairs = {}
    skipped = Counter()
    probes = 0
    blocked = False
    sketch_cache = {}
    groups = db.execute("""
        SELECT kind,value,count(*) AS members FROM signatures
        GROUP BY kind,value HAVING count(*)>1
        ORDER BY CASE kind WHEN 'content' THEN 0 WHEN 'identifier' THEN 1
            WHEN 'title' THEN 2 ELSE 3 END, value
    """)
    for kind, value, members in groups:
        if members > MAX_BUCKET:
            skipped[kind] += 1
            continue
        keys = [
            row[0]
            for row in db.execute(
                "SELECT document_id FROM signatures WHERE kind=? AND value=? ORDER BY document_id",
                (kind, value),
            )
        ]
        for left, right in combinations(keys, 2):
            probes += 1
            if probes > MAX_PAIR_PROBES:
                blocked = True
                break
            matches = pairs.get((left, right))
            if matches and kind in matches:
                continue
            if kind == "shingle_band":
                if (left, right) in sketch_cache:
                    similarity = sketch_cache[(left, right)]
                else:
                    sketches = [
                        set(json.loads(row[0]))
                        for row in db.execute(
                            "SELECT minima FROM sketches WHERE document_id IN (?,?)", (left, right)
                        )
                    ]
                    # Compare the collective bottom-24 sample instead of full texts.
                    if len(sketches) != 2:
                        continue
                    collective = set(sorted(sketches[0] | sketches[1])[:24])
                    similarity = round(
                        len(collective & sketches[0] & sketches[1]) / len(collective), 3
                    )
                    sketch_cache[(left, right)] = similarity
                if similarity < 0.75:
                    continue
            pairs.setdefault((left, right), set()).add(kind)
        if blocked:
            break
    results = []
    counts = Counter()
    for (left, right), matches in sorted(pairs.items()):
        a, b = (quality.document_quality(db, key) for key in (left, right))
        cross_source = a["reference"]["source"] != b["reference"]["source"]
        date_left, date_right = (item["evidence"].get("published_on") for item in (a, b))
        editions = [a.get("edition"), b.get("edition")]
        corrections = [item["evidence"]["correction_status"] for item in (a, b)]
        if "content" in matches:
            classification = "identical_normalized_content"
        elif "identifier" in matches:
            classification = "shared_canonical_publication_identifier"
        elif "title" in matches and all(editions) and editions[0] != editions[1]:
            classification = "edition_relationship_candidate"
        elif "title" in matches and "notice_present" in corrections:
            classification = "correction_relationship_candidate"
        elif "title" in matches and date_left != date_right:
            classification = "same_title_different_recorded_dates"
        elif "shingle_band" in matches:
            classification = "near_duplicate_text_candidate"
        else:
            classification = "title_relationship_unresolved"
        counts[classification] += 1
        counts["cross_source"] += cross_source
        results.append(
            {
                "left": left,
                "right": right,
                "matches": sorted(matches),
                "classification": classification,
                "cross_source": cross_source,
                "bottom_k_similarity": sketch_cache.get((left, right)),
                "published_on": [date_left, date_right],
                "edition": editions,
                "requires_review": True,
            }
        )
    report = {
        "candidate_pairs": len(results),
        "profile": dict(counts),
        "pair_probes": min(probes, MAX_PAIR_PROBES),
        "bucket_cap": MAX_BUCKET,
        "oversized_buckets_skipped": dict(skipped),
        "pair_budget_reached": blocked,
        "title_candidate_pairs": sum("title" in row["matches"] for row in results),
        "raw_shingle_candidate_pairs": sum("shingle_band" in row["matches"] for row in results),
    }
    title_review = _baseline_titles(root, db)
    report["a3_title_candidates_revisited"] = title_review["candidate_records"]
    quality._store_report(root, "duplicate_reports", "a3_title_review.json", title_review)
    quality._store_report(
        root, "duplicate_reports", "candidates.json", {**report, "pairs": results}
    )
    return {**report, "pairs": results[:limit]}


def validate(root, db, source, *, rehash=False):
    if (
        db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise KnowledgeError("The derived quality database did not pass integrity checks.")
    report = quality.reports(root, db, source)
    if not report["complete"]:
        raise KnowledgeError(
            "The quality index is incomplete for the current corpus. Resume cleaning first."
        )
    legacy, _, _ = quality._legacy(root, True)
    replayed = 0
    text_bytes_delta = 0
    rehashed = set()
    delta_index = []
    for row in quality._findings(db):
        result = quality._payload(row)
        identity = row["document_id"]
        ref = result["reference"]
        if identity != ref["document_id"] or result["pipeline_version"] != quality.VERSION:
            raise KnowledgeError("A derived record has the wrong identity or pipeline version.")
        if result["evidence"]["clinical_review"] != "pending":
            raise KnowledgeError("The automated quality index cannot approve clinical evidence.")
        if any(
            not 1 <= section.get("section", 0) <= len(result["normalized_structure"])
            for section in result["section_holds"]
        ):
            raise KnowledgeError("An invalid section hold was encountered.")
        if result["section_transformations"]:
            doc = quality._get_record(root, ref, legacy)
            after = quality._edited_sections(doc, result)
            text_bytes_delta += sum(
                len(new["text"].encode()) - len(old["text"].encode())
                for old, new in zip(doc["sections"], after, strict=True)
            )
            replayed += 1
        elif result["original_content_sha256"] != result["cleaned_content_sha256"]:
            raise KnowledgeError("An unchanged text version has conflicting content hashes.")
        if result["section_transformations"] or result["metadata_transformations"]:
            delta_index.append(
                {
                    "document_id": identity,
                    "source_version": row["source_version"],
                    "pipeline": quality.VERSION,
                    "original_content_sha256": result["original_content_sha256"],
                    "cleaned_content_sha256": result["cleaned_content_sha256"],
                    "section_deltas": result["section_transformations"],
                    "metadata_deltas": result["metadata_transformations"],
                }
            )
        if rehash:
            for key in ("normalized", "raw"):
                path = ref[f"{key}_path"]
                expected = ref[f"{key}_hash"]
                if path in rehashed:
                    continue
                quality._file(
                    root,
                    path,
                    expected,
                    MAX_PROCESSED if ref["source"] == APPROVED_ID else quality.ARTIFACT_LIMIT,
                )
                rehashed.add(path)
    quality._store_report(
        root, "cleaned", "deltas.json", {"count": len(delta_index), "records": delta_index}
    )
    validated = {
        "state": "validated",
        "pipeline_version": quality.VERSION,
        "records": report["expected"],
        "text_corrections_replayed": replayed,
        "projected_text_utf8_byte_delta": text_bytes_delta,
        "derived_delta_records": len(delta_index),
        "source_artifacts_rehashed": len(rehashed),
        "clinical_approval": False,
    }
    quality._store_report(root, "quality_reports", "validation.json", validated)
    return validated


def audit_sample(root, db, limit=24):
    """Inspect a reproducible cross-format sample without displaying clinical prose."""
    pool = {}
    for row in quality._findings(db):
        result = quality._payload(row)
        evidence = result["evidence"]
        ref = result["reference"]
        group = (ref["source"], result["source_analysis"]["format"], evidence["publication_type"])
        score = digest(ref["document_id"].encode())
        current = pool.get(group)
        if current is None or score < current[0]:
            pool[group] = (score, result)
    output = []
    legacy, _, _ = quality._legacy(root, True)
    for _, result in sorted(pool.values(), key=lambda row: row[0])[:limit]:
        ref = result["reference"]
        doc = quality._get_record(root, ref, legacy)
        before = doc["sections"]
        after = quality._edited_sections(doc, result)
        native = result["source_analysis"]
        output.append(
            {
                "document_id": ref["document_id"],
                "publisher": result["source_publisher"],
                "format": native["format"],
                "evidence_type": result["evidence"]["publication_type"],
                "domains": result["medical_domains"],
                "title_preserved": bool(doc["title"].strip()),
                "normalized_section_count": len(before),
                "derived_section_count": len(after),
                "source_structure_blocks": len(native.get("structure", [])),
                "publisher_headings": len(native.get("source_headings", [])),
                "source_tables": len(native.get("tables", [])),
                "visual_category": result["visual_classification"],
                "privacy_hold": result["eligibility"] == "privacy_review_required",
                "format_issue": native.get("parse_error"),
                "preserved_medical_tokens": all(
                    a["text"].split() == b["text"].split()
                    or any(
                        e["section"] == i and "known_boundary_navigation" in e["transformations"]
                        for e in result["section_transformations"]
                    )
                    for i, (a, b) in enumerate(zip(before, after, strict=True), 1)
                ),
            }
        )
    result = {
        "sample_size": len(output),
        "automated_only": True,
        "stratification": "publisher source, native format and evidence category; lowest stable ID hash per group",
        "records": output,
    }
    quality._store_report(root, "quality_reports", "fidelity_sample.json", result)
    return result


def inspect_table(root, result, ordinal):
    blocked = {
        "privacy_review_required",
        "untrusted_content_review",
        "license_restricted",
        "withdrawn_or_superseded",
    }
    if blocked.intersection(result["eligibility_reasons"]):
        raise KnowledgeError("This document permits table layout metadata only.")
    analysis = result["source_analysis"]
    if ordinal > len(analysis.get("tables", ())):
        raise KnowledgeError("That table locator is unavailable in the source analysis.")
    ref = result["reference"]
    data = quality._file(root, ref["raw_path"], ref["raw_hash"])
    native = safe_xml(
        data, publisher_dtd=JATS_DTD if analysis["format"] == "jats_xml" else BOOK_DTD
    )
    locator = analysis["tables"][ordinal - 1]["location"]
    for position in locator.strip("/").split("/"):
        native = native[int(position) - 1]
    if native.tag != "table-wrap":
        raise KnowledgeError("The table locator no longer matches the original XML.")
    if native.find(".//license") is not None:
        raise KnowledgeError("The table has an independent rights notice.")
    plain = " ".join(native.itertext())
    if any(
        pattern.search(plain)
        for pattern in (INJECTION, MARKUP, PATIENT_CONTEXT, PRIVATE_PATIENT_MARKER)
    ) or (CASE_CONTEXT.search(plain) and PRIVATE_CONTACT.search(plain)):
        raise KnowledgeError("The table requires privacy or untrusted content review.")
    result = table_layout(native, include_cells=True)
    content = json.dumps(result, ensure_ascii=False)
    if len(content) > 80_000:
        raise KnowledgeError("The original table exceeds the bounded local inspection limit.")
    return {"document_id": ref["document_id"], "locator": locator, "table": result}


def _boilerplate_probe(root, ref, legacy):
    doc = quality._get_record(root, ref, legacy)
    parts = doc["sections"]
    lines = [line.strip() for part in parts for line in part["text"].splitlines() if line.strip()]
    ui_marker = any(CLUTTER.search(part["text"]) for part in parts)
    repeated = len(lines) >= 10 and (len(lines) - len(set(lines))) * 5 >= len(lines)
    if not ui_marker and not repeated:
        return None
    return {
        "document_id": ref["document_id"],
        "source": ref["source"],
        "source_version": ref["source_version"],
        "exact_navigation_phrase": bool(ui_marker),
        "repeated_lines": len(lines) - len(set(lines)),
        "total_lines": len(lines),
        "classification": "inspect_navigation_in_scope"
        if ui_marker
        else "repetition_may_be_source_structure",
    }


def boilerplate_scan(root, source):
    legacy, _, _ = quality._legacy(root, True)
    refs = quality._combine(
        (reference for reference, _ in legacy.values()),
        source.execute(quality.SOURCE_QUERY, (None,) * 4),
    )
    items = []
    checked = 0
    with ThreadPoolExecutor(max_workers=8) as executor:
        for group in batched(refs, 64, strict=False):
            observations = executor.map(lambda ref: _boilerplate_probe(root, ref, legacy), group)
            items.extend(item for item in observations if item is not None)
            checked += len(group)
    result = {"records_checked": checked, "candidates": items}
    quality._store_report(root, "quality_reports", "boilerplate.json", result)
    return result


def investigate_findings(root, db, source, *, scan_boilerplate=False):
    entries = []
    totals = Counter()
    legacy, _, _ = quality._legacy(root, True)
    for row in quality._findings(db):
        doc = quality._payload(row)
        flags = doc["findings"]
        evidence = doc["evidence"]
        outcomes = {}
        if flags["heading_state"] != "present":
            state = flags["heading_state"]
            if state == "unheaded_original_or_unmapped_structure" and doc["source_analysis"][
                "format"
            ] in {"jats_xml", "bits_xml", "medlineplus_xml"}:
                state = "no_publisher_section_heading_markup"
            outcomes["heading"] = state
        if flags["known_dates_missing"] or flags["future_publication_year"]:
            outcomes["date"] = {
                "classification": (
                    "publisher_online_and_issue_reconciled"
                    if doc["metadata_transformations"]
                    else "publication_date_review"
                ),
                "original_publication_date": evidence["published_on"],
                "revision_label": evidence["publisher_revision_label"],
                "original_metadata_dates": evidence["source_dates"],
                "derived_metadata": doc["metadata_transformations"],
            }
        if flags["dated_over_decade"]:
            publication_type = evidence["publication_type"]
            outcomes["age"] = (
                "context_or_foundational_material_check_applicability"
                if publication_type in {"reference_book", "nursing_textbook", "patient_education"}
                else "review_currency_of_evidence_or_recommendations"
            )
        if flags["encoding_sections"]:
            ref = doc["reference"]
            original = quality._get_record(root, ref, legacy)
            sections = [
                h["section"]
                for h in doc["section_holds"]
                if "encoding_or_control_review" in h["reasons"]
            ]
            points = sorted(
                {
                    f"U+{ord(char):04X}"
                    for number in sections
                    for char in CONTROL.findall(
                        (original["sections"][number - 1].get("heading") or "")
                        + original["sections"][number - 1]["text"]
                    )
                }
            )
            native_contains_replacement = None
            if ref["raw_path"].endswith((".xml", ".html")):
                native = quality._file(root, ref["raw_path"], ref["raw_hash"])
                native_contains_replacement = "\ufffd".encode() in native
            outcomes["encoding"] = {
                "classification": "unresolved_without_source_aligned_repair",
                "code_points": points,
                "sections": sections,
                "native_contains_replacement_marker": native_contains_replacement,
            }
        if flags["has_legacy_visual_flag"]:
            outcomes["visual"] = doc["visual_classification"]
        if flags["repeated_exact_sections"]:
            outcomes["repeated_sections"] = flags["repeated_exact_sections"]
        if outcomes:
            totals.update(outcomes.keys())
            entries.append(
                {
                    "document_id": doc["reference"]["document_id"],
                    "source_version": row["source_version"],
                    "source": row["source"],
                    "outcomes": outcomes,
                }
            )
    report = {
        "per_record_investigations": len(entries),
        "counts": dict(totals),
        "disposition": "Heuristics and preserved publisher evidence. Review flags do not imply clinical defects.",
    }
    quality._store_report(
        root, "quality_reports", "investigations.json", {**report, "records": entries}
    )
    if scan_boilerplate:
        result = boilerplate_scan(root, source)
        report["boilerplate_candidates"] = len(result["candidates"])
    return report
