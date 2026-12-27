"""Finite LangGraph knowledge agent; caller authorization never comes from a model."""

import asyncio
import threading
import time
from dataclasses import dataclass
from typing import NotRequired, TypedDict
from uuid import uuid4

from ezcare_gateway import ErrorCode, SuccessResponse
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from ..agentic.planning import EMERGENCY
from ..realtime.contracts import Response as RetrievalResponse
from . import grounding
from .authorization import Denied
from .contracts import AnswerResult, Question, RequestError, Settings
from .gateway import GatewayAnswers


class Cancelled(Exception):
    pass


def emergency(text):
    from ...chat import emergency_reply

    reply = emergency_reply(text)
    return reply or (emergency_reply("cannot breathe") if EMERGENCY.search(text) else None)


class State(TypedDict):
    question: Question
    result: NotRequired[AnswerResult]
    topic: NotRequired[object]
    retrieval_request: NotRequired[object]
    retrieval: NotRequired[object]
    packed: NotRequired[object]
    generated: NotRequired[object]


@dataclass
class Run:
    service: object
    caller: object
    question: Question
    request_id: str
    deadline: float
    stop: threading.Event
    cancelled: object
    snapshot: object = None

    def alive(self):
        if self.stop.is_set() or self.cancelled():
            raise Cancelled
        if time.monotonic() >= self.deadline:
            raise TimeoutError

    async def check(self):
        self.alive()
        if self.service.authorization is None:
            raise Denied
        current = await self.service.authorization.snapshot(
            self.caller, self.question.active_profile_id
        )
        if self.snapshot is None:
            self.snapshot = current
        elif current != self.snapshot:
            raise Denied
        self.alive()
        return True

    def sensitive(self, text):
        if self.caller is None:
            return False
        claims = self.caller.claims
        values = (
            self.caller.bearer,
            claims.sub,
            claims.session_id,
            claims.email,
            str(self.question.active_profile_id) if self.question.active_profile_id else "",
        )
        return any(value and value.casefold() in text.casefold() for value in values)

    def result(self, status, safety="research_only", **kwargs):
        return AnswerResult(
            request_id=self.request_id,
            status=status,
            safety_outcome=safety,
            limitations=(*self.service.answer_limitations, *self.service.reference_warnings),
            uncertainty=grounding.UNCERTAINTY,
            **kwargs,
        )


class MedicalKnowledgeAgent:
    def __init__(
        self,
        *,
        authorization=None,
        retriever=None,
        topics=(),
        settings=None,
        mock_provider=None,
        provider_factory=None,
        planner=None,
    ):
        self.authorization, self.retriever, self.topics = authorization, retriever, tuple(topics)
        self.settings = settings or Settings()
        self.gateway = GatewayAnswers(
            self.settings, mock_provider=mock_provider, provider_factory=provider_factory
        )
        self.explainer = None
        self.reference_warnings = ()
        self.answer_limitations = grounding.LIMITATIONS
        self.planner = planner or grounding.plan

        def screen(state, runtime):
            run = runtime.context
            reply = emergency(state["question"].text)
            if reply:
                return {
                    "result": run.result("completed", "emergency", emergency_message=reply.message)
                }
            if not self.settings.enabled:
                return {
                    "result": run.result(
                        "denied",
                        "disabled",
                        error=RequestError(
                            code="feature_disabled",
                            message="Experimental medical answers are disabled.",
                        ),
                    )
                }
            reason = grounding.question_block(state["question"].text)
            if reason:
                return {
                    "result": run.result(
                        "denied",
                        "blocked",
                        error=RequestError(
                            code=reason,
                            message="This service cannot provide personalized treatment, prescriptions or execute instructions.",
                        ),
                    )
                }
            return {}

        async def authorize(state, runtime):
            run = runtime.context
            await run.check()
            if run.sensitive(state["question"].text):
                raise Denied
            return {}

        def plan(state, runtime):
            run = runtime.context
            run.alive()
            planned = self.planner(
                state["question"], self.topics, self.settings, run.deadline - time.monotonic()
            )
            if planned is None:
                return {
                    "result": run.result(
                        "abstained",
                        evidence_availability="insufficient",
                        error=RequestError(
                            code="topic_unclear",
                            message="Choose one supported topic; evidence requirements are unclear.",
                        ),
                    )
                }
            topic, request = planned
            if not self.settings.real_retrieval_authorized and (
                not getattr(self.retriever, "synthetic", False)
                or any(not s.startswith("synthetic:") for s in topic.sources)
            ):
                return {
                    "result": run.result(
                        "denied",
                        "blocked",
                        error=RequestError(
                            code="retrieval_not_authorized",
                            message="This retrieval execution is not authorized.",
                        ),
                    )
                }
            return {"topic": topic, "retrieval_request": request}

        async def retrieve(state, runtime):
            run = runtime.context
            await run.check()
            if self.retriever is None:
                return {
                    "result": run.result(
                        "unavailable",
                        error=RequestError(
                            code="retrieval_unavailable",
                            message="Evidence retrieval is unavailable.",
                        ),
                    )
                }
            value = await self.retriever.retrieve(
                state["retrieval_request"], run.check, run.deadline, run.stop
            )
            await run.check()
            response = RetrievalResponse.model_validate(value.model_dump())
            if response.outcome != "candidate_evidence":
                if response.outcome in {"timeout", "cancelled", "not_authorized", "unavailable"}:
                    status = {"not_authorized": "denied", "unavailable": "unavailable"}.get(
                        response.outcome, response.outcome
                    )
                    return {
                        "result": run.result(
                            status,
                            "blocked",
                            error=RequestError(
                                code="retrieval_" + response.outcome,
                                message="Evidence retrieval did not complete within the authorized request scope.",
                            ),
                        )
                    }
                return {
                    "result": run.result(
                        "abstained",
                        evidence_availability="insufficient",
                        error=RequestError(
                            code="evidence_unavailable",
                            message="Sufficient permitted evidence is unavailable.",
                        ),
                    )
                }
            return {"retrieval": response}

        async def assemble(state, runtime):
            run = runtime.context
            await run.check()
            packed = grounding.pack(
                run.request_id, state["question"], state["topic"], state["retrieval"], self.settings
            )
            if packed is None:
                return {
                    "result": run.result(
                        "abstained",
                        evidence_availability="irrelevant",
                        error=RequestError(
                            code="no_usable_context",
                            message="No relevant complete source context fits the safety and input limits.",
                        ),
                    )
                }
            if grounding.conflicting(packed):
                return {
                    "result": run.result(
                        "abstained",
                        evidence_availability="conflicting",
                        error=RequestError(
                            code="possible_conflict",
                            message="Possibly conflicting source wording needs independent review.",
                        ),
                    )
                }
            if run.sensitive(packed.request.model_dump_json()):
                raise Denied
            return {"packed": packed}

        async def generate(state, runtime):
            run = runtime.context
            await run.check()
            packed = state["packed"]
            value = await self.gateway.generate(
                packed.request,
                run.check,
                lambda output: grounding.selection_valid(output, packed),
                run.deadline - time.monotonic(),
            )
            await run.check()
            if not isinstance(value, SuccessResponse):
                return {
                    "result": run.result(
                        "timeout"
                        if value.error.code == ErrorCode.PROVIDER_TIMEOUT
                        else "unavailable",
                        evidence_availability="candidate",
                        error=RequestError(
                            code=value.error.code.value.lower(),
                            message="The model did not return an acceptable grounded result.",
                        ),
                    )
                }
            if (
                value.request_id != run.request_id
                or not grounding.selection_valid(value.output, packed)
                or (
                    value.usage.input_tokens is not None
                    and value.usage.input_tokens > self.settings.max_input_tokens
                )
                or (
                    value.usage.output_tokens is not None
                    and value.usage.output_tokens > self.settings.max_output_tokens
                )
            ):
                return {
                    "result": run.result(
                        "unavailable",
                        error=RequestError(
                            code="invalid_grounding",
                            message="The model result could not be grounded.",
                        ),
                    )
                }
            return {"generated": value}

        async def finalize(state, runtime):
            run = runtime.context
            await run.check()
            generated = state["generated"]
            disposition = generated.output["disposition"]
            if disposition != "answer":
                return {
                    "result": run.result(
                        "abstained",
                        evidence_availability=disposition,
                        error=RequestError(
                            code="evidence_" + disposition,
                            message="The sources do not support a reliable answer to this question.",
                        ),
                    )
                }
            answer, refs = grounding.render(
                state["topic"], state["packed"], generated.output["evidence_ids"]
            )
            run.alive()
            result = run.result(
                "completed",
                answer=answer,
                citations=refs,
                evidence_availability="candidate",
                model=generated.model.model_dump(),
                usage=generated.usage.model_dump(),
            )
            if self.explainer is not None:
                result = await self.explainer(
                    result, run.check, run.deadline, question=run.question.text
                )
            await run.check()
            return {"result": result}

        graph = StateGraph(State, context_schema=Run)
        nodes = (screen, authorize, plan, retrieve, assemble, generate, finalize)
        for node in nodes:
            graph.add_node(node.__name__, node)
        graph.add_edge(START, "screen")
        for first, second in zip(nodes, nodes[1:], strict=False):
            name = second.__name__
            graph.add_conditional_edges(
                first.__name__,
                lambda state, next_=name: END if "result" in state else next_,
                [END, name],
            )
        graph.add_edge("finalize", END)
        self.graph = graph.compile()

    async def answer(self, caller, question, *, cancelled=lambda: False):
        identifier = str(uuid4())
        try:
            question = Question.model_validate(
                question.model_dump() if isinstance(question, Question) else question
            )
        except ValueError:
            return AnswerResult(
                request_id=identifier,
                status="invalid",
                safety_outcome="blocked",
                error=RequestError(code="invalid_question", message="Invalid question."),
            )
        reply = emergency(question.text)
        if reply:
            return AnswerResult(
                request_id=identifier,
                status="completed",
                safety_outcome="emergency",
                emergency_message=reply.message,
                limitations=(
                    "Deterministic emergency interruption; no retrieval or model was used.",
                ),
            )
        run = Run(
            self,
            caller,
            question,
            identifier,
            time.monotonic() + self.settings.seconds,
            threading.Event(),
            cancelled,
        )
        try:
            with tracing_context(enabled=False, parent=False, client=None):
                async with asyncio.timeout_at(run.deadline):
                    state = await self.graph.ainvoke(
                        {"question": question},
                        context=run,
                        config={"recursion_limit": 10, "callbacks": []},
                    )
                    result = state["result"]
                    if result.safety_outcome != "emergency":
                        run.alive()
                        if result.answer is not None:
                            await run.check()
                    return result
        except asyncio.CancelledError:
            raise
        except Cancelled:
            return run.result(
                "cancelled",
                "blocked",
                error=RequestError(code="cancelled", message="The request was cancelled."),
            )
        except TimeoutError:
            return run.result(
                "timeout",
                "blocked",
                error=RequestError(code="timeout", message="The request deadline elapsed."),
            )
        except Denied:
            return run.result(
                "denied",
                "blocked",
                error=RequestError(
                    code="not_authorized", message="This session cannot access the requested scope."
                ),
            )
        except Exception:
            return run.result(
                "unavailable",
                "blocked",
                error=RequestError(
                    code="request_unavailable",
                    message="The grounded answer service is unavailable.",
                ),
            )
        finally:
            run.stop.set()
