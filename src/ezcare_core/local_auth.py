"""Local GoTrue/PostgREST composition and bounded HttpOnly browser sessions.

No privileged key, refresh token or bearer is persisted by the browser-session
bridge. Real OTP/TOTP verification remains in Supabase Auth. Role provisioning
remains the reviewed owner-operated path; choosing Doctor never assigns a role.
"""

import json
import secrets
import time
from contextlib import asynccontextmanager

from fastapi import APIRouter, Request, Response
from pydantic import Field

from .api.dependencies import _read
from .api.errors import Failure, ServiceError
from .api.schemas import Input, OtpVerification
from .knowledge.answers.authorization import ApplicationAuthorization, Denied
from .supabase import Supabase, client_for_supabase

router = APIRouter(prefix="/api/v1/auth/local", tags=["local-auth"])
COOKIE = "ezcare_local_session"
ORIGINS = {"http://127.0.0.1:5173", "http://localhost:5173"}


class LocalSupabase(Supabase):
    async def _request(self, method, path, *, body=None, caller=None, rpc=False):
        if path.startswith("/auth/v1/"):
            origin, relative = "http://127.0.0.1:55325", path.removeprefix("/auth/v1")
        elif path.startswith("/rest/v1/"):
            origin, relative = "http://127.0.0.1:55326", path.removeprefix("/rest/v1")
        else:
            raise ServiceError(Failure.DENIED)
        # The same bounded/no-redirect/no-cookie HTTP transport and verified
        # publishable caller contract, with separate local service listeners.
        import asyncio

        import httpx2

        headers = {"apikey": self.publishable_key, "Accept": "application/json"}
        if caller:
            headers["Authorization"] = f"Bearer {caller.bearer}"
        if rpc:
            headers["Content-Profile"] = "app_api"
        try:
            async with asyncio.timeout(18):
                return await self.client.request(
                    method, origin + relative, headers=headers, json=body
                )
        except (TimeoutError, httpx2.RequestError):
            raise ServiceError(Failure.UNAVAILABLE) from None


class SourceOwnerAuthorization(ApplicationAuthorization):
    """Own temporary transcription only; no patient medical-answer permission."""

    async def snapshot(self, caller, profile=None, *, staff_only=True):
        from dataclasses import replace
        from uuid import UUID

        value = await super().snapshot(caller, None, staff_only=False)
        if value.role == "doctor":
            return value
        if value.role != "patient" or not getattr(self.supabase, "family", None):
            raise Denied
        selected, owned = await self.supabase.family.selection(caller, consent=True)
        if not owned["owned"]:
            raise Denied
        return replace(
            value,
            profile=UUID(selected["profile_id"]),
            consent_revision=owned["revision"],
            consent_event=selected["revision"],
        )


def state(request):
    value = getattr(request.app.state, "local_auth", None)
    if value is None:
        raise ServiceError(Failure.UNAVAILABLE)
    return value


def origin(request):
    if request.headers.get("origin") not in ORIGINS:
        raise ServiceError(Failure.DENIED)


class BrowserAuth:
    def __init__(self, service, app):
        self.service, self.app, self.sessions = service, app, {}

    def issue(self, response, caller):
        now = time.time()
        self.sessions = {k: v for k, v in self.sessions.items() if v.claims.exp > now}
        if len(self.sessions) >= 64:
            raise ServiceError(Failure.UNAVAILABLE)
        key = secrets.token_urlsafe(32)
        self.sessions[key] = caller
        response.set_cookie(
            COOKIE,
            key,
            httponly=True,
            secure=False,
            samesite="strict",
            path="/api/v1/auth/local",
        )

    async def caller(self, request):
        origin(request)
        key = request.cookies.get(COOKIE, "")
        stored = self.sessions.get(key)
        if stored is None:
            raise ServiceError(Failure.UNAUTHENTICATED)
        return await self.service.verify_token(stored.bearer)

    async def view(self, caller):
        from .local_environment import environment

        account = await self.service.account(caller, initialize=True)
        result = {
            "access_token": caller.bearer,
            "expires_at": caller.claims.exp,
            "account": account,
            "product_preview": environment().name != "development",
            "operational_admin_enabled": account.role == "admin",
            "retained_sources_enabled": environment().name == "development"
            and account.role in {"patient", "doctor"},
        }
        family = getattr(self.app.state, "family", None)
        if family:
            current = await family.register(caller)
            result.update(
                family_enabled=True,
                family_context=(current.get("active") or {}).get("context"),
                care_enabled=account.role in {"patient", "doctor", "admin"},
                appointments_enabled=account.role == "patient",
                monitoring_enabled=account.role in {"patient", "doctor"},
            )
        return result


@router.get("/options")
async def options(request: Request):
    from .local_environment import environment

    state(request)
    return {
        "mode": "local_supabase",
        "inbox": f"http://127.0.0.1:{environment().inbox_port}",
        "recovery": "email_otp",
        "privileged_recovery": "operator_only",
        "live_inference": bool(state(request).app.state.chat._supervisor.live),
    }


class Login(OtpVerification):
    purpose: str = Field(default="patient", pattern=r"^(patient|doctor|admin|caregiver)$")


@router.post("/verify")
async def verify(request: Request, response: Response):
    origin(request)
    body = await _read(request, Login)
    auth = state(request)
    caller = await auth.service.verify_otp(body.email, body.code)
    if body.purpose == "caregiver":
        from .api.schemas import Account

        await auth.service.rpc("initialize_caregiver_account", caller, Account)
    auth.issue(response, caller)
    if body.purpose in {"doctor", "admin"}:
        raw = await auth.service._request("GET", "/auth/v1/user", caller=caller)
        if raw.status_code != 200:
            raise ServiceError(Failure.UNAUTHENTICATED)
        factors = auth.service._json(raw).get("factors", [])
        return {
            "mfa_required": True,
            "factors": [
                {"id": f["id"], "status": f["status"]}
                for f in factors
                if f.get("factor_type") == "totp"
            ],
            "role_provisioning": "owner_operator_required",
        }
    return {"session": await auth.view(caller)}


@router.get("/session")
async def session(request: Request):
    auth = state(request)
    return await auth.view(await auth.caller(request))


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    origin(request)
    auth = state(request)
    stored = auth.sessions.pop(request.cookies.get(COOKIE, ""), None)
    response.delete_cookie(COOKIE, path="/api/v1/auth/local")
    if stored:
        from .api.v1 import logout as end_session

        await end_session(request, auth.service, stored)
    response.status_code = 204


@router.post("/enroll")
async def enroll(request: Request):
    auth = state(request)
    caller = await auth.caller(request)
    r = await auth.service._request(
        "POST",
        "/auth/v1/factors",
        caller=caller,
        body={"factor_type": "totp", "friendly_name": "EzCare local fictional staff"},
    )
    if r.status_code != 200:
        raise ServiceError(Failure.DENIED)
    value = auth.service._json(r)
    return {
        "factor_id": value["id"],
        "secret": value["totp"]["secret"],
        "uri": value["totp"]["uri"],
    }


class Mfa(Input):
    factor_id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/mfa")
async def mfa(request: Request, response: Response):
    auth = state(request)
    caller = await auth.caller(request)
    body = await _read(request, Mfa)
    r = await auth.service._request(
        "POST", f"/auth/v1/factors/{body.factor_id}/challenge", caller=caller, body={}
    )
    if r.status_code != 200:
        raise ServiceError(Failure.DENIED)
    challenge = auth.service._json(r)
    r = await auth.service._request(
        "POST",
        f"/auth/v1/factors/{body.factor_id}/verify",
        caller=caller,
        body={"challenge_id": challenge["id"], "code": body.code},
    )
    if r.status_code != 200:
        raise ServiceError(Failure.INVALID_CODE)
    verified = await auth.service.verify_token(auth.service._json(r)["access_token"])
    if verified.claims.aal != "aal2":
        raise ServiceError(Failure.DENIED)
    auth.sessions.pop(request.cookies.get(COOKIE, ""), None)
    auth.issue(response, verified)
    try:
        view = await auth.view(verified)
        if view["account"].role not in {"doctor", "admin"}:
            return {
                "mfa_verified": True,
                "provisioning_required": True,
                "operator_proof": verified.bearer,
                "subject": verified.claims.sub,
            }
        return {"session": view, "mfa_verified": True}
    except ServiceError as e:
        if e.failure != Failure.DENIED:
            raise
        return {
            "mfa_verified": True,
            "provisioning_required": True,
            "operator_proof": verified.bearer,
            "subject": verified.claims.sub,
        }


def application(runtime=None, *, intelligence=None):
    """Same application, genuine local Auth; live inference requires its new permit."""
    from .appointments.store import PostgresAppointmentStore
    from .care.store import PostgresCareStore
    from .clinical_memory.postgres import PostgresMemoryStore
    from .conversations import PostgresConversations
    from .documents.fixtures import demo_documents
    from .family.store import PostgresFamilyStore
    from .hybrid_intake import HybridIntakeAgent
    from .local_environment import environment
    from .monitoring.store import PostgresMonitoringStore
    from .private_chat_demo import MockGroq, demo_app

    profile = environment()
    cfg = json.loads((profile.home / "credentials.json").read_text(encoding="utf-8"))
    from .local_transport import DockerLocalTransport

    client = client_for_supabase(DockerLocalTransport())
    service = LocalSupabase(client, "http://127.0.0.1:55325", cfg["publishable"])

    def documents(service):
        result = demo_documents(service, MockGroq())
        result.authorization = SourceOwnerAuthorization(service)
        if runtime is not None:
            from .phase_c.application import evidence

            evidence(result.education, runtime)
            evidence(result.medication.education, runtime)
        return result

    options = dict(
        memory_store=PostgresMemoryStore(),
        care_store=PostgresCareStore(),
        appointment_store=PostgresAppointmentStore(),
        monitoring_store=PostgresMonitoringStore(),
        family_store=PostgresFamilyStore(),
        conversation_store=PostgresConversations(),
        browser_auth=True,
    )
    overrides = {
        "document_factory": documents,
        "intake_factory": lambda service: HybridIntakeAgent(None),
    }
    overrides.update(intelligence or {})
    if profile.name != "development":
        if runtime is not None or intelligence:
            raise ValueError("The clean application requires its default offline workflow")
        from .appointments.service import Appointments
        from .care.service import Care
        from .clinical_memory.service import ClinicalMemory
        from .family.service import Family
        from .main import create_app
        from .monitoring.service import Monitoring

        app = create_app(
            supabase_service=service,
            browser_auth=True,
            conversation_store=options["conversation_store"],
            memory_factory=lambda service: ClinicalMemory(service, options["memory_store"]),
            care_factory=lambda service, chat: Care(service, chat, options["care_store"]),
            appointment_factory=lambda service, chat: Appointments(
                service, chat, options["appointment_store"]
            ),
            monitoring_factory=lambda care, appointments: Monitoring(
                care, appointments, options["monitoring_store"]
            ),
            family_factory=lambda service, chat, monitoring: Family(
                service, chat, monitoring, options["family_store"]
            ),
        )
    elif runtime is None:
        app = demo_app(service, intelligence=overrides, **options)
    else:
        from .phase_c.application import application as with_live
        from .phase_e_live import PhaseERuntime
        from .phase_f.permit import IntelligenceRuntime as PhaseFRuntime

        if not isinstance(runtime, (PhaseERuntime, PhaseFRuntime)):
            raise ValueError("A separately authorized Phase E runtime is required.")
        app = with_live(runtime, service, overrides=overrides, **options)
    previous = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        async with client:
            async with previous(app):
                app.state.local_auth = BrowserAuth(service, app)
                app.state.chat.synthetic_patient_intake = profile.name == "development"
                app.state.chat.synthetic_patient_documents = profile.name == "development"
                app.state.chat.restrict_admin_clinical = True
                app.state.clinical_memory.patient_family = app.state.family
                if profile.name != "development":
                    yield
                    return
                from .care.sources import RetainedSources

                retained = RetainedSources(app.state.care)
                app.state.care.retained_sources = retained
                if app.state.chat.drafts is not None:
                    app.state.chat.drafts.retained_sources = retained
                app.state.chat.on_retained_intake_change = retained.intake_changed
                retained.start()
                try:
                    yield
                finally:
                    await retained.close()

    app.router.lifespan_context = lifespan
    return app


def application_from_environment():
    import os

    mode = os.getenv("EZCARE_PHASE_E_MODE", "offline")
    phase_f_authorization = os.getenv("EZCARE_PHASE_F_AUTHORIZATION")
    if phase_f_authorization:
        from .phase_f.application import application as phase_f_application
        from .phase_f.permit import IntelligenceRuntime, Permit

        if mode not in {"offline", "live"}:
            raise ValueError("Unknown Phase F inference mode")
        permit = Permit(phase_f_authorization)
        runtime = (
            IntelligenceRuntime(
                permit=permit,
                authorization=phase_f_authorization,
                free_tier_confirmed=os.getenv("EZCARE_PHASE_E_FREE_ONLY") == "1",
                share_sources=True,
            )
            if mode == "live"
            else None
        )
        return phase_f_application(permit, runtime)
    if mode == "offline":
        return application()
    if mode != "live":
        raise ValueError("Unknown Phase E inference mode")
    from .phase_e_live import PhaseERuntime

    return application(
        PhaseERuntime(
            authorization=os.getenv("EZCARE_PHASE_E_AUTHORIZATION"),
            free_tier_confirmed=os.getenv("EZCARE_PHASE_E_FREE_ONLY") == "1",
        )
    )
