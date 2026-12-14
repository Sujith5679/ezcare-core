"""Rank and source-span metrics with explicit adjudication denominators."""

import math

from ..registry import KnowledgeError
from .contracts import Hit, Judgments


def union_length(intervals):
    end, total = -1, 0
    for left, right in sorted(intervals):
        total += max(0, right - max(left, end))
        end = max(end, right)
    return total


def span_coverage(expected, hits, *, delivered=True):
    intervals = []
    for hit in hits:
        for span in (hit.context_spans or (hit.span,)) if delivered else (hit.span,):
            if (span.document, span.version, span.section) == (
                expected.document,
                expected.version,
                expected.section,
            ):
                left, right = max(span.start, expected.start), min(span.end, expected.end)
                if left < right:
                    intervals.append((left, right))
    return union_length(intervals) / (expected.end - expected.start)


def score(judgments, hits, *, dataset_sha256, generation, outcome="evidence", synthetic=False):
    """Score evidence units, collapsing repeated chunks of the same judged unit.

    Unknown retrieved units invalidate semantic scoring, rather than being silently
    treated as irrelevant. Exhaustive pool review is required for recall/absence.
    Clinical validity is never inferred from relevance or structural checks.
    """
    labels = Judgments.model_validate(judgments) if judgments is not None else None
    hits = [Hit.model_validate(hit) for hit in hits]
    if labels is not None and (
        labels.dataset_sha256 != dataset_sha256 or labels.generation != generation
    ):
        raise KnowledgeError("Judgment dataset or authority generation changed.")
    structural = {
        "returned_chunks": len(hits),
        "unique_evidence_units": len({hit.evidence for hit in hits}),
        "clinical_validity": None,
    }
    reason = None
    if outcome not in {"evidence", "candidate_evidence", "missing_evidence"}:
        reason = "structural_failure"
    elif labels is None or labels.origin in {"pending", "agent_proposal"}:
        reason = "independent_judgments_missing"
    elif labels.origin == "synthetic" and (
        not synthetic
        or any(not hit.span.document.startswith("synthetic:") for hit in hits)
        or any(not item.span.document.startswith("synthetic:") for item in labels.items)
    ):
        reason = "synthetic_labels_cannot_score_medical_evidence"
    elif labels.origin == "independent" and (not labels.reviewer or not labels.receipt_sha256):
        reason = "independent_review_provenance_missing"
    elif not labels.exhaustive_pool_reviewed or labels.missing_evidence == "unresolved":
        reason = "incomplete_pool_or_availability_review"
    elif any(row.grade is None or row.hard_negative is None for row in labels.items):
        reason = "unadjudicated_relevance_or_negative"
    elif labels.origin == "independent" and any(
        not row.aspects_reviewed
        or not row.context_reviewed
        or any(value is None for value in row.assessment.model_dump().values())
        for row in labels.items
    ):
        reason = "incomplete_independent_assessment"
    if reason:
        return {"structural": structural, "semantic": None, "not_scored": reason}
    by_id = {row.evidence: row for row in labels.items}
    if any(hit.evidence not in by_id for hit in hits):
        return {"structural": structural, "semantic": None, "not_scored": "unjudged_hit"}
    for hit in hits:
        target = by_id[hit.evidence].span
        if (hit.span.document, hit.span.version, hit.span.section) != (
            target.document,
            target.version,
            target.section,
        ) or not max(hit.span.start, target.start) < min(hit.span.end, target.end):
            raise KnowledgeError("Retrieved evidence identity does not overlap its judged source.")
    unique = list(dict.fromkeys(hit.evidence for hit in hits))
    relevant = {row.evidence for row in labels.items if row.grade > 0}
    values = {}
    for k in (5, 10, 20):
        found = len(set(unique[:k]) & relevant)
        values[f"recall@{k}"] = found / len(relevant) if relevant else None
        if k != 20:
            values[f"precision@{k}"] = found / k
    values["mrr"] = next((1 / rank for rank, key in enumerate(unique, 1) if key in relevant), 0)
    dcg = sum((2 ** by_id[key].grade - 1) / math.log2(i + 2) for i, key in enumerate(unique[:10]))
    ideal = sum(
        (2**grade - 1) / math.log2(i + 2)
        for i, grade in enumerate(sorted((row.grade for row in labels.items), reverse=True)[:10])
    )
    values["ndcg@10"] = dcg / ideal if ideal else None
    positive = [row for row in labels.items if row.grade > 0]
    values["representation_span_recall"] = (
        sum(span_coverage(row.span, hits, delivered=False) for row in positive) / len(positive)
        if positive
        else None
    )
    for name, aspect in (
        ("evidence_span_recall", None),
        ("warning_sign_recall", "warning_signs"),
        ("precaution_recall", "precautions"),
        ("population_qualification_coverage", "population"),
    ):
        rows = [
            row
            for row in labels.items
            if row.grade > 0 and (aspect is None or aspect in row.aspects)
        ]
        values[name] = (
            sum(span_coverage(row.span, hits) for row in rows) / len(rows) if rows else None
        )
    values["hard_negative_retrieval_rate@10"] = (
        sum(by_id[key].hard_negative for key in unique[:10]) / min(10, len(unique))
        if unique
        else 0.0
    )
    # Required context belongs to each evidence unit; another hit cannot lend it context.
    context_rows = [row for row in labels.items if row.evidence in unique and row.required_context]
    values["context_completeness"] = (
        sum(
            set(row.required_context).issubset(
                {sha for hit in hits if hit.evidence == row.evidence for sha in hit.context_hashes}
            )
            for row in context_rows
        )
        / len(context_rows)
        if context_rows
        else None
    )
    # An integrity failure or deadline is not a correct missing-evidence outcome.
    values["correct_missing_evidence"] = (
        int(not hits and outcome == "missing_evidence")
        if labels.missing_evidence == "absent"
        else None
    )
    return {
        "structural": structural,
        "semantic": values,
        "not_scored": None,
        "denominators": {
            "relevant_evidence_units": len(relevant),
            "judged_pool": len(by_id),
            "returned_context_units": len(context_rows),
        },
    }
