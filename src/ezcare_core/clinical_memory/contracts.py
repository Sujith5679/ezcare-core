"""Versioned memory/context contracts. Client input cannot assert clinical verification."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..api.schemas import Input

SCOPE = "synthetic_record_storage_and_access"
NOTICE = "synthetic-clinical-memory-v1"
Category = Literal[
    "demographics",
    "medical_history",
    "allergies",
    "current_medications",
    "previous_medications",
    "symptom_assessment",
    "report_finding",
    "document_reference",
    "observation",
    "risk_factors",
]
Origin = Literal["patient_reported", "extracted", "ai_inference", "clinician_verified"]


class ProfileCreate(Input):
    operation_id: UUID
    label: str = Field(min_length=10, max_length=80, pattern=r"^SYNTHETIC [\w .-]+$")
    synthetic: Literal[True]


class SelectProfile(Input):
    profile_id: UUID | None


class Mutation(Input):
    profile_id: UUID
    operation_id: UUID
    expected_revision: int = Field(strict=True, ge=0, le=2**31 - 1)


class ConsentChange(Mutation):
    action: Literal["grant", "revoke"]
    notice_version: Literal["synthetic-clinical-memory-v1"]


class FactWrite(Mutation):
    fact_id: UUID | None = None
    category: Category
    key: str = Field(min_length=1, max_length=60, pattern=r"^[a-z][a-z0-9_]*$")
    value: str = Field(min_length=1, max_length=1000)
    origin: Literal["patient_reported", "extracted", "ai_inference"]
    source: str = Field(min_length=1, max_length=1000)
    source_ref: str = Field(min_length=1, max_length=250, pattern=r"^synthetic:[^\r\n]+$")
    uncertainty: Literal["unverified", "needs_confirmation", "unknown"] = "unverified"
    observed_at: datetime | None = None
    review_after: datetime | None = None
    source_expires_at: datetime | None = None
    tags: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("observed_at", "review_after", "source_expires_at")
    @classmethod
    def timezone_required(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Use a timestamp with timezone.")
        return value

    @field_validator("tags")
    @classmethod
    def bounded_tags(cls, values):
        if any(not v.isascii() or not v.isalpha() or len(v) > 30 for v in values):
            raise ValueError("Use short English relevance tags.")
        return sorted(set(v.casefold() for v in values))

    @field_validator("value", "source")
    @classmethod
    def visible(cls, value):
        if not value.strip() or any(ord(c) < 32 and c not in "\n\t" for c in value):
            raise ValueError("Use visible synthetic wording.")
        return value.strip()


class DeleteFact(Mutation):
    fact_id: UUID


class SaveIntake(Mutation):
    conversation_id: UUID
    revision: int = Field(strict=True, ge=0)
    fields: list[
        Literal["medical_history", "allergies", "medications", "risk_factors", "symptoms"]
    ] = Field(min_length=1, max_length=5)


class MemoryFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    profile_id: UUID
    fact_id: UUID
    revision: int
    category: Category
    key: str
    value: str
    origin: Origin
    source: str
    source_ref: str
    uncertainty: str
    verification: Literal["unverified", "review_required", "verified_simulated"]
    recorded_at: datetime
    observed_at: datetime
    review_after: datetime | None
    source_expires_at: datetime | None
    tags: list[str]
    consent_scope: Literal["synthetic_record_storage_and_access"]
    consent_epoch: int

    @field_validator("observed_at", mode="before")
    @classmethod
    def postgres_timestamp(cls, value):
        # PostgreSQL's timestamp text may use a +00 offset. Parse that exact
        # stored instant, then emit the contract's ISO timestamp on serialization.
        return datetime.fromisoformat(value) if isinstance(value, str) else value


class ContextItem(BaseModel):
    fact: MemoryFact
    stale: bool
    conflicting: bool
    confirmation_required: bool = True
    source_unavailable: bool


class PatientContext(BaseModel):
    contract: Literal["ezcare.clinical-context.0.3.2.1"] = "ezcare.clinical-context.0.3.2.1"
    profile_id: UUID
    revision: int
    consent_epoch: int
    items: list[ContextItem]
    missing: list[str]
    truncated: bool
    patient_delivery_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False
