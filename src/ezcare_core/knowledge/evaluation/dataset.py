"""Audit the immutable E3 suite and prepare blinded, source-linked review forms."""

import json
import re
from collections import Counter
from itertools import combinations

from ..documents import canonical, digest
from ..eligibility import Eligibility, Scope, permit
from ..registry import KnowledgeError, safe_path
from ..selection.evaluation import families
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store
from .contracts import Assessment


def validate_partition(suite):
    partition, groups = suite["source_partition"], suite["source_families"]
    if set(partition) != set(groups):
        raise KnowledgeError("Family and source partition identities differ.")
    seen = {}
    for document, family in groups.items():
        part = partition[document]
        if part not in {"development", "frozen"} or (family in seen and seen[family] != part):
            raise KnowledgeError("Publication family crosses development/frozen partitions.")
        seen[family] = part
    ids = set()
    for question in suite["questions"]:
        if question["id"] in ids or question["partition"] not in {"development", "frozen"}:
            raise KnowledgeError("Duplicate question or invalid partition.")
        ids.add(question["id"])
        allowed = question["allowed_sources"]
        if len(allowed) != len(set(allowed)) or any(
            partition.get(d) != question["partition"] for d in allowed
        ):
            raise KnowledgeError("A query contains sources from another partition.")
        if set(question["source_versions"]) != set(allowed) or any(
            not isinstance(v, str) or not v.strip() for v in question["source_versions"].values()
        ):
            raise KnowledgeError("Every permitted source must have an exact version.")
    return True


def query_scope(suite, question_id, partition):
    validate_partition(suite)
    question = next((q for q in suite["questions"] if q["id"] == question_id), None)
    if question is None or question["partition"] != partition:
        raise KnowledgeError("Question is outside the authorized partition.")
    return question


def publication_pairs(sources, partition):
    """Proposed leakage flags; never automatic repartitioning or independent clearance."""
    grouped = families(sources)
    rows = []
    for left, right in combinations(sources, 2):
        signals = []
        if grouped[left["id"]] == grouped[right["id"]]:
            signals.append("existing_conservative_family")
        # Namespace identifiers to avoid accidental DOI/PMID cross-type collisions.
        for kind in set(left.get("identifiers", {})) & set(right.get("identifiers", {})):
            a, b = (
                str(left["identifiers"][kind]).casefold().strip(),
                str(right["identifiers"][kind]).casefold().strip(),
            )
            a, b = a.removeprefix("https://doi.org/"), b.removeprefix("https://doi.org/")
            if a and a == b:
                signals.append("same_identifier:" + kind)
        if signals:
            rows.append(
                {
                    "sources": [left["id"], right["id"]],
                    "signals": signals,
                    "cross_partition": partition[left["id"]] != partition[right["id"]],
                    "independent_decision": None,
                }
            )
    return rows


def audit(suite, investigation):
    validate_partition(suite)
    templates = Counter(
        re.sub(re.escape(q["focus"].replace("-", " ")), "{topic}", q["query"])
        for q in suite["questions"]
    )
    pairs = publication_pairs(investigation["sources"], suite["source_partition"])
    return {
        "contract": "ezcare.dataset-audit.e4.1",
        "questions": len(suite["questions"]),
        "partitions": dict(Counter(q["partition"] for q in suite["questions"])),
        "kinds": dict(Counter(q["kind"] for q in suite["questions"])),
        "distinct_wording_templates": len(templates),
        "unavailable_cells": [q["id"] for q in suite["questions"] if not q["allowed_sources"]],
        "null_judgments": sum(q["judgments"] is None for q in suite["questions"]),
        "publication_pairs": pairs,
        "all_publication_pairs": len(investigation["sources"])
        * (len(investigation["sources"]) - 1)
        // 2,
        "source_families": len(set(suite["source_families"].values())),
        "independent_leakage_clearance": False,
        "limitations": [
            "Template-driven evidence-location queries lack independently tested realism.",
            "Ambiguous MS/PAH questions are repeated across unrelated topics.",
            "No explicit independently judged missing-evidence class or hard-negative labels.",
            "Warning/precaution category is an intent, not a relevance judgment.",
            "No independently reviewed language, population or India-applicability labels.",
            "Metadata similarity cannot exclude uncatalogued publication, translation or series relationships.",
        ],
    }


def adjudication_packet(root, suite):
    """No source bodies or agent-proposed dispositions enter the blinded packet."""
    validate_partition(suite)
    rows = []
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        generation = digest(canonical(store.queue()))
        with Authority(root, meta["inputs"]["a4"]) as access:
            cache = {}
            for entry in store.queue():
                record, lifecycle, revision = store.evidence(entry["evidence"])
                permit(record, entry["decision"], lifecycle, Scope(operation="source_context"))
                if record.id not in cache:
                    resolution = Eligibility(access).check(
                        record,
                        entry["decision"],
                        lifecycle,
                        scope=Scope(operation="source_context"),
                    )
                    cache[record.id] = resolution
                rows.append(
                    {
                        "association": entry["id"],
                        "focus": entry["focus"],
                        "aspect": entry["aspect"],
                        "priority": 0 if entry["aspect"] in {"warning_signs", "precautions"} else 1,
                        "partition": suite["source_partition"][record.source.document_id],
                        "evidence": record.model_dump(mode="json"),
                        "revision": revision,
                        "permitted_context": cache[record.id],
                        "assessment": Assessment().model_dump(),
                        "independent_reviewer": None,
                        "review_receipt": None,
                        "technical_decision_applied": False,
                        "clinical_approval": None,
                    }
                )
        # New authority instance and fresh queue; no persistent authority cache.
        with Authority(root, meta["inputs"]["a4"]) as final:
            for evidence_id in cache:
                record, lifecycle, _ = store.evidence(evidence_id)
                Eligibility(final).check(
                    record, lifecycle=lifecycle, scope=Scope(operation="source_context")
                )
    with Store(root) as current:
        if digest(canonical(current.queue())) != generation:
            raise KnowledgeError("Review generation changed while preparing the packet.")
    return {
        "contract": "ezcare.independent-adjudication.e4.1",
        "generation": generation,
        "questions_sha256": digest(canonical(suite)),
        "association_forms": sorted(rows, key=lambda r: (r["priority"], r["association"])),
        "question_forms": [
            {
                "question": q["id"],
                "partition": q["partition"],
                "allowed_sources": q["source_versions"],
                "expected_aspects": None,
                "relevant_spans": None,
                "hard_negatives": None,
                "missing_evidence": "unresolved",
                "independent_reviewer": None,
            }
            for q in suite["questions"]
        ],
        "review_instructions": [
            "Review source versions, exact section/Unicode offsets, hash and permitted section/ancestor context.",
            "Use structured inspect <evidence-id> --context for fresh, permitted original wording only.",
            "Use one partition per reviewer session; frozen labels must not be exposed to development tuning.",
            "Review direct topic/aspect relevance and all eight assessment dimensions independently.",
            "Judge all equivalent candidate units and explicit hard negatives; unresolved is not absent.",
            "Required warning, precaution and population spans need independent exact-source labels.",
            "Do not infer Indian applicability, repair foreign instructions, or turn agent proposals into ground truth.",
            "A second independent reviewer resolves disagreements; technical decisions use separate owner receipts.",
        ],
        "independent_labels_created": 0,
    }


def load_inputs(root):
    suite = json.loads(safe_path(root, "evaluation", "selection", "e3-suite.json").read_bytes())
    investigation = json.loads(
        safe_path(root, "corpus", "selection-e3", "investigation.json").read_bytes()
    )
    return suite, investigation


def preflight_judgments(root, manifest, phase, adjudication, receipt, *, authority=Authority):
    """Validate every medical label and locator before opening a retrieval reader."""
    from .authorization import medical_evaluation_gate
    from .contracts import Judgments

    medical_evaluation_gate(adjudication)
    if (
        receipt.get("adjudication_sha256") != digest(canonical(adjudication))
        or adjudication.get("dataset_sha256") != manifest["suite_payload_sha256"]
        or adjudication.get("generation") != manifest["review_generation"]
    ):
        raise KnowledgeError("Medical judgments do not match the approved dataset/generation.")
    rows = [Judgments.model_validate(row) for row in adjudication.get("judgments", [])]
    expected = {q["id"]: q for q in phase["evaluation_questions"]}
    if len(rows) != len(expected) or {r.question for r in rows} != set(expected):
        raise KnowledgeError("Medical judgments have duplicate, missing or extra questions.")
    sources = {s["source"]["document_id"]: s for s in manifest["source_identities"]}
    with authority(root, manifest["source_authority"]["a4"]) as access:
        for row in rows:
            if (
                row.origin != "independent"
                or not row.reviewer
                or not row.receipt_sha256
                or row.dataset_sha256 != manifest["suite_payload_sha256"]
                or row.generation != manifest["review_generation"]
                or not row.exhaustive_pool_reviewed
                or row.missing_evidence == "unresolved"
            ):
                raise KnowledgeError("Independent medical adjudication is incomplete.")
            q = expected[row.question]
            for item in row.items:
                if (
                    item.grade is None
                    or item.hard_negative is None
                    or not item.context_reviewed
                    or not item.aspects_reviewed
                    or any(v is None for v in item.assessment.model_dump().values())
                ):
                    raise KnowledgeError(
                        "Medical assessment dimensions or applicability are unreviewed."
                    )
                span = item.span
                if (
                    q["source_versions"].get(span.document) != span.version
                    or span.document not in q["allowed_sources"]
                ):
                    raise KnowledgeError(
                        "Gold evidence crosses its allowed source/version partition."
                    )
                source = sources[span.document]
                _, _, allowed, safe = access.load(source["source"], source["quality_hash"])
                text = safe.get(span.section)
                if (
                    span.section not in allowed
                    or text is None
                    or span.end > len(text)
                    or digest(text[span.start : span.end].encode()) != span.sha256
                ):
                    raise KnowledgeError("Gold source span/hash is not currently permitted.")
                valid_hashes = {digest(text.encode()) for text in safe.values()}
                if not set(item.required_context).issubset(valid_hashes):
                    raise KnowledgeError("Gold required context is outside the permitted source.")
    return {row.question: row for row in rows}
