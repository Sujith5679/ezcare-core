"""Finite E request, budget and candidate contracts."""

from dataclasses import dataclass
from typing import NotRequired, TypedDict

from ..documents import canonical, digest
from ..registry import KnowledgeError

VERSION = "ezcare.knowledge.acquisition.v1"
TOPICS = (
    "glaucoma",
    "maternal-health",
    "hand-hygiene",
    "nursing-fundamentals",
    "patient-safety",
    "fixture-education",
)
CATEGORIES = (
    "topic",
    "collection",
    "patient_education",
    "guideline",
    "warning",
    "contraindication",
    "population",
    "jurisdiction",
    "language",
    "currency",
    "source",
)
COLLECTIONS = (
    "patient_education",
    "clinical_guidelines",
    "medical_references",
    "indian_healthcare",
    "biomedical_research",
    "medication_knowledge",
)
LANGUAGES = ("en", "hi", "ta", "es")
JURISDICTIONS = ("international", "IN", "US", "AU", "NZ")
PATIENT_TOPICS = frozenset(f"topic-{index:03d}" for index in range(1, 101))
D_CODES = {
    "unavailable_collection": "collection",
    "missing_required_collection_coverage": "collection",
    "missing_evidence_aspect": "topic",
    "missing_qualification_cue": "warning",
    "missing_identifier_source_association": "source",
    "language_support_unverified": "language",
    "ambiguous_terminology": "topic",
    "no_eligible_candidates": "topic",
    "parent_token_budget_exhausted": "topic",
    "qualification_cue_outside_context_budget": "warning",
}
D_OUTCOMES = {
    "retrieved_unassessed",
    "insufficient_evidence",
    "clarification_required",
    "unsupported_scope",
    "review_required",
    "execution_failure",
}


@dataclass(frozen=True)
class Gap:
    topic: str
    category: str
    collection: str
    language: str = "en"
    jurisdiction: str = "international"
    signal: str = "manual"
    outcome: str = "insufficient_evidence"

    def __post_init__(self):
        if (
            self.topic not in (*TOPICS, *PATIENT_TOPICS)
            or self.category not in CATEGORIES
            or self.collection not in COLLECTIONS
            or self.language not in LANGUAGES
            or self.jurisdiction not in JURISDICTIONS
            or self.signal not in {"manual", *D_CODES}
            or self.outcome not in D_OUTCOMES
        ):
            raise KnowledgeError("The gap must use the approved non-identifying taxonomy.")

    @property
    def id(self):
        return digest(
            canonical(
                [1, self.topic, self.category, self.collection, self.language, self.jurisdiction]
            )
        )

    @property
    def priority(self):
        return (
            "priority_review"
            if self.category
            in {
                "patient_education",
                "guideline",
                "warning",
                "contraindication",
                "jurisdiction",
                "language",
            }
            else "routine_review"
        )


def from_retrieval(outcome, *, topic, collection, language="en", jurisdiction="international"):
    """Consume only D's allowlisted outcome and gap signals, never its text or identifiers."""
    status = outcome.get("outcome")
    if type(status) is not str or status not in D_OUTCOMES:
        raise KnowledgeError("The D receipt lacks a recognized outcome.")
    gaps = outcome.get("gaps")
    if (
        not isinstance(gaps, list)
        or len(gaps) > 64
        or any(not isinstance(row, dict) for row in gaps)
    ):
        raise KnowledgeError("The D receipt has an invalid gap list.")
    codes = [
        row["code"] for row in gaps if isinstance(row.get("code"), str) and row["code"] in D_CODES
    ]
    stop = outcome.get("stop_reason")
    signal = codes[0] if codes else stop if isinstance(stop, str) and stop in D_CODES else "manual"
    return Gap(
        topic, D_CODES.get(signal, "topic"), collection, language, jurisdiction, signal, status
    )


@dataclass(frozen=True)
class Limits:
    requests: int = 8
    sources: int = 4
    candidates: int = 8
    artifact_bytes: int = 16 * 1024**2
    storage_bytes: int = 2 * 1024**2
    parse_seconds: float = 8.0
    processing_seconds: float = 18.0
    transitions: int = 24
    deadline_seconds: float = 25.0

    def __post_init__(self):
        caps = (
            (self.requests, 16),
            (self.sources, 8),
            (self.candidates, 12),
            (self.artifact_bytes, 24 * 1024**2),
            (self.storage_bytes, 8 * 1024**2),
            (self.transitions, 32),
        )
        if (
            any(type(x) is not int or not 1 <= x <= maximum for x, maximum in caps)
            or self.storage_bytes < 64 * 1024
            or not 0.05 <= self.parse_seconds <= 15
            or not 0.05 <= self.processing_seconds <= 30
            or not 0.05 <= self.deadline_seconds <= 45
        ):
            raise KnowledgeError("The acquisition budget falls outside E's bounded offline limits.")


@dataclass(frozen=True)
class Item:
    document: str
    version: str
    source: str
    license: str
    kind: str
    language: str
    jurisdiction: str
    bytes_to_verify: int
    status: str
    fixture: str = ""

    @property
    def id(self):
        return digest(canonical([1, self.document, self.version]))


class State(TypedDict):
    gap: Gap
    coverage: NotRequired[str]
    sources: NotRequired[list[dict]]
    selected: NotRequired[list[Item]]
    inventory: NotRequired[list[dict]]
    outcome: NotRequired[str]
    trace: NotRequired[list[str]]
