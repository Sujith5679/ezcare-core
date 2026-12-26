"""Patient app help and explicitly enabled private staff chat; server-owned graph/history."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.v1 import Service, Verified
from ezcare_core.chat import ChatHistory, ChatMessage, ChatService, ConversationId
from ezcare_core.supabase import Caller

from .dependencies import _body_schema as _body_schema
from .dependencies import _read as _read

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])


def _chat(request: Request) -> ChatService:
    return request.app.state.chat


Chat = Annotated[ChatService, Depends(_chat)]


async def chat_caller(request: Request, caller: Verified, supabase: Service, chat: Chat) -> Caller:
    account = await supabase.account(caller)
    staff = account.role in {"doctor", "admin"} and account.assurance_level == "aal2"
    caregiver = account.role == "caregiver" and getattr(request.app.state, "family", None)
    if (
        account.role != "patient"
        and not caregiver
        and not (staff and (chat.private_medical_enabled or chat.discovery_enabled or chat.education_enabled))
    ):
        raise ServiceError(Failure.DENIED)
    request.state.chat_account = account
    restricted_admin = account.role == "admin" and getattr(chat, "restrict_admin_clinical", False)
    if restricted_admin and request.url.path.startswith("/api/v1/chat/memory"):
        raise ServiceError(Failure.DENIED)
    request.state.medical_allowed = staff and chat.private_medical_enabled and not restricted_admin
    request.state.intake_allowed = False
    if account.role == "patient" and getattr(chat, "synthetic_patient_intake", False):
        family = getattr(request.app.state, "family", None)
        if family:
            try:
                _, profile = await family.selection(caller, consent=True)
            except ServiceError as failure:
                if failure.failure != Failure.DENIED:
                    raise
            else:
                request.state.intake_allowed = profile["owned"]
    request.state.clinician_allowed = (
        account.role == "doctor" and account.assurance_level == "aal2" and chat.drafts is not None
    )
    documents = getattr(request.app.state, "documents", None)
    if documents:
        documents.prune()
    return caller


ChatCaller = Annotated[Caller, Depends(chat_caller)]


@router.get("")
async def history(request: Request, caller: ChatCaller, chat: Chat) -> ChatHistory:
    if chat.memory:
        await chat.memory.guard(caller)
    return chat.history(
        caller,
        medical_allowed=request.state.medical_allowed,
        clinician_allowed=request.state.clinician_allowed,
        intake_allowed=request.state.intake_allowed,
    )


@router.post("/reset", openapi_extra=_body_schema(ConversationId))
async def reset(request: Request, caller: ChatCaller, chat: Chat) -> ChatHistory:
    body = await _read(request, ConversationId)
    return chat.reset(
        caller,
        body.conversation_id,
        medical_allowed=request.state.medical_allowed,
        clinician_allowed=request.state.clinician_allowed,
        intake_allowed=request.state.intake_allowed,
    )


@router.post("/messages", openapi_extra=_body_schema(ChatMessage))
async def send(request: Request, caller: ChatCaller, chat: Chat, supabase: Service) -> ChatHistory:
    body = await _read(request, ChatMessage)
    override = chat.emergency_for(caller, body.message)
    urgent = override is not None
    guard = None
    if chat.memory:
        if urgent:
            # Do not consult a failed/revoked memory store before emergency guidance,
            # and do not return previously retrieved clinical context with that reply.
            current = chat._find(caller)
            if current:
                current.turns.clear()
                current.intake = None
            body = body.model_copy(update={"use_memory": False})
        else:
            guard = await chat.memory.guard(caller)
    disconnected = asyncio.Event()

    async def watch_disconnect() -> None:
        while (await request.receive())["type"] != "http.disconnect":
            pass
        disconnected.set()

    async def reauthorize() -> None:
        current = await supabase.verify_token(caller.bearer)
        if (
            current.claims != caller.claims
            or await supabase.account(current) != request.state.chat_account
        ):
            raise ServiceError(Failure.DENIED)
        if disconnected.is_set():
            raise ServiceError(Failure.CHAT_CANCELLED)
        if chat.memory and not urgent:
            await chat.memory.recheck(caller, guard)

    disconnect = asyncio.create_task(watch_disconnect())
    reply = asyncio.create_task(
        chat.reply(
            caller,
            body,
            reauthorize,
            medical_allowed=request.state.medical_allowed,
            emergency_override=override,
            clinician_allowed=request.state.clinician_allowed,
            intake_allowed=request.state.intake_allowed,
        )
    )
    try:
        done, _ = await asyncio.wait((disconnect, reply), return_when=asyncio.FIRST_COMPLETED)
        if disconnect in done:
            raise ServiceError(Failure.CHAT_CANCELLED)
        return reply.result()
    finally:
        disconnect.cancel()
        reply.cancel()
        await asyncio.gather(disconnect, reply, return_exceptions=True)
