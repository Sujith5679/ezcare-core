from uuid import UUID

from fastapi import APIRouter, Request

from ..care.contracts import (
    Assignment,
    DoctorProfile,
    EndAssignment,
    MatchCase,
    OfferCase,
    VerifyDoctor,
)
from .chat import _read
from .errors import Failure, ServiceError
from .schemas import BrowserSession
from .v1 import Verified

router = APIRouter(prefix="/api/v1/care", tags=["synthetic-case-assignment"])


def care(request):
    value = getattr(request.app.state, "care", None)
    if value is None:
        raise ServiceError(Failure.DENIED)
    return value


@router.post("/session")
async def session(request: Request, caller: Verified):
    service = care(request)
    await service.identity(caller)
    result = BrowserSession(
        access_token=caller.bearer,
        expires_at=caller.claims.exp,
        account=await service.service.account(caller),
    )
    return {**result.model_dump(mode="json"), "care_enabled": True}


@router.get("/state")
async def state(request: Request, caller: Verified):
    return await care(request).state(caller)


@router.post("/doctors/profile")
async def profile(request: Request, caller: Verified):
    return await care(request).onboarding(caller, "profile", await _read(request, DoctorProfile))


@router.post("/doctors/verify")
async def verify(request: Request, caller: Verified):
    return await care(request).onboarding(caller, "verify", await _read(request, VerifyDoctor))


@router.post("/offers")
async def offer(request: Request, caller: Verified):
    return await care(request).offer(caller, await _read(request, OfferCase))


@router.post("/cases/{case_id}/matches")
async def matches(case_id: UUID, request: Request, caller: Verified):
    return await care(request).matches(caller, case_id, await _read(request, MatchCase))


@router.post("/cases/{case_id}/assign")
async def assign(case_id: UUID, request: Request, caller: Verified):
    return await care(request).assign(caller, case_id, await _read(request, Assignment))


@router.post("/cases/{case_id}/end")
async def end(case_id: UUID, request: Request, caller: Verified):
    return await care(request).end(caller, case_id, await _read(request, EndAssignment))


@router.get("/cases/{case_id}")
async def body(case_id: UUID, request: Request, caller: Verified):
    return await care(request).read_case(caller, case_id)
