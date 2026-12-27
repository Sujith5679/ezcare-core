from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from ..api.schemas import Input
from ..drafts.contracts import ReviewTarget

Specialty = Literal["general_medicine", "dermatology", "paediatrics", "orthopaedics"]
Language = Literal["en", "hi", "ta", "te", "bn", "mr"]


class DoctorProfile(Input):
    expected_revision: int = Field(strict=True, ge=0)
    synthetic: Literal[True]
    display_name: str = Field(pattern=r"^SYNTHETIC [\w .-]+$", max_length=80)
    qualifications: str = Field(pattern=r"^SYNTHETIC [\w .,-]+$", max_length=200)
    registration: str = Field(pattern=r"^SYNTHETIC-[A-Z0-9-]+$", max_length=80)
    specialties: list[Specialty] = Field(min_length=1, max_length=4)
    languages: list[Language] = Field(min_length=1, max_length=6)
    location: str = Field(pattern=r"^SYNTHETIC [\w .-]+$", max_length=80)
    fee_inr: int = Field(strict=True, ge=0, le=100000)
    available_from: datetime | None = None
    available_until: datetime | None = None

    @model_validator(mode="after")
    def availability(self):
        if (self.available_from is None) != (self.available_until is None):
            raise ValueError("Supply an explicit availability window or leave it unknown.")
        if self.available_from and (
            not self.available_from.tzinfo
            or not self.available_until.tzinfo
            or not 0 < (self.available_until - self.available_from).total_seconds() <= 7 * 86400
        ):
            raise ValueError("Use an explicit bounded, timezone-aware availability window.")
        return self


class VerifyDoctor(Input):
    doctor_id: UUID
    expected_revision: int = Field(strict=True, ge=0)
    decision: Literal["simulated_verified", "rejected", "suspended"]
    reason: str = Field(min_length=1, max_length=200)


class OfferCase(Input):
    operation_id: UUID
    patient_id: UUID
    target: ReviewTarget


class Preferences(Input):
    specialty: Specialty
    language: Language
    max_fee_inr: int = Field(strict=True, ge=0, le=100000)
    location: str | None = Field(default=None, max_length=80)
    preferred_doctor: UUID | None = None


class MatchCase(Input):
    profile_id: UUID
    expected_revision: int = Field(strict=True, ge=0)
    preferences: Preferences


class Assignment(MatchCase):
    operation_id: UUID
    doctor_id: UUID
    doctor_revision: int = Field(strict=True, ge=1)
    verification_revision: int = Field(strict=True, ge=1)
    target: ReviewTarget
    confirmed: Literal[True]
    consent_scope: Literal["synthetic_case_assignment"]


class ReconfirmCase(Input):
    operation_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    confirmed: Literal[True]


class EndAssignment(Input):
    operation_id: UUID
    profile_id: UUID
    expected_revision: int = Field(strict=True, ge=0)
    action: Literal["withdrawn", "cancelled"]
