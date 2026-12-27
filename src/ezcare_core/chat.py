"""Local chat supervision and bounded, session-owned conversations."""

import asyncio
import re
import time
import unicodedata
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from uuid import UUID, uuid4

from langsmith import tracing_context

from ezcare_core.ai import AIService, ChatIntent, OfflineChatProvider
from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.discovery.contracts import Result as DiscoveryResult
from ezcare_core.emergency import contextual_screen
from ezcare_core.intake import IntakeState
from ezcare_core.supabase import Caller

from .orchestration.contracts import ChatHistory as ChatHistory
from .orchestration.contracts import ChatMessage as ChatMessage
from .orchestration.contracts import ChatReply as ChatReply
from .orchestration.contracts import ChatRun as ChatRun
from .orchestration.contracts import ChatTurn as ChatTurn
from .orchestration.contracts import ConversationId as ConversationId
from .orchestration.contracts import HelpTopic as HelpTopic
from .orchestration.contracts import SupervisorState as SupervisorState
from .orchestration.graph import build_graph
from .orchestration.limits import CONTEXT_TURNS as CONTEXT_TURNS
from .orchestration.limits import GRAPH_TIMEOUT_SECONDS as GRAPH_TIMEOUT_SECONDS
from .orchestration.limits import MAX_ACTIVE_REPLIES as MAX_ACTIVE_REPLIES
from .orchestration.limits import MAX_CONVERSATIONS as MAX_CONVERSATIONS
from .orchestration.limits import MAX_MESSAGE_CHARS as MAX_MESSAGE_CHARS
from .orchestration.limits import MAX_TURNS as MAX_TURNS
from .orchestration.policy import _EMERGENCY, _INTENT_CUES, _expected_reply, _signals
from .orchestration.policy import emergency_reply as emergency_reply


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
        application_help=False,
    ) -> None:
        self.live = False
        self.application_help = application_help
        self._ai = ai
        self.knowledge = knowledge
        self.medication = medication
        self.documents = documents
        self.intake = intake
        self.triage = triage
        self.draft_agent = draft_agent
        self.discovery = discovery
        self.appointments = None
        self.monitoring = None
        self.test_patient_medication = False
        ai = ai if ai is not None else AIService(OfflineChatProvider())

        self._graph = build_graph(self, ai)

    async def reply(self, text: str, recent: Sequence[ChatTurn] = ()) -> ChatReply | None:
        return await self.reply_authorized(None, text, recent)

    async def reply_authorized(
        self,
        caller,
        text,
        recent=(),
        *,
        medical_allowed=False,
        intake_allowed=False,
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
        education_topic=None,
        previous_education=None,
        public_only=False,
    ):
        state = _signals(text, recent)
        # Emergency interruption precedes every agent, consent question and model call.
        if state["urgent"]:
            return _expected_reply(state)
        if self.application_help and re.fullmatch(
            r"(?:hi|hello|hey|good (?:morning|afternoon|evening))[!. ]*", text.strip(), re.I
        ):
            return ChatReply(
                kind="conversation",
                message="Hello. What health topic or medication term would you like to explore?",
            )
        if self.live and (medical_allowed or intake_allowed):
            state.update(routing_text=text, recent=tuple(recent[-3:]), live_authorized=True)
        wants_monitoring = (
            not public_only
            and self.monitoring is not None
            and re.search(_INTENT_CUES[ChatIntent.MONITORING], text, re.I) is not None
            and discovery_command is None
            and intake_action is None
            and document_id is None
        )
        if wants_monitoring:
            state["monitoring_requested"] = True
        wants_appointment = (
            not public_only
            and not wants_monitoring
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
            and (
                discovery_command is not None
                or ChatIntent.APPLICATION_ASSISTANCE not in state["cues"]
                and self.discovery.routes(text, discovery_state)
            )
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
                        r"(?:(?:what (?:is|are)|tell me about|explain|review .*report)\b|(?:SYNTHETIC RX|reference)\s*:)",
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
            if not (
                (medical_allowed or intake_allowed)
                and self.intake is not None
                and self.intake.enabled
            ):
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
            (
                medical_allowed
                or (
                    self.test_patient_medication
                    and intake_allowed
                    and re.search(r"\bDEMO-[A-Za-z]+\b", text, re.I)
                )
            )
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
            and caller is not None
            and (medical_allowed or getattr(self.knowledge, "public_education", False))
            and self.knowledge is not None
            and self.knowledge.settings.enabled
        ):
            education = getattr(self.knowledge, "public_education", False)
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
                prior_question = previous_education if education else None
                for turn in reversed(recent[-CONTEXT_TURNS:]):
                    if turn.reply.kind == "emergency":
                        break
                    if turn.reply.knowledge and turn.reply.knowledge.answer:
                        if education:
                            prior_question = turn.message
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
                if topic is None and education_topic:
                    topic = next(
                        (t for t in self.knowledge.topics if t.id == education_topic), None
                    )
                if topic is not None:
                    text = f"About {topic.aliases[0]}: {text}"
                elif prior_question and getattr(self.knowledge, "archive", None):
                    prior = self.knowledge.educational_question(prior_question)
                    if prior and len(prior) <= 300:
                        text = f"{text} In relation to this earlier educational question: {prior}"
            if education:
                query = self.knowledge.educational_question(text)
                if query:
                    state.update(medical_question=query, medical_topic=topic.id if topic else None)
            elif topic is not None:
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
                if self.live:
                    seconds = max(seconds, 35)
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
    intake_allowed: bool = False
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
            (
                agent is not None
                and agent.settings.enabled
                and not getattr(agent, "public_education", False)
            )
            or (medication is not None and medication.enabled)
            or (documents is not None and documents.enabled)
            or (intake is not None and intake.enabled)
        )

    @property
    def education_enabled(self) -> bool:
        agent = self._supervisor.knowledge
        return bool(agent and getattr(agent, "public_education", False))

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
            conversation_archive_enabled=getattr(self, "conversation_archive_enabled", False),
            synthetic_intake_enabled=conversation.intake_allowed,
            synthetic_documents_enabled=conversation.intake_allowed
            and getattr(self, "synthetic_patient_documents", False),
            medical_tools_enabled=conversation.medical_allowed,
            knowledge_origin="permitted_sources"
            if self._supervisor.knowledge is not None
            and not getattr(self._supervisor.knowledge.retriever, "synthetic", False)
            else "synthetic",
            inference_mode="live_groq"
            if self._supervisor.live
            and (conversation.medical_allowed or conversation.intake_allowed)
            else "offline",
            conversation_id=conversation.conversation_id,
            revision=conversation.revision,
            turns=list(conversation.turns),
            intake=conversation.intake,
            memory_enabled=self.memory is not None
            and (
                conversation.medical_allowed
                or conversation.intake_allowed
                and getattr(self.memory, "patient_family", None) is not None
            ),
            drafts_enabled=self.drafts is not None and conversation.clinician_allowed,
            care_enabled=getattr(self, "care_enabled", False),
            discovery_enabled=getattr(self._supervisor, "discovery", None) is not None,
            appointments_enabled=getattr(self._supervisor, "appointments", None) is not None,
            monitoring_enabled=getattr(self._supervisor, "monitoring", None) is not None,
            discovery=conversation.discovery,
        )

    def history(
        self,
        caller: Caller,
        *,
        medical_allowed=False,
        clinician_allowed=False,
        intake_allowed=False,
    ) -> ChatHistory:
        current = self._find(caller)
        if current is not None and (
            current.medical_allowed != medical_allowed
            or current.clinician_allowed != clinician_allowed
            or current.intake_allowed != intake_allowed
        ):
            self.forget(caller)
            current = None
        current = current or self._start(caller)
        current.medical_allowed = medical_allowed
        current.clinician_allowed = clinician_allowed
        current.intake_allowed = intake_allowed
        return self._history(current)

    def reset(
        self,
        caller: Caller,
        expected: UUID,
        *,
        medical_allowed=False,
        clinician_allowed=False,
        intake_allowed=False,
    ) -> ChatHistory:
        current = self._find(caller)
        if current is None or current.conversation_id != expected:
            raise ServiceError(Failure.CHAT_CHANGED)
        self.forget(caller)
        return self.history(
            caller,
            medical_allowed=medical_allowed,
            clinician_allowed=clinician_allowed,
            intake_allowed=intake_allowed,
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
        intake_allowed=False,
    ) -> ChatHistory:
        conversation = self._find(caller)
        if conversation is None or conversation.conversation_id != message.conversation_id:
            raise ServiceError(Failure.CHAT_CHANGED)
        if (
            conversation.medical_allowed != medical_allowed
            or conversation.clinician_allowed != clinician_allowed
            or conversation.intake_allowed != intake_allowed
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
                if self.memory is None or not (
                    medical_allowed or intake_allowed and message.intake_action == "start"
                ):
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
                    intake_allowed=intake_allowed,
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
                hook = getattr(self, "on_retained_intake_change", None)
                if hook is not None and reply.kind != "emergency":
                    await hook(caller, conversation, reply.intake)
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
            reference_permit = (
                getattr(getattr(self._supervisor.knowledge, "retriever", None), "permit", None)
                if reply.knowledge and reply.knowledge.answer
                else None
            )
            reference_expiry = (
                reference_permit.check().get("expires") if reference_permit is not None else None
            )
            if reference_expiry is not None:
                lease = int(reference_expiry)
                if lease < conversation.expires_at:
                    conversation.expires_at = lease
                    conversation.timer.cancel()
                    conversation.timer = asyncio.get_running_loop().call_later(
                        max(0, lease - time.time()), self._discard, key
                    )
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
