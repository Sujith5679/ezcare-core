"""Authorized synthetic memory service and intake bridge. No provider access."""

import asyncio
import re
import time
from dataclasses import asdict, dataclass
from uuid import UUID, uuid4

from ..api.errors import Failure, ServiceError
from ..intake import Fact, IntakeAgent, IntakeField, IntakeState
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied, Snapshot
from .context import build_context
from .contracts import FactWrite, MemoryFact

REUSE = {
    "medical_history": IntakeField.HISTORY,
    "allergies": IntakeField.ALLERGIES,
    "current_medications": IntakeField.MEDICATIONS,
    "risk_factors": IntakeField.RISKS,
}


@dataclass
class Binding:
    profile: UUID
    selection: UUID
    revision: int
    timer: object


@dataclass(frozen=True)
class PatientMemoryIdentity(Snapshot):
    family_profile: UUID | None = None
    family_revision: int = 0


class ClinicalMemory:
    enabled = True

    def __init__(self, service, store):
        self.authorization = ApplicationAuthorization(service)
        self.store = store
        self.bindings = {}
        self.on_invalidate = lambda key: None
        self._mutation_lock = asyncio.Lock()
        self.patient_family = None

    @staticmethod
    def key(caller):
        return caller.claims.sub, caller.claims.session_id

    async def identity(self, caller):
        try:
            identity = await self.authorization.snapshot(caller, None, staff_only=self.patient_family is None)
            if identity.role in {'doctor','admin'}:
                return identity
            if identity.role!='patient' or self.patient_family is None:
                raise Denied
            selected, profile = await self.patient_family.selection(caller, consent=True)
            if not profile['owned']:
                raise Denied
            return PatientMemoryIdentity(**asdict(identity),family_profile=UUID(selected['profile_id']),family_revision=profile['revision'])
        except Denied:
            self.forget(self.key(caller))
            raise ServiceError(Failure.DENIED) from None

    def forget(self, key):
        previous = self.bindings.pop(key, None)
        if previous:
            previous.timer.cancel()
        self.on_invalidate(key)

    def close(self):
        for key in tuple(self.bindings):
            self.forget(key)

    async def _call(self, identity, profile, action, body=None):
        return await self.store.call(identity, profile, action, body)

    async def create(self, caller, body):
        identity = await self.identity(caller)
        result = await self._call(identity, None, "create", body.model_dump(mode="json"))
        if await self.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        return result

    async def select(self, caller, profile):
        async with asyncio.timeout(10), self._mutation_lock:
            return await self._select(caller, profile)

    async def _select(self, caller, profile):
        identity = await self.identity(caller)
        key = self.key(caller)
        if profile is None:
            self.forget(key)
            return
        meta = await self._call(identity, profile, "meta")
        if await self.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        if len(self.bindings) >= 128 and key not in self.bindings:
            raise ServiceError(Failure.UNAVAILABLE)
        self.forget(key)
        timer = asyncio.get_running_loop().call_later(
            max(0, identity.expires_at - time.time()), self.forget, key
        )
        self.bindings[key] = Binding(profile, uuid4(), meta["revision"], timer)

    async def guard(self, caller):
        """Called before cached chat reads, retries and after agent execution."""
        binding = self.bindings.get(self.key(caller))
        if binding is None:
            return None
        identity = await self.identity(caller)
        try:
            meta = await self._call(identity, binding.profile, "meta")
        except ServiceError:
            self.forget(self.key(caller))
            raise
        if self.bindings.get(self.key(caller)) is not binding:
            raise ServiceError(Failure.CHAT_CHANGED)
        if await self.identity(caller) != identity:
            self.forget(self.key(caller))
            raise ServiceError(Failure.DENIED)
        if meta["revision"] != binding.revision:
            self.on_invalidate(self.key(caller))
            binding.revision = meta["revision"]
        return identity, binding.selection, binding.profile, meta["revision"], meta["consent_epoch"]

    async def recheck(self, caller, expected):
        current = await self.guard(caller)
        if current != expected:
            self.on_invalidate(self.key(caller))
            raise ServiceError(Failure.CHAT_CHANGED)

    async def view(self, caller, symptoms=""):
        identity = await self.identity(caller)
        profiles = await self._call(identity, None, "list")
        guard = await self.guard(caller)
        if guard is None:
            if await self.identity(caller) != identity:
                raise ServiceError(Failure.DENIED)
            return {**profiles, "active": None, "records": [], "context": None}
        meta = await self._call(identity, guard[2], "meta")
        records, context = [], None
        if meta["consent"]:
            data = await self._call(identity, guard[2], "read")
            records = [MemoryFact.model_validate(r).model_dump(mode="json") for r in data["facts"]]
            context = build_context(data["profile"], records, symptoms)
        await self.recheck(caller, guard)
        return {
            **profiles,
            "active": meta,
            "records": records,
            "context": context.model_dump(mode="json") if context else None,
        }

    async def mutate(self, caller, action, body, *, expected_guard=None):
        # Serialize profile switches and writes; PostgreSQL also checks revisions
        # across processes. Reads and emergency routing remain independent.
        async with asyncio.timeout(10), self._mutation_lock:
            guard = await self.guard(caller)
            if guard is None:
                raise ServiceError(Failure.DENIED)
            identity, _, profile, _, _ = guard
            payload = body.model_dump(mode="json") if hasattr(body, "model_dump") else body
            if str(payload.get("profile_id")) != str(profile) or (
                expected_guard is not None and guard != expected_guard
            ):
                raise ServiceError(Failure.CHAT_CHANGED)
            if action == "write":
                if payload.get("fact_id"):
                    previous = await self._call(
                        identity, profile, "history", {"fact_id": payload["fact_id"]}
                    )
                    if not previous["facts"]:
                        raise ServiceError(Failure.DENIED)
                    last = max(previous["facts"], key=lambda f: f["revision"])
                    # Omitted lifecycle fields carry forward. A value correction must
                    # not silently make an old observation or expired source fresh.
                    for field in ("observed_at", "review_after", "source_expires_at", "tags"):
                        if field not in body.model_fields_set:
                            payload[field] = last[field]
                fact = {
                    k: v
                    for k, v in payload.items()
                    if k not in {"operation_id", "expected_revision", "profile_id"}
                }
                payload = {
                    "operation_id": payload["operation_id"],
                    "expected_revision": payload["expected_revision"],
                    "fact": fact,
                }
            await self.recheck(caller, guard)
            result = await self._call(identity, profile, action, payload)
            # Persisted operation receipts resolve an ambiguous/cancelled response on retry.
            # Clear every bound session's derived chat content on any memory mutation.
            for other, binding in tuple(self.bindings.items()):
                if binding.profile == profile:
                    self.on_invalidate(other)
            if action == "erase":
                for other, binding in tuple(self.bindings.items()):
                    if binding.profile == profile:
                        self.forget(other)
            if await self.identity(caller) != identity:
                raise ServiceError(Failure.DENIED)
            return result

    async def history(self, caller, fact_id):
        guard = await self.guard(caller)
        if guard is None:
            raise ServiceError(Failure.DENIED)
        result = await self._call(guard[0], guard[2], "history", {"fact_id": str(fact_id)})
        result["facts"] = [
            MemoryFact.model_validate(r).model_dump(mode="json") for r in result["facts"]
        ]
        await self.recheck(caller, guard)
        return result

    async def seed(self, caller, profile, revision):
        view = await self.view(caller)
        active, context = view["active"], view["context"]
        if (
            not active
            or not context
            or active["id"] != str(profile)
            or active["revision"] != revision
        ):
            raise ServiceError(Failure.CONFLICT)
        state = IntakeAgent.advance(None, "start", action="start")
        facts = dict(state.facts)
        groups = {}
        for item in context["items"]:
            fact = item["fact"]
            if fact["category"] in REUSE:
                groups.setdefault(fact["category"], []).append(item)
        for category, items in groups.items():
            # A truncated group, conflict, expired source, AI inference or stale record
            # is displayed as context but cannot silently answer an intake question.
            if context["truncated"] or any(
                i["stale"]
                or i["conflicting"]
                or i["source_unavailable"]
                or i["fact"]["origin"] == "ai_inference"
                or i["fact"]["uncertainty"] == "unknown"
                for i in items
            ):
                continue
            value = "; ".join(i["fact"]["value"] for i in items)
            if len(value) > 1000:
                continue
            origins = {i["fact"]["origin"] for i in items}
            references = "Confirmed historical memory references: " + ", ".join(
                f"{i['fact']['fact_id']} revision {i['fact']['revision']}" for i in items
            )
            if len(references) > 1000:
                continue
            facts[REUSE[category]] = Fact(
                value=value,
                origin="user_reported" if origins == {"patient_reported"} else "extracted",
                uncertainty="unverified"
                if origins == {"patient_reported"}
                else "needs_confirmation",
                source=references,
                source_turn=1,
                addressed=True,
            )
        return IntakeState.model_validate(state.model_copy(update={"facts": facts}).model_dump())

    def intake_payload(self, body, history):
        if (
            history.conversation_id != body.conversation_id
            or history.revision != body.revision
            or not history.intake
            or history.intake.status != "summary"
        ):
            raise ServiceError(Failure.CHAT_CHANGED)
        categories = {"medications": "current_medications", "symptoms": "symptom_assessment"}
        facts = []
        for key in sorted(set(body.fields)):
            fact = history.intake.facts[IntakeField(key)]
            if fact.value is None or (fact.source or "").startswith(
                "Confirmed historical memory references:"
            ):
                continue
            record = FactWrite(
                profile_id=body.profile_id,
                operation_id=body.operation_id,
                expected_revision=body.expected_revision,
                category=categories.get(key, key),
                key=key,
                value=fact.value,
                origin="patient_reported" if fact.origin == "user_reported" else fact.origin,
                uncertainty="unverified"
                if fact.uncertainty == "unverified"
                else "needs_confirmation",
                source=fact.source,
                source_ref=f"synthetic:intake:{body.conversation_id}:turn:{fact.source_turn}",
                tags=sorted(
                    set(re.findall(r"\b[a-z]{3,30}\b", fact.value.casefold()))
                    - {
                        "the",
                        "have",
                        "with",
                        "for",
                        "since",
                        "and",
                        "from",
                        "reported",
                        "current",
                        "none",
                        "unknown",
                        "two",
                        "days",
                        "yesterday",
                    }
                )[:8]
                if key == "symptoms"
                else [],
            )
            facts.append(
                {
                    k: v
                    for k, v in record.model_dump(mode="json").items()
                    if k not in {"operation_id", "expected_revision", "profile_id"}
                }
            )
        if not facts:
            raise ServiceError(Failure.INVALID)
        return {
            "profile_id": str(body.profile_id),
            "operation_id": str(body.operation_id),
            "expected_revision": body.expected_revision,
            "facts": facts,
        }
