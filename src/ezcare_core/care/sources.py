"""Explicit retained patient packets, exact-source doctor access and draft assembly.

No raw upload, token or hidden reasoning is stored. Patient projections contain
metadata only. All model execution continues through the existing supervisor.
"""

import asyncio
import time
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import Field

from ..api.errors import Failure, ServiceError
from ..appointments.contracts import Contract
from ..clinical_memory.postgres import PostgresMemoryStore
from ..documents.contracts import ReportReview
from ..drafts.contracts import MODEL, POLICY, ClinicalDraft, SourceBinding
from ..drafts.fixtures import catalog_sha
from ..drafts.service import DraftRun, sha
from ..intake import IntakeState
from ..knowledge.documents import canonical, digest


class Share(Contract):
    operation_id: UUID
    conversation_id: UUID
    revision: int = Field(strict=True, ge=0)
    memory_profile: UUID
    memory_revision: int = Field(strict=True, ge=1)
    doctor_id: UUID
    doctor_revision: int = Field(strict=True, ge=1)
    verification_revision: int = Field(strict=True, ge=1)
    report_context: tuple[dict, ...] = Field(default=(), max_length=2)
    confirmed: bool = Field(strict=True)
    retain_confirmed_transcriptions: bool = Field(strict=True)


class SourceStore(PostgresMemoryStore):
    runtime_role = "ezcare_source_runtime"
    context_setting = "ezcare.care_context"
    dispatcher = "source_private.dispatch"

    async def dispatch(self, identity, action, body=None):
        return await self.call(identity, identity.profile, action, body)


class ExpiryStore(SourceStore):
    dispatcher = "source_private.expire"


class RetainedSources:
    def __init__(self, care):
        self.care = care
        self.store = SourceStore()
        self.doctors = {}  # Current verified capabilities, RAM only.
        self.cases = set()
        self.intakes = {}
        self.lock = asyncio.Lock()
        self.expiry_task = None

    async def expire(self):
        from ..knowledge.answers.authorization import Snapshot

        return await ExpiryStore().dispatch(Snapshot("", "", "worker", "", 0), "expire")

    def start(self):
        async def run():
            while True:
                try:
                    await self.expire()
                except ServiceError:
                    pass  # Access expiry still denies delivery during DB outages.
                await asyncio.sleep(60)

        self.expiry_task = asyncio.create_task(run())

    async def close(self):
        if self.expiry_task is not None:
            self.expiry_task.cancel()
            await asyncio.gather(self.expiry_task, return_exceptions=True)
        self.doctors.clear()
        self.cases.clear()
        self.intakes.clear()

    async def state(self, caller):
        identity = await self.care.identity(caller, ("patient", "doctor"))
        await self.expire()
        result = await self.store.dispatch(identity, "list")
        if identity.role == "doctor":
            self.doctors = {a: c for a, c in self.doctors.items() if c.claims.exp > time.time()}
            if len(self.doctors) >= 64 and identity.actor not in self.doctors:
                raise ServiceError(Failure.RATE_LIMIT)
            self.doctors[identity.actor] = caller
        if len(self.cases) >= 512:
            self.cases.clear()  # Metadata routing only; fresh SQL checks still gate reads.
        self.cases.update(p["case_id"] for p in result["packets"] if p["case_id"])
        if await self.care.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        return {"synthetic_only": True, "retention_hours": 24, **result}

    async def create(self, caller, body):
        if not body.confirmed or not body.retain_confirmed_transcriptions:
            raise ServiceError(Failure.DENIED)
        identity = await self.care.identity(caller, ("patient",))
        current = self.care.chat._find(caller)
        if (
            not current
            or current.conversation_id != body.conversation_id
            or current.revision != body.revision
            or not current.intake
            or current.intake.status == "interrupted"
            or (current.turns and current.turns[-1].reply.kind == "emergency")
        ):
            raise ServiceError(Failure.CONFLICT)
        memory = self.care.chat.memory
        guard = await memory.guard(caller)
        if not guard or guard[2] != body.memory_profile or guard[3] != body.memory_revision:
            raise ServiceError(Failure.CONFLICT)
        view = await memory.view(caller, current.intake.facts["symptoms"].value or "")
        if not view["context"]:
            raise ServiceError(Failure.DENIED)
        reports = []
        for ref in body.report_context:
            if set(ref) != {"document_id", "review_revision"}:
                raise ServiceError(Failure.INVALID)
            review, _expires = await self.care.chat._supervisor.documents.triage_findings(
                caller, UUID(str(ref["document_id"])), ref["review_revision"]
            )
            if not review.confirmed_findings:
                raise ServiceError(Failure.CONFLICT)
            reports.append(review.model_dump(mode="json"))
        snapshot = {
            "conversation": str(current.conversation_id),
            "intake_sha256": sha(current.intake),
            "intake": current.intake.model_dump(mode="json"),
            "memory": view["context"],
            "reports": reports,
            "retention": "Explicitly retained synthetic transcriptions; unverified, no raw upload.",
        }
        raw = canonical(snapshot)
        await memory.recheck(caller, guard)
        # Ensure the existing care actor is registered against this exact profile.
        await self.care.state(caller)
        self.intakes = {k: e for k, e in self.intakes.items() if e > time.time()}
        intake_key = (identity.actor, str(current.conversation_id))
        if len(self.intakes) >= 128 and intake_key not in self.intakes:
            raise ServiceError(Failure.RATE_LIMIT)
        self.intakes[intake_key] = int(time.time()) + 86400
        await self.store.dispatch(
            identity,
            "create",
            {
                **body.model_dump(mode="json"),
                "memory_epoch": guard[4],
                "canonical_snapshot": raw.decode(),
                "snapshot_sha256": digest(raw),
                "expires_at": int(time.time()) + 86400,
            },
        )
        if self.care.chat._find(caller) is not current or current.revision != body.revision:
            raise ServiceError(Failure.CHAT_CHANGED)
        await memory.recheck(caller, guard)
        return await self.state(caller)

    async def intake_changed(self, caller, conversation, intake):
        if (caller.claims.sub, str(conversation.conversation_id)) not in self.intakes:
            return
        identity = await self.care.identity(caller, ("patient",))
        await self.store.dispatch(
            identity,
            "invalidate_intake",
            {"conversation": str(conversation.conversation_id), "intake_sha256": sha(intake)},
        )

    async def document_changed(self, caller, document_id):
        identity = await self.care.identity(caller, ("patient",))
        await self.store.dispatch(
            identity, "invalidate_document", {"document_id": str(document_id)}
        )

    async def read(self, caller, **query):
        identity = await self.care.identity(caller, ("doctor",))
        self.doctors = {a: c for a, c in self.doctors.items() if c.claims.exp > time.time()}
        if len(self.doctors) >= 64 and identity.actor not in self.doctors:
            raise ServiceError(Failure.RATE_LIMIT)
        packet = await self.store.dispatch(identity, "read", query)
        if digest(canonical(packet["snapshot"])) != packet["snapshot_sha256"]:
            raise ServiceError(Failure.CONFLICT)
        if await self.care.identity(caller) != identity:
            raise ServiceError(Failure.DENIED)
        await self.store.dispatch(identity, "check", {"id": packet["id"]})
        self.doctors[identity.actor] = caller
        if len(self.cases) >= 512:
            self.cases.clear()
        if packet["case_id"]:
            self.cases.add(packet["case_id"])
        return identity, packet

    async def generate(self, caller, packet_id):
        async with self.lock:
            identity, packet = await self.read(caller, id=str(packet_id))
            if packet["draft"] is None:
                source = packet["snapshot"]
                intake = IntakeState.model_validate(source["intake"])
                reports = tuple(
                    (ReportReview.model_validate(r), packet["expires_at"])
                    for r in source["reports"]
                )
                supervisor = self.care.chat._supervisor
                triage = supervisor.triage.assess(intake, memory=source["memory"], reports=reports)
                binding = SourceBinding(
                    actor=identity.actor,
                    session=identity.session,
                    conversation=uuid4(),
                    profile=packet["memory_profile"],
                    profile_revision=packet["memory_revision"],
                    consent_epoch=packet["memory_epoch"],
                    intake_sha256=sha(intake),
                    context_sha256=sha(source["memory"]),
                    reports=tuple(
                        {
                            "document_id": str(r.document_id),
                            "review_revision": r.revision,
                            "source_sha256": r.source_sha256,
                            "review_sha256": sha(r),
                            "expires_at": e,
                        }
                        for r, e in reports
                    ),
                    evidence_sha256="",
                    triage_sha256=sha(triage),
                    catalog_sha256=catalog_sha(),
                    model_version=getattr(supervisor.draft_agent.provider, "model", MODEL),
                )
                run = DraftRun(
                    binding,
                    None,
                    intake,
                    source["memory"],
                    reports,
                    triage,
                    1,
                    packet["expires_at"],
                )
                reply = await supervisor.reply_authorized(
                    caller,
                    "Generate synthetic draft",
                    medical_allowed=True,
                    intake_action="draft",
                    intake_state=intake,
                    draft_run=run,
                )
                if not reply or not run.candidate:
                    return {
                        "status": "abstained",
                        "outcome": reply.draft.model_dump(mode="json")
                        if reply and reply.draft
                        else None,
                    }
                draft = ClinicalDraft.model_validate(
                    run.candidate.model_copy(
                        update={
                            "status": "awaiting_review",
                            "lifecycle": ("generated", "awaiting_review"),
                        }
                    ).model_dump()
                )
                await self.store.dispatch(
                    identity,
                    "save_draft",
                    {
                        "id": packet["id"],
                        "expected_revision": packet["revision"],
                        "new_case_id": str(uuid4()),
                        "draft": draft.model_dump(mode="json"),
                    },
                )
                identity, packet = await self.read(caller, id=packet["id"])
            draft = self.validate(packet)
            if packet.get("offered"):
                return {"status": "awaiting_review", "case_id": packet["case_id"], "draft": draft}
            body = {
                "case_id": packet["case_id"],
                "operation_id": packet["case_id"],
                "patient_id": packet["patient"],
                "target": draft.review_target.model_dump(mode="json"),
                "source_profile": packet["memory_profile"],
                "source_revision": packet["memory_revision"],
                "source_epoch": packet["memory_epoch"],
                "source_session": str(draft.sources.session),
                "access_expires": datetime.fromtimestamp(draft.expires_at, UTC).isoformat(),
            }
            case = await self.care.store.dispatch(identity, "offer", body)
            if case["patient_profile"] != packet["profile"]:
                await self.care.store.dispatch(identity, "invalidate", {"case_id": case["id"]})
                raise ServiceError(Failure.CONFLICT)
            await self.store.dispatch(
                identity, "offered", {"id": packet["id"], "case_id": case["id"]}
            )
            self.cases.add(case["id"])
            return {"status": "awaiting_review", "case_id": case["id"], "draft": draft}

    def validate(self, packet):
        if not packet["draft"]:
            raise ServiceError(Failure.CONFLICT)
        draft = ClinicalDraft.model_validate(packet["draft"])
        model = getattr(self.care.chat._supervisor.draft_agent.provider, "model", MODEL)
        if (
            draft.expires_at <= time.time()
            or draft.sources.policy_version != POLICY
            or draft.sources.model_version != model
            or draft.sources.catalog_sha256 != catalog_sha()
        ):
            raise ServiceError(Failure.CONFLICT)
        return draft

    async def draft(self, caller, draft_id):
        _, packet = await self.read(caller, draft_id=str(draft_id))
        return self.validate(packet)

    async def source(self, case):
        if case["id"] not in self.cases and case["id"] in self.care.origins:
            return None
        caller = self.doctors.get(case["creator"])
        if caller is None:
            raise ServiceError(Failure.DENIED)
        _, packet = await self.read(caller, case_id=case["id"])
        draft = self.validate(packet)
        if (
            case["target"] != draft.review_target.model_dump(mode="json")
            or case["source_profile"] != packet["memory_profile"]
            or case["source_revision"] != packet["memory_revision"]
            or case["source_epoch"] != packet["memory_epoch"]
        ):
            raise ServiceError(Failure.CONFLICT)
        return draft

    async def shared_report(self, case, draft, index):
        if not 0 <= index < len(draft.sources.reports):
            raise ServiceError(Failure.DENIED)
        doctor = self.doctors.get(case["creator"])
        if doctor is None:
            raise ServiceError(Failure.DENIED)
        _, packet = await self.read(doctor, case_id=case["id"])
        if self.validate(packet) != draft or index >= len(packet["snapshot"]["reports"]):
            raise ServiceError(Failure.CONFLICT)
        review = ReportReview.model_validate(packet["snapshot"]["reports"][index])
        if sha(review) != draft.sources.reports[index]["review_sha256"]:
            raise ServiceError(Failure.CONFLICT)
        return {
            "synthetic": True,
            "review_revision": review.revision,
            "confirmed_findings": [
                field.model_dump(mode="json") for field in review.confirmed_findings
            ],
        }

    async def delete(self, caller, packet_id):
        identity = await self.care.identity(caller, ("patient",))
        await self.store.dispatch(identity, "delete", {"id": str(packet_id)})
        return await self.state(caller)
