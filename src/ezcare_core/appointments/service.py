"""Deterministic appointment tools. Zero provider/LLM calls and no clinical inputs."""

import asyncio
import time
from datetime import UTC, datetime, timedelta

from ..api.errors import Failure, ServiceError
from ..api.schemas import PatientProfile
from ..discovery.contracts import AppointmentTarget, public_url
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied
from ..knowledge.documents import canonical, digest
from .contracts import LABEL, ActionProposal, Appointment, ReminderTarget, Workspace


class Appointments:
    def __init__(self, service, chat, store, *, outcome="success"):
        if outcome not in {"success", "failure", "delayed"}:
            raise ValueError("Unknown sandbox fixture outcome")
        self.service, self.chat, self.store, self.outcome = service, chat, store, outcome
        self.authorization = ApplicationAuthorization(service)
        self.interrupted = set()
        self.lock = asyncio.Lock()

    def interrupt(self, caller):
        self.interrupted.add(self.chat._key(caller))

    def blocked(self, caller):
        return self.chat._key(caller) in self.interrupted

    async def identity(self, caller, profile=None):
        try:
            identity = await self.authorization.snapshot(caller, None, staff_only=False)
        except Denied:
            raise ServiceError(Failure.DENIED) from None
        if identity.role != "patient":
            raise ServiceError(Failure.DENIED)
        family = getattr(self.service, "family", None)
        if family:
            identity = await family.bind_identity(caller, identity)
            owned = await family.current_owned_profile(caller)
        else:
            owned = await self.service.rpc("get_patient_profile", caller, PatientProfile | None)
        if owned is None or (profile is not None and owned.id != profile):
            raise ServiceError(Failure.DENIED)
        return identity, owned.id

    async def recheck(self, caller, identity, profile):
        if await self.identity(caller, profile) != (identity, profile):
            raise ServiceError(Failure.DENIED)

    @staticmethod
    def slots():
        # Fixed fictional availability, never inferred from any real listing.
        day = datetime.now(UTC).date() + timedelta(days=1)
        return tuple(
            (
                datetime.combine(day + timedelta(days=n), datetime.min.time(), UTC)
                + timedelta(hours=h, minutes=30)
            )
            .isoformat()
            .replace("+00:00", "Z")
            for n in range(3)
            for h in (4, 8)
        )  # 10:00 / 14:00 Asia/Kolkata

    def selection(self, caller, target=None):
        conv = self.chat._find(caller)
        result = conv.discovery if conv else None
        handoff = result.handoff if result else None
        if (
            not handoff
            or handoff.expires_at <= time.time()
            or result.expires_at <= time.time()
            or result.status != "selected"
        ):
            raise ServiceError(Failure.CONFLICT)
        if target is not None and handoff != target:
            raise ServiceError(Failure.CONFLICT)
        card = next((c for c in result.cards if c.listing.id == handoff.listing_id), None)
        if card is None or result.result_sha256 != handoff.result_sha256:
            raise ServiceError(Failure.CONFLICT)
        return handoff, card.listing

    async def state(self, caller):
        identity, profile = await self.identity(caller)
        raw = await self.store.call(identity, profile, "state")
        return await self.project(caller, identity, profile, raw)

    async def resume_preview(self, caller):
        identity, profile = await self.identity(caller)
        if not getattr(self.service, "family", None) or self.blocked(caller):
            raise ServiceError(Failure.DENIED)
        result = await self.store.resume(identity, profile, "resume_preview")
        await self.recheck(caller, identity, profile)
        return result

    async def resume(self, caller, body):
        async with self.lock:
            identity, profile = await self.identity(caller, body.profile_id)
            if not getattr(self.service, "family", None) or self.blocked(caller):
                raise ServiceError(Failure.DENIED)
            await self.store.resume(identity, profile, "resume_confirm", body.model_dump(mode="json"))
            await self.recheck(caller, identity, profile)
            return await self.state(caller)

    async def project(self, caller, identity, profile, raw):
        await self.recheck(caller, identity, profile)
        # Recheck consent just before delivering persisted content.
        fresh = await self.store.call(identity, profile, "state")
        if (fresh["consent_revision"], fresh["consented"]) != (
            raw["consent_revision"],
            raw["consented"],
        ):
            raise ServiceError(Failure.CONFLICT)
        await self.recheck(caller, identity, profile)
        rows = tuple(Appointment.model_validate(r) for r in fresh["appointments"])
        now = datetime.now(UTC)
        upcoming = tuple(
            r
            for r in rows
            if r.state != "cancelled"
            and datetime.fromisoformat(r.slot.replace("Z", "+00:00")) > now
        )
        past = tuple(r for r in rows if r not in upcoming)
        manual = None
        try:
            target, listing = self.selection(caller)
            if not target.synthetic:
                manual = {
                    "name": listing.name,
                    "website": listing.website if public_url(listing.website) else None,
                    "phone": listing.phone,
                    "sources": [s.model_dump(mode="json") for s in listing.sources],
                    "notice": "MANUAL HANDOFF ONLY. Availability and booking status unknown. Contact the source yourself; Core has not contacted or booked anything.",
                }
        except ServiceError:
            pass
        return Workspace(
            profile_id=profile,
            consent_revision=fresh["consent_revision"],
            consented=fresh["consented"],
            interrupted=self.blocked(caller),
            upcoming=upcoming,
            past=past,
            proposals=tuple(ActionProposal.model_validate(q) for q in fresh["proposals"]),
            slots=self.slots()
            if fresh["consented"] and not self.blocked(caller) and (manual is None or upcoming)
            else (),
            manual_handoff=manual,
        )

    async def consent(self, caller, body):
        identity, profile = await self.identity(caller, body.profile_id)
        if self.blocked(caller) and body.granted:
            raise ServiceError(Failure.CONFLICT)
        raw = await self.store.call(identity, profile, "consent", body.model_dump(mode="json"))
        return await self.project(caller, identity, profile, raw)

    async def propose(self, caller, body):
        async with self.lock:
            identity, profile = await self.identity(caller, body.profile_id)
            if self.blocked(caller):
                raise ServiceError(Failure.CONFLICT)
            raw = await self.store.call(identity, profile, "state")
            if not raw["consented"] or raw["consent_revision"] != body.consent_revision:
                raise ServiceError(Failure.DENIED)
            prior = next((p for p in raw["proposals"] if p["id"] == str(body.operation_id)), None)
            # Stable body binds retries. Generated timestamps/IDs are not client supplied.
            request_hash = digest(canonical(body.model_dump(mode="json")))
            if prior:
                if prior["details"].get("request_sha256") != request_hash:
                    raise ServiceError(Failure.CONFLICT)
                return await self.project(caller, identity, profile, raw)
            expires = int(time.time()) + 300
            if body.action == "book":
                target, listing = self.selection(caller, body.target)
                if (
                    not target.synthetic
                    or not listing.id.startswith("fixture:")
                    or any(s.origin != "synthetic" for s in listing.sources)
                ):
                    raise ServiceError(Failure.DENIED)
                provider = dict(
                    provider_id=listing.id, provider_name=listing.name, provider_kind=listing.kind
                )
                appointment_id = str(body.operation_id)
                previous_slot = None
                expires = min(expires, target.expires_at)
            else:
                ap = next(
                    (a for a in raw["appointments"] if a["id"] == str(body.appointment_id)), None
                )
                if (
                    not ap
                    or ap["revision"] != body.expected_revision
                    or ap["state"] not in {"booked", "rescheduled"}
                ):
                    raise ServiceError(Failure.CONFLICT)
                provider = {k: ap[k] for k in ("provider_id", "provider_name", "provider_kind")}
                appointment_id = ap["id"]
                previous_slot = ap["slot"]
            if body.action != "cancel" and body.slot not in self.slots():
                raise ServiceError(Failure.INVALID)
            details = {
                "label": LABEL,
                "action": body.action,
                "profile_id": str(profile),
                "consent_revision": body.consent_revision,
                "appointment_id": appointment_id,
                "expected_revision": body.expected_revision,
                "slot": body.slot,
                "previous_slot": previous_slot,
                "timezone": "Asia/Kolkata",
                "duration_minutes": 30,
                "target": body.target.model_dump(mode="json") if body.target else None,
                "request_sha256": request_hash,
                **provider,
            }
            wire = canonical(details)
            await self.recheck(caller, identity, profile)
            if self.blocked(caller):
                raise ServiceError(Failure.CONFLICT)
            result = await self.store.call(
                identity,
                profile,
                "propose",
                {
                    "operation_id": str(body.operation_id),
                    "consent_revision": body.consent_revision,
                    "canonical_details": wire.decode(),
                    "details_sha256": digest(wire),
                    "expires_at": expires,
                    "outcome": self.outcome,
                },
            )
            return await self.project(caller, identity, profile, result)

    async def confirm(self, caller, body, *, reconcile=False):
        async with self.lock:
            identity, profile = await self.identity(caller, body.profile_id)
            if self.blocked(caller):
                raise ServiceError(Failure.CONFLICT)
            raw = await self.store.call(identity, profile, "state")
            q = next((q for q in raw["proposals"] if q["id"] == str(body.proposal_id)), None)
            if q is None:
                raise ServiceError(Failure.DENIED)
            if not reconcile and q["state"] == "proposed" and q["action"] == "book":
                self.selection(caller, AppointmentTarget.model_validate(q["details"]["target"]))
            await self.recheck(caller, identity, profile)
            if self.blocked(caller):
                raise ServiceError(Failure.CONFLICT)
            result = await self.store.call(
                identity,
                profile,
                "reconcile" if reconcile else "confirm",
                body.model_dump(mode="json"),
            )
            return await self.project(caller, identity, profile, result)

    async def respond_chat(self, caller):
        await self.identity(caller)
        if self.blocked(caller):
            return "Appointment actions are interrupted. Address the emergency before starting a fresh signed-in session."
        return "Open Synthetic appointments below. Select a fictional discovery option, allow appointment storage, choose a fictional slot, review the exact proposal and explicitly confirm. Rescheduling and cancellation also require their own confirmation. Real listings support manual handoff only."

    async def reminder_target(self, caller, appointment_id):
        state = await self.state(caller)
        ap = next((a for a in state.upcoming if a.id == appointment_id), None)
        if ap is None or state.interrupted:
            raise ServiceError(Failure.DENIED)
        binding = {
            "appointment": ap.model_dump(mode="json"),
            "profile_id": str(state.profile_id),
            "consent_revision": state.consent_revision,
        }
        return ReminderTarget(
            appointment=ap,
            profile_id=state.profile_id,
            consent_revision=state.consent_revision,
            content_sha256=digest(canonical(binding)),
        )
