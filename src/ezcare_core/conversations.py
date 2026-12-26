"""Opt-in patient-visible archives; no restoration of clinical action capabilities."""

from dataclasses import replace
from uuid import UUID

from .api.errors import Failure, ServiceError
from .clinical_memory.postgres import PostgresMemoryStore
from .knowledge.answers.authorization import ApplicationAuthorization, Denied


class PostgresConversations(PostgresMemoryStore):
    runtime_role = "ezcare_history_runtime"
    context_setting = "ezcare.history_context"
    dispatcher = "history_private.dispatch"


class Conversations:
    def __init__(self, service, chat, store, family=None):
        self.service, self.chat, self.store, self.family = service, chat, store, family
        self.authorization = ApplicationAuthorization(service, synthetic_only=False)

    async def scope(self, caller):
        try:
            identity = await self.authorization.snapshot(caller, None, staff_only=False)
        except Denied:
            raise ServiceError(Failure.DENIED) from None
        if identity.role != "patient":
            raise ServiceError(Failure.DENIED)
        if self.family:
            selected, profile = await self.family.selection(caller, consent=True)
            if not profile["owned"]:
                raise ServiceError(Failure.DENIED)
            return replace(identity, profile=UUID(selected["profile_id"])), selected["context"]
        # A non-family account has one own profile, resolved by the existing RPC.
        from .api.schemas import PatientProfile

        profile = await self.service.rpc("get_patient_profile", caller, PatientProfile | None)
        if profile is None:
            raise ServiceError(Failure.DENIED)
        return replace(identity, profile=profile.id), None

    async def call(self, caller, action, body=None):
        identity, context = await self.scope(caller)
        result = await self.store.call(identity, identity.profile, action, body)
        if await self.scope(caller) != (identity, context):
            raise ServiceError(Failure.DENIED)
        # Final read happens after asynchronous identity/profile checks. A
        # concurrent withdrawal/deletion cannot be delivered from an old result.
        if action == "get":
            return await self.store.call(identity, identity.profile, "get", body)
        if action != "list":
            return await self.store.call(identity, identity.profile, "list")
        fresh = await self.store.call(identity, identity.profile, "list", body)
        if fresh["revision"] != result["revision"]:
            raise ServiceError(Failure.CONFLICT)
        return fresh

    async def save(self, caller, epoch, *, conversation_id=None, revision=None, automatic=False):
        # Only server-owned, committed turns can enter storage. Never accept a
        # client-supplied transcript, model reasoning, draft or approval proof.
        current = self.chat._find(caller)
        if current is None:
            raise ServiceError(Failure.CONFLICT)
        if conversation_id is not None and (
            current.conversation_id != conversation_id or current.revision != revision
        ):
            raise ServiceError(Failure.CHAT_CHANGED)
        turns = []
        knowledge = getattr(getattr(self.chat, "_supervisor", None), "knowledge", None)
        for turn in current.turns[-32:]:
            safe = turn.reply.kind in {
                "application_help",
                "conversation",
                "unsupported",
                "capability_unavailable",
                "emergency",
            }
            public_summary = None
            if (
                getattr(knowledge, "public_education", False)
                and turn.reply.knowledge is not None
                and turn.reply.knowledge.answer is not None
            ):
                answer = turn.reply.knowledge
                try:
                    knowledge.retriever.validate_answer(answer)
                    statement = answer.answer.statements[0]
                    citation = next(ref.citation for ref in answer.citations if ref.id == statement.citation_id)
                    text = f"Educational reference\n{statement.text}\n{citation.attribution}\n{citation.url}\n{citation.license_url}"
                    if len(text.encode()) <= 800:
                        public_summary = text
                except (PermissionError, OSError, StopIteration, ValueError):
                    pass
            turns.append(
                {
                    "id": str(turn.turn_id),
                    "user": turn.message,
                    "assistant": turn.reply.message
                    if safe
                    else public_summary or "Source-bound content is not retained in chat history. Reopen the authorized source workflow to review current information.",
                    "kind": turn.reply.kind,
                    "origin": turn.reply.inference_origin,
                    "source_content_retained": public_summary is not None,
                }
            )
        return await self.call(
            caller,
            "save",
            {
                "id": str(current.conversation_id),
                "revision": current.revision,
                "title": (current.turns[0].message[:80] if current.turns else "New conversation"),
                "turns": turns,
                "epoch": epoch,
                "automatic": automatic,
            },
        )
