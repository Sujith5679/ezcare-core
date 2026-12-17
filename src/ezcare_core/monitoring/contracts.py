from datetime import timedelta
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, field_validator, model_validator

from ..appointments.contracts import Contract, ReminderTarget
from ..care.delivery_contracts import MonitoringTarget

LABEL = "SIMULATED — NOT MEDICAL CARE. NO EXTERNAL NOTIFICATION."
QUESTIONS = {
    "progress": "Synthetic progress since the last check-in?",
    "adherence": "Reported adherence to the fictional placeholder schedule?",
    "symptoms": "Any synthetic symptom changes?",
    "side_effects": "Any reported potential side effects in this fictional case?",
}


class Schedule(Contract):
    starts_at: AwareDatetime
    timezone: Literal["Asia/Kolkata", "UTC"] = "Asia/Kolkata"
    frequency_minutes: int = Field(strict=True, ge=1, le=10080)
    duration_minutes: int = Field(strict=True, ge=1, le=43200)
    response_window_minutes: int = Field(default=60, strict=True, ge=1, le=1440)
    questions: tuple[Literal["progress", "adherence", "symptoms", "side_effects"], ...] = Field(
        min_length=1, max_length=4
    )
    reminder_kinds: tuple[Literal["followup", "medication", "appointment"], ...] = ("followup",)

    @model_validator(mode="after")
    def bounded(self):
        if (self.duration_minutes + self.frequency_minutes - 1) // self.frequency_minutes > 16:
            raise ValueError("At most sixteen occurrences per plan.")
        if (
            len(set(self.questions)) != len(self.questions)
            or not self.reminder_kinds
            or len(set(self.reminder_kinds)) != len(self.reminder_kinds)
        ):
            raise ValueError("Choose unique questions and reminder types.")
        return self

    def due_times(self):
        return tuple(
            int((self.starts_at + timedelta(minutes=i)).timestamp())
            for i in range(0, self.duration_minutes, self.frequency_minutes)
        )


class CreatePlan(Contract):
    operation_id: UUID
    case_id: UUID
    target: MonitoringTarget
    schedule: Schedule
    confirmed: Literal[True]


class Decision(Contract):
    operation_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    plan_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["consent", "revoke", "pause", "resume", "cancel", "complete", "preferences"]
    in_app_reminders: bool = Field(default=False, strict=True)
    appointment_target: ReminderTarget | None = None
    confirmed: Literal[True]


class CheckIn(Contract):
    operation_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    job_id: UUID
    status: Literal["completed", "declined"]
    answers: dict[Literal["progress", "adherence", "symptoms", "side_effects"], str] = Field(
        default_factory=dict, max_length=4
    )
    synthetic: Literal[True]

    @field_validator("answers")
    @classmethod
    def bounded_answers(cls, values):
        if any(
            not v.strip() or len(v) > 300 or any(ord(c) < 32 and c not in "\n\t" for c in v)
            for v in values.values()
        ):
            raise ValueError("Use short visible fictional answers.")
        return values

    @model_validator(mode="after")
    def no_inferred_answers(self):
        if self.status == "declined" and self.answers:
            raise ValueError("Declined check-ins have no inferred answers.")
        return self
