"""Exact retained catalogue reads and patient-education eligibility inventory."""

from collections import Counter

from .. import quality
from ..benchmark_corpus import allowed_sections, audited_snapshot
from ..registry import KnowledgeError, load_registry, safe_path
from .contracts import Item
from .policy import EXACT_REPLAY, TOPIC_ITEMS, eligible_license

FINDING = "SELECT f.* FROM active JOIN findings f USING(document_id,source_version,pipeline)"


def catalogue(root, topic, exact=None):
    identities = (exact,) if exact else TOPIC_ITEMS[topic]
    if exact and exact not in EXACT_REPLAY:
        raise KnowledgeError(
            "The publication is outside the exact previously reviewed retained set."
        )
    if not identities:
        return []
    registry = load_registry()
    rows = []
    with audited_snapshot(root) as (_, a4, current):
        for identity in identities:
            ref = current.get(identity)
            row = a4.execute(FINDING + " where f.document_id=?", (identity,)).fetchone()
            if ref is None or row is None:
                continue
            finding = quality._payload(row)
            source = registry.source(ref["source"])
            if not source.enabled or finding["reference"] != ref:
                continue
            evidence = finding["evidence"]
            permitted = eligible_license(evidence["license"]) and allowed_sections(finding)
            sizes = (
                [
                    safe_path(root, *ref[field].split("/")).stat().st_size
                    for field in ("raw_path", "normalized_path")
                ]
                if permitted
                else [0]
            )
            rows.append(
                Item(
                    identity,
                    ref["source_version"],
                    ref["source"],
                    evidence["license"],
                    evidence["publication_type"],
                    "en",
                    evidence.get("jurisdiction") or "international",
                    sum(sizes),
                    finding["eligibility"],
                )
            )
    return rows


def audit_patient_education(root):
    by_source, totals, by_gate, by_source_gate, flags = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    with audited_snapshot(root) as (manifest, db, current):
        for row in db.execute(FINDING):
            finding = quality._payload(row)
            evidence = finding["evidence"]
            if evidence.get("publication_type") != "patient_education":
                continue
            source = row["source"]
            by_source[source, evidence.get("license") or "missing", finding["eligibility"]] += 1
            totals["normalized_patient_education"] += 1
            for reason in set(finding["eligibility_reasons"]):
                by_gate[reason] += 1
                by_source_gate[source, reason] += 1
            for field in (
                "known_dates_missing",
                "dated_over_decade",
                "future_publication_year",
                "empty_text",
            ):
                flags[field] += bool(finding["findings"].get(field))
            flags["held_sections"] += len(finding["section_holds"])
            if (
                allowed_sections(finding)
                and current.get(row["document_id"]) == finding["reference"]
            ):
                totals["eligible_metadata"] += 1
            if not eligible_license(evidence.get("license") or ""):
                totals["license_outside_automatic_reuse"] += 1
    return {
        "a4_manifest": manifest["artifact_checksum"],
        "total": dict(totals),
        "by_source": [
            {"source": source, "license": license_id, "primary": state, "count": count}
            for (source, license_id, state), count in sorted(by_source.items())
        ],
        "gate_counts": dict(by_gate),
        "source_gates": [
            {"source": source, "reason": reason, "count": count}
            for (source, reason), count in sorted(by_source_gate.items())
        ],
        "metadata_flags": dict(flags),
        "held_bodies_opened": 0,
    }
