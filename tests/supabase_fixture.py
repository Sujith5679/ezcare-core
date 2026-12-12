"""Isolated signed Auth and RPC fixture. Run this file to preview patient sign-in locally."""

import json
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

import httpx2 as httpx
import jwt
import uvicorn
from cryptography.hazmat.primitives.asymmetric import ec
from ezcare_gateway import Provider
from jwt.algorithms import ECAlgorithm

from ezcare_core.api.schemas import ConsentScope
from ezcare_core.config import Settings
from ezcare_core.main import create_app

ORIGIN = "http://127.0.0.1:55439"
ISSUER = f"{ORIGIN}/auth/v1"
PUBLIC_KEY = "sb_publishable_synthetic_fixture_key"
CODE = "246810"
SCOPE: ConsentScope = "synthetic_record_storage_and_access"


@dataclass
class Identity:
    account_id: str = field(default_factory=lambda: str(uuid4()))
    role: str = "patient"
    initialized: bool = False
    status: str = "active"
    profile: dict | None = None
    events: list[dict] = field(default_factory=list)
    receipts: dict[str, tuple[dict, dict]] = field(default_factory=dict)

    def account(self, assurance: str) -> dict:
        return {
            "account_id": self.account_id,
            "role": self.role,
            "status": self.status,
            "assurance_level": assurance,
        }

    def state(self) -> dict:
        last = self.events[0] if self.events else None
        return {
            "scope": SCOPE,
            "revision": len(self.receipts),
            "current_notice_version": "v1",
            "granted": bool(last and last["action"] == "grant"),
            "latest_event": last,
        }


class SyntheticSupabase:
    def __init__(self, *, record_requests: bool = False) -> None:
        self.identities = {
            "patient@example.test": Identity(),
            "second-patient@example.test": Identity(),
            "doctor@example.test": Identity(role="doctor", initialized=True),
            "admin@example.test": Identity(role="admin", initialized=True),
        }
        self.record_requests = record_requests
        self.requests: list[httpx.Request] = []
        self.otp_deadlines: dict[str, float] = {}
        self.sessions: dict[str, tuple[str, str]] = {}
        self.overrides: dict[str, httpx.Response | Exception] = {}
        self.event_id = 0
        self.rotate_key()

    def rotate_key(self) -> None:
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.kid = str(uuid4())

    def issue(self, email: str, aal: str = "aal1", /, *, seconds: int = 600, **claims) -> str:
        session_id = str(uuid4())
        self.sessions[session_id] = (email, aal)
        now = int(time.time())
        methods = [{"method": "otp", "timestamp": now}]
        if aal == "aal2":
            methods.append({"method": "totp", "timestamp": now})
        payload = {
            "iss": ISSUER,
            "aud": "authenticated",
            "role": "authenticated",
            "sub": self.identities[email].account_id,
            "session_id": session_id,
            "is_anonymous": False,
            "email": email,
            "iat": now,
            "exp": now + seconds,
            "aal": aal,
            "amr": methods,
            **claims,
        }
        return jwt.encode(payload, self.key, algorithm="ES256", headers={"kid": self.kid})

    @staticmethod
    def response(body: object = None, status: int = 200) -> httpx.Response:
        if status == 204:
            return httpx.Response(204)
        return httpx.Response(
            status, content=json.dumps(body), headers={"Content-Type": "application/json"}
        )

    def handle(self, request: httpx.Request) -> httpx.Response:
        if self.record_requests:
            self.requests.append(request)
        assert request.url.host == "127.0.0.1" and request.url.port == 55439
        assert request.headers["apikey"] == PUBLIC_KEY and "cookie" not in request.headers
        path = request.url.path
        forced = self.overrides.get(path)
        if isinstance(forced, Exception):
            raise forced
        if forced is not None:
            return forced
        if path == "/auth/v1/.well-known/jwks.json":
            assert request.method == "GET" and "authorization" not in request.headers
            public_key = ECAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
            return self.response(
                {"keys": [{**public_key, "kid": self.kid, "alg": "ES256", "use": "sig"}]}
            )
        assert request.method == "POST"
        body = json.loads(request.content) if request.content else {}
        if path == "/auth/v1/otp":
            assert "authorization" not in request.headers and set(body) == {"email", "create_user"}
            if body["email"] in self.identities:
                self.otp_deadlines[body["email"]] = time.monotonic() + 600
            return self.response({})
        if path == "/auth/v1/verify":
            assert "authorization" not in request.headers and body["type"] == "email"
            email = body["email"]
            if self.otp_deadlines.get(email, 0) <= time.monotonic() or body["token"] != CODE:
                return self.response({"message": "private-otp-detail"}, 403)
            self.otp_deadlines.pop(email)
            return self.response(
                {"access_token": self.issue(email), "refresh_token": "private-refresh-fixture"}
            )

        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        try:
            claims = jwt.decode(
                token,
                self.key.public_key(),
                algorithms=["ES256"],
                issuer=ISSUER,
                audience="authenticated",
            )
        except jwt.PyJWTError:
            return self.response({}, 401)
        session_id = claims["session_id"]
        session = self.sessions.get(session_id)
        if not session:
            return self.response({}, 403)
        if path == "/auth/v1/logout":
            assert dict(request.url.params) == {"scope": "local"}
            self.sessions.pop(session_id)
            return self.response(status=204)

        assert path.startswith("/rest/v1/rpc/") and request.headers["content-profile"] == "app_api"
        email, assurance = session
        identity = self.identities[email]
        if identity.status != "active" or claims["sub"] != identity.account_id:
            return self.response({}, 403)
        if identity.role != "patient" and assurance != "aal2":
            return self.response({}, 403)
        rpc = path.rsplit("/", 1)[-1]
        if rpc == "initialize_patient_account":
            identity.initialized = True
        if not identity.initialized:
            return self.response({}, 403)
        if rpc in {"initialize_patient_account", "get_account"}:
            return self.response(identity.account(assurance))
        if identity.role != "patient":
            return self.response({}, 403)
        if rpc == "get_patient_profile":
            return self.response(identity.profile)
        if rpc == "save_patient_profile":
            profile_id = identity.profile["id"] if identity.profile else str(uuid4())
            identity.profile = {
                "id": profile_id,
                "display_name": body["p_name"],
                "date_of_birth": body["p_birth_date"],
                "preferred_language": body["p_language"],
                "account_id": identity.account_id,
            }
            return self.response(identity.profile)
        if not identity.profile:
            return self.response({}, 403)
        assert body["p_scope"] == SCOPE
        if rpc == "get_consent_state":
            return self.response(identity.state())
        if rpc == "list_consent_history":
            before = body["p_before"]
            page = [event for event in identity.events if before is None or event["id"] < before]
            return self.response({"state": identity.state(), "history": page[: body["p_limit"]]})
        assert rpc in {"grant_consent", "revoke_consent"}
        return self.decision(identity, rpc.removesuffix("_consent"), body)

    def decision(self, identity: Identity, action: str, body: dict) -> httpx.Response:
        revision = len(identity.receipts)
        operation = body["p_operation_id"]
        request = {**body, "action": action}
        if operation in identity.receipts:
            original, receipt = identity.receipts[operation]
            if request != original:
                return self.response({}, 409)
            return self.response({"state": identity.state(), "receipt": receipt})
        if body["p_expected_revision"] != revision:
            return self.response({}, 409)
        notice = body["p_notice_version"]
        if notice != "v1":
            return self.response({"code": "22023"}, 400)
        now = datetime.now(UTC).isoformat()
        latest = identity.events[0] if identity.events else None
        outcome = "no_change"
        if (action == "grant") != bool(latest and latest["action"] == "grant"):
            self.event_id += 1
            latest = {
                "id": self.event_id,
                "action": action,
                "notice_version": notice,
                "occurred_at": now,
                "grant_event_id": latest["id"] if action == "revoke" and latest else None,
            }
            identity.events.insert(0, latest)
            outcome = "transitioned"
        receipt = {
            "scope": SCOPE,
            "operation_id": operation,
            "revision": revision + 1,
            "action": action,
            "notice_version": notice,
            "outcome": outcome,
            "consent_event_id": latest["id"] if latest else None,
            "occurred_at": now,
        }
        identity.receipts[operation] = (request, receipt)
        return self.response({"state": identity.state(), "receipt": receipt})

    def app(self, *, chat_provider: Provider | None = None):
        settings = Settings(
            _env_file=None, supabase_url=ORIGIN, supabase_publishable_key=PUBLIC_KEY
        )
        return create_app(
            settings,
            supabase_transport=httpx.MockTransport(self.handle),
            chat_provider=chat_provider,
        )


if __name__ == "__main__":
    uvicorn.run(SyntheticSupabase().app(), host="127.0.0.1", port=8000, access_log=False)
