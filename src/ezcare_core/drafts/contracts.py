"""Versioned draft and future review-target contracts. No executable prescriptions."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

from ..intake import Observation
from ..knowledge.answers.contracts import AnswerResult
from ..triage import TriageResult

POLICY = "ezcare-draft-policy-0.3.4.1"
MODEL = "synthetic-draft-v034"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceBinding(Contract):
    actor: UUID
    session: UUID
    conversation: UUID
    profile: UUID
    profile_revision: int
    consent_epoch: int
    consent_scope: Literal["synthetic_record_storage_and_access"] = (
        "synthetic_record_storage_and_access"
    )
    intake_sha256: str
    context_sha256: str
    reports: tuple[dict, ...] = Field(max_length=2)
    evidence_sha256: str
    triage_sha256: str
    catalog_sha256: str
    policy_version: str = POLICY
    model_version: str = MODEL
    intake_model_version: Literal[
        "synthetic-intake-v033", "openai/gpt-oss-20b", "openai/gpt-oss-120b"
    ] = "synthetic-intake-v033"
    triage_policy_version: Literal["ezcare.triage.0.3.3.1"] = "ezcare.triage.0.3.3.1"
    evidence_policy_version: Literal["0.2.2-F"] = "0.2.2-F"


class CaseFact(Contract):
    label: str
    value: str | None
    origin: str
    verification: str
    uncertainty: tuple[str, ...]
    source_ref: str
    original_source: str | None = None
    original_source_ref: str | None = None
    recorded_at: str | None = None


class EvidenceLink(Contract):
    source_ref: str
    text: str
    origin: str
    uncertainty: tuple[str, ...] = ()


class FictionalProposal(Contract):
    id: str
    kind: Literal["differential", "mock_investigation", "mock_treatment"]
    text: str
    citation_id: str
    supporting_refs: tuple[str, ...]
    conflicting_refs: tuple[str, ...] = ()
    synthetic_only: Literal[True] = True
    executable: Literal[False] = False
    valid_prescription: Literal[False] = False


class ReviewTarget(Contract):
    draft_id: UUID
    version: int = Field(ge=1, le=3)
    content_sha256: str
    sources_sha256: str
    policy_version: str = POLICY
    model_version: str = MODEL
    clinician_review_required: Literal[True] = True
    review_actions_enabled: Literal[False] = False
    release_enabled: Literal[False] = False


class ClinicalDraft(Contract):
    contract: Literal["ezcare.clinical-draft.0.3.4.1"] = "ezcare.clinical-draft.0.3.4.1"
    id: UUID
    version: int = Field(ge=1, le=3)
    status: Literal["generated", "awaiting_review"] = "generated"
    lifecycle: tuple[Literal["generated", "awaiting_review"], ...] = ("generated",)
    created_at: int
    expires_at: int
    case_id: Literal["fictional-marker-v1"] = "fictional-marker-v1"
    label: Literal["SYNTHETIC CLINICAL DRAFT — NOT A DIAGNOSIS OR PRESCRIPTION"] = (
        "SYNTHETIC CLINICAL DRAFT — NOT A DIAGNOSIS OR PRESCRIPTION"
    )
    sources: SourceBinding
    clinical_case_summary: tuple[CaseFact, ...] = Field(max_length=48)
    intake_observations: tuple[Observation, ...] = Field(max_length=48)
    differential_considerations: tuple[FictionalProposal, ...] = Field(max_length=2)
    mock_investigations: tuple[FictionalProposal, ...] = Field(max_length=1)
    mock_treatment_proposals: tuple[FictionalProposal, ...] = Field(max_length=1)
    supporting_evidence: tuple[EvidenceLink, ...] = Field(max_length=48)
    conflicting_evidence: tuple[EvidenceLink, ...] = Field(max_length=48)
    allergies_and_medications: tuple[CaseFact, ...] = Field(max_length=32)
    safety_flags: tuple[str, ...]
    missing_information: tuple[str, ...]
    uncertainty: tuple[str, ...]
    triage: TriageResult
    grounded_evidence: AnswerResult
    educational_reference: AnswerResult | None = None
    educational_reference_generation: str | None = None
    review_target: ReviewTarget
    patient_delivery_enabled: Literal[False] = False
    clinical_execution_enabled: Literal[False] = False

    @model_validator(mode="after")
    def source_bound(self):
        from ..knowledge.documents import canonical, digest

        evidence = AnswerResult.model_validate(self.grounded_evidence.model_dump())
        if self.educational_reference is not None:
            AnswerResult.model_validate(self.educational_reference.model_dump())
            if (
                not self.educational_reference_generation
                or len(self.educational_reference_generation) != 64
            ):
                raise ValueError("Educational reference needs its exact index generation.")
        statements = (
            {s.citation_id: s.text for s in evidence.answer.statements} if evidence.answer else {}
        )
        refs = {r.source_ref for r in self.supporting_evidence}
        conflicts = {r.source_ref for r in self.conflicting_evidence}
        for proposal in (
            *self.differential_considerations,
            *self.mock_investigations,
            *self.mock_treatment_proposals,
        ):
            if (
                statements.get(proposal.citation_id) != proposal.text
                or not proposal.supporting_refs
                or not set(proposal.supporting_refs) <= refs
                or not set(proposal.conflicting_refs) <= conflicts
            ):
                raise ValueError(
                    "Draft proposal requires exact source wording and case provenance."
                )
        if (
            self.review_target.draft_id != self.id
            or self.review_target.version != self.version
            or self.review_target.sources_sha256
            != digest(canonical(self.sources.model_dump(mode="json")))
        ):
            raise ValueError("Review target must bind this exact draft and sources.")
        if self.status != self.lifecycle[-1] or self.lifecycle not in {
            ("generated",),
            ("generated", "awaiting_review"),
        }:
            raise ValueError("Unsupported lifecycle transition.")
        if self.review_target.content_sha256 != digest(canonical(self.content())):
            raise ValueError("Review target must bind exact clinical content.")
        return self

    def content(self):
        return self.model_dump(mode="json", exclude={"status", "lifecycle", "review_target"})

    @model_serializer(mode="wrap")
    def legacy_content(self, handler):
        value = handler(self)
        if self.educational_reference is None:
            value.pop("educational_reference", None)
            value.pop("educational_reference_generation", None)
        return value


class DraftReference(Contract):
    id: UUID
    version: int = Field(ge=1, le=3)
    content_sha256: str
    expires_at: int


class DraftOutcome(Contract):
    status: Literal["generated", "abstained"]
    reference: DraftReference | None = None
    missing_information: tuple[str, ...] = ()
    uncertainty: tuple[str, ...] = ()
    patient_delivery_enabled: Literal[False] = False

    @model_validator(mode="after")
    def coherent(self):
        if (self.status == "generated") != (self.reference is not None):
            raise ValueError("Only generated drafts have references.")
        return self
