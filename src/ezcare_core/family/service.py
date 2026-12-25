"""Explicit delegation. Never turn a caregiver into a patient or forward their token."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from uuid import NAMESPACE_URL, UUID, uuid5

from ..api.errors import Failure, ServiceError
from ..api.schemas import PatientProfile
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied
from ..orchestration.policy import emergency_reply
from .contracts import LABEL


class Family:
    def __init__(self, service, chat, monitoring, store):
        self.service, self.chat, self.monitoring, self.store = service, chat, monitoring, store
        self.authorization = ApplicationAuthorization(service, synthetic_only=False)
        self.owners = {}  # Live owner capabilities in RAM only, never delegated bearer tokens.
        self.locks = {}
        self.interrupted = set()

    async def identity(self, caller):
        try:
            return await self.authorization.snapshot(caller, None, staff_only=False)
        except Denied:
            raise ServiceError(Failure.DENIED) from None

    def lock(self, caller):
        key = (caller.claims.sub, caller.claims.session_id)
        if key not in self.locks and len(self.locks) >= 64:
            raise ServiceError(Failure.UNAVAILABLE)
        return self.locks.setdefault(key, asyncio.Lock())

    @asynccontextmanager
    async def request_scope(self, caller):
        lock = self.lock(caller)
        try:
            async with asyncio.timeout(5):
                await lock.acquire()
        except TimeoutError:
            raise ServiceError(Failure.UNAVAILABLE) from None
        try:
            yield
        finally:
            lock.release()

    async def state(self, caller):
        identity = await self.identity(caller)
        result = await self.store.call(identity, None, "state")
        if identity.role == "caregiver":
            live = []
            for grant in result["grants"]:
                owner = next((c for (a, _), c in self.owners.items() if a == grant["owner"]), None)
                try:
                    if owner is None:
                        continue
                    await self.identity(owner)
                    live.append(grant)
                except ServiceError:
                    pass
            result["grants"] = live
            profiles = {g["profile_id"] for g in live}
            result["profiles"] = [p for p in result["profiles"] if p["id"] in profiles]
            if result["active"] and result["active"]["profile_id"] not in profiles:
                result["active"] = None
        if await self.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        return {"label": LABEL, **result}

    async def register(self, caller):
        identity = await self.identity(caller)
        default = uuid5(NAMESPACE_URL, "synthetic-care-profile:" + identity.actor)
        await self.store.call(identity, None, "register", {"default_profile": str(default)})
        if identity.role == "patient":
            self.owners[(identity.actor, identity.session)] = caller
        return await self.state(caller)

    async def selection(self, caller, *, consent=False):
        state = await self.state(caller)
        selected = state.get("active")
        profile = next(
            (p for p in state["profiles"] if selected and p["id"] == selected["profile_id"]), None
        )
        if not selected or not profile or (consent and not profile["consented"]):
            raise ServiceError(Failure.DENIED)
        return selected, profile

    async def check_context(self, caller, context):
        selected, _ = await self.selection(caller)
        if not context or selected["context"] != context:
            raise ServiceError(Failure.CONFLICT)

    async def bind_identity(self, caller, identity):
        selected, profile = await self.selection(caller, consent=True)
        if identity.role != "patient" or not profile["owned"]:
            raise ServiceError(Failure.DENIED)
        return replace(
            identity,
            profile=UUID(profile["id"]),
            consent_revision=profile["revision"],
            consent_event=selected["revision"],
        )

    async def current_owned_profile(self, caller):
        identity = await self.identity(caller)
        selected, profile = await self.selection(caller)
        if identity.role != "patient" or not profile["owned"]:
            raise ServiceError(Failure.DENIED)
        return PatientProfile(
            id=selected["profile_id"],
            display_name=profile["label"],
            date_of_birth="1990-01-01",
            preferred_language="en",
        )

    async def action(self, caller, action, body):
        identity = await self.identity(caller)
        payload = body.model_dump(mode="json")
        pid = payload.get("profile_id")
        if action not in {"create", "select", "guardian_request", "guardian_decide"}:
            selected, _ = await self.selection(caller)
            if pid and pid != selected["profile_id"]:
                raise ServiceError(Failure.DENIED)
            pid = selected["profile_id"]
        await self.store.call(identity, pid, action, payload)
        if action in {"select", "consent"}:
            self.chat.forget(caller)
            if self.chat.memory:
                self.chat.memory.forget(self.chat.memory.key(caller))
        return await self.state(caller)

    async def validate_sources(self, caller, profile_id):
        """Recheck the actual granting owner and every clinical source; no impersonation writes."""
        state = await self.state(caller)
        if state["role"] != "caregiver":
            return
        grants = [g for g in state["grants"] if g["profile_id"] == profile_id and g["active"]]
        if not grants:
            raise ServiceError(Failure.DENIED)
        for grant in grants:
            # SQL independently checks exact granting session, scope, epoch and expiry.
            owner = next((c for (a, _), c in self.owners.items() if a == grant["owner"]), None)
            if owner is None:
                raise ServiceError(Failure.DENIED)
            await self.identity(owner)
        return state

    async def workspace(self, caller):
        identity = await self.identity(caller)
        selected, _ = await self.selection(caller)
        pid = selected["profile_id"]
        await self.validate_sources(caller, pid)
        raw = await self.store.call(identity, pid, "workspace")
        if identity.role == "caregiver":
            safe = []
            for plan in raw["plans"]:
                try:
                    await self.monitoring.validate(plan["id"])
                    safe.append(plan)
                except ServiceError:
                    pass  # Source expired/corrected: never disclose stale clinical context.
            raw["plans"] = safe
        await self.check_context(caller, selected["context"])
        await self.validate_sources(caller, pid)
        # Final database read rechecks revocation immediately before projection.
        fresh = await self.store.call(identity, pid, "workspace")
        fresh["plans"] = [p for p in fresh["plans"] if p["id"] in {p["id"] for p in raw["plans"]}]
        return {"label": LABEL, **fresh}

    async def checkin(self, caller, body):
        urgent = emergency_reply(" ".join(body.answers.values()))
        if urgent:
            self.interrupted.add((caller.claims.sub, caller.claims.session_id))
            if self.monitoring:
                self.monitoring.interrupt(caller, " ".join(body.answers.values()))
            return {"interrupted": True, "emergency": urgent}
        identity = await self.identity(caller)
        if identity.role != "caregiver":
            raise ServiceError(Failure.DENIED)
        if (identity.actor, identity.session) in self.interrupted:
            raise ServiceError(Failure.CONFLICT)
        selected, _ = await self.selection(caller, consent=True)
        if str(body.profile_id) != selected["profile_id"]:
            raise ServiceError(Failure.DENIED)
        state = await self.validate_sources(caller, str(body.profile_id))
        if not any(
            g["profile_id"] == str(body.profile_id)
            and g["active"]
            and "checkins.write" in g["scopes"]
            and "followups.read" in g["scopes"]
            for g in state["grants"]
        ):
            raise ServiceError(Failure.DENIED)
        scoped = await self.store.call(identity, body.profile_id, "workspace")
        if not any(p["id"] == str(body.plan_id) for p in scoped["plans"]):
            raise ServiceError(Failure.DENIED)
        await self.monitoring.validate(body.plan_id)
        await self.store.call(identity, body.profile_id, "checkin", body.model_dump(mode="json"))
        return await self.workspace(caller)

    async def emergency(self, caller, body):
        urgent = emergency_reply(body.message)
        if urgent is None:
            raise ServiceError(Failure.INVALID)
        # Guidance is determined before any identity/database work. UI has the same local floor.
        result = {
            "interrupted": True,
            "emergency": urgent,
            "notification": "not_confirmed",
            "external_dispatch": False,
        }
        try:
            identity = await self.identity(caller)
            self.interrupted.add((identity.actor, identity.session))
            await self.check_context(caller, str(body.context))
            self.chat.emergency_for(caller, body.message)
            if self.monitoring:
                self.monitoring.interrupt(caller, body.message)
            await self.store.call(
                identity,
                body.profile_id,
                "notify",
                {
                    "profile_id": str(body.profile_id),
                    "operation_id": str(body.operation_id),
                    "context": str(body.context),
                },
            )
            result["notification"] = "simulated_in_app_only"
        except ServiceError:
            pass
        return result

    async def logout(self, caller):
        identity = await self.identity(caller)
        await self.store.call(identity, None, "logout")
        self.owners.pop((identity.actor, identity.session), None)
