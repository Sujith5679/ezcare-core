from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ..discovery.contracts import AppointmentTarget

LABEL = "SIMULATED — NOT A REAL APPOINTMENT."
State = Literal[
    "proposed",
    "confirmed_by_user",
    "executing",
    "booked",
    "failed",
    "unknown",
    "cancelled",
    "rescheduled",
]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    @field_validator("confirmed", check_fields=False, mode="before")
    @classmethod
    def explicit_boolean(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation is required.")
        return value


class Consent(Contract):
    profile_id: UUID
    expected_revision: int = Field(ge=0, strict=True)
    operation_id: UUID
    granted: bool = Field(strict=True)
    confirmed: Literal[True]
    synthetic: Literal[True]


class Proposal(Contract):
    profile_id: UUID
    consent_revision: int = Field(ge=1, strict=True)
    operation_id: UUID
    action: Literal["book", "reschedule", "cancel"]
    target: AppointmentTarget | None = None
    appointment_id: UUID | None = None
    expected_revision: int = Field(default=0, ge=0, strict=True)
    slot: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def exact_action(self):
        if self.action == "book":
            if self.target is None or self.appointment_id or self.expected_revision:
                raise ValueError("Booking requires a current selected discovery handoff.")
        elif self.target is not None or self.appointment_id is None or self.expected_revision < 1:
            raise ValueError("Management requires the exact current appointment revision.")
        if (self.action == "cancel") != (self.slot is None):
            raise ValueError("Choose a fictional slot for booking/rescheduling only.")
        return self


class Resume(Contract):
    profile_id: UUID
    snapshot_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    operation_id: UUID
    confirmed: Literal[True]


class Confirmation(Contract):
    profile_id: UUID
    consent_revision: int = Field(ge=1, strict=True)
    proposal_id: UUID
    details_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    operation_id: UUID
    confirmed: Literal[True]


class Reconciliation(Contract):
    profile_id: UUID
    consent_revision: int = Field(ge=1, strict=True)
    proposal_id: UUID
    confirmed: Literal[True]


class Appointment(Contract):
    id: UUID
    revision: int
    provider_id: str
    provider_name: str
    provider_kind: Literal["doctor", "hospital", "clinic"]
    slot: str
    state: State
    label: Literal["SIMULATED — NOT A REAL APPOINTMENT."] = LABEL
    updated_at: str


class ActionProposal(Contract):
    id: UUID
    action: Literal["book", "reschedule", "cancel"]
    state: State
    details: dict
    details_sha256: str
    expires_at: int
    reason: str | None = None


class Workspace(Contract):
    contract: Literal["ezcare.appointments.0.5.2.1"] = "ezcare.appointments.0.5.2.1"
    label: Literal["SIMULATED — NOT A REAL APPOINTMENT."] = LABEL
    profile_id: UUID
    consent_revision: int
    consented: bool
    interrupted: bool = False
    upcoming: tuple[Appointment, ...] = ()
    past: tuple[Appointment, ...] = ()
    proposals: tuple[ActionProposal, ...] = ()
    slots: tuple[str, ...] = ()
    manual_handoff: dict | None = None
    real_booking_enabled: Literal[False] = False
    reminders_enabled: Literal[False] = False


class ReminderTarget(Contract):
    contract: Literal["ezcare.appointment-monitoring-target.0.5.2.1"] = (
        "ezcare.appointment-monitoring-target.0.5.2.1"
    )
    appointment: Appointment
    profile_id: UUID
    consent_revision: int
    content_sha256: str
    scheduling_enabled: Literal[False] = False
