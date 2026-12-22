"""Exact owner permit, durable local/public counters and separate source sharing."""

import json
import time
from pathlib import Path

from ezcare_gateway import ErrorCode, ProviderFailure
from filelock import FileLock

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from ..phase_c.runtime import LiveRuntime

PIN = "8891a3aad1f7dc95127e72f1068b79041bafdd2c1e668fe179583c2aa52fd77d"
HOME = PROJECT_ROOT / "local-data/phase-d-functional-001"


def manifest():
    data = json.loads(
        (PROJECT_ROOT / "docs/phase-d-functional-001.json").read_text(encoding="utf-8")
    )
    if digest(canonical(data)) != PIN:
        raise PermissionError("Changed Phase D scope requires a new owner permit.")
    return data


class Permit:
    pin = PIN
    load_policy = staticmethod(manifest)
    default_home = HOME

    def __init__(self, authorization, *, home=None, root=None):
        if authorization != self.pin:
            raise PermissionError("Exact bounded Phase D authorization required.")
        self.policy = self.load_policy()
        self.home = Path(home or self.default_home)
        self.root = Path(root or PROJECT_ROOT / "data").resolve()
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = self.home / "operations.json"
        self.lock = FileLock(self.home / "operations.lock", timeout=0)
        with self.lock:
            if not self.path.exists():
                self.save(
                    dict(
                        pin=self.pin,
                        expires=None,
                        local_queries=0,
                        public_requests=[],
                        public_bytes=0,
                    )
                )

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def save(self, data):
        temp = self.path.with_suffix(".tmp")
        temp.write_bytes(canonical(data))
        temp.replace(self.path)

    def check(self):
        self.load_policy()
        data = self.read()
        if (
            data["pin"] != self.pin
            or data.get("closed")
            or (data["expires"] is not None and time.time() >= data["expires"])
        ):
            raise PermissionError("Phase D execution permit expired.")
        return data

    def consume(self, operation, url=None):
        with self.lock:
            data = self.check()
            if data["expires"] is None:
                data["expires"] = time.time() + self.policy["duration_seconds"]
            if operation == "local":
                if data["local_queries"] >= self.policy["local_retrieval"]["max_queries"]:
                    raise PermissionError("Local retrieval budget consumed.")
                data["local_queries"] += 1
            elif operation == "public":
                allowed = {r["url"] for r in self.policy["public_network"]["requests"]}
                if url not in allowed or any(r["url"] == url for r in data["public_requests"]):
                    raise PermissionError("Unapproved or already attempted public endpoint.")
                data["public_requests"].append(
                    dict(url=url, status="executing", started=time.time())
                )
            else:
                raise PermissionError("Unknown bounded operation.")
            self.save(data)

    def start(self):
        with self.lock:
            data = self.check()
            if data["expires"] is None:
                data["expires"] = time.time() + self.policy["duration_seconds"]
                self.save(data)

    def public_result(self, url, status, size=0, **metadata):
        with self.lock:
            data = self.read()
            row = next(r for r in data["public_requests"] if r["url"] == url)
            row.update(status=status, bytes=size, **metadata)
            self.save(data)

    def charge(self, size):
        with self.lock:
            data = self.check()
            data["public_bytes"] += size
            self.save(data)
            if data["public_bytes"] > self.policy["public_network"]["max_bytes"]:
                raise PermissionError("Public transfer budget exhausted.")


def live_policy():
    data = manifest()
    g = data["groq"]
    return dict(
        inference_models=[g["model"]],
        tasks=[
            "chat_intent_live",
            "synthetic_conversation",
            "clinical_intake_extract",
            "grounded_medical_knowledge",
            "clinical_draft_select",
            "grounded_explain",
            "grounded_verify",
        ],
        limits=dict(
            duration_seconds=data["duration_seconds"],
            completions=g["max_calls"],
            input_reservation_tokens=g["input_reservation_units"],
            output_reservation_tokens=g["output_reservation_tokens"],
            max_input_per_call=g["max_input_per_call"],
            max_output_per_call=g["max_output_per_call"],
            minimum_interval_seconds=g["minimum_interval_seconds"],
        ),
    )


class IntelligenceRuntime(LiveRuntime):
    pin = PIN
    load_policy = staticmethod(live_policy)
    default_home = HOME

    def __init__(self, *, share_sources=False, **kwargs):
        self.operation_permit = Permit(kwargs.get("authorization"), home=kwargs.get("home") or HOME)
        self.share_sources = share_sources
        self.source_contexts = {}
        self.request_checks = {}
        super().__init__(**kwargs)

    def check(self):
        self.operation_permit.check()
        return super().check()

    def prepare(self, request, settings):
        call = super().prepare(request, settings)

        async def invoke(seconds):
            result = await call(seconds)
            self.check()
            return result

        return invoke

    def allow_context(self, chunks):
        if not self.share_sources:
            raise PermissionError("Local retrieval does not authorize provider sharing.")
        if len(self.source_contexts) + len(chunks) > 80:
            raise PermissionError("Provider context grant bound reached.")
        for chunk in chunks:
            self.source_contexts[chunk["id"]] = digest(chunk["text"].encode())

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
        self.check()
        return super().context_permitted(request)

    async def before_dispatch(self, request):
        self.operation_permit.start()
        if request.task in {"grounded_explain", "grounded_verify"}:
            check = self.request_checks.get(request.request_id)
            if check is None or await check() is not True:
                raise ProviderFailure(ErrorCode.POLICY_BLOCKED)

    async def catalog(self):
        # Phase D has no model-catalogue request: do not reuse the exhausted C permit.
        return {"status": "not_permitted_in_phase_d"}
