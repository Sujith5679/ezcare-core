"""Source-bound identity and extracted-instruction contracts; no prescribing contract."""

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from ..knowledge.answers.contracts import AnswerResult
from ..knowledge.realtime.contracts import Citation, Context
from ..knowledge.structured.contracts import Contract


class Medicine(Contract):
    id: str = Field(min_length=1, max_length=120)
    brand: str = Field(min_length=1, max_length=120)
    generic: str = Field(min_length=1, max_length=240)
    composition: tuple[str, ...] = Field(min_length=1, max_length=6)
    strength: str = Field(min_length=1, max_length=100)
    form: str = Field(min_length=1, max_length=80)
    fictional: bool
    identity_verified: bool = False
    permitted: Literal[True] = True
    valid_until: datetime
    citation: Citation
    context: Context
    education_sources: tuple[str, ...] = ()

    @model_validator(mode="after")
    def binding(self):
        if (
            len(self.context.text) > 4000
            or any(not 1 <= len(c) <= 120 for c in self.composition)
            or len(self.education_sources) > 5
        ):
            raise ValueError("Reference metadata budget exceeded.")
        if self.citation.span != self.context.span or not self.composition:
            raise ValueError("Identity requires a complete bound reference label.")
        if not all(
            v and v in self.context.text
            for v in (self.brand, self.generic, self.strength, self.form, *self.composition)
        ):
            raise ValueError("Identity fields must occur verbatim in the reference label.")
        if self.valid_until.tzinfo is None:
            raise ValueError("Reference expiry requires a timezone.")
        if self.fictional and not self.citation.span.document.startswith("synthetic:"):
            raise ValueError("Fictional identity must have synthetic provenance.")
        return self


class Resolution(Contract):
    status: Literal[
        "resolved", "ambiguous", "spelling_suggestion", "not_found", "conflicting_details"
    ]
    candidates: tuple[Medicine, ...] = Field(default=(), max_length=6)
    selected: Medicine | None = None

    @model_validator(mode="after")
    def selection(self):
        if self.status == "resolved":
            if self.selected is None or self.candidates != (self.selected,):
                raise ValueError("Only a unique exact identity may resolve.")
        elif self.selected is not None:
            raise ValueError("Uncertain identities cannot be selected.")
        return self


class Extract(Contract):
    field: Literal[
        "name",
        "strength",
        "form",
        "dose_quantity",
        "dispense_quantity",
        "frequency",
        "duration",
        "abbreviation",
    ]
    text: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)


class PrescriptionLine(Contract):
    raw: str = Field(min_length=1, max_length=500)
    extracts: tuple[Extract, ...]
    resolution: Resolution
    uncertainties: tuple[str, ...]
    unparsed: str = ""

    @model_validator(mode="after")
    def literal(self):
        if any(e.end > len(self.raw) or self.raw[e.start : e.end] != e.text for e in self.extracts):
            raise ValueError("Prescription values must be literal source substrings.")
        return self


class Prescription(Contract):
    kind: Literal["synthetic_text_extract"] = "synthetic_text_extract"
    lines: tuple[PrescriptionLine, ...] = Field(min_length=1, max_length=6)
    original_instructions_modified: Literal[False] = False
    valid_prescription: Literal[False] = False


class ReferenceName(Contract):
    name: str = Field(min_length=1, max_length=500)
    rxcui: str = Field(pattern=r"^[0-9]{1,12}$")
    term_type: Literal["SCD", "SBD", "GPCK", "BPCK", "IN", "BN"]
    source_url: str = Field(pattern=r"^https://rxnav\.nlm\.nih\.gov/REST/")
    source_version: str = Field(min_length=1, max_length=80)
    retrieved_at: int
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    clinical_identity_verified: Literal[False] = False
    india_availability: Literal["unknown"] = "unknown"


class MedicationResult(Contract):
    contract: Literal["ezcare.medication.0.2.3.1"] = "ezcare.medication.0.2.3.1"
    status: Literal["completed", "clarification", "denied", "unavailable", "timeout", "emergency"]
    message: str
    resolution: Resolution | None = None
    prescription: Prescription | None = None
    education: AnswerResult | None = None
    reference_names: tuple[ReferenceName, ...] = Field(default=(), max_length=8)
    clarifications: tuple[str, ...] = ()
    limitations: tuple[str, ...] = (
        "Private educational sandbox only; no patient or clinical use.",
        "Identity is limited to the permitted reference; no medicine substitution or dosage recommendation.",
        "Extracted instructions are unverified source text, not approved instructions to follow.",
    )
    safety_outcome: Literal["educational_sandbox", "blocked", "disabled", "emergency"] = (
        "educational_sandbox"
    )
    patient_delivery_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False

    @model_validator(mode="after")
    def grounded(self):
        if self.education is not None:
            AnswerResult.model_validate(self.education.model_dump())
            selected = self.resolution.selected if self.resolution else None
            if selected is None or self.prescription is not None:
                raise ValueError(
                    "Education requires a resolved reference identity, separate from prescription extraction."
                )
            if any(
                ref.citation.span.document not in selected.education_sources
                for ref in self.education.citations
            ):
                raise ValueError("Education crossed medication source scope.")
        if self.status in {"denied", "unavailable", "timeout", "emergency"} and any(
            (self.resolution, self.prescription, self.education, self.reference_names)
        ):
            raise ValueError("Failed requests must not release medication content.")
        return self
