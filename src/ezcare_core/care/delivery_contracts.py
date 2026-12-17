"""Patient-safe fictional output. No real medicine, regimen or execution permission."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from ..api.schemas import Input
from ..drafts.contracts import Contract

LABEL = "SIMULATED — NOT VALID FOR MEDICAL USE."
MEDICATION = (
    "FICTIONAL MEDICATION PLACEHOLDER: imaginary display token only; no real medicine or regimen."
)
CARE = "FICTIONAL CARE PLACEHOLDER: imaginary display-care token only; no real-world action."
CAUTION = "Software demonstration only. No dose, route, frequency, duration or clinical instruction is supplied."


class ApprovalSelection(Input):
    assignment_revision: int = Field(strict=True, ge=1)
    expected_review_sequence: int = Field(strict=True, ge=1, le=64)
    review_revision_id: UUID
    review_content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    operation_id: UUID


class ArtifactSelection(Input):
    assignment_revision: int = Field(strict=True, ge=1)
    prescription_id: UUID
    artifact_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    expected_revision: int = Field(strict=True, ge=1, le=4)
    operation_id: UUID
    confirmed: Literal[True]


class ReleaseConfirmation(ArtifactSelection):
    approval_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class DemoPrescription(Contract):
    contract: Literal["ezcare.demo-prescription.0.4.3.1"] = "ezcare.demo-prescription.0.4.3.1"
    label: Literal["SIMULATED — NOT VALID FOR MEDICAL USE."] = LABEL
    prescription_id: UUID
    case_id: UUID
    patient_profile: UUID
    patient_ref: str
    doctor_ref: str
    approved_revision: int = Field(ge=1, le=8)
    approved_proposal: Literal["mock_care"] = "mock_care"
    issued_at: int
    expires_at: int
    medication_placeholder: Literal[MEDICATION] = MEDICATION
    care_placeholder: Literal[CARE] = CARE
    caution: Literal[CAUTION] = CAUTION
    fictional: Literal[True] = True
    valid_for_medical_use: Literal[False] = False
    clinical_execution_enabled: Literal[False] = False


def artifact(case, revision, prescription_id, issued_at):
    from datetime import datetime

    return DemoPrescription(
        prescription_id=prescription_id,
        case_id=case["id"],
        patient_profile=case["patient_profile"],
        patient_ref="SYNTHETIC-PATIENT:" + case["patient_id"],
        doctor_ref="SYNTHETIC-DOCTOR:" + case["doctor_id"],
        approved_revision=revision,
        issued_at=issued_at,
        expires_at=int(datetime.fromisoformat(case["access_expires"]).timestamp()),
    )


class MonitoringTarget(Contract):
    contract: Literal["ezcare.demo-monitoring-target.0.4.3.1"] = (
        "ezcare.demo-monitoring-target.0.4.3.1"
    )
    label: Literal["SIMULATED — NOT VALID FOR MEDICAL USE."] = LABEL
    case_id: UUID
    patient_profile: UUID
    doctor_id: UUID
    assignment_revision: int
    prescription_id: UUID
    artifact_sha256: str
    release_revision: int
    approval_sha256: str
    scheduling_enabled: Literal[False] = False
    followups_enabled: Literal[False] = False
