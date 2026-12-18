"""Doctor-only complete responses; draft text never enters patient chat or streams."""

import asyncio
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field

from .chat import Chat, ChatCaller
from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input

router = APIRouter(prefix="/api/v1/chat/drafts", tags=["synthetic-clinical-drafts"])


class ReviewRequest(Input):
    version: int = Field(strict=True, ge=1, le=3)
    content_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def service(request, chat):
    if not request.state.clinician_allowed or not chat.drafts:
        raise ServiceError(Failure.DENIED)
    return chat.drafts


@router.get("/{identity}")
async def read(identity: UUID, request: Request, caller: ChatCaller, chat: Chat):
    async with asyncio.timeout(15):
        return await service(request, chat).read(caller, identity)


@router.post("/{identity}/await-review")
async def await_review(identity: UUID, request: Request, caller: ChatCaller, chat: Chat):
    body = await _read(request, ReviewRequest)
    async with asyncio.timeout(15):
        return await service(request, chat).await_review(
            caller, identity, body.version, body.content_sha256
        )
