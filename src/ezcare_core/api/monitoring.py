from uuid import UUID

from fastapi import APIRouter, Request

from ..monitoring.contracts import CheckIn, CreatePlan, Decision
from ..monitoring.recovery import AlertDecision
from ..orchestration.policy import emergency_reply
from .appointments import Interruption
from .dependencies import _read
from .errors import Failure, ServiceError
from .v1 import Verified

router = APIRouter(prefix="/api/v1/monitoring", tags=["synthetic-followups"])


def service(request):
    value = getattr(request.app.state, "monitoring", None)
    if value is None:
        raise ServiceError(Failure.DENIED)
    return value


@router.get("")
async def listing(request: Request, caller: Verified):
    return await service(request).listing(caller)


@router.post("")
async def create(request: Request, caller: Verified):
    return await service(request).create(caller, await _read(request, CreatePlan))


@router.get("/history")
async def history(request: Request, caller: Verified):
    from ..monitoring.history import patient_history

    return await patient_history(service(request), caller)


@router.get("/appointment-targets")
async def targets(request: Request, caller: Verified):
    return await service(request).appointment_targets(caller)


@router.post("/emergency")
async def emergency(request: Request, caller: Verified):
    body = await _read(request, Interruption)
    urgent = emergency_reply(body.message)
    if urgent is None:
        raise ServiceError(Failure.INVALID)
    service(request).interrupt(caller, body.message)
    return {"interrupted": True, "emergency": urgent}


@router.get("/{plan_id}")
async def get(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).get(caller, plan_id)


@router.post("/{plan_id}/decision")
async def decision(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).decide(caller, plan_id, await _read(request, Decision))


@router.post("/{plan_id}/checkins")
async def checkin(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).checkin(caller, plan_id, await _read(request, CheckIn))


@router.get("/{plan_id}/assessment-input")
async def assessment_input(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).assessment_input(caller, plan_id)


@router.get("/{plan_id}/review")
async def recovery_review(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).recovery.get(caller, plan_id)


@router.post("/{plan_id}/alerts")
async def alert_decision(plan_id: UUID, request: Request, caller: Verified):
    return await service(request).recovery.decide(
        caller, plan_id, await _read(request, AlertDecision)
    )
