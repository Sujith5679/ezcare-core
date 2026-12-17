"""Exact-approved fictional artifact lifecycle, separate from private clinical drafts."""

import time

from ..api.errors import Failure, ServiceError
from ..knowledge.documents import canonical, digest
from .delivery_contracts import LABEL, DemoPrescription, MonitoringTarget, artifact
from .store import PostgresDeliveryStore


class Delivery:
    def __init__(self, care):
        self.care = care
        self.review = care.review
        self.store = PostgresDeliveryStore()

    async def context(self, caller, case_id, *, doctor=False):
        identity, case, _ = await self.review.guard(caller, case_id)
        if doctor and identity.role != "doctor":
            raise ServiceError(Failure.DENIED)
        state = await self.review.get(caller, case_id)
        if state["emergency"] or case["id"] in self.review.emergency_cases:
            raise ServiceError(Failure.CONFLICT)
        if state["assignment_revision"] != case["revision"]:
            raise ServiceError(Failure.CONFLICT)
        return identity, case, state

    async def final_check(self, caller, identity, case, state):
        await self.review.recheck(caller, (identity, case))
        latest = await self.review.store.dispatch(
            identity, "state", {"case_id": case["id"], "assignment_revision": case["revision"]}
        )
        if latest["sequence"] != state["sequence"] or case["id"] in self.review.emergency_cases:
            raise ServiceError(Failure.CONFLICT)

    def approved(self, identity, state):
        proof = state.get("approval")
        if (
            state["review_state"] != "simulated_approved"
            or not proof
            or proof["doctor_id"] != identity.actor
            or proof["doctor_session"] != identity.session
        ):
            raise ServiceError(Failure.CONFLICT)
        content = state["current_revision"]["content"]
        proposals = content["source_draft"]["mock_treatment_proposals"]
        if (
            not content["selection"]["include_mock_treatment"]
            or len(proposals) != 1
            or proposals[0]["id"] != "mock_care"
            or not proposals[0]["synthetic_only"]
            or proposals[0]["executable"]
        ):
            raise ServiceError(Failure.CONFLICT)
        return proof

    async def prepare(self, caller, case_id, body):
        identity, case, state = await self.context(caller, case_id, doctor=True)
        proof = self.approved(identity, state)
        if (
            body.assignment_revision != case["revision"]
            or body.expected_review_sequence != state["sequence"]
            or str(body.review_revision_id) != proof["review_revision_id"]
            or body.review_content_sha256 != proof["content_sha256"]
        ):
            raise ServiceError(Failure.CONFLICT)
        value = artifact(case, proof["review_revision"], body.operation_id, int(time.time()))
        data = {
            "case_id": case["id"],
            **body.model_dump(mode="json"),
            "content": value.model_dump(mode="json"),
            "canonical_content": canonical(value.model_dump(mode="json")).decode(),
            "artifact_sha256": digest(canonical(value.model_dump(mode="json"))),
            "approval_canonical": canonical(proof).decode(),
            "approval_sha256": digest(canonical(proof)),
            "request_sha256": digest(canonical(body.model_dump(mode="json"))),
        }
        await self.store.dispatch(identity, "prepare", data)
        await self.final_check(caller, identity, case, state)
        return await self.get(caller, case_id)

    async def action(self, caller, case_id, body, action):
        identity, case, state = await self.context(caller, case_id, doctor=action == "release")
        if action == "acknowledge" and identity.role != "patient":
            raise ServiceError(Failure.DENIED)
        if state["review_state"] != "simulated_approved":
            raise ServiceError(Failure.CONFLICT)
        if action == "release":
            proof = self.approved(identity, state)
            if body.approval_sha256 != digest(canonical(proof)):
                raise ServiceError(Failure.CONFLICT)
        await self.store.dispatch(
            identity,
            action,
            {
                "case_id": case["id"],
                **body.model_dump(mode="json"),
                "expected_review_sequence": state["sequence"],
                "request_sha256": digest(canonical(body.model_dump(mode="json"))),
            },
        )
        await self.final_check(caller, identity, case, state)
        return await self.get(caller, case_id)

    async def read(self, identity, case, state):
        result = await self.store.dispatch(
            identity,
            "state",
            {
                "case_id": case["id"],
                "assignment_revision": case["revision"],
                "expected_review_sequence": state["sequence"],
            },
        )
        value = result.get("prescription")
        if value:
            model = DemoPrescription.model_validate(value)
            if (
                model
                != artifact(case, model.approved_revision, model.prescription_id, model.issued_at)
                or digest(canonical(value)) != result["artifact_sha256"]
                or model.expires_at <= time.time()
            ):
                raise ServiceError(Failure.CONFLICT)
        return {
            "contract": "ezcare.demo-delivery.0.4.3.1",
            "label": LABEL,
            "case_id": case["id"],
            "assignment_revision": case["revision"],
            "clinical_execution_enabled": False,
            "printable_export_enabled": False,
            **result,
        }

    async def get(self, caller, case_id):
        identity, case, state = await self.context(caller, case_id)
        value = state["demo_delivery"]
        await self.final_check(caller, identity, case, state)
        if await self.read(identity, case, state) != value:
            raise ServiceError(Failure.CONFLICT)
        return value

    async def monitoring_target(self, caller, case_id):
        await self.care.identity(caller, ("doctor",))
        value = await self.get(caller, case_id)
        if value["status"] not in ("released", "acknowledged"):
            raise ServiceError(Failure.CONFLICT)
        p = value["prescription"]
        return MonitoringTarget(
            case_id=case_id,
            patient_profile=p["patient_profile"],
            doctor_id=p["doctor_ref"].removeprefix("SYNTHETIC-DOCTOR:"),
            assignment_revision=value["assignment_revision"],
            prescription_id=p["prescription_id"],
            artifact_sha256=value["artifact_sha256"],
            release_revision=value["revision"],
            approval_sha256=value["approval_sha256"],
        )
