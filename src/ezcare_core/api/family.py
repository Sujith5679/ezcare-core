"""Private synthetic family entry points; caregiver never enters patient dependencies."""

from fastapi import APIRouter, Request

from ..family import contracts as c
from ..orchestration.policy import emergency_reply
from .dependencies import _read
from .errors import Failure, ServiceError
from .v1 import Verified

router = APIRouter(prefix="/api/v1/family", tags=["synthetic-family"])
profile_router = APIRouter(prefix="/api/v1/family", tags=["family-profiles"])


def service(request):
    value = getattr(request.app.state, "family", None)
    if value is None:
        raise ServiceError(Failure.DENIED)
    return value


@router.post("/session")
async def session(request: Request, caller: Verified):
    family = service(request)
    state = await family.register(caller)
    account = await family.service.account(caller)
    return {
        "access_token": caller.bearer,
        "expires_at": caller.claims.exp,
        "account": account,
        "family_enabled": True,
        "family_context": (state.get("active") or {}).get("context"),
        "care_enabled": account.role in {"patient", "doctor", "admin"},
        "appointments_enabled": account.role == "patient",
        "monitoring_enabled": account.role in {"patient", "doctor"},
    }


@profile_router.get("/state")
async def state(request: Request, caller: Verified):
    return await service(request).state(caller)


@router.get("/workspace")
async def workspace(request: Request, caller: Verified):
    return await service(request).workspace(caller)


@profile_router.post("/select")
async def select(request: Request, caller: Verified):
    return await service(request).action(caller, "select", await _read(request, c.Selection))


@profile_router.post("/profiles")
async def profile(request: Request, caller: Verified):
    return await service(request).action(caller, "create", await _read(request, c.Profile))


@profile_router.post("/consent")
async def consent(request: Request, caller: Verified):
    return await service(request).action(caller, "consent", await _read(request, c.Consent))


@router.post("/grants")
async def grant(request: Request, caller: Verified):
    return await service(request).action(caller, "grant", await _read(request, c.Grant))


@router.post("/revoke")
async def revoke(request: Request, caller: Verified):
    return await service(request).action(caller, "revoke", await _read(request, c.Revoke))


@router.post("/guardian-requests")
async def guardian_request(request: Request, caller: Verified):
    return await service(request).action(
        caller, "guardian_request", await _read(request, c.GuardianRequest)
    )


@router.post("/guardian-decisions")
async def guardian_decision(request: Request, caller: Verified):
    return await service(request).action(
        caller, "guardian_decide", await _read(request, c.GuardianDecision)
    )


@router.post("/contacts")
async def contact(request: Request, caller: Verified):
    return await service(request).action(caller, "contact", await _read(request, c.Contact))


@router.post("/records")
async def record(request: Request, caller: Verified):
    return await service(request).action(caller, "record", await _read(request, c.Record))


@router.post("/checkins")
async def checkin(request: Request, caller: Verified):
    body = await _read(request, c.CaregiverCheckin)
    family = service(request)
    if emergency_reply(" ".join(body.answers.values())):
        return await family.checkin(caller, body)
    async with family.request_scope(caller):
        await family.check_context(caller, request.headers.get("X-EzCare-Profile-Context"))
        return await family.checkin(caller, body)


@router.post("/emergency")
async def emergency(request: Request, caller: Verified):
    return await service(request).emergency(caller, await _read(request, c.Emergency))
