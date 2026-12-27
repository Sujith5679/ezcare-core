"""Explicit patient choice and case-scoped synthetic snapshot access, never clinical release."""

import asyncio
from datetime import UTC, datetime

from ..api.errors import Failure, ServiceError
from ..api.schemas import PatientProfile
from ..drafts.contracts import ClinicalDraft
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied
from ..local_environment import environment
from .store import PostgresCaseConsent


class Care:
    def __init__(self, service, chat, store):
        self.service, self.chat, self.store = service, chat, store
        self.authorization = ApplicationAuthorization(service)
        self.origins = {}  # Ephemeral capabilities: never store bearer tokens in PostgreSQL.
        self.consenters = {}
        self.retained_sources = None
        self.case_consent = PostgresCaseConsent() if environment().name == "test" else None
        self.lock = asyncio.Lock()
        from .review import Review

        self.review = Review(self)
        from .delivery import Delivery

        self.delivery = Delivery(self)

    async def identity(self, caller, roles=("patient", "doctor", "admin")):
        try:
            identity = await self.authorization.snapshot(caller, None, staff_only=False)
        except Denied:
            raise ServiceError(Failure.DENIED) from None
        if identity.role not in roles:
            raise ServiceError(Failure.DENIED)
        family = getattr(self.service, "family", None)
        if family and identity.role == "patient":
            identity = await family.bind_identity(caller, identity)
        return identity

    async def profile(self, caller):
        await self.identity(caller, ("patient",))
        family = getattr(self.service, "family", None)
        if family:
            return (await family.current_owned_profile(caller)).id
        profile = await self.service.rpc("get_patient_profile", caller, PatientProfile | None)
        if profile is None:
            raise ServiceError(Failure.DENIED)
        return profile.id

    async def state(self, caller):
        identity = await self.identity(caller)
        profile = await self.profile(caller) if identity.role == "patient" else None
        await self.store.dispatch(
            identity, "register", {"profile_id": str(profile) if profile else None}
        )
        doctors = await self.store.dispatch(identity, "doctors")
        cases = await self.store.dispatch(identity, "list")
        if await self.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        for case in cases["cases"]:
            if case["state"] == "assigned" and (
                (identity.role == "patient" and case["patient_profile"] == str(profile))
                or (identity.role == "doctor" and case["doctor_id"] == identity.actor)
            ):
                self.review.known[(*self.chat._key(caller), case["id"])] = case["revision"]
        return {
            "enabled": True,
            "synthetic_only": True,
            "actor_id": identity.actor,
            "profile_id": str(profile) if profile else None,
            **doctors,
            **cases,
            "clinical_execution_enabled": False,
        }

    async def onboarding(self, caller, action, body):
        identity = await self.identity(caller, ("doctor",) if action == "profile" else ("admin",))
        await self.store.dispatch(identity, action, body.model_dump(mode="json"))
        return await self.state(caller)

    async def offer(self, caller, body):
        identity = await self.identity(caller, ("doctor",))
        if not self.chat.drafts:
            raise ServiceError(Failure.DENIED)
        draft = await self.chat.drafts.read(caller, body.target.draft_id)
        if draft.status != "awaiting_review" or draft.review_target != body.target:
            raise ServiceError(Failure.CONFLICT)
        packet = {
            "case_id": str(body.operation_id),
            **body.model_dump(mode="json"),
            "source_profile": str(draft.sources.profile),
            "source_revision": draft.sources.profile_revision,
            "source_epoch": draft.sources.consent_epoch,
            "source_session": identity.session,
            "access_expires": datetime.fromtimestamp(draft.expires_at, UTC).isoformat(),
        }
        result = await self.store.dispatch(identity, "offer", packet)
        self.origins[result["id"]] = (caller, body.target.draft_id, body.target)
        await self.source(result)
        return result

    async def source(self, case):
        if self.retained_sources is not None:
            retained = await self.retained_sources.source(case)
            if retained is not None:
                return retained
        origin = self.origins.get(case["id"])
        if origin is None:
            raise ServiceError(Failure.CONFLICT)
        caller, draft_id, target = origin
        try:
            source_identity = await self.identity(caller, ("doctor",))
            source_doctors = (await self.store.dispatch(source_identity, "doctors"))["doctors"]
            if not any(
                d["id"] == source_identity.actor and d["status"] == "simulated_verified"
                for d in source_doctors
            ):
                raise ServiceError(Failure.DENIED)
            draft = await self.chat.drafts.read(caller, draft_id)
            if (
                draft.review_target != target
                or case["target"] != target.model_dump(mode="json")
                or str(draft.sources.profile) != case["source_profile"]
            ):
                raise ServiceError(Failure.CONFLICT)
            return draft
        except ServiceError:
            self.origins.pop(case["id"], None)
            try:
                identity = await self.identity(caller, ("doctor",))
                await self.store.dispatch(identity, "invalidate", {"case_id": case["id"]})
            except ServiceError:
                pass  # Expiry/RLS and missing source capability still deny delivery.
            raise

    async def meta(self, caller, case_id, *, patient=False):
        identity = await self.identity(caller, ("patient",) if patient else ("doctor", "patient"))
        case = await self.store.dispatch(identity, "meta", {"case_id": str(case_id)})
        if patient and str(await self.profile(caller)) != case["patient_profile"]:
            raise ServiceError(Failure.DENIED)
        return identity, case

    async def matches(self, caller, case_id, body):
        if str(case_id) in self.review.emergency_cases:
            raise ServiceError(Failure.CONFLICT)
        identity, case = await self.meta(caller, case_id, patient=True)
        if (
            str(body.profile_id) != case["patient_profile"]
            or body.expected_revision != case["revision"]
            or case["state"] not in ("offered", "assigned")
        ):
            raise ServiceError(Failure.CONFLICT)
        await self.source(case)
        doctors = (await self.store.dispatch(identity, "doctors"))["doctors"]
        result = self.rank(doctors, body.preferences)
        if await self.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        return {
            "case_id": case["id"],
            "revision": case["revision"],
            "target": case["target"],
            **result,
            "specialty_basis": "Patient-selected preference only; no model-inferred specialty requirement.",
            "confirmation_required": True,
        }

    async def reconfirm(self, caller, case_id, body):
        if self.case_consent is None or self.retained_sources is None:
            raise ServiceError(Failure.DENIED)
        async with self.lock:
            identity, case = await self.meta(caller, case_id, patient=True)
            if (
                case["state"] != "assigned"
                or not case["consent"]
                or case["patient_id"] != identity.actor
                or case["revision"] != body.expected_revision
                or case["id"] in self.review.emergency_cases
                or (case["id"], case["revision"]) in self.review.emergencies
            ):
                raise ServiceError(Failure.CONFLICT)
            await self.source(case)
            if await self.identity(caller) != identity:
                raise ServiceError(Failure.DENIED)
            updated = await self.case_consent.dispatch(
                identity,
                "reconfirm",
                {"case_id": case["id"], **body.model_dump(mode="json")},
            )
            await self.source(updated)
            if await self.identity(caller) != identity:
                raise ServiceError(Failure.DENIED)
            if case["patient_session"] != identity.session:
                self.review.approvers.pop((case["id"], case["revision"]), None)
            self.consenters[case["id"]] = caller
            return {"confirmed": True, "assignment_revision": updated["revision"]}

    @staticmethod
    def rank(doctors, preferences, *, now=None):
        now = now or datetime.now(UTC)
        eligible, excluded = [], []
        for doctor in doctors:
            p = doctor["profile"]
            reasons = []
            if doctor["status"] != "simulated_verified":
                reasons.append("Not currently fictionally verified")
            if preferences.specialty not in p["specialties"]:
                reasons.append("Requested specialty not declared")
            if preferences.language not in p["languages"]:
                reasons.append("Requested language not declared")
            if p["fee_inr"] > preferences.max_fee_inr:
                reasons.append("Fee exceeds your limit")
            if preferences.location and p["location"] != preferences.location:
                reasons.append("Location does not match your preference")
            start, end = p.get("available_from"), p.get("available_until")
            if not start or not end:
                reasons.append("Availability unknown; no availability inferred")
            elif not datetime.fromisoformat(start) <= now < datetime.fromisoformat(end):
                reasons.append("Outside the doctor-declared availability window")
            if reasons:
                excluded.append({"doctor_id": doctor["id"], "reasons": reasons})
            else:
                eligible.append(
                    {
                        **doctor,
                        "preferred": str(preferences.preferred_doctor) == doctor["id"],
                        "reasons": [
                            "Declared specialty/language match",
                            "Within your fee/location preferences",
                            "Within explicit doctor-declared availability window",
                        ],
                    }
                )
        eligible.sort(key=lambda d: (not d["preferred"], d["profile"]["fee_inr"], d["id"]))
        if eligible and eligible[0]["preferred"]:
            eligible[0]["reasons"].insert(0, "Your preferred eligible doctor is shown first")
        return {"eligible": eligible, "excluded": excluded}

    async def assign(self, caller, case_id, body):
        async with self.lock:
            identity, case = await self.meta(caller, case_id, patient=True)
            matches = await self.matches(caller, case_id, body)
            choice = next(
                (
                    d
                    for d in matches["eligible"]
                    if d["id"] == str(body.doctor_id)
                    and d["revision"] == body.doctor_revision
                    and d["verification_revision"] == body.verification_revision
                ),
                None,
            )
            if choice is None or body.target.model_dump(mode="json") != case["target"]:
                raise ServiceError(Failure.CONFLICT)
            draft = await self.source(case)
            result = await self.store.dispatch(
                identity,
                "assign",
                {
                    "case_id": str(case_id),
                    **body.model_dump(mode="json"),
                    "payload": draft.model_dump(mode="json"),
                },
            )
            self.consenters[result["id"]] = caller
            try:
                await self.source(result)
                if await self.identity(caller) != identity:
                    raise ServiceError(Failure.DENIED)
            except ServiceError:
                await self.store.dispatch(identity, "invalidate", {"case_id": str(case_id)})
                raise
            self.review.known[(*self.chat._key(caller), result["id"])] = result["revision"]
            return result

    async def end(self, caller, case_id, body):
        identity, case = await self.meta(caller, case_id, patient=True)
        if str(body.profile_id) != case["patient_profile"]:
            raise ServiceError(Failure.DENIED)
        result = await self.store.dispatch(
            identity, "end", {"case_id": str(case_id), **body.model_dump(mode="json")}
        )
        self.consenters.pop(str(case_id), None)
        return result

    async def read_case(self, caller, case_id):
        if str(case_id) in self.review.emergency_cases:
            raise ServiceError(Failure.CONFLICT)
        identity, case = await self.meta(caller, case_id)
        if (
            identity.role != "doctor"
            or case["doctor_id"] != identity.actor
            or not case["consent"]
            or case["state"] != "assigned"
        ):
            raise ServiceError(Failure.DENIED)
        await self.source(case)
        patient = self.consenters.get(case["id"])
        if (
            patient is None
            or (await self.identity(patient, ("patient",))).actor != case["patient_id"]
            or str(await self.profile(patient)) != case["patient_profile"]
        ):
            raise ServiceError(Failure.DENIED)
        content = await self.store.dispatch(
            identity,
            "body",
            {"case_id": str(case_id), "source_checked": case["target"]["content_sha256"]},
        )
        draft = ClinicalDraft.model_validate(content)
        await self.source(case)
        fresh = await self.store.dispatch(identity, "meta", {"case_id": str(case_id)})
        await self.identity(patient, ("patient",))
        if (
            fresh != case
            or await self.identity(caller) != identity
            or draft.review_target.model_dump(mode="json") != case["target"]
        ):
            raise ServiceError(Failure.CONFLICT)
        return {
            "case_id": case["id"],
            "assignment_revision": case["revision"],
            "draft": draft,
            "clinical_execution_enabled": False,
        }

    async def invalidate_document(self, key, document_id):
        for case_id, patient in tuple(self.consenters.items()):
            if self.chat._key(patient) == key:
                self.consenters.pop(case_id, None)
                if self.retained_sources is not None and case_id in self.retained_sources.cases:
                    # Ending a live session is not withdrawal of the separately
                    # retained packet. Actions still require fresh assignment.
                    continue
                identity = await self.identity(patient, ("patient",))
                await self.store.dispatch(identity, "invalidate", {"case_id": case_id})
        for case_id, (caller, _, target) in tuple(self.origins.items()):
            if self.chat._key(caller) != key:
                continue
            # on_delete already invalidates the underlying draft entry. Purge only its offered/assigned cases.
            if target.draft_id not in self.chat.drafts.entries:
                self.origins.pop(case_id, None)
                try:
                    identity = await self.identity(caller, ("doctor",))
                    await self.store.dispatch(identity, "invalidate", {"case_id": case_id})
                except ServiceError:
                    pass  # All HTTP reads still require the now-absent live source capability.

    async def close(self):
        await self.review.close()
        for case_id, (caller, _, _) in tuple(self.origins.items()):
            try:
                identity = await self.identity(caller, ("doctor",))
                case = await self.store.dispatch(identity, "meta", {"case_id": case_id})
                if case["state"] in ("offered", "assigned"):
                    await self.store.dispatch(identity, "invalidate", {"case_id": case_id})
            except ServiceError:
                pass  # Expired or removed sources cannot deliver snapshots after restart.
        self.origins.clear()
        self.consenters.clear()
        if self.retained_sources is not None:
            self.retained_sources.doctors.clear()
            self.retained_sources.cases.clear()
