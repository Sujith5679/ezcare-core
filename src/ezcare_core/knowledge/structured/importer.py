"""Import the accepted recovery cohort as pointers, not medical text or approvals."""

import json
from collections import Counter

from ..controlled import recovery
from ..documents import canonical, digest
from ..pipeline import _bounded
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from .authority import Authority
from .contracts import VERSION, Association
from .store import Store


def inputs(root):
    home = safe_path(root, "corpus", "recovery-e1.2")
    receipt = json.loads(_bounded(safe_path(home, "results.json"), 65536))
    selected = _bounded(safe_path(home, "selected-corpus.json"), 2 * 1024**2)
    return {
        "a4": receipt["a4_authority"],
        "evidence_sha256": receipt["artifacts"]["evidence.jsonl"]["sha256"],
        "selected_sha256": digest(selected),
        "topics_sha256": digest((PROJECT_ROOT / "data/registry/medical-topics.json").read_bytes()),
        "focus_sha256": digest((PROJECT_ROOT / "data/registry/recovery-focus.json").read_bytes()),
    }


def validate_inputs(root, meta):
    if inputs(root) != meta["inputs"]:
        raise KnowledgeError(
            "The structured import manifests changed; rebuild requires owner review."
        )


def build(root):
    recovery.verify(root)
    pins = inputs(root)
    home = safe_path(root, "corpus", "recovery-e1.2")
    raw = _bounded(safe_path(home, "evidence.jsonl"), 8 * 1024**2)
    if digest(raw) != pins["evidence_sha256"]:
        raise KnowledgeError("Recovery evidence differs from its accepted import pin.")
    rows = [json.loads(line) for line in raw.splitlines()]
    if len(rows) != 396 or len({row["document"] for row in rows}) != 124:
        raise KnowledgeError("E2 is restricted to the accepted 124-document, 396-span cohort.")
    focus, topics = recovery.configuration()
    topics_by_id = {row["id"]: row for row in topics}
    focuses = []
    for item in focus["focuses"]:
        name = (
            topics_by_id[item["catalogue_links"][0]]["name"]
            if item["link_relation"] == "engineering_label_equivalence"
            else item["id"].replace("-", " ").capitalize()
        )
        focuses.append(
            item | {"name": name, "terminology_status": "engineering_scope_not_verified_synonyms"}
        )
    records, associations, unresolved = [], [], []
    with Authority(root, pins["a4"]) as authority:
        for row in rows:
            record, missing = authority.import_record(row)
            records.append(record)
            if missing:
                unresolved.append(record.id)
            doc, _, _, safe = authority.load(record.source, record.quality_hash)
            excerpt = safe[record.section][record.start : record.end]
            for mapping in row["mappings"]:
                flags = []
                view = next(f for f in focuses if f["id"] == mapping["focus"])
                if not recovery.term_pattern(view["terms"]).search(excerpt):
                    flags.append("topic_anchor_missing_in_exact_span")
                if not recovery.term_pattern(view["terms"]).search(doc["title"]):
                    flags.append("source_title_scope_requires_relevance_review")
                if record.cues:
                    flags.append("population_negation_or_uncertainty_requires_review")
                if missing:
                    flags.append("required_context_unavailable")
                if view["link_relation"] != "engineering_label_equivalence":
                    flags.append("non_equivalent_catalogue_scope")
                aspect = (
                    "management" if mapping["aspect"] == "general_management" else mapping["aspect"]
                )
                identity = digest(canonical([VERSION, record.id, mapping["focus"], aspect]))
                associations.append(
                    Association(
                        id=identity,
                        evidence=record.id,
                        focus=mapping["focus"],
                        aspect=aspect,
                        triage_flags=tuple(flags),
                    )
                )
    if len(associations) != 808:
        raise KnowledgeError("The accepted recovery association count differs from E2 scope.")
    meta = {
        "contract": VERSION,
        "base_revision": "a5a3f9d",
        "inputs": pins,
        "evidence_records": len(records),
        "associations": len(associations),
        "clinical_review": "pending",
        "verified_synonyms": 0,
        "mode": "offline_candidate_registry",
    }
    with Store(root, writable=True) as store:
        created = store.initialize(meta, topics, focuses, records, associations)
    return meta | {
        "created": created,
        "unresolved_context_records": len(unresolved),
        "queue_priority_associations": sum(
            a.aspect in {"warning_signs", "precautions"} for a in associations
        ),
        "warning_records": sum(
            any(a.evidence == r.id and a.aspect == "warning_signs" for a in associations)
            for r in records
        ),
        "precaution_records": sum(
            any(a.evidence == r.id and a.aspect == "precautions" for a in associations)
            for r in records
        ),
        "triage_flags": dict(Counter(flag for a in associations for flag in a.triage_flags)),
    }
