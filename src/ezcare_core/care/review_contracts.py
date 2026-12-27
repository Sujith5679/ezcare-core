"""Finite fictional review/content choices; no executable or free-text clinical output."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from ..api.schemas import Input

QUESTIONS = {
    "duration": "SYNTHETIC clarification: how long has the fictional blue marker been present?",
    "onset": "SYNTHETIC clarification: when did the fictional marker first appear?",
    "allergies": "SYNTHETIC clarification: is the made-up allergy record unchanged?",
}
ANSWERS = {
    "two_days": "SYNTHETIC patient report: the fictional marker has been present for two days.",
    "three_days": "SYNTHETIC patient report: the fictional marker has been present for three days.",
    "yesterday": "SYNTHETIC patient report: the fictional marker began yesterday.",
    "unchanged": "SYNTHETIC patient report: the made-up allergy record is unchanged.",
    "unknown": "SYNTHETIC patient report: this information is unknown.",
}
CHAT = {
    "doctor_hello": (
        "doctor",
        "SYNTHETIC doctor: welcome to this fictional case consultation. No real clinical advice is provided.",
    ),
    "doctor_marker_question": (
        "doctor",
        "SYNTHETIC doctor: please confirm whether the imaginary marker is unchanged.",
    ),
    "doctor_ack": (
        "doctor",
        "SYNTHETIC doctor: your fictional message was received for review; this is not a clinical conclusion.",
    ),
    "patient_hello": (
        "patient",
        "SYNTHETIC patient: I accept this fictional consultation and understand that no real care is provided.",
    ),
    "patient_no_change": (
        "patient",
        "SYNTHETIC patient: the imaginary marker is unchanged in this fixture.",
    ),
    "patient_changed": (
        "patient",
        "SYNTHETIC patient: the imaginary marker changed in this fixture; this is an unverified report.",
    ),
}
NOTES = {
    "fixture_reviewed": "FICTIONAL doctor modification: selected source-bound fixture considerations retained for simulated review only.",
    "needs_reconciliation": "FICTIONAL doctor modification: differences between source wording and patient reports require reconciliation; no fact is clinically verified.",
}


class Scope(Input):
    assignment_revision: int = Field(strict=True, ge=1)
    expected_sequence: int = Field(strict=True, ge=0, le=64)
    operation_id: UUID


class ReviewSelection(Input):
    differentials: list[Literal["pattern_alpha", "pattern_beta"]] = Field(
        min_length=1, max_length=2
    )
    include_investigation: bool
    include_mock_treatment: bool
    note: Literal["fixture_reviewed", "needs_reconciliation"]


class DoctorDecision(Scope):
    action: Literal[
        "approve",
        "modify",
        "reject",
        "request_information",
        "request_consultation",
        "start_consultation",
        "complete_consultation",
    ]
    revision_id: UUID
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    context_reviewed: Literal[True]
    selection: ReviewSelection | None = None
    question: Literal["duration", "onset", "allergies"] | None = None


class PatientDecision(Scope):
    action: Literal["answer_information", "accept_consultation"]
    request_id: UUID | None = None
    answer: Literal["two_days", "three_days", "yesterday", "unchanged", "unknown"] | None = None


class ConsultationMessage(Scope):
    code: (
        Literal[
            "doctor_hello",
            "doctor_marker_question",
            "doctor_ack",
            "patient_hello",
            "patient_no_change",
            "patient_changed",
        ]
        | None
    ) = None
    text: str = Field(default="", max_length=1000)
    note: str | None = Field(default=None, max_length=500)
    synthetic: Literal[True]


class ConversationReceipt(Input):
    assignment_revision: int = Field(strict=True, ge=1)
    sequence: int = Field(strict=True, ge=1, le=64)


class ReportShare(Scope):
    report_index: int = Field(strict=True, ge=0, le=1)
    confirmed: Literal[True]
