"""E1 operation permissions and metadata-only coverage manifests."""

import json
from collections import Counter

from .. import quality
from ..benchmark_corpus import allowed_sections, audited_snapshot
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, load_registry, safe_path

OPERATIONS = (
    "local_storage",
    "preprocessing",
    "embedding",
    "internal_retrieval",
    "source_excerpts",
    "generative_rag",
    "dataset_redistribution",
    "commercial_use",
    "model_training",
)
ASPECTS = (
    "definition",
    "causes",
    "symptoms",
    "diagnostic_information",
    "management_prevention",
    "warning_signs",
    "precautions",
    "population",
    "jurisdiction",
)
MANIFESTS = ("patient-rights.json", "medical-topics.json", "patient-source-proposals.json")


def manifest(name):
    if name not in MANIFESTS:
        raise KnowledgeError("Unknown E1 manifest.")
    return json.loads((PROJECT_ROOT / "data/registry" / name).read_text(encoding="utf-8"))


def permitted(policy, operation, *, territory, attribution=False):
    """Evaluate a separately reviewed operation grant. Unknown scope always denies."""
    if operation not in OPERATIONS or policy.get("decision") != "approved":
        return False
    grant = policy.get("operations", {}).get(operation, {})
    if not isinstance(grant, dict) or grant.get("status") != "allowed":
        return False
    territories = grant.get("territories", [])
    if "worldwide" not in territories and territory not in territories:
        return False
    return bool(grant.get("rights_basis")) and (
        not grant.get("attribution_required", False) or attribution
    )


def validate_topics(topics):
    identifiers, names = set(), set()
    for topic in topics:
        identity, name = topic["id"], topic["name"].casefold()
        if identity in identifiers or name in names or topic["aspects"] != list(ASPECTS):
            raise KnowledgeError(
                "The E1 topic catalogue contains inconsistent or duplicate topics."
            )
        identifiers.add(identity)
        names.add(name)
        if (
            set(topic["language_requirements"]) != {"en", "hi", "ta"}
            or topic["clinical_review"] != "pending"
        ):
            raise KnowledgeError("The E1 topic language or review status is invalid.")
    return topics


def row_record(row, finding, current, registry):
    evidence = finding["evidence"]
    source = registry.source(row["source"])
    safe = finding["eligibility"] not in {"privacy_review_required", "untrusted_content_review"}
    eligible = (
        bool(allowed_sections(finding)) and current.get(row["document_id"]) == finding["reference"]
    )
    return {
        "document_id": row["document_id"],
        "source_version": row["source_version"],
        "a4_payload_sha256": row["payload_hash"],
        "publisher": source.publisher,
        "source": row["source"],
        "source_url": finding["source_url"] if safe else None,
        "rights_class": evidence.get("license") or "unknown",
        "policy_url": evidence.get("license_url") or source.policy_url,
        "source_terms": source.reuse,
        "ownership_scope": "retained_first_party_scope_only",
        "geographic_clearance": "unresolved_for_intended_worldwide_use",
        "third_party": "excluded_from_retained_scope_separate_clearance_required",
        "ai_specific_permission": "unresolved",
        "audience": evidence.get("audience"),
        "language": "en",
        "jurisdiction": evidence.get("jurisdiction"),
        "quality": finding["eligibility"],
        "quality_reasons": finding["eligibility_reasons"],
        "eligible_current_policy": eligible,
        "published_on": evidence.get("published_on"),
        "revised_on": evidence.get("revised_on"),
        "currency": "review_required"
        if "requires_source_currency_review" in finding["eligibility_reasons"]
        else "unknown"
        if finding["findings"].get("known_dates_missing")
        else "metadata_present_unverified",
        "attribution": evidence.get("attribution") if safe else None,
        "metadata_synonyms": finding["terminology"]["document_synonyms"] if safe else [],
        "clinical_review": "pending",
    }


def coverage(topics, records):
    output = []
    for topic in validate_topics(topics):
        urls = set(topic["candidate_urls"])
        # Only exact editorially listed official identities count as a candidate link.
        matches = [record for record in records if record["source_url"] in urls]
        synonyms = {
            (item["value"], record["document_id"], record["source_version"])
            for record in matches
            for item in record["metadata_synonyms"]
            if item.get("provenance") == "publisher_synonym"
        }
        langs = {}
        for language in ("en", "hi", "ta"):
            candidates = [r for r in matches if r["language"] == language]
            eligible = [r for r in candidates if r["eligible_current_policy"]]
            langs[language] = {
                "candidate_documents": [r["document_id"] for r in candidates],
                "eligible_documents": [r["document_id"] for r in eligible],
                "availability": "restricted_existing"
                if candidates and not eligible
                else "candidate_requires_aspect_review"
                if eligible
                else "no_verified_exact_association",
                "verified_aspects": [],
                "missing_or_unassessed_aspects": list(ASPECTS),
                "aspect_status": "unassessed_source_link_only",
                "structured_record_readiness": "owner_rights_and_aspect_review_required"
                if candidates
                else "source_matching_required",
            }
        output.append(
            {
                **topic,
                "verified_synonyms": [
                    {"name": value, "document": doc, "version": version}
                    for value, doc, version in sorted(synonyms)
                ],
                "candidate_association": "editorial_exact_official_url_confirmed_in_A4_metadata",
                "languages": langs,
            }
        )
    return output


def build(root):
    topics = manifest("medical-topics.json")["topics"]
    policies = manifest("patient-rights.json")
    registry = load_registry()
    records = []
    with audited_snapshot(root) as (snapshot, db, current):
        for row in db.execute(
            "SELECT f.* FROM active JOIN findings f USING(document_id,source_version,pipeline)"
        ):
            finding = quality._payload(row)
            if finding["evidence"].get("publication_type") == "patient_education":
                records.append(row_record(row, finding, current, registry))
    applicable = {policy["source"]: policy for policy in policies["source_policies"]}
    if set(record["source"] for record in records) - applicable.keys():
        raise KnowledgeError("A patient-education source lacks an E1 rights review entry.")
    for record in records:
        record["rights_policy"] = applicable[record["source"]]["id"]
        record["operation_decisions"] = {
            operation: permitted(
                applicable[record["source"]], operation, territory="IN", attribution=True
            )
            for operation in OPERATIONS
        }
    matrix = coverage(topics, records)
    before = {
        "patient_education_records": len(records),
        "eligible_patient_education": sum(r["eligible_current_policy"] for r in records),
        "topic_count": len(matrix),
        "topics_with_verified_candidate_link": sum(
            bool(t["languages"]["en"]["candidate_documents"]) for t in matrix
        ),
        "topics_with_eligible_patient_education": sum(
            bool(t["languages"]["en"]["eligible_documents"]) for t in matrix
        ),
        "verified_warning_aspects": 0,
        "verified_precaution_aspects": 0,
        "verified_india_aspects": 0,
        "verified_hindi_aspects": 0,
        "verified_tamil_aspects": 0,
        "e2_ready_after_rights_and_aspect_review": 0,
    }
    output = {
        "schema_version": 1,
        "audit_basis": snapshot["artifact_checksum"],
        "rights_decision": "pending_owner_review_no_policy_change",
        "records": records,
        "topics": matrix,
        "source_license_counts": [
            {"source": source, "license": license_id, "count": count}
            for (source, license_id), count in sorted(
                Counter((record["source"], record["rights_class"]) for record in records).items()
            )
        ],
        "quality_counts": dict(Counter(record["quality"] for record in records)),
        "currency_counts": dict(Counter(record["currency"] for record in records)),
        "before": before,
        "after": dict(before),
        "new_acquisitions": 0,
        "held_bodies_opened": 0,
        "clinical_review": "pending",
    }
    home = safe_path(root, "corpus", "patient-centric-e1")
    home.mkdir(parents=True, exist_ok=True)
    output["sha256"] = digest(canonical(output))
    _write(safe_path(home, "coverage.json"), canonical(output))
    return {key: value for key, value in output.items() if key not in {"records", "topics"}}
