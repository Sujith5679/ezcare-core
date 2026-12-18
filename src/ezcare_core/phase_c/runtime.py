"""One durable, bounded live permit. Metadata only; no prompts, secrets or reasoning in receipts."""

import asyncio
import json
import os
import re
import time
from contextlib import asynccontextmanager

from ezcare_gateway import ErrorCode, GatewaySettings, GroqProvider, ProviderFailure
from filelock import FileLock
from pydantic import SecretStr

from ..ai import DEFAULT_MODEL
from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT

PIN = "efdfee1dca68813e7df331ef72a69d0392c0f9ceb72003c2e51048c4220e812a"
MODELS = {DEFAULT_MODEL, "openai/gpt-oss-120b"}
PRIVATE = re.compile(
    r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|\b[0-9a-f]{8}-[0-9a-f-]{27,}\b|\b(?:access_token|bearer|patient_id|profile_id|actor_id|session_id|recorded_at)\b",
    re.I,
)


def manifest():
    value = json.loads((PROJECT_ROOT / "docs/phase-c-live-001.json").read_text(encoding="utf-8"))
    if digest(canonical(value)) != PIN:
        raise ValueError("Changed live scope requires a separately approved permit.")
    return value


def key_from_environment():
    """Read the existing owner key without printing/configuring other environment values."""
    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        path = PROJECT_ROOT.parent / "ezcare gateway/.env"
        if path.is_file():
            for line in path.read_text(encoding="utf-8-sig").splitlines():
                if line.strip().startswith("GROQ_API_KEY="):
                    key = line.split("=", 1)[1].strip()
    return SecretStr(key.strip().strip("\"'"))


def is_live(provider):
    return isinstance(provider, LiveRuntime)


class LiveRuntime:
    name = "groq"
    live = True
    pin = PIN
    load_policy = staticmethod(manifest)
    default_home = PROJECT_ROOT / "local-data/phase-c-live-001"

    def __init__(self, *, authorization, free_tier_confirmed, model=None, provider=None, home=None):
        self.policy = self.load_policy()
        self.model = model or os.getenv("EZCARE_AI_MODEL_ID", DEFAULT_MODEL)
        if (
            authorization != self.pin
            or free_tier_confirmed is not True
            or self.model not in self.policy["inference_models"]
        ):
            raise ValueError(
                "Explicit exact permit, free-only account confirmation and approved model required."
            )
        self.home = home or self.default_home
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = self.home / "receipt.json"
        self.file_lock = FileLock(self.home / "receipt.lock", timeout=0)
        self.gate = asyncio.Lock()
        self.cooldown_until = 0.0
        with self.file_lock:
            if not self.path.exists():
                self._save(
                    dict(
                        manifest_sha256=self.pin,
                        model=self.model,
                        free_only_owner_confirmed=True,
                        expires_epoch=time.time() + self.policy["limits"]["duration_seconds"],
                        input_reserved=0,
                        output_reserved=0,
                        catalog_requests=0,
                        calls=[],
                    )
                )
            self.check()
        # Constructing the SDK client performs no network operation.
        self.provider = provider or GroqProvider(key_from_environment(), structured_outputs=True)

    def _read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def _save(self, value):
        temp = self.path.with_suffix(".tmp")
        temp.write_bytes(canonical(value))
        temp.replace(self.path)

    def check(self):
        self.load_policy()
        value = self._read()
        if (
            value["manifest_sha256"] != self.pin
            or value["model"] != self.model
            or time.time() >= value["expires_epoch"]
        ):
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        return value

    def settings(self, policy, *, input_tokens=8192, output_tokens=512):
        return GatewaySettings(
            provider="groq",
            model_id=self.model,
            allowed_model_ids={self.model},
            policy_version=policy,
            timeout_ms=10000,
            max_input_tokens=min(input_tokens, 16384),
            max_output_tokens=min(output_tokens, 1024),
            max_retries=0,
            require_request_hook=True,
            require_response_hook=True,
        )

    @asynccontextmanager
    async def factory(self):
        yield self

    def context_permitted(self, request):
        return all(
            any(mark in c.text.upper() for mark in ("SYNTHETIC", "FICTIONAL", "IMAGINARY"))
            for c in request.context
        )

    async def before_dispatch(self, request):
        return None

    def prepare(self, request, settings):
        self.check()
        data = json.dumps([m.model_dump() for m in request.messages], ensure_ascii=True)
        context = json.dumps([c.model_dump() for c in request.context], ensure_ascii=True)
        if (
            request.task not in self.policy["tasks"]
            or settings.model_id != self.model
            or PRIVATE.search(data + context)
        ):
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        if not self.context_permitted(request):
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        input_bound = len(request.model_dump_json().encode()) + 512
        output_bound = settings.max_output_tokens
        if (
            input_bound > self.policy["limits"]["max_input_per_call"]
            or output_bound > self.policy["limits"]["max_output_per_call"]
        ):
            raise ProviderFailure(ErrorCode.INVALID_REQUEST)
        call = self.provider.prepare(request, settings)

        async def invoke(seconds):
            started = time.monotonic()
            deadline = started + seconds
            async with self.gate:
                value = self.check()
                previous = max((c["started_epoch"] for c in value["calls"]), default=0)
                delay = max(
                    0,
                    previous + self.policy["limits"]["minimum_interval_seconds"] - time.time(),
                    self.cooldown_until - time.time(),
                )
                if delay + 0.1 >= deadline - time.monotonic():
                    raise ProviderFailure(ErrorCode.RATE_LIMITED)
                if delay:
                    await asyncio.sleep(delay)
                await self.before_dispatch(request)
                with self.file_lock:
                    value = self.check()
                    limits = self.policy["limits"]
                    if (
                        len(value["calls"]) >= limits["completions"]
                        or value["input_reserved"] + input_bound
                        > limits["input_reservation_tokens"]
                        or value["output_reserved"] + output_bound
                        > limits["output_reservation_tokens"]
                    ):
                        raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
                    index = len(value["calls"])
                    value["input_reserved"] += input_bound
                    value["output_reserved"] += output_bound
                    value["calls"].append(
                        dict(
                            task=request.task,
                            model=self.model,
                            started_epoch=time.time(),
                            status="executing",
                            input_reserved=input_bound,
                            output_reserved=output_bound,
                        )
                    )
                    self._save(value)
                    outcome, usage = "cancelled_or_unknown", {}
                    try:
                        result = await call(max(0.01, deadline - time.monotonic()))
                        outcome = "provider_response"
                        usage = dict(
                            input_tokens=result.input_tokens, output_tokens=result.output_tokens
                        )
                        if isinstance(result.output, dict):
                            disposition = result.output.get("disposition")
                            if disposition in {
                                "answer",
                                "insufficient",
                                "irrelevant",
                                "conflicting",
                            }:
                                usage["structured_disposition"] = disposition
                        return result
                    except ProviderFailure as failure:
                        outcome = failure.code.value
                        if hasattr(failure, "http_status"):
                            usage["http_status"] = failure.http_status
                            usage["schema_keywords"] = failure.schema_keywords
                        if failure.code == ErrorCode.RATE_LIMITED:
                            self.cooldown_until = time.time() + max(30, failure.retry_after or 0)
                        raise
                    finally:
                        value = self._read()
                        value["calls"][index].update(
                            status=outcome,
                            latency_ms=round((time.monotonic() - started) * 1000, 2),
                            **usage,
                        )
                        self._save(value)

        return invoke

    async def catalog(self):
        async with self.gate:
            with self.file_lock:
                value = self.check()
                if value["catalog_requests"] >= 1:
                    return value.get("model_availability", {})
                value["catalog_requests"] += 1
                self._save(value)
                try:
                    async with asyncio.timeout(10):
                        ids = await self.provider.available_model_ids()
                    result = {model: model in ids for model in MODELS}
                except Exception:
                    result = {"status": "unavailable"}
                value["model_availability"] = result
                self._save(value)
                return result

    async def close(self):
        await self.provider.__aexit__(None, None, None)
