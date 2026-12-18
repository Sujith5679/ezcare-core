"""Exact-source monitoring tools. Authorization capabilities stay in process memory."""

import asyncio
import time
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from ..api.errors import Failure, ServiceError
from ..appointments.contracts import ReminderTarget
from ..knowledge.documents import canonical, digest
from ..orchestration.policy import emergency_reply
from .contracts import LABEL, QUESTIONS
from .store import PostgresWorkerStore


@dataclass
class Capability:
    doctor: object
    patient: object
    target: object
    appointment: object = None


class Monitoring:
    def __init__(self, care, appointments, store):
        self.care, self.appointments, self.store = care, appointments, store
        self.worker_store = PostgresWorkerStore()
        self.capabilities = {}
        self.interrupted = set()
        from .worker import LocalWorker

        self.worker = LocalWorker(self)
        from .recovery import Recovery

        self.recovery = Recovery(self)

    def blocked(self, caller):
        return self.care.chat._key(caller) in self.interrupted

    def interrupt(self, caller, text):
        self.interrupted.add(self.care.chat._key(caller))
        for cap in tuple(self.capabilities.values()):
            if self.care.chat._key(cap.patient) == self.care.chat._key(caller):
                self.care.review.interrupt(caller, cap.target.case_id, text)

    async def pause(self, plan_id):
        try:
            await self.worker_store.operation("pause", {"plan_id": str(plan_id)})
        except ServiceError:
            pass  # Database failure cannot authorize delivery; leases remain bounded.

    async def validate(self, plan_id):
        cap = self.capabilities.get(str(plan_id))
        try:
            if cap is None or self.blocked(cap.patient) or self.blocked(cap.doctor):
                raise ServiceError(Failure.DENIED)
            patient = await self.care.identity(cap.patient, ("patient",))
            if str(await self.care.profile(cap.patient)) != str(cap.target.patient_profile):
                raise ServiceError(Failure.DENIED)
            doctor, case, draft = await self.care.review.guard(cap.doctor, cap.target.case_id)
            state = await self.care.review.store.dispatch(
                doctor, "state", {"case_id": case["id"], "assignment_revision": case["revision"]}
            )
            if state["emergency"] or case["id"] in self.care.review.emergency_cases:
                raise ServiceError(Failure.CONFLICT)
            approver = self.care.review.approvers.get((case["id"], case["revision"]))
            proof = self.care.delivery.approved(doctor, state)
            if (
                approver is None
                or approver[1] != proof
                or state["current_revision"]["content"]["source_draft"]
                != draft.model_dump(mode="json")
            ):
                raise ServiceError(Failure.CONFLICT)
            delivery = await self.care.delivery.read(doctor, case, state)
            prescription = delivery.get("prescription") or {}
            if delivery["status"] not in ("released", "acknowledged") or (
                case["revision"],
                case["doctor_id"],
                case["patient_profile"],
                prescription.get("prescription_id"),
                delivery["revision"],
                delivery.get("artifact_sha256"),
                delivery.get("approval_sha256"),
            ) != (
                cap.target.assignment_revision,
                str(cap.target.doctor_id),
                str(cap.target.patient_profile),
                str(cap.target.prescription_id),
                cap.target.release_revision,
                cap.target.artifact_sha256,
                cap.target.approval_sha256,
            ):
                raise ServiceError(Failure.CONFLICT)
            if cap.appointment:
                if (
                    self.appointments is None
                    or await self.appointments.reminder_target(
                        cap.patient, cap.appointment.appointment.id
                    )
                    != cap.appointment
                ):
                    raise ServiceError(Failure.CONFLICT)
            return cap, doctor, patient
        except ServiceError:
            await self.pause(plan_id)
            raise

    async def create(self, caller, body):
        identity = await self.care.identity(caller, ("doctor",))
        target = await self.care.delivery.monitoring_target(caller, body.case_id)
        if (
            target != body.target
            or target.doctor_id != UUID(identity.actor)
            or self.blocked(caller)
        ):
            raise ServiceError(Failure.CONFLICT)
        patient = self.care.consenters.get(str(body.case_id))
        if patient is None:
            raise ServiceError(Failure.DENIED)
        patient_identity = await self.care.identity(patient, ("patient",))
        if str(await self.care.profile(patient)) != str(target.patient_profile):
            raise ServiceError(Failure.DENIED)
        if len(self.capabilities) >= 64 and str(body.operation_id) not in self.capabilities:
            raise ServiceError(Failure.RATE_LIMIT)
        _, case = await self.care.meta(caller, body.case_id)
        packet = body.model_dump(mode="json")
        auth_until = min(
            identity.expires_at,
            patient_identity.expires_at,
            int(datetime.fromisoformat(case["access_expires"]).timestamp()),
        )
        # The doctor defines timing; the backend never derives treatment schedules.
        raw = canonical({"target": packet["target"], "schedule": packet["schedule"]})
        known = self.capabilities.get(str(body.operation_id))
        if known and (
            known.target != target
            or self.care.chat._key(known.doctor) != self.care.chat._key(caller)
        ):
            raise ServiceError(Failure.CONFLICT)
        if known:
            await self.validate(body.operation_id)
        result = await self.store.dispatch(
            identity,
            "create",
            {
                **packet,
                "patient_session": patient_identity.session,
                "auth_until": auth_until,
                "canonical_plan": raw.decode(),
                "plan_sha256": digest(raw),
                "request_sha256": digest(canonical(packet)),
            },
        )
        if known is None:
            binding = result["plan"].get("appointment_binding")
            self.capabilities[str(body.operation_id)] = Capability(
                caller, patient, target, ReminderTarget.model_validate(binding) if binding else None
            )
        return await self.get(caller, body.operation_id)

    async def guard(self, caller, plan_id):
        identity = await self.care.identity(caller, ("doctor", "patient"))
        known = self.capabilities.get(str(plan_id))
        if known is None:
            raise ServiceError(Failure.DENIED)
        participant = known.doctor if identity.role == "doctor" else known.patient
        if self.care.chat._key(caller) != self.care.chat._key(participant):
            raise ServiceError(Failure.DENIED)
        if identity.role == "patient" and str(await self.care.profile(caller)) != str(
            known.target.patient_profile
        ):
            raise ServiceError(Failure.DENIED)
        cap, doctor, patient = await self.validate(plan_id)
        expected = doctor if identity.role == "doctor" else patient
        if identity != expected:
            raise ServiceError(Failure.DENIED)
        raw = await self.store.dispatch(identity, "state", {"plan_id": str(plan_id)})
        if (
            identity.role == "patient"
            and str(await self.care.profile(caller)) != raw["plan"]["profile_id"]
        ):
            raise ServiceError(Failure.DENIED)
        return identity, cap, raw

    async def get(self, caller, plan_id):
        identity, cap, raw = await self.guard(caller, plan_id)
        fresh = await self.store.dispatch(identity, "state", {"plan_id": str(plan_id)})
        if raw["plan"]["revision"] != fresh["plan"]["revision"]:
            raise ServiceError(Failure.CONFLICT)
        plan = dict(fresh["plan"])
        plan.pop("appointment_binding", None)
        plan["appointment_attached"] = cap.appointment is not None
        plan["question_labels"] = {q: QUESTIONS[q] for q in plan["schedule"]["questions"]}
        jobs = fresh["jobs"]
        # No reminder survives disabled preferences, pause, expiry or emergency.
        reminders = (
            [
                j["id"]
                for j in jobs
                if j["state"] == "delivered" and j["due_at"] + plan["window_seconds"] >= time.time()
            ]
            if plan["consented"]
            and plan["in_app_reminders"]
            and plan["state"] in {"scheduled", "active"}
            else []
        )
        if await self.care.identity(caller, (identity.role,)) != identity or self.blocked(
            cap.patient
        ):
            raise ServiceError(Failure.DENIED)
        if (
            identity.role == "patient"
            and str(await self.care.profile(caller)) != plan["profile_id"]
        ):
            raise ServiceError(Failure.DENIED)
        return {
            "contract": "ezcare.monitoring.0.6.1.1",
            "label": LABEL,
            "plan": plan,
            "jobs": jobs,
            "observations": fresh["observations"],
            "progress": self.reported_progress(fresh),
            "reminders": reminders,
            "assessment_enabled": False,
            "external_notifications_enabled": False,
            "notice": "Missed or declined check-ins are unknown outcomes, never evidence of recovery. Patient and caregiver reports are unverified; no clinical conclusion is established.",
        }

    @staticmethod
    def reported_progress(raw):
        from .recovery_rules import public_report

        return public_report(raw)

    async def listing(self, caller):
        identity = await self.care.identity(caller, ("doctor", "patient"))
        raw = await self.store.dispatch(identity, "list")
        views, unavailable = [], False
        async with asyncio.timeout(45):
            for plan in raw["plans"][:8]:
                try:
                    views.append(await self.get(caller, plan["id"]))
                except ServiceError:
                    unavailable = True
        return {
            "enabled": True,
            "label": LABEL,
            "plans": views,
            "authorization_unavailable": unavailable,
            "external_notifications_enabled": False,
        }

    async def decide(self, caller, plan_id, body):
        identity, cap, raw = await self.guard(caller, plan_id)
        if self.blocked(caller):
            raise ServiceError(Failure.CONFLICT)
        if body.appointment_target is not None and body.action != "consent":
            raise ServiceError(Failure.INVALID)
        if body.action == "consent":
            if identity.role != "patient":
                raise ServiceError(Failure.DENIED)
            needs_appointment = "appointment" in raw["plan"]["schedule"]["reminder_kinds"]
            if needs_appointment != (body.appointment_target is not None):
                raise ServiceError(Failure.INVALID)
            if needs_appointment:
                if (
                    self.appointments is None
                    or await self.appointments.reminder_target(
                        caller, body.appointment_target.appointment.id
                    )
                    != body.appointment_target
                ):
                    raise ServiceError(Failure.CONFLICT)
        previous = cap.appointment
        try:
            if body.action == "consent":
                cap.appointment = body.appointment_target
            await self.validate(plan_id)
            await self.store.dispatch(
                identity, "decision", {"plan_id": str(plan_id), **body.model_dump(mode="json")}
            )
        except BaseException:
            cap.appointment = previous
            raise
        return await self.get(caller, plan_id)

    async def checkin(self, caller, plan_id, body):
        text = " ".join(body.answers.values())
        urgent = emergency_reply(text)
        if urgent:
            self.interrupt(caller, text)
            return {
                "interrupted": True,
                "label": LABEL,
                "emergency": urgent.model_dump(mode="json"),
            }
        identity, _, raw = await self.guard(caller, plan_id)
        if identity.role != "patient":
            raise ServiceError(Failure.DENIED)
        expected = set(raw["plan"]["schedule"]["questions"])
        if body.status == "completed" and set(body.answers) != expected:
            raise ServiceError(Failure.INVALID)
        await self.validate(plan_id)
        await self.store.dispatch(
            identity, "checkin", {"plan_id": str(plan_id), **body.model_dump(mode="json")}
        )
        return await self.get(caller, plan_id)

    async def appointment_targets(self, caller):
        await self.care.identity(caller, ("patient",))
        if self.appointments is None:
            return {"targets": []}
        state = await self.appointments.state(caller)
        return {
            "targets": [
                await self.appointments.reminder_target(caller, a.id) for a in state.upcoming[:4]
            ]
        }

    async def assessment_input(self, caller, plan_id):
        await self.care.identity(caller, ("doctor",))
        view = await self.get(caller, plan_id)
        if not view["plan"]["consented"]:
            raise ServiceError(Failure.DENIED)
        return {
            "contract": "ezcare.monitoring-observations.0.6.1.1",
            "label": LABEL,
            "case_id": view["plan"]["case_id"],
            "profile_id": view["plan"]["profile_id"],
            "plan_id": str(plan_id),
            "plan_revision": view["plan"]["revision"],
            "observations": [
                {
                    **o,
                    "source": "synthetic_caregiver_checkin"
                    if o.get("origin") == "caregiver_reported"
                    else "synthetic_patient_checkin",
                    "source_reference": "synthetic:checkin:" + o["job_id"],
                    "plan_revision": o["source_revision"],
                }
                for o in view["observations"]
            ],
            "job_outcomes": [
                {
                    "job_id": j["id"],
                    "status": j["state"],
                    "due_at": j["due_at"],
                    "responded_at": j["responded_at"],
                }
                for j in view["jobs"]
            ],
            "recovery": "unknown",
            "assessment_enabled": False,
            "escalation_enabled": False,
        }

    async def close(self):
        await self.worker.stop()
        try:
            async with asyncio.timeout(8):
                for plan_id in tuple(self.capabilities):
                    await self.pause(plan_id)
        except TimeoutError:
            pass  # A later worker cannot execute without fresh capabilities.
        finally:
            self.capabilities.clear()
