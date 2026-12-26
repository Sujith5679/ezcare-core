"""Local chat supervision and bounded, session-owned conversations."""

from langgraph.graph import END, START, StateGraph

from ezcare_core.ai import ChatIntent
from ezcare_core.documents.contracts import ReportResult
from ezcare_core.knowledge.answers.contracts import AnswerResult
from ezcare_core.medications.contracts import MedicationResult

from .contracts import ChatReply, ChatRun, SupervisorState
from .policy import _EMERGENCY, _UNAVAILABLE, _expected_reply


def build_graph(self, ai):
    """Construct the existing bounded graph; session ownership stays in ChatService."""
    knowledge, medication, documents = self.knowledge, self.medication, self.documents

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
        result = (
            await ai.classify_text(state["routing_text"], state["cues"])
            if state.get("live_authorized")
            else await ai.classify_chat(state["cues"])
        )
        if result.status != "ok" and state.get("live_authorized"):
            result = await ai.classify_chat(state["cues"])
        return {"intent": ChatIntent(result.output["intent"]) if result.status == "ok" else None}

    def screen(state: SupervisorState) -> dict:
        return {"reply": _expected_reply(state) if state["urgent"] else None}

    async def respond(state: SupervisorState) -> dict:
        if state.get("live_authorized") and state.get("intent") in {
            ChatIntent.APPLICATION_ASSISTANCE,
            ChatIntent.UNSUPPORTED,
        }:
            return {
                "reply": await ai.converse(
                    state["routing_text"], state.get("recent", ()), state["intent"]
                )
            }
        return {"reply": _expected_reply(state, application=self.application_help)}

    def validate(state: SupervisorState) -> dict:
        if (
            state.get("live_authorized")
            and not state["urgent"]
            and state.get("reply")
            and state["reply"].kind == "conversation"
            and state.get("intent") in {ChatIntent.APPLICATION_ASSISTANCE, ChatIntent.UNSUPPORTED}
        ):
            return {"reply": ChatReply.model_validate(state["reply"].model_dump())}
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
        expected = _expected_reply(state, application=self.application_help)
        return {"reply": expected if state.get("reply") == expected else None}

    async def medical(state: SupervisorState, runtime) -> dict:
        result = await knowledge.answer(runtime.context.caller, {"text": state["medical_question"]})
        result = AnswerResult.model_validate(result.model_dump())
        if result.safety_outcome == "emergency":
            return {"reply": ChatReply(kind="emergency", message=_EMERGENCY)}
        return {
            "reply": ChatReply(
                kind="medical_knowledge",
                intent=ChatIntent.MEDICAL_KNOWLEDGE,
                message=(
                    "General medical education with source citations."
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
        from ezcare_core.drafts.service import ClinicalDrafts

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
    return graph.compile()
