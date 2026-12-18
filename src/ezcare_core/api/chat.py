"""Patient app help and explicitly enabled private staff chat; server-owned graph/history."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import ValidationError
from starlette.requests import ClientDisconnect

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.v1 import Service, Verified
from ezcare_core.chat import ChatHistory, ChatMessage, ChatService, ConversationId
from ezcare_core.supabase import Caller

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])
MAX_BODY_BYTES = 16_384


def _chat(request: Request) -> ChatService:
    return request.app.state.chat


Chat = Annotated[ChatService, Depends(_chat)]


async def chat_caller(request: Request, caller: Verified, supabase: Service, chat: Chat) -> Caller:
    account = await supabase.account(caller)
    staff = account.role in {"doctor", "admin"} and account.assurance_level == "aal2"
    caregiver = account.role == "caregiver" and getattr(request.app.state, "family", None)
    if account.role != "patient" and not caregiver and not (
        staff and (chat.private_medical_enabled or chat.discovery_enabled)
    ):
        raise ServiceError(Failure.DENIED)
    request.state.chat_account = account
    request.state.medical_allowed = staff and chat.private_medical_enabled
    request.state.clinician_allowed = (
        account.role == "doctor" and account.assurance_level == "aal2" and chat.drafts is not None
    )
    documents = getattr(request.app.state, "documents", None)
    if documents:
        documents.prune()
    return caller


ChatCaller = Annotated[Caller, Depends(chat_caller)]


async def _read[Body: ConversationId](request: Request, model: type[Body]) -> Body:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise ServiceError(Failure.INVALID)
    total = bytearray()
    try:
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(total) + len(chunk) > MAX_BODY_BYTES:
                    raise ServiceError(Failure.BODY_TOO_LARGE)
                total.extend(chunk)
        return model.model_validate_json(total)
    except (ValidationError, ValueError, RecursionError):
        raise ServiceError(Failure.INVALID) from None
    except (ClientDisconnect, TimeoutError):
        raise ServiceError(Failure.CHAT_CANCELLED) from None


def _body_schema(model: type[ConversationId]) -> dict:
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": model.model_json_schema()}},
        }
    }


@router.get("")
async def history(request: Request, caller: ChatCaller, chat: Chat) -> ChatHistory:
    if chat.memory:
        await chat.memory.guard(caller)
    return chat.history(
        caller,
        medical_allowed=request.state.medical_allowed,
        clinician_allowed=request.state.clinician_allowed,
    )


@router.post("/reset", openapi_extra=_body_schema(ConversationId))
async def reset(request: Request, caller: ChatCaller, chat: Chat) -> ChatHistory:
    body = await _read(request, ConversationId)
    return chat.reset(
        caller,
        body.conversation_id,
        medical_allowed=request.state.medical_allowed,
        clinician_allowed=request.state.clinician_allowed,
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
