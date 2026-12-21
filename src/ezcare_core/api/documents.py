"""Raw bounded private uploads; no public source URLs or multipart dependency."""

import asyncio
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from starlette.requests import ClientDisconnect

from .errors import Failure, ServiceError
from .v1 import Verified

router = APIRouter(prefix="/api/v1/documents", tags=["temporary documents"])


def documents(request: Request):
    service = getattr(request.app.state, "documents", None)
    if service is None or not service.enabled:
        raise ServiceError(Failure.UNAVAILABLE)
    return service


Documents = Annotated[object, Depends(documents)]


@router.post("", status_code=202)
async def upload(request: Request, caller: Verified, service: Documents):
    await service.authorize(caller)
    if request.headers.get("x-ezcare-synthetic") != "true":
        raise ServiceError(Failure.INVALID)
    raw = bytearray()
    try:
        identity = (
            UUID(request.headers["x-document-id"]) if "x-document-id" in request.headers else None
        )
    except ValueError:
        raise ServiceError(Failure.INVALID) from None
    try:
        async with asyncio.timeout(10):
            async for chunk in request.stream():
                if len(raw) + len(chunk) > 4 * 1024**2:
                    raise ServiceError(Failure.BODY_TOO_LARGE)
                raw.extend(chunk)

        async def watch():
            while (await request.receive())["type"] != "http.disconnect":
                pass

        task = asyncio.create_task(
            service.upload(
                caller,
                bytes(raw),
                request.headers.get("content-type", "").split(";", 1)[0].strip(),
                True,
                identity,
            )
        )
        disconnected = asyncio.create_task(watch())
        released = False
        try:
            done, _ = await asyncio.wait((task, disconnected), return_when=asyncio.FIRST_COMPLETED)
            if disconnected in done:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                if identity is None and not task.cancelled() and task.exception() is None:
                    identity = task.result().id
                entry = service.entries.get(identity)
                if entry and entry.key == (caller.claims.sub, caller.claims.session_id):
                    service.retire(entry)
                raise ServiceError(Failure.CHAT_CANCELLED)
            result = task.result()
            released = True
            return result
        finally:
            disconnected.cancel()
            await asyncio.gather(disconnected, return_exceptions=True)
            if not released:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
                if identity is None and not task.cancelled() and task.exception() is None:
                    identity = task.result().id
                entry = service.entries.get(identity)
                if entry and entry.key == (caller.claims.sub, caller.claims.session_id):
                    service.retire(entry)
    except (TimeoutError, ClientDisconnect):
        raise ServiceError(Failure.CHAT_CANCELLED) from None


@router.get("/{identity}")
async def status(identity: UUID, caller: Verified, service: Documents):
    return service.status(await service.check(caller, identity))


@router.get("/{identity}/transcription")
async def transcription(identity: UUID, caller: Verified, service: Documents):
    from ..documents.analysis import fields
    from ..documents.review import reviewed

    entry = await service.check(caller, identity)
    if entry.extraction is None:
        raise ServiceError(Failure.CONFLICT)
    findings = fields(entry.extraction)[0]
    result = {
        "contract": "ezcare.document.transcription.e1",
        "document_id": str(entry.id),
        "expires_at": entry.expires_at,
        "extraction": entry.extraction.model_dump(mode="json"),
        "findings": [
            f.model_copy(update={"comparison": "not_compared"}).model_dump(mode="json")
            for f in findings
        ],
        "review": reviewed(entry).model_dump(mode="json"),
        "clinical_use_enabled": False,
        "retention": "temporary",
    }
    await service.check(caller, identity)
    return result


@router.delete("/{identity}", status_code=204)
async def delete(identity: UUID, caller: Verified, service: Documents):
    await service.delete(caller, identity)
    return Response(status_code=204)


@router.post("/{identity}/review")
async def review(identity: UUID, request: Request, caller: Verified, service: Documents):
    from ..documents.review import ReviewChange
    from .dependencies import _read

    body = await _read(request, ReviewChange)
    retained = getattr(getattr(request.app.state, "care", None), "retained_sources", None)
    if retained is not None and (await retained.care.service.account(caller)).role == "patient":
        await service.check(caller, identity)
        # Persist the invalidation before changing the in-memory source review.
        await retained.document_changed(caller, identity)
    return await service.review(caller, identity, body)
