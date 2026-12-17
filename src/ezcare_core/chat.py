"""Local chat supervision and bounded, session-owned conversations."""

import asyncio
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal, NotRequired, TypedDict
from uuid import UUID, uuid4

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from ezcare_core.ai import AIService, ChatIntent, OfflineChatProvider
from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.schemas import Input
from ezcare_core.discovery.contracts import Command as DiscoveryCommand
from ezcare_core.discovery.contracts import Result as DiscoveryResult
from ezcare_core.documents.contracts import ReportResult
from ezcare_core.drafts.contracts import DraftOutcome
from ezcare_core.emergency import GUIDANCE, EmergencySignal, contextual_screen
from ezcare_core.emergency import screen as emergency_screen
from ezcare_core.intake import IntakeState
from ezcare_core.knowledge.answers.contracts import AnswerResult
from ezcare_core.medications.contracts import MedicationResult
from ezcare_core.supabase import Caller
from ezcare_core.triage import ReportReference, TriageResult

MAX_MESSAGE_CHARS = 1000
MAX_TURNS = 8
CONTEXT_TURNS = 3
MAX_CONVERSATIONS = 128
MAX_ACTIVE_REPLIES = 32
GRAPH_TIMEOUT_SECONDS = 3


class HelpTopic(StrEnum):
    BASICS = "basics"
    PROFILE = "profile"
    CONSENT = "consent"
    SIGN_IN = "sign_in"
    CONVERSATION = "conversation"


_HELP = {
    HelpTopic.BASICS: "I can help you find your demo profile, manage consent, sign in, or start a new conversation.",
    HelpTopic.PROFILE: "Open My profile from the patient menu. Use made-up details, then choose Save changes when you’re ready.",
    HelpTopic.CONSENT: "Open My consent from the patient menu. You can review your current choice, allow demo record storage and access, or withdraw consent.",
    HelpTopic.SIGN_IN: "Sign in with a test email ending in .test and enter the six-digit code from your sandbox inbox. A new code is needed after your session ends.",
    HelpTopic.CONVERSATION: "Choose New conversation at the top of the chat to clear this conversation and start again.",
}

_EMERGENCY = GUIDANCE
_UNSUPPORTED = "I couldn’t match this to a supported request. Try asking how to use your demo profile, consent, or chat."
_UNAVAILABLE = {
    ChatIntent.MEDICAL_KNOWLEDGE: "Medical information",
    ChatIntent.MEDICATION_INFORMATION: "Medication information",
    ChatIntent.REPORT_INTERPRETATION: "Report interpretation",
    ChatIntent.SYMPTOM_ASSESSMENT: "Symptom assessment",
    ChatIntent.HEALTHCARE_DISCOVERY: "Healthcare discovery",
    ChatIntent.MONITORING: "Health monitoring",
}

_INTENT_CUES = {
    ChatIntent.REPORT_INTERPRETATION: r"\b(?:reports?|lab results?|test results?|blood tests?|scan results?|pdf)\b",
    ChatIntent.MEDICATION_INFORMATION: r"\b(?:medications?|medicines?|tablets?|drugs?|dose|dosages?|side effects?|take paracetamol)\b",
    ChatIntent.SYMPTOM_ASSESSMENT: r"\b(?:symptoms?|fever|headache|dizz(?:y|iness)|nausea|cough|rash|pain|vomiting)\b(?!\s+(?:mean|definition))",
    ChatIntent.HEALTHCARE_DISCOVERY: r"\b(?:hospitals?|clinics?|doctors? near|find (?:a |me a )?doctor|nearby doctor)\b",
    ChatIntent.MONITORING: r"\b(?:reminders?|follow[ -]?up|monitor(?:ing)?|track my|check[ -]?ins?)\b",
    ChatIntent.MEDICAL_KNOWLEDGE: r"\b(?:medical (?:knowledge|information)|health (?:education|information)|diabetes|hypertension|anemia|vaccines?|what is (?:asthma|malaria))\b",
}
_HELP_CUES = {
    HelpTopic.PROFILE: r"\b(?:profiles?|display name|date of birth)\b",
    HelpTopic.CONSENT: r"\b(?:consent|privacy settings|demo record storage)\b",
    HelpTopic.SIGN_IN: r"\b(?:sign[ -]?in|log[ -]?in|sign[ -]?out|one.time code|test email|otp)\b",
    HelpTopic.CONVERSATION: r"\b(?:new (?:chat|conversation)|reset (?:the )?chat|clear (?:the )?(?:chat|conversation))\b",
    HelpTopic.BASICS: r"\b(?:ezcare|sandbox|app assistance|what can you do|how do i use (?:this|the) app)\b|^(?:hello|hi|help)[!. ]*$",
}
_FOLLOW_UP = re.compile(r"^(?:and then|what next|what about that|how (?:can|do) i do that)[?.! ]*$")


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
    model_config = ConfigDict(frozen=True)
    kind: Literal[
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


def _signals(text: str, recent: Sequence[ChatTurn]) -> SupervisorState:
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    normalized = " ".join(normalized.split())
    signals = emergency_screen(text)
    if signals:
        return {"urgent": True, "cues": (), "topic": None, "emergency_signals": signals}
    cues = tuple(
        intent for intent, pattern in _INTENT_CUES.items() if re.search(pattern, normalized)
    )
    topic = next((topic for topic, rule in _HELP_CUES.items() if re.search(rule, normalized)), None)
    if topic is not None:
        cues += (ChatIntent.APPLICATION_ASSISTANCE,)
    if not cues and _FOLLOW_UP.fullmatch(normalized):
        for turn in reversed(recent[-CONTEXT_TURNS:]):
            if turn.reply.kind == "emergency":
                break
            if turn.reply.intent not in {None, ChatIntent.UNSUPPORTED}:
                cues, topic = (turn.reply.intent,), turn.reply.topic
                break
    return {"urgent": False, "cues": cues or (ChatIntent.UNSUPPORTED,), "topic": topic}


def _expected_reply(state: SupervisorState) -> ChatReply | None:
    if state["urgent"]:
        return ChatReply(
            kind="emergency",
            message=_EMERGENCY,
            emergency_signals=state.get("emergency_signals", ()),
        )
    intent = state.get("intent")
    if intent == ChatIntent.APPLICATION_ASSISTANCE and state["topic"] is not None:
        return ChatReply(
            kind="application_help",
            intent=intent,
            topic=state["topic"],
            message=_HELP[state["topic"]],
        )
    if intent == ChatIntent.UNSUPPORTED:
        return ChatReply(kind="unsupported", intent=intent, message=_UNSUPPORTED)
    if intent in _UNAVAILABLE:
        return ChatReply(
            kind="capability_unavailable",
            intent=intent,
            message=f"{_UNAVAILABLE[intent]} is unavailable in this sandbox. I can help with using EzCare.",
        )
    return None


def emergency_reply(text: str) -> ChatReply | None:
    """Reuse the application's deterministic interruption without calling any model."""
    state = _signals(text, ())
    return _expected_reply(state) if state["urgent"] else None


class Supervisor:
    def __init__(
        self,
        ai: AIService | None = None,
        *,
        knowledge=None,
        medication=None,
        documents=None,
        intake=None,
        triage=None,
        draft_agent=None,
        discovery=None,
    ) -> None:
        self.knowledge = knowledge
        self.medication = medication
        self.documents = documents
        self.intake = intake
        self.triage = triage
        self.draft_agent = draft_agent
        self.discovery = discovery
        self.appointments = None
        self.monitoring = None
        ai = ai if ai is not None else AIService(OfflineChatProvider())

        async def classify(state: SupervisorState) -> dict:
            if state.get("monitoring_requested"):
                return {"intent": ChatIntent.MONITORING}
            if state.get("appointment_requested"):
                return {"intent": ChatIntent.HEALTHCARE_DISCOVERY}
            if state.get("discovery_requested"):
                return {"intent": ChatIntent.HEALTHCARE_DISCOVERY}
            if state.get("draft_requested"):
                return {"intent": ChatIntent.SYMPTOM_ASSESSMENT}
            if state.get("triage_result") is not None:
                return {"intent": ChatIntent.SYMPTOM_ASSESSMENT}
            if state.get("intake_result") is not None:
                return {"intent": ChatIntent.SYMPTOM_ASSESSMENT}
            if state.get("document_id") is not None:
                return {"intent": ChatIntent.REPORT_INTERPRETATION}
            if state.get("medication_question") is not None:
                return {"intent": ChatIntent.MEDICATION_INFORMATION}
            if state.get("medical_question") is not None:
                return {"intent": ChatIntent.MEDICAL_KNOWLEDGE}
            result = await ai.classify_chat(state["cues"])
            return {
                "intent": ChatIntent(result.output["intent"]) if result.status == "ok" else None
            }

        def screen(state: SupervisorState) -> dict:
            return {"reply": _expected_reply(state) if state["urgent"] else None}

        def respond(state: SupervisorState) -> dict:
            return {"reply": _expected_reply(state)}

        def validate(state: SupervisorState) -> dict:
            if state.get("monitoring_requested") and not state["urgent"]:
                reply = state.get("reply")
                return {"reply": reply if reply and reply.kind == "monitoring" else None}
            if state.get("appointment_requested") and not state["urgent"]:
                reply = state.get("reply")
                return {"reply": reply if reply and reply.kind == "appointment" else None}
            if state.get("discovery_requested") and not state["urgent"]:
                reply = state.get("reply")
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply and reply.kind == "discovery"
                    else None
                }
            if state.get("draft_requested") and not state["urgent"]:
                reply = state.get("reply")
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply is not None and reply.kind in {"clinical_draft", "emergency"}
                    else None
                }
            if state.get("triage_result") is not None and not state["urgent"]:
                reply = state.get("reply")
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply is not None
                    and reply.kind == "triage"
                    and reply.triage == state["triage_result"]
                    else None
                }
            if state.get("intake_result") is not None and not state["urgent"]:
                reply = state.get("reply")
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply is not None
                    and reply.kind == "intake"
                    and reply.intake == state["intake_result"]
                    else None
                }
            if state.get("document_id") is not None and not state["urgent"]:
                reply = state.get("reply")
                if reply is not None and reply.kind == "emergency" and reply.message == _EMERGENCY:
                    return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply is not None and reply.kind == "report"
                    else None
                }
            if state.get("medication_question") is not None and not state["urgent"]:
                reply = state.get("reply")
                if reply is not None and reply.kind == "emergency" and reply.message == _EMERGENCY:
                    return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
                return {
                    "reply": ChatReply.model_validate(reply.model_dump())
                    if reply is not None and reply.kind == "medication"
                    else None
                }
            if state.get("medical_question") is not None and not state["urgent"]:
                reply = state.get("reply")
                if reply is not None and reply.kind == "emergency" and reply.message == _EMERGENCY:
                    return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
                if reply is None or reply.kind != "medical_knowledge":
                    return {"reply": None}
                return {"reply": ChatReply.model_validate(reply.model_dump())}
            expected = _expected_reply(state)
            return {"reply": expected if state.get("reply") == expected else None}

        async def medical(state: SupervisorState, runtime) -> dict:
            result = await knowledge.answer(
                runtime.context.caller, {"text": state["medical_question"]}
            )
            result = AnswerResult.model_validate(result.model_dump())
            if result.safety_outcome == "emergency":
                return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
            return {
                "reply": ChatReply(
                    kind="medical_knowledge",
                    intent=ChatIntent.MEDICAL_KNOWLEDGE,
                    message=(
                        "Source-attributed experimental evidence."
                        if result.answer
                        else result.emergency_message
                        or (
                            result.error.message
                            if result.error
                            else "Reliable evidence is unavailable."
                        )
                    ),
                    knowledge=result,
                    knowledge_topic=state.get("medical_topic"),
                )
            }

        async def medicines(state: SupervisorState, runtime) -> dict:
            result = await medication.answer(runtime.context.caller, state["medication_question"])
            result = MedicationResult.model_validate(result.model_dump())
            if result.safety_outcome == "emergency":
                return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
            return {
                "reply": ChatReply(
                    kind="medication",
                    intent=ChatIntent.MEDICATION_INFORMATION,
                    message=result.message,
                    medication=result,
                )
            }

        async def report(state: SupervisorState, runtime) -> dict:
            result = await documents.answer(runtime.context.caller, state["document_id"])
            result = ReportResult.model_validate(result.model_dump())
            if result.status == "emergency":
                return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
            return {
                "reply": ChatReply(
                    kind="report",
                    intent=ChatIntent.REPORT_INTERPRETATION,
                    message=result.message,
                    report=result,
                )
            }

        def collect(state: SupervisorState) -> dict:
            result = state["intake_result"]
            return {
                "reply": ChatReply(
                    kind="intake",
                    intent=ChatIntent.SYMPTOM_ASSESSMENT,
                    message=result.question
                    or (
                        "Intake interrupted. Do not wait for more questions; follow emergency guidance."
                        if result.status == "interrupted"
                        else "Intake turn limit reached. Review this incomplete summary; start a new conversation if needed."
                        if result.status == "limit_reached"
                        else "Structured synthetic intake summary ready for review. This is not a clinical assessment."
                    ),
                    intake=result,
                )
            }

        def assess(state: SupervisorState) -> dict:
            result = state["triage_result"]
            return {
                "reply": ChatReply(
                    kind="triage",
                    intent=ChatIntent.SYMPTOM_ASSESSMENT,
                    message=result.message,
                    triage=result,
                )
            }

        async def draft(state: SupervisorState, runtime) -> dict:
            from .drafts.service import ClinicalDrafts

            run = runtime.context.draft
            result = await self.draft_agent.generate(
                runtime.context.caller, run.intake, run.memory, run.reports, run.triage
            )
            outcome = ClinicalDrafts.build(run, result)
            if outcome is None:
                return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
            return {
                "reply": ChatReply(
                    kind="clinical_draft",
                    intent=ChatIntent.SYMPTOM_ASSESSMENT,
                    message="Synthetic draft generated. Open the clinician-only view; future review is required."
                    if outcome.reference
                    else "Draft abstained. Required information or source-bound evidence is missing.",
                    draft=outcome,
                )
            }

        async def discover(state: SupervisorState, runtime) -> dict:
            result = await self.discovery.handle(
                state["discovery_text"],
                runtime.context.discovery_command,
                runtime.context.discovery_state,
            )
            return {
                "reply": ChatReply(
                    kind="discovery",
                    intent=ChatIntent.HEALTHCARE_DISCOVERY,
                    message=result.message,
                    discovery=result,
                )
            }

        async def appointment(state: SupervisorState, runtime) -> dict:
            message = await self.appointments.respond_chat(runtime.context.caller)
            return {
                "reply": ChatReply(
                    kind="appointment", intent=ChatIntent.HEALTHCARE_DISCOVERY, message=message
                )
            }

        graph = StateGraph(SupervisorState, context_schema=ChatRun)

        async def monitor(state: SupervisorState, runtime) -> dict:
            await self.monitoring.care.identity(runtime.context.caller, ("patient", "doctor"))
            return {
                "reply": ChatReply(
                    kind="monitoring",
                    intent=ChatIntent.MONITORING,
                    message="Open Synthetic follow-ups below. Only the assigned fictional doctor defines schedules. Patients explicitly consent, choose in-app reminders and report synthetic check-ins. Missed answers never imply recovery; no treatment changes or assessment are performed.",
                )
            }

        graph.add_node("monitoring", monitor)
        graph.add_node("appointment", appointment)
        graph.add_node("screen", screen)
        graph.add_node("classify", classify)
        graph.add_node("application_help", respond)
        graph.add_node("capability_unavailable", respond)
        graph.add_node("unsupported", respond)
        graph.add_node("fallback", lambda _state: {"reply": None})
        graph.add_node("medical_knowledge", medical)
        graph.add_node("medication", medicines)
        graph.add_node("report", report)
        graph.add_node("intake", collect)
        graph.add_node("triage", assess)
        graph.add_node("clinical_draft", draft)
        graph.add_node("discovery", discover)
        graph.add_node("validate", validate)
        graph.add_edge(START, "screen")
        graph.add_conditional_edges(
            "screen",
            lambda state: "validate" if state["urgent"] else "classify",
            ["validate", "classify"],
        )
        routes = {
            ChatIntent.APPLICATION_ASSISTANCE: "application_help",
            ChatIntent.UNSUPPORTED: "unsupported",
            **dict.fromkeys(_UNAVAILABLE, "capability_unavailable"),
        }
        graph.add_conditional_edges(
            "classify",
            lambda state: (
                "monitoring"
                if state.get("monitoring_requested")
                else "appointment"
                if state.get("appointment_requested")
                else "discovery"
                if state.get("discovery_requested")
                else "clinical_draft"
                if state.get("draft_requested")
                else "triage"
                if state.get("triage_result") is not None
                else "intake"
                if state.get("intake_result") is not None
                else "report"
                if state.get("document_id") is not None
                else "medication"
                if state.get("medication_question") is not None
                else "medical_knowledge"
                if state.get("medical_question") is not None
                else routes.get(state.get("intent"), "fallback")
            ),
            [
                "monitoring",
                "appointment",
                "application_help",
                "unsupported",
                "capability_unavailable",
                "fallback",
                "medical_knowledge",
                "medication",
                "report",
                "intake",
                "triage",
                "clinical_draft",
                "discovery",
            ],
        )
        for node in (
            "monitoring",
            "appointment",
            "application_help",
            "capability_unavailable",
            "unsupported",
            "fallback",
            "medical_knowledge",
            "medication",
            "report",
            "intake",
            "triage",
            "clinical_draft",
            "discovery",
        ):
            graph.add_edge(node, "validate")
        graph.add_edge("validate", END)
        self._graph = graph.compile()

    async def reply(self, text: str, recent: Sequence[ChatTurn] = ()) -> ChatReply | None:
        return await self.reply_authorized(None, text, recent)

    async def reply_authorized(
        self,
        caller,
        text,
        recent=(),
        *,
        medical_allowed=False,
        document_id=None,
        intake_state=None,
        intake_action=None,
        synthetic_consent=False,
        memory_seed=None,
        triage_memory=None,
        triage_reports=(),
        draft_run=None,
        discovery_command=None,
        discovery_state=None,
    ):
        state = _signals(text, recent)
        # Emergency interruption precedes every agent, consent question and model call.
        if state["urgent"]:
            return _expected_reply(state)
        wants_monitoring = (
            self.monitoring is not None
            and re.search(_INTENT_CUES[ChatIntent.MONITORING], text, re.I) is not None
            and discovery_command is None
            and intake_action is None
            and document_id is None
        )
        if wants_monitoring:
            state["monitoring_requested"] = True
        wants_appointment = (
            not wants_monitoring
            and self.appointments is not None
            and re.search(
                r"\b(?:appointments?|book(?:ing)?|reschedul\w*|cancel (?:my |the )?booking)\b",
                text,
                re.I,
            )
            is not None
            and discovery_command is None
            and intake_action is None
            and document_id is None
        )
        if wants_appointment:
            state["appointment_requested"] = True
        wants_discovery = (
            not wants_appointment
            and not wants_monitoring
            and self.discovery is not None
            and self.discovery.enabled
            and (discovery_command is not None or self.discovery.routes(text, discovery_state))
            and intake_action is None
            and document_id is None
        )
        if wants_discovery:
            state.update(discovery_requested=True, discovery_text=text)
        elif discovery_command is not None:
            raise ServiceError(Failure.DENIED)
        if intake_action == "draft":
            if not medical_allowed or self.draft_agent is None or draft_run is None:
                raise ServiceError(Failure.DENIED)
            state["draft_requested"] = True
        if intake_action == "triage":
            if not medical_allowed or self.triage is None or not self.triage.enabled:
                raise ServiceError(Failure.DENIED)
            state["triage_result"] = self.triage.assess(
                intake_state, memory=triage_memory, reports=triage_reports
            )
        if intake_state is not None and intake_action is None:
            if re.fullmatch(
                r"(?:show (?:the )?(?:intake )?summary|summari[sz]e(?: intake)?)[.!? ]*", text, re.I
            ):
                intake_action = "summary"
            elif re.fullmatch(r"(?:continue|resume)(?: intake)?[.!? ]*", text, re.I):
                intake_action = "continue"
        wants_intake = (
            not wants_discovery
            and not wants_monitoring
            and not wants_appointment
            and (
                intake_action is not None
                or (
                    intake_state is not None
                    and (
                        intake_state.status == "collecting"
                        or re.match(r"(?:correct|clarify|actually)\s+[a-z_ ]+:", text, re.I)
                        or (
                            hasattr(self.intake, "routes_correction")
                            and self.intake.routes_correction(text)
                        )
                    )
                    and document_id is None
                    and ChatIntent.APPLICATION_ASSISTANCE not in state["cues"]
                    and not re.match(
                        r"(?:what (?:is|are)|tell me about|explain|SYNTHETIC RX:|review .*report)\b",
                        text,
                        re.I,
                    )
                )
            )
        )
        if wants_intake:
            if intake_action in {"triage", "draft"}:
                wants_intake = False
        if wants_intake:
            if not (medical_allowed and self.intake is not None and self.intake.enabled):
                raise ServiceError(Failure.DENIED)
            if document_id is not None:
                raise ServiceError(Failure.INVALID)
            if intake_action == "start":
                if not synthetic_consent or intake_state is not None:
                    raise ServiceError(Failure.DENIED)
            elif intake_state is None:
                raise ServiceError(Failure.DENIED)
            arguments = (memory_seed if memory_seed is not None else intake_state, text)
            action = "continue" if memory_seed is not None else intake_action or "answer"
            if hasattr(self.intake, "advance_async"):
                state["intake_result"] = await self.intake.advance_async(*arguments, action=action)
            else:
                state["intake_result"] = self.intake.advance(*arguments, action=action)
        if (
            document_id is not None
            and medical_allowed
            and self.documents is not None
            and self.documents.enabled
        ):
            state["document_id"] = document_id
        if (
            medical_allowed
            and not wants_discovery
            and not wants_intake
            and intake_action not in {"triage", "draft"}
            and self.medication is not None
            and self.medication.enabled
            and (
                self.medication.routes(text)
                or (
                    recent
                    and recent[-1].reply.medication is not None
                    and re.fullmatch(
                        r"what about (?:side effects|precautions|warnings|interactions|contraindications)[?.! ]*",
                        text,
                        re.I,
                    )
                )
            )
        ):
            previous = recent[-1].reply.medication if recent else None
            if previous and previous.resolution:
                selected = previous.resolution.selected
                if selected and re.fullmatch(
                    r"what about (?:side effects|precautions|warnings|interactions|contraindications)[?.! ]*",
                    text,
                    re.I,
                ):
                    text = f"{selected.brand} {selected.strength} {selected.form}: {text}"
                elif previous.resolution.candidates and re.fullmatch(
                    r"\s*\d+(?:\.\d+)?\s*(?:mg|mcg|g|ml)\s+(?:tablet|capsule)s?[?.! ]*", text, re.I
                ):
                    brands = {m.brand for m in previous.resolution.candidates}
                    if len(brands) == 1:
                        text = f"{next(iter(brands))} {text}"
            state["medication_question"] = text
        if (
            not state.get("medication_question")
            and not wants_discovery
            and not wants_intake
            and intake_action not in {"triage", "draft"}
            and medical_allowed
            and self.knowledge is not None
            and self.knowledge.settings.enabled
        ):
            normalized = unicodedata.normalize("NFKC", text).casefold()
            matches = [
                t
                for t in self.knowledge.topics
                if any(
                    re.search(r"(?<!\w)" + re.escape(a.casefold()) + r"(?!\w)", normalized)
                    for a in t.aliases
                )
            ]
            topic = matches[0] if len(matches) == 1 else None
            # Carry only the trusted topic identifier, never past source text or patient details.
            if not matches and re.fullmatch(
                r"(?:what about (?:that|precautions|causes|symptoms|prevention)|and then|what next)[?.! ]*",
                normalized,
            ):
                for turn in reversed(recent[-CONTEXT_TURNS:]):
                    if turn.reply.kind == "emergency":
                        break
                    if turn.reply.knowledge and turn.reply.knowledge.answer:
                        topic = next(
                            (
                                t
                                for t in self.knowledge.topics
                                if t.id == turn.reply.knowledge_topic
                            ),
                            None,
                        )
                        break
                    # A topic change, failed answer or app-help turn ends implicit carryover.
                    break
                if topic is not None:
                    text = f"About {topic.aliases[0]}: {text}"
            if topic is not None:
                state.update(medical_question=text, medical_topic=topic.id)
        try:
            with tracing_context(enabled=False, parent=False):
                seconds = (
                    self.discovery.seconds + GRAPH_TIMEOUT_SECONDS
                    if state.get("discovery_requested")
                    else 45
                    if state.get("document_id")
                    else self.medication.seconds + GRAPH_TIMEOUT_SECONDS
                    if state.get("medication_question")
                    else self.knowledge.settings.seconds + GRAPH_TIMEOUT_SECONDS
                    if state.get("medical_question")
                    else 8
                    if state.get("draft_requested")
                    else GRAPH_TIMEOUT_SECONDS
                )
                async with asyncio.timeout(seconds):
                    result = await self._graph.ainvoke(
                        state,
                        context=ChatRun(caller, draft_run, discovery_command, discovery_state),
                        config={"recursion_limit": 8, "callbacks": []},
                    )
            return result.get("reply")
        except ServiceError:
            if (
                state.get("discovery_requested")
                or state.get("appointment_requested")
                or state.get("monitoring_requested")
            ):
                raise
            return None
        except Exception:
            # Do not retain graph internals or exception text. Cancellation still propagates.
            return _expected_reply(state) if state["urgent"] else None


SessionKey = tuple[str, str]


@dataclass(slots=True)
class _Conversation:
    conversation_id: UUID
    expires_at: int
    timer: asyncio.TimerHandle
    revision: int = 0
    turns: list[ChatTurn] = field(default_factory=list)
    medical_allowed: bool = False
    intake: IntakeState | None = None
    clinician_allowed: bool = False
    draft_attempts: int = 0
    discovery: DiscoveryResult | None = None


class ChatService:
    def __init__(self, supervisor: Supervisor, *, memory=None) -> None:
        self._supervisor = supervisor
        self.memory = memory
        self.drafts = None
        self._conversations: dict[SessionKey, _Conversation] = {}
        self._pending: set[SessionKey] = set()
        self.on_forget = lambda key: None

    @property
    def discovery_enabled(self) -> bool:
        return getattr(self._supervisor, "discovery", None) is not None

    @property
    def private_medical_enabled(self) -> bool:
        agent = getattr(self._supervisor, "knowledge", None)
        medication = getattr(self._supervisor, "medication", None)
        documents = getattr(self._supervisor, "documents", None)
        intake = getattr(self._supervisor, "intake", None)
        return bool(
            (agent is not None and agent.settings.enabled)
            or (medication is not None and medication.enabled)
            or (documents is not None and documents.enabled)
            or (intake is not None and intake.enabled)
        )

    @staticmethod
    def _key(caller: Caller) -> SessionKey:
        return caller.claims.sub, caller.claims.session_id

    def _discard(self, key: SessionKey) -> None:
        if self.drafts:
            self.drafts.forget(key)
        previous = self._conversations.pop(key, None)
        if previous is not None:
            previous.timer.cancel()
        self.on_forget(key)

    def redact_document(self, key, identity):
        if self.drafts and any(
            e.key == key
            and any(str(r["document_id"]) == str(identity) for r in e.draft.sources.reports)
            for e in self.drafts.entries.values()
        ):
            self.drafts.invalidate(key)
        conversation = self._conversations.get(key)
        if conversation:
            conversation.turns[:] = [
                turn.model_copy(
                    update={
                        "reply": ChatReply(
                            kind="capability_unavailable",
                            intent=ChatIntent.REPORT_INTERPRETATION,
                            message="Temporary document deleted or expired; extracted content was removed.",
                        )
                    }
                )
                if turn.document_id == identity
                or (
                    turn.reply.triage
                    and any(r.document_id == identity for r in turn.reply.triage.report_references)
                )
                else turn
                for turn in conversation.turns
            ]

    def forget(self, caller: Caller) -> None:
        self._discard(self._key(caller))

    def emergency_for(self, caller, text):
        current = self._find(caller)
        symptoms = location = ""
        if current and current.intake:
            intake = current.intake
            symptoms = intake.facts["symptoms"].value or ""
            if intake.observations:
                symptoms = " ".join(
                    o.value
                    for o in intake.observations
                    if o.field == "symptoms"
                    and o.assertion in {"present", "uncertain"}
                    and not o.superseded
                )
            location = (
                text if intake.pending == "location" else intake.facts["location"].value or ""
            )
        signals = contextual_screen(text, symptoms, location)
        if signals and getattr(self._supervisor, "monitoring", None):
            self._supervisor.monitoring.interrupt(caller, text)
        if signals and getattr(self._supervisor, "appointments", None):
            self._supervisor.appointments.interrupt(caller)
        return (
            ChatReply(kind="emergency", message=_EMERGENCY, emergency_signals=signals)
            if signals
            else None
        )

    def close(self) -> None:
        for key in tuple(self._conversations):
            self._discard(key)

    def _find(self, caller: Caller) -> _Conversation | None:
        key = self._key(caller)
        now = time.time()
        if caller.claims.exp <= now:
            self._discard(key)
            raise ServiceError(Failure.UNAUTHENTICATED)
        conversation = self._conversations.get(key)
        if conversation is not None and conversation.expires_at <= now:
            self._discard(key)
            return None
        return conversation

    def _start(self, caller: Caller) -> _Conversation:
        key = self._key(caller)
        now = time.time()
        if len(self._conversations) >= MAX_CONVERSATIONS:
            for other, conversation in tuple(self._conversations.items()):
                if conversation.expires_at <= now:
                    self._discard(other)
            if len(self._conversations) >= MAX_CONVERSATIONS:
                raise ServiceError(Failure.CHAT_UNAVAILABLE)
        timer = asyncio.get_running_loop().call_later(caller.claims.exp - now, self._discard, key)
        conversation = _Conversation(uuid4(), caller.claims.exp, timer)
        self._conversations[key] = conversation
        return conversation

    def _history(self, conversation: _Conversation) -> ChatHistory:
        return ChatHistory(
            conversation_id=conversation.conversation_id,
            revision=conversation.revision,
            turns=list(conversation.turns),
            intake=conversation.intake,
            memory_enabled=self.memory is not None and conversation.medical_allowed,
            drafts_enabled=self.drafts is not None and conversation.clinician_allowed,
            care_enabled=getattr(self, "care_enabled", False),
            discovery_enabled=getattr(self._supervisor, "discovery", None) is not None,
            appointments_enabled=getattr(self._supervisor, "appointments", None) is not None,
            monitoring_enabled=getattr(self._supervisor, "monitoring", None) is not None,
            discovery=conversation.discovery,
        )

    def history(
        self, caller: Caller, *, medical_allowed=False, clinician_allowed=False
    ) -> ChatHistory:
        current = self._find(caller)
        if current is not None and (
            current.medical_allowed != medical_allowed
            or current.clinician_allowed != clinician_allowed
        ):
            self.forget(caller)
            current = None
        current = current or self._start(caller)
        current.medical_allowed = medical_allowed
        current.clinician_allowed = clinician_allowed
        return self._history(current)

    def reset(
        self, caller: Caller, expected: UUID, *, medical_allowed=False, clinician_allowed=False
    ) -> ChatHistory:
        current = self._find(caller)
        if current is None or current.conversation_id != expected:
            raise ServiceError(Failure.CHAT_CHANGED)
        self.forget(caller)
        return self.history(
            caller, medical_allowed=medical_allowed, clinician_allowed=clinician_allowed
        )

    async def reply(
        self,
        caller: Caller,
        message: ChatMessage,
        reauthorize: Callable[[], Awaitable[None]],
        *,
        medical_allowed=False,
        emergency_override=None,
        clinician_allowed=False,
    ) -> ChatHistory:
        conversation = self._find(caller)
        if conversation is None or conversation.conversation_id != message.conversation_id:
            raise ServiceError(Failure.CHAT_CHANGED)
        if (
            conversation.medical_allowed != medical_allowed
            or conversation.clinician_allowed != clinician_allowed
        ):
            self.forget(caller)
            raise ServiceError(Failure.DENIED)
        for turn in conversation.turns:
            if turn.turn_id == message.turn_id:
                if (
                    turn.message,
                    turn.revision,
                    turn.document_id,
                    turn.intake_action,
                    turn.synthetic_consent,
                    turn.use_memory,
                    turn.memory_profile,
                    turn.memory_revision,
                    turn.report_context,
                    turn.discovery_command,
                ) != (
                    message.message,
                    message.revision,
                    message.document_id,
                    message.intake_action,
                    message.synthetic_consent,
                    message.use_memory,
                    message.memory_profile,
                    message.memory_revision,
                    message.report_context,
                    message.discovery_command,
                ):
                    raise ServiceError(Failure.CHAT_CHANGED)
                await reauthorize()
                return self._history(conversation)
        key = self._key(caller)
        if key in self._pending or message.revision != conversation.revision:
            raise ServiceError(Failure.CHAT_CHANGED)
        if len(self._pending) >= MAX_ACTIVE_REPLIES:
            raise ServiceError(Failure.CHAT_UNAVAILABLE)

        self._pending.add(key)
        try:
            seed = None
            triage_memory = None
            triage_reports = []
            draft_run = None
            if emergency_override is not None:
                pass
            elif message.intake_action in {"triage", "draft"}:
                if not medical_allowed:
                    raise ServiceError(Failure.DENIED)
                if message.intake_action == "draft" and (
                    not clinician_allowed or self.drafts is None
                ):
                    raise ServiceError(Failure.DENIED)
                if message.use_memory:
                    if self.memory is None:
                        raise ServiceError(Failure.DENIED)
                    view = await self.memory.view(
                        caller,
                        conversation.intake.facts["symptoms"].value if conversation.intake else "",
                    )
                    if (
                        not view["active"]
                        or not view["context"]
                        or view["active"]["id"] != str(message.memory_profile)
                        or view["active"]["revision"] != message.memory_revision
                    ):
                        raise ServiceError(Failure.CONFLICT)
                    triage_memory = view["context"]
                for ref in message.report_context:
                    documents = getattr(self._supervisor, "documents", None)
                    if documents is None:
                        raise ServiceError(Failure.DENIED)
                    review, expires = await documents.triage_findings(
                        caller, ref.document_id, ref.review_revision
                    )
                    triage_reports.append((review, expires))
                if message.intake_action == "draft":
                    draft_run = await self.drafts.prepare(
                        caller, message, conversation, triage_memory, tuple(triage_reports)
                    )
            elif message.report_context:
                raise ServiceError(Failure.INVALID)
            elif message.use_memory:
                if self.memory is None or not medical_allowed:
                    raise ServiceError(Failure.DENIED)
                seed = await self.memory.seed(
                    caller, message.memory_profile, message.memory_revision
                )
            recent = tuple(conversation.turns[-CONTEXT_TURNS:])
            if emergency_override is not None:
                reply = emergency_override
            elif isinstance(self._supervisor, Supervisor):
                reply = await self._supervisor.reply_authorized(
                    caller,
                    message.message,
                    recent,
                    medical_allowed=medical_allowed,
                    document_id=message.document_id,
                    intake_state=conversation.intake,
                    intake_action=message.intake_action,
                    synthetic_consent=message.synthetic_consent,
                    memory_seed=seed,
                    triage_memory=triage_memory,
                    triage_reports=tuple(triage_reports),
                    draft_run=draft_run,
                    discovery_command=message.discovery_command,
                    discovery_state=conversation.discovery,
                )
            else:
                reply = await self._supervisor.reply(message.message, recent)
            if reply is None:
                raise ServiceError(Failure.CHAT_UNAVAILABLE)
            await reauthorize()
            for ref in () if reply.kind == "emergency" else message.report_context:
                await self._supervisor.documents.triage_findings(
                    caller, ref.document_id, ref.review_revision
                )
            if (
                message.document_id
                and getattr(self._supervisor, "documents", None)
                and reply.kind != "emergency"
            ):
                await self._supervisor.documents.check(caller, message.document_id)
            reply = ChatReply.model_validate(reply.model_dump())
            if self._find(caller) is not conversation:
                raise ServiceError(Failure.CHAT_CHANGED)
            if reply.discovery is not None:
                conversation.discovery = reply.discovery
            if reply.kind == "emergency":
                conversation.discovery = None
            if reply.intake is not None:
                if self.drafts:
                    self.drafts.invalidate(key)
                conversation.intake = reply.intake
            elif reply.kind == "emergency" and conversation.intake is not None:
                conversation.intake = conversation.intake.model_copy(
                    update={
                        "status": "interrupted",
                        "pending": None,
                        "question": None,
                    }
                )
            if reply.kind == "emergency" and self.drafts:
                self.drafts.invalidate(key)
            if draft_run and draft_run.candidate and reply.kind == "clinical_draft":
                await self.drafts.commit(caller, draft_run)
            conversation.turns.append(
                ChatTurn(
                    turn_id=message.turn_id,
                    revision=message.revision,
                    message=message.message,
                    reply=reply,
                    document_id=message.document_id,
                    intake_action=message.intake_action,
                    synthetic_consent=message.synthetic_consent,
                    use_memory=message.use_memory,
                    memory_profile=message.memory_profile,
                    memory_revision=message.memory_revision,
                    report_context=message.report_context,
                    discovery_command=message.discovery_command,
                )
            )
            del conversation.turns[:-MAX_TURNS]
            conversation.revision += 1
            return self._history(conversation)
        finally:
            self._pending.discard(key)
