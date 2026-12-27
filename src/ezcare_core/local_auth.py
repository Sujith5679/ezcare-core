"""Local GoTrue/PostgREST composition and bounded HttpOnly browser sessions.

No privileged key, refresh token or bearer is persisted by the browser-session
bridge. Supabase Auth handles credentials and TOTP. Role provisioning
remains the reviewed owner-operated path; choosing Doctor never assigns a role.
"""

import asyncio
import json
import secrets
import time
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import Field, SecretStr, field_validator

from .api.dependencies import _read
from .api.errors import Failure, ServiceError
from .api.schemas import Input, is_synthetic_email
from .config import DEFAULT_CORS_ORIGINS
from .demo_authenticator import EMAIL as DEMO_DOCTOR_EMAIL
from .demo_authenticator import DemoAuthenticator, totp
from .knowledge.answers.authorization import ApplicationAuthorization, Denied
from .local_environment import environment, local_auth_method
from .product_email import is_application_email, product_email
from .supabase import Claims, Supabase, client_for_supabase

router = APIRouter(prefix="/api/v1/auth/local", tags=["local-auth"])
COOKIE = "ezcare_local_session"
TEST_ORIGIN = "http://127.0.0.1:5174"


class ApplicationClaims(Claims):
    accepts_email = staticmethod(is_application_email)


class PasswordClaims(ApplicationClaims):
    primary_method = "password"


class TestPasswordClaims(Claims):
    primary_method = "password"


class LocalSupabase(Supabase):
    def __init__(self, *args):
        super().__init__(*args)
        self.profile = environment().name
        self.auth_method = local_auth_method(self.profile)
        self.email_enabled = self.profile == "test" and self.auth_method == "otp"
        if self.auth_method == "password":
            self.claims_type = PasswordClaims if self.profile == "clean" else TestPasswordClaims
        elif self.profile == "clean":
            self.claims_type = ApplicationClaims
            self.email_enabled = product_email().enabled

    async def request_otp(self, email, *, create_user=True, registration=None):
        if self.auth_method != "otp":
            raise ServiceError(Failure.DENIED)
        accepts = is_application_email if self.profile == "clean" else is_synthetic_email
        if not accepts(email):
            raise ServiceError(Failure.INVALID)
        if not self.email_enabled:
            raise ServiceError(Failure.UNAVAILABLE)
        await super().request_otp(email, create_user=create_user, registration=registration)

    async def verify_otp(self, email, code):
        if self.auth_method != "otp":
            raise ServiceError(Failure.DENIED)
        return await super().verify_otp(email, code)

    async def sign_in_password(self, email, password, *, register_as=None):
        if register_as:
            settings = await self._request("GET", "/auth/v1/settings")
            configuration = self._json(settings) if settings.status_code == 200 else None
            if (
                not isinstance(configuration, dict)
                or configuration.get("mailer_autoconfirm") is not True
                or configuration.get("disable_signup") is not False
            ):
                raise ServiceError(Failure.UNAVAILABLE)
            signup = await self._request(
                "POST",
                "/auth/v1/signup",
                body={
                    "email": email,
                    "password": password,
                    "data": {"ezcare_registration": register_as, "ezcare_password_signup": "v1"},
                },
            )
            if signup.status_code == 429:
                raise ServiceError(Failure.RATE_LIMIT)
            if signup.status_code in {400, 403, 422}:
                raise ServiceError(Failure.INVALID)
            if signup.status_code != 200:
                raise ServiceError(Failure.UNAVAILABLE)
        # Establish access by checking the submitted password. The signup
        # response alone is never authority to open an account.
        result = await self._request(
            "POST",
            "/auth/v1/token?grant_type=password",
            body={"email": email, "password": password},
        )
        if result.status_code == 429:
            raise ServiceError(Failure.RATE_LIMIT)
        if result.status_code in {400, 401, 403, 422}:
            raise ServiceError(Failure.UNAUTHENTICATED)
        if result.status_code != 200:
            raise ServiceError(Failure.UNAVAILABLE)
        payload = self._json(result)
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str):
            raise ServiceError(Failure.UNAVAILABLE)
        caller = await self.verify_token(token)
        if caller.claims.aal != "aal1" or caller.claims.email.lower() != email:
            raise ServiceError(Failure.UNAUTHENTICATED)
        return caller

    async def _request(self, method, path, *, body=None, caller=None, rpc=False):
        if path.startswith("/auth/v1/"):
            origin, relative = "http://127.0.0.1:55325", path.removeprefix("/auth/v1")
        elif path.startswith("/rest/v1/"):
            origin, relative = "http://127.0.0.1:55326", path.removeprefix("/rest/v1")
        else:
            raise ServiceError(Failure.DENIED)
        # The same bounded/no-redirect/no-cookie HTTP transport and verified
        # publishable caller contract, with separate local service listeners.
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
    allowed = DEFAULT_CORS_ORIGINS
    if state(request).service.profile == "test":
        allowed += (TEST_ORIGIN,)
    if request.headers.get("origin") not in allowed:
        raise ServiceError(Failure.DENIED)


class BrowserAuth:
    def __init__(self, service, app):
        self.service, self.app, self.sessions = service, app, {}
        self.cookie = "ezcare_test_session" if service.profile == "test" else COOKIE
        self.demo_authenticator = DemoAuthenticator.from_environment(
            service.profile, service.auth_method, environment().home
        )

    def issue(self, request, response, caller, *, ready):
        now = time.time()
        self.sessions = {k: v for k, v in self.sessions.items() if v[0].claims.exp > now}
        self.sessions.pop(request.cookies.get(self.cookie, ""), None)
        if len(self.sessions) >= 64:
            raise ServiceError(Failure.UNAVAILABLE)
        key = secrets.token_urlsafe(32)
        self.sessions[key] = caller, ready
        response.set_cookie(
            self.cookie,
            key,
            httponly=True,
            secure=False,
            samesite="strict",
            path="/api/v1/auth/local",
            max_age=max(0, int(caller.claims.exp - now)),
        )

    async def caller(self, request, *, ready):
        origin(request)
        key = request.cookies.get(self.cookie, "")
        stored = self.sessions.get(key)
        if stored is None or stored[1] != ready:
            raise ServiceError(Failure.UNAUTHENTICATED)
        return await self.service.verify_token(stored[0].bearer)

    async def view(self, caller, *, initialize=False):
        account = await self.service.account(caller, initialize=initialize)
        test_workflows = self.service.profile == "test" and self.service.auth_method == "password"
        product = self.service.profile == "clean" or test_workflows
        result = {
            "access_token": caller.bearer,
            "expires_at": caller.claims.exp,
            "account": account,
            "product_mode": product,
            "test_workflows": test_workflows,
            "password_auth": self.service.auth_method == "password",
            "product_preview": self.service.profile == "test" and not test_workflows,
            "education_enabled": self.app.state.chat.education_enabled,
            "operational_admin_enabled": account.role == "admin",
            "retained_sources_enabled": (self.service.profile == "development" or test_workflows)
            and account.role in {"patient", "doctor"},
        }
        family = getattr(self.app.state, "family", None)
        if family:
            current = await family.register(caller)
            active = current.get("active") or {}
            consent = next(
                (
                    p["consented"]
                    for p in current["profiles"]
                    if p["id"] == active.get("profile_id")
                ),
                False,
            )
            result.update(
                family_enabled=True,
                family_context=active.get("context"),
                family_revision=active.get("revision"),
                family_storage_allowed=consent,
                care_enabled=self.app.state.care is not None
                and account.role in {"patient", "doctor", "admin"},
                appointments_enabled=self.app.state.appointments is not None
                and account.role == "patient",
                monitoring_enabled=self.app.state.monitoring is not None
                and account.role in {"patient", "doctor"},
            )
        return result


@router.get("/options")
async def options(request: Request):
    auth = state(request)
    return {
        "mode": "local_supabase",
        "method": auth.service.auth_method,
        "email_available": auth.service.email_enabled,
        "test_email": auth.service.profile == "test",
        "test_doctor_code_assistance": auth.demo_authenticator is not None,
        "recovery": "email_otp" if auth.service.email_enabled else "unavailable",
        "privileged_recovery": "operator_only",
        "live_inference": bool(state(request).app.state.chat._supervisor.live),
    }


class EmailInput(Input):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value):
        return value.strip().lower()


class CodeRequest(EmailInput):
    intent: Literal["register", "sign_in", "recover"]
    purpose: Literal["patient", "doctor", "admin"] = "patient"


@router.post("/code", status_code=202)
async def code(request: Request):
    origin(request)
    body = await _read(request, CodeRequest)
    registering = body.intent == "register"
    if registering and body.purpose == "admin":
        raise ServiceError(Failure.DENIED)
    await state(request).service.request_otp(
        body.email, create_user=registering, registration=body.purpose if registering else None
    )
    return Response(status_code=202)


class Login(EmailInput):
    code: str = Field(pattern=r"^[0-9]{6}$")
    purpose: Literal["patient", "doctor", "admin", "caregiver"] = "patient"


@router.post("/verify")
async def verify(request: Request, response: Response):
    origin(request)
    body = await _read(request, Login)
    auth = state(request)
    if auth.service.auth_method != "otp":
        raise ServiceError(Failure.DENIED)
    if not auth.service.claims_type.accepts_email(body.email):
        raise ServiceError(Failure.INVALID)
    if body.purpose == "caregiver" and auth.service.profile == "clean":
        raise ServiceError(Failure.DENIED)
    caller = await auth.service.verify_otp(body.email, body.code)
    if body.purpose == "caregiver":
        from .api.schemas import Account

        await auth.service.rpc("initialize_caregiver_account", caller, Account)
    return await finish_primary(auth, request, response, caller, body.purpose)


async def finish_primary(auth, request, response, caller, purpose):
    if (
        auth.service.auth_method == "password"
        or auth.service.profile == "clean"
        or purpose in {"doctor", "admin"}
    ):
        raw = await auth.service._request("GET", "/auth/v1/user", caller=caller)
        if raw.status_code != 200:
            raise ServiceError(Failure.UNAUTHENTICATED)
        user = auth.service._json(raw)
    else:
        user = {}
    if (
        purpose in {"doctor", "admin"}
        or (user.get("user_metadata") or {}).get("ezcare_registration") == "doctor"
    ):
        factors = user.get("factors") or []
        fixture = auth.demo_authenticator
        if (
            fixture
            and purpose != "admin"
            and request.client
            and request.client.host == "127.0.0.1"
            and request.headers.get("origin") == TEST_ORIGIN
            and caller.claims.email == DEMO_DOCTOR_EMAIL
            and caller.claims.sub == fixture.account == user.get("id")
            and any(
                f.get("id") == fixture.factor
                and f.get("factor_type") == "totp"
                and f.get("status") == "verified"
                for f in factors
            )
        ):
            try:
                verified = await verify_factor(
                    auth.service, caller, fixture.factor, totp(fixture.secret)
                )
            except ServiceError as failure:
                if failure.failure != Failure.INVALID_CODE:
                    raise
                # A previous login may have consumed this code. Wait for a
                # fresh authenticator interval for the one permitted retry.
                await asyncio.sleep(31 - time.time() % 30)
                verified = await verify_factor(
                    auth.service, caller, fixture.factor, totp(fixture.secret)
                )
            view = await auth.view(verified)
            if view["account"].role != "doctor":
                raise ServiceError(Failure.DENIED)
            auth.issue(request, response, verified, ready=True)
            return {"session": view}
        auth.issue(request, response, caller, ready=False)
        return {
            "mfa_required": True,
            "factors": [
                {"id": f["id"], "status": f["status"]}
                for f in factors
                if f.get("factor_type") == "totp"
            ],
            "role_provisioning": "owner_operator_required",
        }
    view = await auth.view(caller, initialize=True)
    auth.issue(request, response, caller, ready=True)
    return {"session": view}


class PasswordLogin(EmailInput):
    password: SecretStr = Field(min_length=1, max_length=72)
    purpose: Literal["patient", "doctor", "admin"] = "patient"


class PasswordRegistration(PasswordLogin):
    purpose: Literal["patient", "doctor"]


def password_value(secret: SecretStr, *, new=False):
    value = secret.get_secret_value()
    try:
        byte_length = len(value.encode("utf-8"))
    except UnicodeEncodeError:
        raise ServiceError(Failure.INVALID) from None
    if "\0" in value or byte_length > 72 or (new and len(value) < 12):
        raise ServiceError(Failure.INVALID)
    return value


async def password_entry(request, response, *, register):
    origin(request)
    auth = state(request)
    if auth.service.auth_method != "password":
        raise ServiceError(Failure.DENIED)
    body = await _read(request, PasswordRegistration if register else PasswordLogin)
    if not auth.service.claims_type.accepts_email(body.email):
        raise ServiceError(Failure.INVALID)
    caller = await auth.service.sign_in_password(
        body.email,
        password_value(body.password, new=register),
        register_as=body.purpose if register else None,
    )
    return await finish_primary(auth, request, response, caller, body.purpose)


@router.post("/register")
async def register_password(request: Request, response: Response):
    return await password_entry(request, response, register=True)


@router.post("/login")
async def login_password(request: Request, response: Response):
    return await password_entry(request, response, register=False)


class PasswordChange(Input):
    current_password: SecretStr = Field(min_length=1, max_length=72)
    new_password: SecretStr = Field(min_length=12, max_length=72)


@router.put("/password", status_code=204)
async def change_password(request: Request):
    auth = state(request)
    if auth.service.auth_method != "password":
        raise ServiceError(Failure.DENIED)
    caller = await auth.caller(request, ready=True)
    await auth.service.account(caller)
    body = await _read(request, PasswordChange)
    current = password_value(body.current_password)
    new = password_value(body.new_password, new=True)
    if current == new:
        raise ServiceError(Failure.INVALID)
    result = await auth.service._request(
        "PUT",
        "/auth/v1/user",
        caller=caller,
        body={"current_password": current, "password": new},
    )
    if result.status_code in {400, 401, 403, 422}:
        raise ServiceError(Failure.INVALID)
    if result.status_code == 429:
        raise ServiceError(Failure.RATE_LIMIT)
    if result.status_code != 200:
        raise ServiceError(Failure.UNAVAILABLE)
    return Response(status_code=204)


@router.get("/session")
async def session(request: Request):
    auth = state(request)
    return await auth.view(await auth.caller(request, ready=True))


@router.post("/logout", status_code=204)
async def logout(request: Request, response: Response):
    origin(request)
    auth = state(request)
    stored = auth.sessions.pop(request.cookies.get(auth.cookie, ""), None)
    response.delete_cookie(auth.cookie, path="/api/v1/auth/local")
    if stored:
        from .api.v1 import logout as end_session

        if stored[1]:
            await end_session(request, auth.service, stored[0])
        else:
            await auth.service.logout(stored[0])
    response.status_code = 204


@router.post("/enroll")
async def enroll(request: Request):
    auth = state(request)
    caller = await auth.caller(request, ready=False)
    current = await auth.service._request("GET", "/auth/v1/user", caller=caller)
    if current.status_code != 200 or any(
        f.get("status") == "verified" for f in (auth.service._json(current).get("factors") or [])
    ):
        raise ServiceError(Failure.DENIED)
    r = await auth.service._request(
        "POST",
        "/auth/v1/factors",
        caller=caller,
        body={"factor_type": "totp", "friendly_name": "EzCare authenticator"},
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


async def verify_factor(service, caller, factor_id, code):
    r = await service._request(
        "POST", f"/auth/v1/factors/{factor_id}/challenge", caller=caller, body={}
    )
    if r.status_code == 429:
        raise ServiceError(Failure.RATE_LIMIT)
    if r.status_code != 200:
        raise ServiceError(Failure.DENIED)
    challenge = service._json(r)
    r = await service._request(
        "POST",
        f"/auth/v1/factors/{factor_id}/verify",
        caller=caller,
        body={"challenge_id": challenge["id"], "code": code},
    )
    if r.status_code == 429:
        raise ServiceError(Failure.RATE_LIMIT)
    if r.status_code != 200:
        raise ServiceError(Failure.INVALID_CODE)
    verified = await service.verify_token(service._json(r)["access_token"])
    if verified.claims.aal != "aal2" or (verified.claims.sub, verified.claims.session_id) != (
        caller.claims.sub,
        caller.claims.session_id,
    ):
        raise ServiceError(Failure.DENIED)
    return verified


@router.post("/mfa")
async def mfa(request: Request, response: Response):
    auth = state(request)
    caller = await auth.caller(request, ready=False)
    body = await _read(request, Mfa)
    verified = await verify_factor(auth.service, caller, body.factor_id, body.code)
    auth.sessions.pop(request.cookies.get(auth.cookie, ""), None)
    try:
        view = await auth.view(verified)
    except ServiceError as e:
        if e.failure != Failure.DENIED:
            raise
        if auth.service.profile == "clean":
            current = await auth.service._request("GET", "/auth/v1/user", caller=verified)
            if (
                current.status_code != 200
                or (auth.service._json(current).get("user_metadata") or {}).get(
                    "ezcare_registration"
                )
                != "doctor"
            ):
                raise ServiceError(Failure.DENIED) from None
            credential = await auth.service.rpc(
                "doctor_credential_self", verified, dict, {"p_input": None}
            )
            auth.issue(request, response, verified, ready=False)
            return {
                "mfa_verified": True,
                "provisioning_required": True,
                "credential_application": credential,
                "operator_proof": verified.bearer,
                "subject": verified.claims.sub,
            }
        return {
            "mfa_verified": True,
            "provisioning_required": True,
            "operator_proof": verified.bearer,
            "subject": verified.claims.sub,
        }
    if view["account"].role not in {"doctor", "admin"}:
        raise ServiceError(Failure.DENIED)
    auth.issue(request, response, verified, ready=True)
    return {"session": view, "mfa_verified": True}


def application(runtime=None, *, intelligence=None):
    """Same application, genuine local Auth; live inference requires its new permit."""
    from .appointments.store import PostgresAppointmentStore
    from .care.store import PostgresCareStore
    from .clinical_memory.postgres import PostgresMemoryStore
    from .conversations import PostgresConversations
    from .documents.fixtures import demo_documents
    from .family.store import PostgresFamilyStore
    from .hybrid_intake import HybridIntakeAgent
    from .monitoring.store import PostgresMonitoringStore
    from .private_chat_demo import MockGroq, demo_app

    profile = environment()
    try:
        cfg = json.loads((profile.home / "credentials.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RuntimeError(
            f"Initialize the {profile.name} database with prepare_application.py."
        ) from None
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

    product = profile.name == "clean"
    options = dict(
        family_store=PostgresFamilyStore(defer_validation=product),
        conversation_store=PostgresConversations(defer_validation=product),
        browser_auth=True,
    )
    if not product:
        options.update(
            memory_store=PostgresMemoryStore(),
            care_store=PostgresCareStore(),
            appointment_store=PostgresAppointmentStore(),
            monitoring_store=PostgresMonitoringStore(),
        )
    overrides = {
        "document_factory": documents,
        "intake_factory": lambda service: HybridIntakeAgent(None),
    }
    overrides.update(intelligence or {})
    test_walkthrough = profile.name == "test" and service.auth_method == "password"
    if test_walkthrough:
        from .medications.fixtures import demo_medication_agent

        overrides["medication_factory"] = lambda service: demo_medication_agent(
            service, MockGroq(), authorization=SourceOwnerAuthorization(service)
        )
    configured_runtime = None
    if profile.name != "development":
        if runtime is not None or intelligence:
            raise ValueError("Historical execution requires its dedicated development environment")
        from .appointments.service import Appointments
        from .care.service import Care
        from .clinical_memory.service import ClinicalMemory
        from .config import Settings
        from .discovery.local_directory import lookup as official_directory
        from .discovery.local_map import LocalMap
        from .discovery.product import saved_listings
        from .discovery.service import DiscoveryAgent
        from .drafts.fixtures import demo_draft_agent
        from .family.service import Family
        from .knowledge.integrated_reference import expand_integrated
        from .knowledge.product_reference import configured
        from .knowledge.registry import KnowledgeError
        from .knowledge.workspace_reference import expand_factory
        from .main import create_app
        from .monitoring.service import Monitoring
        from .triage import TriageAgent

        fixtures = profile.name == "test"
        knowledge, configured_runtime = (
            configured() if product or test_walkthrough else (None, None)
        )
        if product or test_walkthrough:
            try:
                knowledge = expand_integrated(expand_factory(knowledge), configured_runtime)
            except (KnowledgeError, OSError, ValueError, KeyError):
                # A changed reference snapshot must not disable core sign-in or the existing index.
                pass
        try:
            local_map = LocalMap.from_env()
        except (OSError, ValueError, TypeError, AttributeError):
            local_map = None
        app = create_app(
            Settings(
                cors_origins=DEFAULT_CORS_ORIGINS + (TEST_ORIGIN,)
                if fixtures
                else DEFAULT_CORS_ORIGINS
            ),
            supabase_service=service,
            browser_auth=True,
            clinical_fixtures=fixtures,
            product_presentation=product or test_walkthrough,
            conversation_store=options["conversation_store"],
            knowledge_factory=knowledge,
            medication_factory=overrides.get("medication_factory"),
            document_factory=documents if test_walkthrough else None,
            intake_factory=overrides["intake_factory"] if test_walkthrough else None,
            triage_factory=(lambda _: TriageAgent()) if test_walkthrough else None,
            draft_factory=demo_draft_agent if test_walkthrough else None,
            discovery_factory=lambda _: DiscoveryAgent(
                synthetic_allowed=fixtures,
                snapshots=saved_listings,
                directory=official_directory,
                local_map=local_map,
            ),
            memory_factory=(lambda service: ClinicalMemory(service, options["memory_store"]))
            if fixtures
            else None,
            care_factory=(lambda service, chat: Care(service, chat, options["care_store"]))
            if fixtures
            else None,
            appointment_factory=(
                lambda service, chat: Appointments(service, chat, options["appointment_store"])
            )
            if fixtures
            else None,
            monitoring_factory=(
                lambda care, appointments: Monitoring(
                    care, appointments, options["monitoring_store"]
                )
            )
            if fixtures
            else None,
            family_factory=lambda service, chat, monitoring: Family(
                service, chat, monitoring, options["family_store"]
            ),
        )
        if product:
            from .api.credentials import router as credential_router
            from .api.scheduling import router as scheduling_router

            app.include_router(credential_router)
            app.include_router(scheduling_router)
    elif runtime is None:
        app = demo_app(
            service,
            intelligence=overrides,
            cors_origins=DEFAULT_CORS_ORIGINS,
            **options,
        )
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
                app.state.chat.synthetic_patient_intake = (
                    profile.name == "development" or test_walkthrough
                )
                app.state.chat.synthetic_patient_documents = (
                    profile.name == "development" or test_walkthrough
                )
                app.state.chat._supervisor.test_patient_medication = test_walkthrough
                app.state.chat.restrict_admin_clinical = True
                if app.state.clinical_memory:
                    app.state.clinical_memory.patient_family = app.state.family
                if profile.name != "development" and not test_walkthrough:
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

    @asynccontextmanager
    async def managed_lifespan(app):
        try:
            async with lifespan(app):
                yield
        finally:
            if configured_runtime:
                await configured_runtime.close()

    app.router.lifespan_context = managed_lifespan
    return app


def product_application():
    """Standard Uvicorn factory for the clean application or isolated test."""
    import os

    selected = os.environ.setdefault("EZCARE_LOCAL_ENVIRONMENT", "clean")
    if selected not in {"clean", "test"}:
        raise ValueError("Use the development launcher for historical workflows.")
    return application()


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
