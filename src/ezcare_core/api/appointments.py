from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from ..appointments.contracts import Confirmation, Consent, Proposal, Reconciliation, Resume
from ..orchestration.policy import emergency_reply
from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import BrowserSession
from .v1 import Verified

router = APIRouter(prefix="/api/v1/appointments", tags=["synthetic-appointments"])


def service(request):
    value = getattr(request.app.state, "appointments", None)
    if value is None:
        raise ServiceError(Failure.DENIED)
    return value


@router.get("")
async def state(request: Request, caller: Verified):
    return await service(request).state(caller)


@router.post("/session")
async def session(request: Request, caller: Verified):
    appointments = service(request)
    await appointments.identity(caller)
    result = BrowserSession(
        access_token=caller.bearer,
        expires_at=caller.claims.exp,
        account=await appointments.service.account(caller),
    )
    return {**result.model_dump(mode="json"), "appointments_enabled": True}


@router.post("/consent")
async def consent(request: Request, caller: Verified):
    return await service(request).consent(caller, await _read(request, Consent))


@router.post("/proposals")
async def propose(request: Request, caller: Verified):
    return await service(request).propose(caller, await _read(request, Proposal))


@router.get("/resume")
async def resume_preview(request: Request, caller: Verified):
    return await service(request).resume_preview(caller)


@router.post("/resume")
async def resume(request: Request, caller: Verified):
    return await service(request).resume(caller, await _read(request, Resume))


@router.post("/confirm")
async def confirm(request: Request, caller: Verified):
    return await service(request).confirm(caller, await _read(request, Confirmation))


@router.post("/reconcile")
async def reconcile(request: Request, caller: Verified):
    return await service(request).confirm(
        caller, await _read(request, Reconciliation), reconcile=True
    )


class Interruption(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=1000)


@router.post("/emergency")
async def emergency(request: Request, caller: Verified):
    body = await _read(request, Interruption)
    reply = emergency_reply(body.message)
    if reply is None:
        raise ServiceError(Failure.INVALID)
    service(request).interrupt(caller)
    return reply


@router.get("/{appointment_id}/monitoring-target")
async def monitoring(appointment_id: UUID, request: Request, caller: Verified):
    return await service(request).reminder_target(caller, appointment_id)
