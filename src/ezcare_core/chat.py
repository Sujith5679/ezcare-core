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
from pydantic import BaseModel, ConfigDict, Field, field_validator

from ezcare_core.ai import AIService, ChatIntent, OfflineChatProvider
from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.schemas import Input
from ezcare_core.supabase import Caller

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

_EMERGENCY = (
    "If this is happening now, call 112 in India or your local emergency number elsewhere. "
    "Do not wait for a chat reply. EzCare cannot contact emergency services for you."
)
_UNSUPPORTED = "I couldn’t match this to a supported request. Try asking how to use your demo profile, consent, or chat."
_UNAVAILABLE = {
    ChatIntent.MEDICAL_KNOWLEDGE: "Medical information",
    ChatIntent.MEDICATION_INFORMATION: "Medication information",
    ChatIntent.REPORT_INTERPRETATION: "Report interpretation",
    ChatIntent.SYMPTOM_ASSESSMENT: "Symptom assessment",
    ChatIntent.HEALTHCARE_DISCOVERY: "Healthcare discovery",
    ChatIntent.MONITORING: "Health monitoring",
}

# These English phrases are a preliminary escalation check, not a triage tool.
_URGENT = re.compile(
    r"\b(?:(?:can't|can not|cannot|unable to) breathe|(?:not|stopped) breathing|"
    r"(?:trouble|difficulty) breathing|shortness of breath|chest (?:pain|pressure)|"
    r"pain in (?:my|the|their) chest|unconscious|unresponsive|"
    r"(?:heavy|severe|uncontrolled) bleeding|bleeding (?:heavily|won't stop)|"
    r"face droop(?:ing)?|slurred speech|overdose|choking)\b"
)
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
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)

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
    kind: Literal["application_help", "capability_unavailable", "unsupported", "emergency"]
    intent: ChatIntent | None = None
    topic: HelpTopic | None = None
    message: str


class ChatTurn(BaseModel):
    model_config = ConfigDict(frozen=True)
    turn_id: UUID
    revision: int
    message: str
    reply: ChatReply


class ChatHistory(BaseModel):
    conversation_id: UUID
    revision: int
    turns: list[ChatTurn]


class SupervisorState(TypedDict):
    urgent: bool
    cues: tuple[ChatIntent, ...]
    topic: HelpTopic | None
    intent: NotRequired[ChatIntent | None]
    reply: NotRequired[ChatReply | None]


def _signals(text: str, recent: Sequence[ChatTurn]) -> SupervisorState:
    normalized = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    normalized = " ".join(normalized.split())
    if _URGENT.search(normalized):
        return {"urgent": True, "cues": (), "topic": None}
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
        return ChatReply(kind="emergency", message=_EMERGENCY)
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
    def __init__(self, ai: AIService | None = None) -> None:
        ai = ai if ai is not None else AIService(OfflineChatProvider())

        async def classify(state: SupervisorState) -> dict:
            result = await ai.classify_chat(state["cues"])
            return {
                "intent": ChatIntent(result.output["intent"]) if result.status == "ok" else None
            }

        def screen(state: SupervisorState) -> dict:
            return {"reply": _expected_reply(state) if state["urgent"] else None}

        def respond(state: SupervisorState) -> dict:
            return {"reply": _expected_reply(state)}

        def validate(state: SupervisorState) -> dict:
            expected = _expected_reply(state)
            return {"reply": expected if state.get("reply") == expected else None}

        graph = StateGraph(SupervisorState)
        graph.add_node("screen", screen)
        graph.add_node("classify", classify)
        graph.add_node("application_help", respond)
        graph.add_node("capability_unavailable", respond)
        graph.add_node("unsupported", respond)
        graph.add_node("fallback", lambda _state: {"reply": None})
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
            lambda state: routes.get(state.get("intent"), "fallback"),
            ["application_help", "unsupported", "capability_unavailable", "fallback"],
        )
        for node in ("application_help", "capability_unavailable", "unsupported", "fallback"):
            graph.add_edge(node, "validate")
        graph.add_edge("validate", END)
        self._graph = graph.compile()

    async def reply(self, text: str, recent: Sequence[ChatTurn] = ()) -> ChatReply | None:
        state = _signals(text, recent)
        try:
            with tracing_context(enabled=False, parent=False):
                async with asyncio.timeout(GRAPH_TIMEOUT_SECONDS):
                    result = await self._graph.ainvoke(state, config={"recursion_limit": 8})
            return result.get("reply")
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


class ChatService:
    def __init__(self, supervisor: Supervisor) -> None:
        self._supervisor = supervisor
        self._conversations: dict[SessionKey, _Conversation] = {}
        self._pending: set[SessionKey] = set()

    @staticmethod
    def _key(caller: Caller) -> SessionKey:
        return caller.claims.sub, caller.claims.session_id

    def _discard(self, key: SessionKey) -> None:
        previous = self._conversations.pop(key, None)
        if previous is not None:
            previous.timer.cancel()

    def forget(self, caller: Caller) -> None:
        self._discard(self._key(caller))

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

    @staticmethod
    def _history(conversation: _Conversation) -> ChatHistory:
        return ChatHistory(
            conversation_id=conversation.conversation_id,
            revision=conversation.revision,
            turns=list(conversation.turns),
        )

    def history(self, caller: Caller) -> ChatHistory:
        return self._history(self._find(caller) or self._start(caller))

    def reset(self, caller: Caller, expected: UUID) -> ChatHistory:
        current = self._find(caller)
        if current is None or current.conversation_id != expected:
            raise ServiceError(Failure.CHAT_CHANGED)
        self.forget(caller)
        return self._history(self._start(caller))

    async def reply(
        self, caller: Caller, message: ChatMessage, reauthorize: Callable[[], Awaitable[None]]
    ) -> ChatHistory:
        conversation = self._find(caller)
        if conversation is None or conversation.conversation_id != message.conversation_id:
            raise ServiceError(Failure.CHAT_CHANGED)
        for turn in conversation.turns:
            if turn.turn_id == message.turn_id:
                if (turn.message, turn.revision) != (message.message, message.revision):
                    raise ServiceError(Failure.CHAT_CHANGED)
                return self._history(conversation)
        key = self._key(caller)
        if key in self._pending or message.revision != conversation.revision:
            raise ServiceError(Failure.CHAT_CHANGED)
        if len(self._pending) >= MAX_ACTIVE_REPLIES:
            raise ServiceError(Failure.CHAT_UNAVAILABLE)

        self._pending.add(key)
        try:
            reply = await self._supervisor.reply(
                message.message, tuple(conversation.turns[-CONTEXT_TURNS:])
            )
            if reply is None:
                raise ServiceError(Failure.CHAT_UNAVAILABLE)
            await reauthorize()
            if self._find(caller) is not conversation:
                raise ServiceError(Failure.CHAT_CHANGED)
            conversation.turns.append(
                ChatTurn(
                    turn_id=message.turn_id,
                    revision=message.revision,
                    message=message.message,
                    reply=reply,
                )
            )
            del conversation.turns[:-MAX_TURNS]
            conversation.revision += 1
            return self._history(conversation)
        finally:
            self._pending.discard(key)
