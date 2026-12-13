"""Versioned source-pointer contracts. Technical review never implies clinical approval."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

VERSION = "ezcare.medical-evidence.v1"
ASPECTS = (
    "definition",
    "causes",
    "symptoms",
    "diagnostic_information",
    "management",
    "prevention",
    "warning_signs",
    "precautions",
    "population",
)
Aspect = Literal[
    "definition",
    "causes",
    "symptoms",
    "diagnostic_information",
    "management",
    "prevention",
    "warning_signs",
    "precautions",
    "population",
]
Decision = Literal["pending", "accept", "reject", "uncertain", "context-required"]
Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Number = Annotated[int, Field(strict=True, ge=0)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Source(Contract):
    document_id: str
    source: str
    source_version: str
    normalized_path: str
    normalized_hash: Hex
    raw_path: str
    raw_hash: Hex
    line: Annotated[int, Field(strict=True, ge=1)] = 1


class Range(Contract):
    start: Number
    end: Number
    sha256: Hex
    kind: Literal["qualification", "negation", "uncertainty", "population"] = "qualification"

    @model_validator(mode="after")
    def bounds(self):
        if self.start >= self.end:
            raise ValueError("A source range must have increasing character offsets.")
        return self


class Context(Contract):
    start: Number
    end: Number
    ancestors: tuple[Annotated[int, Field(strict=True, ge=1)], ...]
    section_hashes: dict[str, Hex]


class Evidence(Contract):
    contract: Literal[VERSION] = VERSION
    schema_version: Literal[1] = 1
    id: Hex
    source: Source
    section: Annotated[int, Field(strict=True, ge=1)]
    start: Number
    end: Number
    offset_basis: Literal["a4_cleaned_section_unicode_characters"]
    span_hash: Hex
    section_hash: Hex
    original_content_hash: Hex
    cleaned_content_hash: Hex
    quality_hash: Hex
    source_type: str
    collection: Literal["professional_reference", "biomedical_research", "patient_education"]
    publisher: str
    source_url: str
    attribution: str
    license: str
    license_url: str
    operations: tuple[Literal["offline_lookup", "source_context_inspection"], ...]
    published_on: str | None
    revised_on: str | None
    language: Literal["en", "hi", "ta"]
    population_review: Literal["unassessed"] = "unassessed"
    jurisdiction: str
    india_applicability: Literal["unassessed"] = "unassessed"
    qualifications: tuple[Range, ...]
    cues: tuple[Range, ...]
    context: Context
    relevance_review: Literal["per_association_pending"] = "per_association_pending"
    clinical_review: Literal["pending"] = "pending"
    withdrawal_status: Literal["none_recorded"] = "none_recorded"
    supersession_status: Literal["none_recorded"] = "none_recorded"
    source_status_live_checked: Literal[False] = False

    @model_validator(mode="after")
    def bounds(self):
        if not 0 <= self.context.start <= self.start < self.end <= self.context.end:
            raise ValueError("Evidence must fit its declared surrounding context.")
        return self


class Association(Contract):
    id: Hex
    evidence: Hex
    focus: str
    aspect: Aspect
    relevance_review: Decision = "pending"
    clinical_review: Literal["pending"] = "pending"
    triage_flags: tuple[str, ...] = ()


class Lookup(Contract):
    topic: Annotated[str, Field(min_length=1, max_length=120)]
    aspects: tuple[Aspect, ...] = ASPECTS
    sources: tuple[str, ...] = ()
    versions: tuple[str, ...] = ()
    collections: tuple[
        Literal[
            "professional_reference",
            "biomedical_research",
            "patient_education",
            "clinical_guidelines",
            "medical_references",
            "indian_healthcare",
            "medication_knowledge",
        ],
        ...,
    ] = ()
    language: Literal["en", "hi", "ta"] = "en"
    population: Literal["unspecified", "adult", "child", "pregnancy", "older"] = "unspecified"
    jurisdiction: str | None = None
    context_characters: Annotated[int, Field(strict=True, ge=0, le=100000)] = 32000
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 3
    accepted_only: bool = False
    operation: Literal["offline_lookup"] = "offline_lookup"

    @model_validator(mode="after")
    def aspect_set(self):
        if not self.aspects or len(set(self.aspects)) != len(self.aspects):
            raise ValueError("Request one or more distinct evidence aspects.")
        return self


class Terminology(Contract):
    alias: Annotated[str, Field(min_length=1, max_length=100)]
    focus: str
    relation: Literal["publisher_synonym", "broader", "narrower", "related"]
    status: Literal["proposed", "verified", "rejected"]
    evidence: Hex
    section: Annotated[int, Field(strict=True, ge=1)]
    source_range: tuple[Number, Number]
    source_range_hash: Hex
    review_status: Literal["proposed", "verified_publisher_terminology"]
    reviewer: str | None
