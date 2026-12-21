"""Narrow patient-to-doctor source sharing. No patient draft projection."""

from uuid import UUID

from fastapi import APIRouter, Request

from ..care.sources import Share
from .dependencies import _read
from .errors import Failure, ServiceError
from .v1 import Verified

router = APIRouter(prefix="/api/v1/care/sources", tags=["retained-synthetic-sources"])


def sources(request):
    value = getattr(getattr(request.app.state, "care", None), "retained_sources", None)
    if value is None:
        raise ServiceError(Failure.DENIED)
    return value


@router.get("")
async def state(request: Request, caller: Verified):
    return await sources(request).state(caller)


@router.post("")
async def create(request: Request, caller: Verified):
    return await sources(request).create(caller, await _read(request, Share))


@router.post("/{packet_id}/generate")
async def generate(packet_id: UUID, request: Request, caller: Verified):
    return await sources(request).generate(caller, packet_id)


@router.delete("/{packet_id}")
async def delete(packet_id: UUID, request: Request, caller: Verified):
    return await sources(request).delete(caller, packet_id)
