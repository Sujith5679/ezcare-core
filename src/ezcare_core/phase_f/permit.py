"""Fresh bounded Phase F execution. Historical permits are never renewed."""

import asyncio
import json
import time

from ezcare_gateway import ErrorCode, ProviderFailure

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from ..phase_c.runtime import LiveRuntime
from ..phase_d.permit import Permit as ExistingPermit

PIN = "21298c0948973aec939ae90de5f318d8abade7c84cd086f76b5c41df86d99736"
HOME = PROJECT_ROOT / "local-data/phase-f-evaluation-001"


def manifest():
    value = json.loads(
        (PROJECT_ROOT / "docs/phase-f-evaluation-001.json").read_text(encoding="utf-8")
    )
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed Phase F scope requires new approval.")
    return value


class Permit(ExistingPermit):
    pin = PIN
    load_policy = staticmethod(manifest)
    default_home = HOME

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.groq_gate = asyncio.Lock()

    def count(self, operation, amount=1):
        limits = self.policy["local_retrieval"]
        key = {
            "query_embeddings": "max_query_embeddings",
            "query_tokens": "max_query_embedding_tokens",
            "reranker_pairs": "max_reranker_pairs",
            "catalog": None,
        }[operation]
        maximum = limits[key] if key else self.policy["groq"]["max_catalog_requests"]
        with self.lock:
            value = self.check()
            if value["expires"] is None:
                value["expires"] = time.time() + self.policy["duration_seconds"]
            if type(amount) is not int or amount < 1 or value.get(operation, 0) + amount > maximum:
                raise PermissionError("Phase F operation budget exceeded.")
            value[operation] = value.get(operation, 0) + amount
            self.save(value)

    def close_execution(self):
        with self.lock:
            value = self.read()
            value.update(closed=True, closed_epoch=time.time())
            self.save(value)


class IntelligenceRuntime(LiveRuntime):
    pin = PIN
    default_home = HOME

    def __init__(
        self,
        *,
        permit,
        authorization,
        free_tier_confirmed,
        model="openai/gpt-oss-20b",
        share_sources=False,
        **kwargs,
    ):
        self.permit = permit
        policy = permit.policy
        if model not in policy["groq"]["models"]:
            raise ValueError("Unapproved model")
        self.comparison_model = model
        self.load_policy = lambda: {
            "inference_models": [model],
            "tasks": [
                "chat_intent_live",
                "synthetic_conversation",
                "clinical_intake_extract",
                "grounded_medical_knowledge",
                "clinical_draft_select",
                "grounded_explain",
                "grounded_verify",
            ],
            "limits": {
                "duration_seconds": policy["duration_seconds"],
                "completions": policy["groq"]["models"][model],
                "input_reservation_tokens": 196608 if model.endswith("20b") else 65536,
                "output_reservation_tokens": 24576 if model.endswith("20b") else 8192,
                "max_input_per_call": policy["groq"]["max_input_per_call"],
                "max_output_per_call": policy["groq"]["max_output_per_call"],
                "minimum_interval_seconds": policy["groq"]["minimum_interval_seconds"],
                "catalog_requests": 1,
            },
        }
        super().__init__(
            authorization=authorization,
            free_tier_confirmed=free_tier_confirmed,
            model=model,
            home=permit.home / model.rsplit("/", 1)[-1],
            **kwargs,
        )
        self.request_checks = {}
        self.share_sources = share_sources
        self.source_contexts = {}

    def check(self):
        try:
            self.permit.check()
        except PermissionError:
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED) from None
        return super().check()

    def allow_context(self, chunks):
        from ..phase_d.permit import IntelligenceRuntime as ExistingRuntime

        return ExistingRuntime.allow_context(self, chunks)

    def context_permitted(self, request):
        if request.task in {"grounded_explain", "grounded_verify"}:
            return (
                self.share_sources
                and bool(request.context)
                and all(
                    self.source_contexts.get(c.id) == digest(c.text.encode())
                    for c in request.context
                )
            )
        return super().context_permitted(request)

    def prepare(self, request, settings):
        invoke = super().prepare(request, settings)

        async def serial(seconds):
            async with self.permit.groq_gate:
                started = time.monotonic()
                with self.permit.lock:
                    value = self.permit.check()
                    if value.get("groq_active"):
                        raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
                    delay = max(0, value.get("last_dispatch", 0) + 7 - time.time())
                    if delay + 0.1 >= seconds:
                        raise ProviderFailure(ErrorCode.RATE_LIMITED)
                    value["groq_active"] = True
                    self.permit.save(value)
                try:
                    async with asyncio.timeout(seconds):
                        if delay:
                            await asyncio.sleep(delay)
                        return await invoke(max(0.01, seconds - (time.monotonic() - started)))
                finally:
                    with self.permit.lock:
                        value = self.permit.read()
                        value["groq_active"] = False
                        self.permit.save(value)

        return serial

    async def before_dispatch(self, request):
        self.permit.start()
        if request.task in {"grounded_explain", "grounded_verify"}:
            check = self.request_checks.get(request.request_id)
            if check is None or await check() is not True:
                raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        with self.permit.lock:
            value = self.permit.check()
            value["last_dispatch"] = time.time()
            self.permit.save(value)

    async def catalog(self):
        self.permit.count("catalog")
        return await super().catalog()
