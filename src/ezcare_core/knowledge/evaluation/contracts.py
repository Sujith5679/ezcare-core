"""Separate source integrity, relevance adjudication and clinical validity."""

from typing import Annotated, Literal

from pydantic import Field, model_validator

from ..structured.contracts import Contract, Hex

Count = Annotated[int, Field(strict=True, ge=0)]


class Span(Contract):
    document: str
    version: str
    section: Annotated[int, Field(strict=True, ge=1)]
    start: Count
    end: Count
    sha256: Hex

    @model_validator(mode="after")
    def bounds(self):
        if self.start >= self.end:
            raise ValueError("An evidence span must have increasing Unicode character offsets.")
        return self


class Assessment(Contract):
    """A blank review form; cues and proposed decisions never fill these fields."""

    topic: Literal["direct", "incidental", "unrelated", "uncertain"] | None = None
    aspect: Literal["direct", "incidental", "unrelated", "uncertain"] | None = None
    stance: Literal["supporting", "contradictory", "neutral", "uncertain"] | None = None
    population: Literal["matches", "restricted", "mismatch", "uncertain"] | None = None
    jurisdiction: Literal["matches", "foreign_qualified", "mismatch", "uncertain"] | None = None
    negation: Literal["present", "absent", "uncertain"] | None = None
    uncertainty: Literal["present", "absent", "uncertain"] | None = None
    context: Literal["sufficient", "insufficient", "external_dependency", "uncertain"] | None = None


class Judgment(Contract):
    evidence: str
    span: Span
    grade: Annotated[int, Field(strict=True, ge=0, le=3)] | None = None
    aspects: tuple[Literal["warning_signs", "precautions", "population"], ...] = ()
    hard_negative: bool | None = None
    required_context: tuple[Hex, ...] = ()
    assessment: Assessment = Assessment()
    aspects_reviewed: bool = False
    context_reviewed: bool = False


class Judgments(Contract):
    contract: Literal["ezcare.retrieval-judgments.e4.1"] = "ezcare.retrieval-judgments.e4.1"
    question: str
    dataset_sha256: Hex
    generation: Hex
    origin: Literal["pending", "agent_proposal", "independent", "synthetic"] = "pending"
    reviewer: str | None = None
    receipt_sha256: Hex | None = None
    exhaustive_pool_reviewed: bool = False
    missing_evidence: Literal["present", "absent", "unresolved"] = "unresolved"
    items: tuple[Judgment, ...] = ()
    clinical_validity: Literal["not_assessed"] = "not_assessed"

    @model_validator(mode="after")
    def consistency(self):
        if len({row.evidence for row in self.items}) != len(self.items):
            raise ValueError("Evidence judgments must be unique within a question.")
        if any(row.hard_negative and row.grade not in (0, None) for row in self.items):
            raise ValueError("A hard negative cannot also be relevant.")
        if self.missing_evidence == "absent" and any(row.grade for row in self.items):
            raise ValueError("Absent-evidence judgments cannot contain positive relevance.")
        return self


class Hit(Contract):
    evidence: str
    span: Span
    context_hashes: tuple[Hex, ...] = ()
    context_spans: tuple[Span, ...] = ()


def assessment_checks(assessment):
    """Deterministic form checks, deliberately not a medical relevance classifier."""
    value = Assessment.model_validate(assessment)
    incomplete = [key for key, item in value.model_dump().items() if item is None]
    holds = []
    if value.topic in {"incidental", "unrelated", "uncertain"}:
        holds.append("topic_requires_review")
    if value.aspect in {"incidental", "unrelated", "uncertain"}:
        holds.append("aspect_requires_review")
    if value.context in {"insufficient", "external_dependency", "uncertain"}:
        holds.append("context_insufficient")
    if value.population in {"restricted", "mismatch", "uncertain"}:
        holds.append("population_qualification_required")
    if value.jurisdiction in {"foreign_qualified", "mismatch", "uncertain"}:
        holds.append("jurisdiction_qualification_required")
    return {"unfilled_fields": incomplete, "review_holds": holds, "approval_created": False}
