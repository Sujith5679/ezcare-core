"""Version 1 routes and response schemas."""

from contextlib import suppress
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from pydantic import BaseModel

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.schemas import (
    MAX_BIGINT,
    Account,
    BrowserSession,
    ConsentAction,
    ConsentChange,
    ConsentHistory,
    ConsentResult,
    ConsentScope,
    ConsentState,
    Input,
    OtpRequest,
    OtpVerification,
    PatientProfile,
    ProfileInput,
)
from ezcare_core.supabase import Caller, Supabase

router = APIRouter(prefix="/api/v1")


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    mode: Literal["sandbox"] = "sandbox"
    auth_mode: Literal["unconfigured", "local_supabase"] = "unconfigured"


@router.get("/health")
async def health(request: Request) -> HealthResponse:
    return HealthResponse(auth_mode="local_supabase" if getattr(request.app.state, "local_auth", None) else "unconfigured")


@router.get("/readiness")
async def readiness(request: Request):
    """Probe the local Auth service and report loaded application resources."""
    import asyncio

    from fastapi.responses import JSONResponse

    browser_auth = getattr(request.app.state, "local_auth", None)
    auth_ready = False
    if browser_auth is not None:
        try:
            async with asyncio.timeout(4):
                response = await browser_auth.service._request("GET", "/auth/v1/settings")
                auth_ready = response.status_code == 200
        except (TimeoutError, ServiceError):
            pass
    chat = getattr(request.app.state, "chat", None)
    return JSONResponse(
        {
            "authentication": "reachable" if auth_ready else "unavailable",
            "educational_index": "loaded" if chat and chat.education_enabled else "unavailable",
            "document_workflow": "enabled" if getattr(request.app.state, "documents", None) else "unavailable",
            "patient_clinical_execution": False,
        },
        status_code=200 if auth_ready else 503,
        headers={"Cache-Control": "no-store"},
    )


def supabase(request: Request) -> Supabase:
    service = getattr(request.app.state, "supabase", None)
    if service is None:
        raise ServiceError(Failure.UNAVAILABLE)
    return service


Service = Annotated[Supabase, Depends(supabase)]


async def verified_caller(
    request: Request, service: Service, authorization: Annotated[list[str] | None, Header()] = None
):
    if not authorization or len(authorization) != 1:
        raise ServiceError(Failure.UNAUTHENTICATED)
    scheme, _, token = authorization[0].partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise ServiceError(Failure.UNAUTHENTICATED)
    caller = await service.verify_token(token)
    family = getattr(request.app.state, "family", None)
    bypass = request.url.path in {
        "/api/v1/family/emergency",
        "/api/v1/family/checkins",
        "/api/v1/monitoring/emergency",
        "/api/v1/appointments/emergency",
    }
    account = await service.account(caller) if family else None
    if family and not bypass and account.role in {"patient", "caregiver"}:
        async with family.request_scope(caller):
            bootstrap = request.url.path in {
                "/api/v1/family/session",
                "/api/v1/family/state",
                "/api/v1/family/select",
                "/api/v1/family/profiles",
                "/api/v1/family/guardian-requests",
                "/api/v1/auth/logout",
                "/api/v1/account",
                "/api/v1/patient/profile",
            }
            if account.role in {"patient", "caregiver"} and not bootstrap:
                await family.check_context(caller, request.headers.get("X-EzCare-Profile-Context"))
            yield caller
    else:
        yield caller


Verified = Annotated[Caller, Depends(verified_caller)]


async def patient_caller(service: Service, caller: Verified) -> Caller:
    account = await service.account(caller)
    if account.role != "patient":
        raise ServiceError(Failure.DENIED)
    return caller


Patient = Annotated[Caller, Depends(patient_caller)]


@router.post("/auth/otp", status_code=202)
async def request_otp(body: OtpRequest, service: Service) -> Response:
    await service.request_otp(body.email)
    return Response(status_code=202)


@router.post("/auth/verify")
async def verify_otp(body: OtpVerification, service: Service) -> BrowserSession:
    caller = await service.verify_otp(body.email, body.code)
    try:
        # The existing initializer is safe for both new and returning patients.
        # SQL rechecks the live session and only inserts a new, fixed-role patient.
        account = await service.account(caller, initialize=True)
    except ServiceError:
        with suppress(ServiceError):
            await service.logout(caller)
        raise
    return BrowserSession(access_token=caller.bearer, expires_at=caller.claims.exp, account=account)


@router.post("/auth/logout", status_code=204)
async def logout(request: Request, service: Service, caller: Verified) -> Response:
    family = getattr(request.app.state, "family", None)
    if family:
        with suppress(ServiceError):
            await family.logout(caller)
    memory = getattr(request.app.state, "clinical_memory", None)
    if memory:
        memory.forget(memory.key(caller))
    request.app.state.chat.forget(caller)
    care = getattr(request.app.state, "care", None)
    if care:
        await care.invalidate_document((caller.claims.sub, caller.claims.session_id), None)
    await service.logout(caller)
    return Response(status_code=204)


@router.post("/auth/session")
async def staff_session(service: Service, caller: Verified) -> BrowserSession:
    """Attach an existing MFA staff session; does not issue tokens or bypass MFA."""
    current = await service.account(caller)
    if current.role not in {"doctor", "admin"} or current.assurance_level != "aal2":
        raise ServiceError(Failure.DENIED)
    return BrowserSession(access_token=caller.bearer, expires_at=caller.claims.exp, account=current)


@router.get("/account")
async def account(service: Service, caller: Verified) -> Account:
    return await service.account(caller)


@router.get("/patient/profile")
async def patient_profile(service: Service, caller: Patient) -> PatientProfile | None:
    return await service.rpc("get_patient_profile", caller, PatientProfile | None)


@router.put("/patient/profile")
async def save_profile(body: ProfileInput, service: Service, caller: Patient) -> PatientProfile:
    return await service.rpc(
        "save_patient_profile",
        caller,
        PatientProfile,
        {
            "p_name": body.display_name,
            "p_birth_date": body.date_of_birth.isoformat(),
            "p_language": body.preferred_language,
        },
    )


class HistoryQuery(Input):
    before: int | None = Query(default=None, gt=0, le=MAX_BIGINT)
    limit: int = Query(default=25, ge=1, le=100)


@router.get("/patient/consent/{scope}")
async def consent_state(scope: ConsentScope, service: Service, caller: Patient) -> ConsentState:
    return await service.rpc("get_consent_state", caller, ConsentState, {"p_scope": scope})


@router.get("/patient/consent/{scope}/history")
async def consent_history(
    scope: ConsentScope,
    page: Annotated[HistoryQuery, Query()],
    service: Service,
    caller: Patient,
) -> ConsentHistory:
    return await service.rpc(
        "list_consent_history",
        caller,
        ConsentHistory,
        {
            "p_scope": scope,
            "p_before": page.before,
            "p_limit": page.limit,
        },
    )


@router.post("/patient/consent/{scope}/{action}")
async def change_consent(
    scope: ConsentScope,
    action: ConsentAction,
    body: ConsentChange,
    service: Service,
    caller: Patient,
) -> ConsentResult:
    return await service.rpc(
        "grant_consent" if action == "grant" else "revoke_consent",
        caller,
        ConsentResult,
        {
            "p_scope": scope,
            "p_notice_version": body.notice_version,
            "p_operation_id": str(body.operation_id),
            "p_expected_revision": int(body.expected_revision),
        },
    )
