"""Profile-scoped PostgreSQL history endpoints, opt-in and no-store."""

from uuid import UUID

from fastapi import APIRouter, Query, Request
from pydantic import Field

from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input
from .v1 import Verified

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


def service(request):
    result = getattr(request.app.state, "conversations", None)
    if result is None:
        raise ServiceError(Failure.UNAVAILABLE)
    return result


class Consent(Input):
    enabled: bool = Field(strict=True)
    revision: int = Field(ge=0, strict=True)


class Save(Input):
    epoch: int = Field(ge=0, strict=True)
    conversation_id: UUID | None = None
    revision: int | None = Field(default=None, ge=0, strict=True)
    automatic: bool = Field(default=False, strict=True)


class Automatic(Consent):
    confirmed: bool = Field(strict=True)


class Rename(Input):
    title: str = Field(min_length=1, max_length=100, pattern=r"^[^\x00-\x1f]+$")


@router.get("")
async def listing(
    request: Request, caller: Verified, query: str = Query(default="", max_length=80)
):
    return await service(request).call(caller, "list", {"query": query})


@router.post("/consent")
async def consent(request: Request, caller: Verified):
    return await service(request).call(
        caller, "consent", (await _read(request, Consent)).model_dump()
    )


@router.post("/save")
async def save(request: Request, caller: Verified):
    body = await _read(request, Save)
    if (
        (body.conversation_id is None) != (body.revision is None)
        or body.automatic
        and body.conversation_id is None
    ):
        raise ServiceError(Failure.INVALID)
    return await service(request).save(
        caller,
        body.epoch,
        conversation_id=body.conversation_id,
        revision=body.revision,
        automatic=body.automatic,
    )


@router.post("/automatic")
async def automatic(request: Request, caller: Verified):
    return await service(request).call(
        caller, "automatic", (await _read(request, Automatic)).model_dump()
    )


@router.get("/{identity}")
async def read(identity: UUID, request: Request, caller: Verified):
    return await service(request).call(caller, "get", {"id": str(identity)})


@router.put("/{identity}")
async def rename(identity: UUID, request: Request, caller: Verified):
    body = await _read(request, Rename)
    return await service(request).call(
        caller, "rename", {"id": str(identity), "title": body.title.strip()}
    )


@router.delete("/{identity}")
async def delete(identity: UUID, request: Request, caller: Verified):
    return await service(request).call(caller, "delete", {"id": str(identity)})
