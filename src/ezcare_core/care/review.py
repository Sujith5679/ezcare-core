"""Case-scoped fictional review and consultation. No model calls or clinical release."""

import asyncio
import re
import time
from uuid import uuid4

from ..api.errors import Failure, ServiceError
from ..drafts.contracts import ClinicalDraft
from ..emergency import GUIDANCE, screen
from ..knowledge.answers.grounding import TREATMENT
from ..knowledge.documents import canonical, digest
from ..local_environment import environment
from .review_contracts import ANSWERS, CHAT, NOTES, QUESTIONS, ReviewSelection
from .store import PostgresCaseMessageDelivery, PostgresCaseNotes, PostgresReviewStore


def content_for(draft, selection):
    selection = ReviewSelection.model_validate(selection)
    allowed = {p.id for p in draft.differential_considerations}
    if not set(selection.differentials) <= allowed or len(set(selection.differentials)) != len(
        selection.differentials
    ):
        raise ServiceError(Failure.INVALID)
    return {
        "source_draft": draft.model_dump(mode="json"),
        "selection": selection.model_dump(mode="json"),
        "modification_label": NOTES[selection.note],
    }


def packet(content, *, new=False):
    raw = canonical(content)
    return {
        "content": content,
        "canonical_content": raw.decode(),
        "new_revision_id" if new else "revision_id": str(uuid4()),
        "new_content_sha256" if new else "content_sha256": digest(raw),
    }


class Review:
    def __init__(self, care):
        self.care = care
        self.store = PostgresReviewStore()
        self.notes = PostgresCaseNotes() if environment().name == "test" else None
        self.message_delivery = PostgresCaseMessageDelivery() if self.notes else None
        self.known = {}
        self.emergencies = set()
        self.emergency_cases = set()
        self.approvers = {}
        self.tasks = set()

    async def guard(self, caller, case_id):
        identity, case = await self.care.meta(caller, case_id)
        if (
            case["state"] != "assigned"
            or not case["consent"]
            or (identity.role == "doctor" and case["doctor_id"] != identity.actor)
            or (
                identity.role == "patient"
                and str(await self.care.profile(caller)) != case["patient_profile"]
            )
        ):
            raise ServiceError(Failure.DENIED)
        draft = await self.care.source(case)
        patient = self.care.consenters.get(case["id"])
        participant = await self.care.identity(patient, ("patient",)) if patient else None
        if (
            participant is None
            or participant.actor != case["patient_id"]
            or participant.session != case["patient_session"]
            or (identity.role == "patient" and identity.session != participant.session)
            or str(await self.care.profile(patient)) != case["patient_profile"]
        ):
            raise ServiceError(Failure.DENIED)
        self.known[(*self.care.chat._key(caller), case["id"])] = case["revision"]
        return identity, case, draft

    async def recheck(self, caller, expected):
        identity, case, _ = await self.guard(caller, expected[1]["id"])
        if identity != expected[0] or case != expected[1]:
            raise ServiceError(Failure.CONFLICT)

    async def get(self, caller, case_id):
        identity, case, draft = await self.guard(caller, case_id)
        body = {"case_id": case["id"], "assignment_revision": case["revision"]}
        state = await self.store.dispatch(identity, "state", body)
        if identity.role == "doctor" and not state.get("current_revision"):
            selection = dict(
                differentials=[p.id for p in draft.differential_considerations],
                include_investigation=True,
                include_mock_treatment=True,
                note="fixture_reviewed",
            )
            state = await self.store.dispatch(
                identity, "init", {**body, **packet(content_for(draft, selection))}
            )
        scope = (case["id"], case["revision"])
        if state["review_state"] == "simulated_approved":
            approved = self.approvers.get(scope)
            valid = False
            if approved:
                author, proof = approved
                try:
                    author_identity = await self.care.identity(author, ("doctor",))
                    valid = (
                        author_identity.actor == case["doctor_id"]
                        and author_identity.session == proof["doctor_session"]
                        and proof["context_revision"] == state["context_revision"]
                        and proof["review_sequence"] == state["sequence"]
                    )
                except ServiceError:
                    pass
            if not valid:
                state = await self.store.dispatch(
                    identity,
                    "invalidate_approval",
                    {**body, "expected_sequence": state["sequence"], "operation_id": str(uuid4())},
                )
                self.approvers.pop(scope, None)
        revision = state.get("current_revision")
        if revision:
            original = ClinicalDraft.model_validate(revision["content"]["source_draft"])
            if (
                original != draft
                or digest(canonical(revision["content"])) != revision["content_sha256"]
            ):
                raise ServiceError(Failure.CONFLICT)
            content_for(original, revision["content"]["selection"])
        delivery = await self.care.delivery.read(identity, case, state)
        if (
            self.message_delivery
            and not state["emergency"]
            and case["id"] not in self.emergency_cases
        ):
            metadata = await self.message_delivery.dispatch(identity, "status", body)
            state.update(metadata)
            state["shareable_reports"] = [
                {"index": index, "review_revision": report["review_revision"]}
                for index, report in enumerate(draft.sources.reports)
                if self.care.retained_sources and report.get("expires_at", 0) > time.time()
            ]
        await self.recheck(caller, (identity, case))
        # Source/auth checks await other services; refuse a review snapshot changed meanwhile.
        latest = await self.store.dispatch(identity, "state", body)
        if latest["sequence"] != state["sequence"]:
            raise ServiceError(Failure.CONFLICT)
        if case["id"] in self.emergency_cases or state["emergency"]:
            state.update(emergency=True, review_state="emergency_interrupted")
            if identity.role == "doctor":
                state["approval"] = None
            delivery = {**delivery, "status": "interrupted"}
            delivery.pop("prescription", None)
        return {
            "contract": "ezcare.case-review.0.4.2.1",
            "case_id": case["id"],
            "assignment_revision": case["revision"],
            **state,
            "emergency_message": GUIDANCE if state["emergency"] else None,
            "prescription_enabled": False,
            "demo_delivery": delivery,
        }

    async def action(self, caller, case_id, body, kind):
        identity, case, draft = await self.guard(caller, case_id)
        if (
            body.assignment_revision != case["revision"]
            or case["id"] in self.emergency_cases
            or (case["id"], case["revision"]) in self.emergencies
        ):
            raise ServiceError(Failure.CONFLICT)
        if (kind == "doctor" and identity.role != "doctor") or (
            kind == "patient" and identity.role != "patient"
        ):
            raise ServiceError(Failure.DENIED)
        data = {"case_id": case["id"], **body.model_dump(mode="json")}
        if kind == "doctor":
            if body.action == "modify":
                if body.selection is None:
                    raise ServiceError(Failure.INVALID)
                data.update(packet(content_for(draft, body.selection), new=True))
            if body.action == "request_information":
                if body.question not in QUESTIONS:
                    raise ServiceError(Failure.INVALID)
                data["safe_text"] = QUESTIONS[body.question]
        elif kind == "patient" and body.action == "answer_information":
            if body.request_id is None or body.answer not in ANSWERS:
                raise ServiceError(Failure.INVALID)
            data["safe_text"] = ANSWERS[body.answer]
        elif kind == "message" and body.note is not None:
            note = body.note.strip()
            if (
                self.notes is None
                or body.text
                or body.code
                or not note
                or TREATMENT.search(note)
                or re.search(r"https?://|www\.|\b\d{6,}\b|[@<>\x00-\x1f]", note, re.I)
            ):
                raise ServiceError(Failure.INVALID)
            data["note"] = note
        elif kind == "message":
            if body.text or body.code not in CHAT or CHAT[body.code][0] != identity.role:
                raise ServiceError(Failure.INVALID)
            data["safe_text"] = CHAT[body.code][1]
        store = self.notes if kind == "message" and body.note is not None else self.store
        result = await store.dispatch(identity, kind, data)
        if kind == "doctor" and body.action == "approve":
            self.approvers[(case["id"], case["revision"])] = (caller, result["approval"])
        await self.recheck(caller, (identity, case))
        fresh = await self.get(caller, case_id)
        if fresh["sequence"] != result["sequence"]:
            raise ServiceError(Failure.CONFLICT)
        return fresh

    async def consultation_activity(self, caller, case_id, action, body=None, *, message_id=None):
        if self.message_delivery is None:
            raise ServiceError(Failure.DENIED)
        identity, case, draft = await self.guard(caller, case_id)
        if case["id"] in self.emergency_cases or (
            body and body.assignment_revision != case["revision"]
        ):
            raise ServiceError(Failure.CONFLICT)
        data = {"case_id": case["id"], "assignment_revision": case["revision"]}
        if body:
            data.update(body.model_dump(mode="json"))
        if action == "share":
            if self.care.retained_sources is None or body.report_index >= len(
                draft.sources.reports
            ):
                raise ServiceError(Failure.DENIED)
            await self.care.retained_sources.shared_report(case, draft, body.report_index)
            data["report_proof"] = draft.sources.reports[body.report_index]
        if message_id is not None:
            data["message_id"] = str(message_id)
        result = await self.message_delivery.dispatch(identity, action, data)
        if action == "report":
            if self.care.retained_sources is None:
                raise ServiceError(Failure.DENIED)
            revision = result["review_revision"]
            result = await self.care.retained_sources.shared_report(
                case, draft, result["report_index"]
            )
            if result["review_revision"] != revision:
                raise ServiceError(Failure.CONFLICT)
        await self.recheck(caller, (identity, case))
        if case["id"] in self.emergency_cases:
            raise ServiceError(Failure.CONFLICT)
        return result

    def interrupt(self, caller, case_id, text):
        if not screen(text):
            return None
        key = (*self.care.chat._key(caller), str(case_id))
        assignment = self.known.get(key)
        if assignment is not None:
            scope = (str(case_id), assignment)
            self.emergencies.add(scope)
            self.emergency_cases.add(str(case_id))
            if len(self.tasks) < 32:

                async def persist():
                    try:
                        async with asyncio.timeout(5):
                            identity, case, _ = await self.guard(caller, case_id)
                            if case["revision"] == assignment:
                                await self.care.delivery.store.dispatch(
                                    identity,
                                    "interrupt",
                                    {
                                        "case_id": str(case_id),
                                        "assignment_revision": assignment,
                                        "operation_id": str(uuid4()),
                                    },
                                )
                    except (ServiceError, TimeoutError):
                        pass

                task = asyncio.create_task(persist())
                self.tasks.add(task)
                task.add_done_callback(self.tasks.discard)
        return {"emergency": True, "message": GUIDANCE, "fictional": True, "release_enabled": False}

    async def approval_target(self, caller, case_id):
        await self.care.identity(caller, ("doctor",))
        state = await self.get(caller, case_id)
        if (
            state["emergency"]
            or not state.get("approval")
            or state["review_state"] != "simulated_approved"
        ):
            raise ServiceError(Failure.CONFLICT)
        return state["approval"]

    async def close(self):
        for task in tuple(self.tasks):
            task.cancel()
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)
        self.known.clear()
        self.emergencies.clear()
        self.emergency_cases.clear()
        self.approvers.clear()
