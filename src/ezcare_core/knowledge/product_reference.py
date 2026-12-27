"""Authenticated educational reference wiring for the ordinary chatbot."""

import logging
import os
import re
import time
from collections import deque
from dataclasses import dataclass, field

from ezcare_gateway import ConfigurationError, ErrorCode, ProviderFailure

from ..phase_c.runtime import LiveRuntime
from ..phase_d.knowledge import LocalSelection
from ..phase_d.permit import IntelligenceRuntime as PhaseDRuntime
from ..phase_d.retrieval import StagedEvidence
from ..phase_d.synthesis import Explainer
from .answers import MedicalKnowledgeAgent, Settings, Topic
from .answers.authorization import ApplicationAuthorization, Denied, Snapshot
from .answers.grounding import question_block
from .answers.retrieval import E5Adapter
from .application_inference import ApplicationInference
from .integrated_policy import HOME as INTEGRATED_HOME
from .integrated_policy import PIN as INTEGRATED_PIN
from .integrated_policy import authorized_local
from .integrated_policy import policy as integrated_policy
from .product_index import DATA, HOME, PIN, active, policy
from .realtime.service import Worker
from .registry import PROJECT_ROOT
from .selection.execution_manifest import python

TERMS = {
    "pharmacokinetics": "pharmacokinetics",
    "drug absorption": "drug absorption",
    "drug distribution": "drug distribution",
    "drug metabolism": "drug metabolism",
    "drug elimination": "drug excretion",
    "drug excretion": "drug excretion",
    "bioavailability": "bioavailability",
    "first pass metabolism": "first-pass metabolism",
    "first-pass metabolism": "first-pass metabolism",
    "drug half-life": "drug half-life",
}
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class GuestClaims:
    sub: str = ""
    session_id: str = ""
    email: str = ""


@dataclass(frozen=True)
class GuestCaller:
    """Created inside the public education endpoint. Never a Supabase caller."""

    expires: int = field(default_factory=lambda: int(time.time()) + 140)
    claims: GuestClaims = field(default_factory=GuestClaims)
    bearer: str = ""


class EducationAuthorization(ApplicationAuthorization):
    async def snapshot(self, caller, profile, *, staff_only=False):
        if profile is not None:
            raise Denied
        if isinstance(caller, GuestCaller):
            if staff_only or caller.expires <= time.time() or not authorized_local():
                raise Denied
            return Snapshot("", "", "guest", "", caller.expires)
        result = await super().snapshot(caller, None, staff_only=False)
        if result.role not in {"patient", "doctor", "admin"}:
            raise Denied
        return result


class ReferenceRate:
    root = DATA

    def __init__(self):
        _, result = active()
        self.generation = result["generation"]
        scope = policy()["knowledge"]
        self.limits = {"local": 90, "dense": 16}
        self.recent = {kind: deque() for kind in self.limits}
        self.policy = {
            "local_retrieval": {
                "generation": scope["staging_generation"],
                "index_sha256": scope["index_sha256"],
                "allowed_books": (scope["book"],),
            }
        }

    def check(self):
        _, receipt = active()
        if receipt["generation"] != self.generation:
            raise PermissionError("The active index changed. Restart to load the new generation.")
        return {}

    def consume(self, kind):
        self.check()
        now = time.monotonic()
        recent = self.recent[kind]
        while recent and recent[0] <= now - 60:
            recent.popleft()
        if len(recent) >= self.limits[kind]:
            raise PermissionError("The local retrieval rate limit was reached.")
        recent.append(now)


class ProductEvidence(StagedEvidence):
    def __init__(self):
        super().__init__(ReferenceRate())
        self.dense = E5Adapter(
            DATA,
            worker_factory=lambda root: Worker(
                root,
                command=[
                    str(python()),
                    "-u",
                    "-I",
                    "-B",
                    str(PROJECT_ROOT / "scripts/product_retrieval_worker.py"),
                ],
            ),
        )

    async def supplemental_candidates(self, request, check, deadline, stop):
        await check()
        try:
            self.permit.consume("dense")
        except PermissionError:
            return None
        request = request.model_copy(update={"method": "dense", "limit": 5, "seconds": 12})
        return await self.dense.retrieve(request, check, deadline, stop)

    def close(self):
        self.dense.close()


class EducationalReference(MedicalKnowledgeAgent):
    public_education = True

    @staticmethod
    def educational_question(text):
        clean = " ".join(text.casefold().split())
        if question_block(clean):
            return None
        match = re.fullmatch(
            r"(?:(?:what is|what does|explain|define|tell me about) )?([a-z -]{2,42}?)(?: mean)?[?.!]?",
            clean,
        )
        if match and (term := TERMS.get(match[1])):
            # The pipeline receives a fixed label, never the user's text or conversation.
            return f"What is {term}?"
        return None


def live_policy():
    return scoped_live_policy(policy()["live"])


def scoped_live_policy(settings):
    interval_key = (
        "minimum_interval_seconds"
        if "minimum_interval_seconds" in settings
        else "min_interval_seconds"
    )
    return {
        "inference_models": [settings["model"]],
        "tasks": settings["tasks"],
        "limits": {
            "duration_seconds": settings["duration_seconds"],
            "completions": settings["max_calls"],
            "input_reservation_tokens": settings["input_reservation_units"],
            "output_reservation_tokens": settings["output_reservation_tokens"],
            "minimum_interval_seconds": settings[interval_key],
            "max_input_per_call": settings["max_input_per_call"],
            "max_output_per_call": settings["max_output_per_call"],
            "catalog_requests": 0,
        },
    }


class ProductGroq(LiveRuntime):
    pin = PIN
    default_home = HOME / "groq"
    load_policy = staticmethod(live_policy)
    share_sources = True
    allow_context = PhaseDRuntime.allow_context
    context_permitted = PhaseDRuntime.context_permitted

    def __init__(self):
        self.source_contexts = {}
        self.request_checks = {}
        super().__init__(
            authorization=os.getenv("EZCARE_PRODUCT_LIVE_AUTHORIZATION"),
            free_tier_confirmed=os.getenv("EZCARE_PRODUCT_FREE_ONLY") == "1",
        )

    async def before_dispatch(self, request):
        check = self.request_checks.get(request.request_id)
        if check is None or await check() is not True:
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)

    async def catalog(self):
        return {"status": "not_authorized"}


def configured_groq():
    from .workspace_index import HOME as WORKSPACE_HOME
    from .workspace_index import PIN as WORKSPACE_PIN
    from .workspace_index import policy as workspace_policy

    if os.getenv("EZCARE_PRODUCT_LIVE_AUTHORIZATION") == WORKSPACE_PIN:

        class WorkspaceGroq(ProductGroq):
            pin = WORKSPACE_PIN
            default_home = WORKSPACE_HOME / "groq"
            load_policy = staticmethod(lambda: scoped_live_policy(workspace_policy()["groq"]))

        return WorkspaceGroq()
    if os.getenv("EZCARE_PRODUCT_LIVE_AUTHORIZATION") == INTEGRATED_PIN:

        class IntegratedGroq(ProductGroq):
            pin = INTEGRATED_PIN
            default_home = INTEGRATED_HOME / "groq"
            load_policy = staticmethod(lambda: scoped_live_policy(integrated_policy()["groq"]))

        return IntegratedGroq()
    return ProductGroq()


def configured():
    """Load approved immutable resources, leaving activation and ingestion to the CLI."""
    runtime = None
    try:
        if os.getenv("EZCARE_HISTORICAL_PRODUCT_REPLAY") == "1":
            runtime = configured_groq()
        else:
            runtime = ApplicationInference.from_env()
    except (ConfigurationError, ProviderFailure, ValueError):
        logger.warning("application_provider_unavailable")
    if not (HOME / "active.json").is_file():
        return None, runtime
    try:
        retriever = ProductEvidence()
    except (OSError, ValueError, KeyError):
        logger.warning("product_education_index_unavailable")
        return None, runtime

    def factory(owner):
        agent = EducationalReference(
            authorization=EducationAuthorization(owner, synthetic_only=False),
            retriever=retriever,
            topics=(
                Topic(
                    id="educational-pharmacology",
                    name="Medication science",
                    aliases=tuple(TERMS),
                    sources=tuple(retriever.documents),
                ),
            ),
            settings=Settings(
                enabled=True,
                real_retrieval_authorized=True,
                allow_reference_context=True,
                provider="local_reference",
                model_id="deterministic-source-selector-v1",
                allowed_models={"deterministic-source-selector-v1"},
                max_input_tokens=16384,
                max_sources=3,
                context_characters=24000,
                seconds=58,
            ),
            mock_provider=LocalSelection(),
        )
        agent.reference_warnings = (
            "General nursing education. Personal medical advice is unavailable.",
        )
        agent.answer_limitations = ("Medication education from the cited sources.",)
        if runtime:
            agent.explainer = Explainer(runtime, retriever)
        return agent

    return factory, runtime
