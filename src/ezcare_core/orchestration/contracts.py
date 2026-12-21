"""Local chat supervision and bounded, session-owned conversations."""

import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal, NotRequired, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ezcare_core.ai import ChatIntent
from ezcare_core.api.schemas import Input
from ezcare_core.discovery.contracts import Command as DiscoveryCommand
from ezcare_core.discovery.contracts import Result as DiscoveryResult
from ezcare_core.documents.contracts import ReportResult
from ezcare_core.drafts.contracts import DraftOutcome
from ezcare_core.emergency import EmergencySignal
from ezcare_core.intake import IntakeState
from ezcare_core.knowledge.answers.contracts import AnswerResult
from ezcare_core.medications.contracts import MedicationResult
from ezcare_core.supabase import Caller
from ezcare_core.triage import ReportReference, TriageResult

from .limits import MAX_MESSAGE_CHARS


class HelpTopic(StrEnum):
    BASICS = "basics"
    PROFILE = "profile"
    CONSENT = "consent"
    SIGN_IN = "sign_in"
    CONVERSATION = "conversation"


class ConversationId(Input):
    conversation_id: UUID


class ChatMessage(ConversationId):
    turn_id: UUID
    revision: int = Field(strict=True, ge=0, le=2**53 - 1)
    document_id: UUID | None = None
    intake_action: Literal["start", "answer", "summary", "continue", "triage", "draft"] | None = (
        None
    )
    synthetic_consent: bool = Field(default=False, strict=True)
    use_memory: bool = Field(default=False, strict=True)
    memory_profile: UUID | None = None
    memory_revision: int | None = Field(default=None, strict=True, ge=0)
    report_context: tuple[ReportReference, ...] = Field(default=(), max_length=2)
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    discovery_command: DiscoveryCommand | None = None

    @model_validator(mode="after")
    def memory_confirmation(self):
        if self.discovery_command and (
            self.intake_action or self.document_id or self.use_memory or self.report_context
        ):
            raise ValueError("Public discovery cannot carry clinical inputs.")
        if self.use_memory:
            if (
                self.intake_action not in {"start", "triage", "draft"}
                or self.memory_profile is None
                or self.memory_revision is None
            ):
                raise ValueError(
                    "Historical reuse requires explicit profile/revision confirmation."
                )
        elif self.memory_profile is not None or self.memory_revision is not None:
            raise ValueError("Memory references require confirmation.")
        return self

    @field_validator("message")
    @classmethod
    def visible_text(cls, message: str) -> str:
        if not message.strip() or any(
            unicodedata.category(char) in {"Cc", "Cs"} and char not in "\n\r\t" for char in message
        ):
            raise ValueError("Enter a visible message.")
        if not any(char.isprintable() and not char.isspace() for char in message):
            raise ValueError("Enter a visible message.")
        return message.strip()


class ChatReply(BaseModel):
    inference_origin: Literal["deterministic", "live_groq"] = "deterministic"
    model_config = ConfigDict(frozen=True)
    kind: Literal[
        "conversation",
        "application_help",
        "capability_unavailable",
        "unsupported",
        "emergency",
        "medical_knowledge",
        "medication",
        "report",
        "intake",
        "triage",
        "clinical_draft",
        "discovery",
        "appointment",
        "monitoring",
    ]
    intent: ChatIntent | None = None
    topic: HelpTopic | None = None
    message: str
    knowledge: AnswerResult | None = None
    knowledge_topic: str | None = None
    medication: MedicationResult | None = None
    report: ReportResult | None = None
    intake: IntakeState | None = None
    emergency_signals: tuple[EmergencySignal, ...] = ()
    triage: TriageResult | None = None
    draft: DraftOutcome | None = None
    discovery: DiscoveryResult | None = None

    @model_validator(mode="after")
    def validated_medical(self):
        if (self.kind == "discovery") != (self.discovery is not None):
            raise ValueError("Discovery replies require the public discovery contract.")
        if (self.kind == "clinical_draft") != (self.draft is not None):
            raise ValueError("Draft chat replies contain only a validated outcome/reference.")
        if (self.kind == "triage") != (self.triage is not None):
            raise ValueError("Triage replies require a complete bounded result.")
        if (self.kind == "intake") != (self.intake is not None):
            raise ValueError("Intake replies require validated intake state.")
        if (self.kind == "medical_knowledge") != (self.knowledge is not None):
            raise ValueError("Medical replies require a complete validated result.")
        if self.knowledge is not None:
            AnswerResult.model_validate(self.knowledge.model_dump())
        if (self.kind == "medication") != (self.medication is not None):
            raise ValueError("Medication replies require a complete validated result.")
        if self.medication is not None:
            MedicationResult.model_validate(self.medication.model_dump())
        if (self.kind == "report") != (self.report is not None):
            raise ValueError("Report replies require a validated report result.")
        if self.report:
            ReportResult.model_validate(self.report.model_dump())
        return self


class ChatTurn(BaseModel):
    model_config = ConfigDict(frozen=True)
    turn_id: UUID
    revision: int
    message: str
    reply: ChatReply
    document_id: UUID | None = None
    intake_action: Literal["start", "answer", "summary", "continue", "triage", "draft"] | None = (
        None
    )
    synthetic_consent: bool = False
    use_memory: bool = False
    memory_profile: UUID | None = None
    memory_revision: int | None = None
    report_context: tuple[ReportReference, ...] = ()
    discovery_command: DiscoveryCommand | None = None


class ChatHistory(BaseModel):
    conversation_archive_enabled: bool = False
    synthetic_intake_enabled: bool = False
    synthetic_documents_enabled: bool = False
    medical_tools_enabled: bool = False
    inference_mode: Literal["offline", "live_groq"] = "offline"
    knowledge_origin: Literal["synthetic", "permitted_sources"] = "synthetic"
    conversation_id: UUID
    revision: int
    turns: list[ChatTurn]
    intake: IntakeState | None = None
    memory_enabled: bool = False
    drafts_enabled: bool = False
    care_enabled: bool = False
    discovery_enabled: bool = False
    appointments_enabled: bool = False
    monitoring_enabled: bool = False
    discovery: DiscoveryResult | None = None


class SupervisorState(TypedDict):
    urgent: bool
    routing_text: NotRequired[str]
    recent: NotRequired[tuple]
    live_authorized: NotRequired[bool]
    emergency_signals: NotRequired[tuple[EmergencySignal, ...]]
    cues: tuple[ChatIntent, ...]
    topic: HelpTopic | None
    intent: NotRequired[ChatIntent | None]
    reply: NotRequired[ChatReply | None]
    medical_question: NotRequired[str | None]
    medical_topic: NotRequired[str | None]
    medication_question: NotRequired[str | None]
    document_id: NotRequired[UUID | None]
    intake_result: NotRequired[IntakeState | None]
    triage_result: NotRequired[TriageResult | None]
    draft_requested: NotRequired[bool]
    discovery_requested: NotRequired[bool]
    discovery_text: NotRequired[str]
    appointment_requested: NotRequired[bool]
    monitoring_requested: NotRequired[bool]


@dataclass(frozen=True)
class ChatRun:
    caller: Caller | None = None
    draft: object = None
    discovery_command: object = None
    discovery_state: object = None
