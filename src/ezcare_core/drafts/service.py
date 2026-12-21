"""Session-only draft lifecycle; authorization and source validity stay outside Gateway."""

import time
from dataclasses import dataclass
from uuid import UUID, uuid4

from ..api.errors import Failure, ServiceError
from ..knowledge.answers.authorization import ApplicationAuthorization, Denied
from ..knowledge.documents import canonical, digest
from .contracts import (
    MODEL,
    POLICY,
    ClinicalDraft,
    DraftOutcome,
    DraftReference,
    ReviewTarget,
    SourceBinding,
)
from .fixtures import catalog_sha


def sha(value):
    return digest(
        canonical(value.model_dump(mode="json") if hasattr(value, "model_dump") else value)
    )


@dataclass
class DraftRun:
    sources: SourceBinding
    guard: object
    intake: object
    memory: dict
    reports: tuple
    triage: object
    version: int
    expires_at: int
    candidate: ClinicalDraft | None = None


@dataclass
class Entry:
    key: tuple
    draft: ClinicalDraft
    guard: object


class ClinicalDrafts:
    def __init__(self, chat, service):
        self.chat = chat
        self.authorization = ApplicationAuthorization(service)
        self.entries = {}
        self.retained_sources = None

    async def doctor(self, caller):
        try:
            identity = await self.authorization.snapshot(caller, None)
        except Denied:
            raise ServiceError(Failure.DENIED) from None
        if identity.role != "doctor" or identity.assurance != "aal2":
            raise ServiceError(Failure.DENIED)
        return identity

    def forget(self, key):
        for identity, entry in tuple(self.entries.items()):
            if entry.key == key:
                del self.entries[identity]

    async def prepare(self, caller, message, conversation, memory, reports):
        await self.doctor(caller)
        if (
            not message.synthetic_consent
            or not message.use_memory
            or not memory
            or not self.chat.memory
            or not self.chat._supervisor.triage
        ):
            raise ServiceError(Failure.DENIED)
        if conversation.draft_attempts >= 3:
            raise ServiceError(Failure.CONFLICT)
        guard = await self.chat.memory.guard(caller)
        if (
            not guard
            or str(guard[2]) != str(message.memory_profile)
            or guard[3] != message.memory_revision
        ):
            raise ServiceError(Failure.CONFLICT)
        conversation.draft_attempts += 1
        triage = self.chat._supervisor.triage.assess(
            conversation.intake, memory=memory, reports=reports
        )
        refs = tuple(
            {
                "document_id": str(review.document_id),
                "review_revision": review.revision,
                "source_sha256": review.source_sha256,
                "review_sha256": sha(review),
                "expires_at": expires,
            }
            for review, expires in reports
        )
        binding = SourceBinding(
            actor=caller.claims.sub,
            session=caller.claims.session_id,
            conversation=conversation.conversation_id,
            profile=guard[2],
            profile_revision=guard[3],
            consent_epoch=guard[4],
            intake_sha256=sha(conversation.intake),
            context_sha256=sha(memory),
            reports=refs,
            evidence_sha256="",
            triage_sha256=sha(triage),
            catalog_sha256=catalog_sha(),
            model_version=getattr(self.chat._supervisor.draft_agent.provider, "model", MODEL),
            intake_model_version=getattr(
                getattr(self.chat._supervisor.intake, "provider", None),
                "model",
                "synthetic-intake-v033",
            )
            if conversation.intake.model_calls
            else "synthetic-intake-v033",
        )
        return DraftRun(
            binding,
            guard,
            conversation.intake,
            memory,
            tuple(reports),
            triage,
            conversation.draft_attempts,
            min([caller.claims.exp, *(e for _, e in reports)]),
        )

    @staticmethod
    def build(run, result):
        if "missing" in result:
            return DraftOutcome(
                status="abstained",
                missing_information=result["missing"],
                uncertainty=result["uncertainty"],
            )
        if result.get("emergency"):
            return None
        if result.get("reference_expires_at"):
            run.expires_at = min(run.expires_at, result["reference_expires_at"])
        binding = run.sources.model_copy(update={"evidence_sha256": result["evidence_sha"]})
        identity = uuid4()
        content = dict(
            id=identity,
            version=run.version,
            created_at=int(time.time()),
            expires_at=run.expires_at,
            sources=binding,
            clinical_case_summary=result["summary"],
            intake_observations=run.intake.observations,
            differential_considerations=tuple(
                p for p in result["proposals"] if p.kind == "differential"
            ),
            mock_investigations=tuple(
                p for p in result["proposals"] if p.kind == "mock_investigation"
            ),
            mock_treatment_proposals=tuple(
                p for p in result["proposals"] if p.kind == "mock_treatment"
            ),
            supporting_evidence=result["support"],
            conflicting_evidence=result["conflict"],
            allergies_and_medications=tuple(
                f
                for f in result["summary"]
                if f.label
                in {"allergies", "medications", "current_medications", "previous_medications"}
            ),
            safety_flags=(
                "Synthetic clinician-only draft; not a confirmed diagnosis or actionable prescription.",
                "Future exact-version clinician review is required; all review/release/execution actions remain disabled.",
                "Allergy/medication wording is retained; no pharmacological interaction or safety clearance was inferred.",
            ),
            missing_information=run.triage.missing_information,
            uncertainty=(
                *run.triage.uncertainty,
                "Fictional evidence is a software fixture, not medical evidence or clinical validation.",
                "Patient-reported, extracted, corrected and AI-inferred facts remain distinct and unverified as labelled.",
            ),
            triage=run.triage,
            grounded_evidence=result["evidence"],
            educational_reference=result.get("educational_reference"),
            educational_reference_generation=result.get("educational_reference_generation"),
        )
        provisional = ClinicalDraft.model_construct(**content)
        target = ReviewTarget(
            draft_id=identity,
            version=run.version,
            content_sha256=sha(provisional.content()),
            sources_sha256=sha(binding),
            model_version=binding.model_version,
        )
        run.candidate = ClinicalDraft(**content, review_target=target)
        return DraftOutcome(
            status="generated",
            reference=DraftReference(
                id=identity,
                version=run.version,
                content_sha256=target.content_sha256,
                expires_at=run.expires_at,
            ),
        )

    async def commit(self, caller, run):
        if run.candidate is None:
            return
        await self.doctor(caller)
        await self.chat.memory.recheck(caller, run.guard)
        if (
            not self.chat._find(caller)
            or sha(self.chat._find(caller).intake) != run.sources.intake_sha256
        ):
            raise ServiceError(Failure.CHAT_CHANGED)
        self.entries[run.candidate.id] = Entry(self.chat._key(caller), run.candidate, run.guard)

    def invalidate(self, key):
        self.forget(key)
        current = self.chat._conversations.get(key)
        if current:
            from ..orchestration.contracts import ChatReply

            current.turns[:] = [
                t.model_copy(
                    update={
                        "reply": ChatReply(
                            kind="capability_unavailable",
                            message="Synthetic draft invalidated after its source changed. Generate a new version with current consent and sources.",
                        )
                    }
                )
                if t.reply.draft is not None
                else t
                for t in current.turns
            ]

    async def read(self, caller, identity):
        entry = self.entries.get(identity)
        if entry is None and self.retained_sources is not None:
            return await self.retained_sources.draft(caller, identity)
        if entry is None or entry.key != self.chat._key(caller):
            raise ServiceError(Failure.DENIED)
        await self.doctor(caller)
        draft = entry.draft
        source = draft.sources
        current = self.chat._find(caller)
        try:
            if draft.educational_reference is not None:
                reference = self.chat._supervisor.draft_agent.reference_agent
                try:
                    if (
                        reference is None
                        or reference.retriever.generation != draft.educational_reference_generation
                    ):
                        raise PermissionError()
                    reference.retriever.validate_answer(draft.educational_reference)
                except (ValueError, PermissionError):
                    raise ServiceError(Failure.CONFLICT) from None
            if (
                not current
                or current.conversation_id != source.conversation
                or sha(current.intake) != source.intake_sha256
                or draft.expires_at <= time.time()
                or source.catalog_sha256 != catalog_sha()
                or source.policy_version != POLICY
                or source.model_version
                != getattr(self.chat._supervisor.draft_agent.provider, "model", MODEL)
            ):
                raise ServiceError(Failure.CONFLICT)
            await self.chat.memory.recheck(caller, entry.guard)
            view = await self.chat.memory.view(
                caller, current.intake.facts["symptoms"].value if current.intake else ""
            )
            if not view["context"] or sha(view["context"]) != source.context_sha256:
                raise ServiceError(Failure.CONFLICT)
            reports = []
            for ref in source.reports:
                review, expires = await self.chat._supervisor.documents.triage_findings(
                    caller, UUID(ref["document_id"]), ref["review_revision"]
                )
                if (
                    sha(review) != ref["review_sha256"]
                    or review.source_sha256 != ref["source_sha256"]
                    or expires != ref["expires_at"]
                ):
                    raise ServiceError(Failure.CONFLICT)
                reports.append((review, expires))
            fresh_triage = self.chat._supervisor.triage.assess(
                current.intake, memory=view["context"], reports=reports
            )
            if (
                sha(fresh_triage) != source.triage_sha256
                or sha(draft.grounded_evidence) != source.evidence_sha256
            ):
                raise ServiceError(Failure.CONFLICT)
            await self.chat.memory.recheck(caller, entry.guard)
            await self.doctor(caller)
            if (
                self.entries.get(identity) is not entry
                or self.chat._find(caller) is not current
                or sha(current.intake) != source.intake_sha256
                or draft.expires_at <= time.time()
            ):
                raise ServiceError(Failure.CONFLICT)
            return ClinicalDraft.model_validate(draft.model_dump())
        except ServiceError:
            self.invalidate(entry.key)
            raise

    async def await_review(self, caller, identity, version, content_sha256):
        draft = await self.read(caller, identity)
        if draft.version != version or draft.review_target.content_sha256 != content_sha256:
            raise ServiceError(Failure.CONFLICT)
        updated = ClinicalDraft.model_validate(
            draft.model_copy(
                update={"status": "awaiting_review", "lifecycle": ("generated", "awaiting_review")}
            ).model_dump()
        )
        self.entries[identity].draft = updated
        return updated
