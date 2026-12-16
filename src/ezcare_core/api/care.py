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
from ..care.review_contracts import ConsultationMessage, DoctorDecision, PatientDecision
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


@router.get("/cases/{case_id}/review")
async def review_state(case_id: UUID, request: Request, caller: Verified):
    return await care(request).review.get(caller, case_id)


@router.post("/cases/{case_id}/review/doctor")
async def doctor_decision(case_id: UUID, request: Request, caller: Verified):
    return await care(request).review.action(
        caller, case_id, await _read(request, DoctorDecision), "doctor"
    )


@router.post("/cases/{case_id}/review/patient")
async def patient_response(case_id: UUID, request: Request, caller: Verified):
    return await care(request).review.action(
        caller, case_id, await _read(request, PatientDecision), "patient"
    )


@router.post("/cases/{case_id}/consultation/messages")
async def consultation_message(case_id: UUID, request: Request, caller: Verified):
    body = await _read(request, ConsultationMessage)
    service = care(request).review
    urgent = service.interrupt(caller, case_id, body.text)
    return urgent or await service.action(caller, case_id, body, "message")


@router.get("/cases/{case_id}/approval-target")
async def approval_target(case_id: UUID, request: Request, caller: Verified):
    return await care(request).review.approval_target(caller, case_id)
