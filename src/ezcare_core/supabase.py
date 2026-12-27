"""Local Supabase Auth and caller-scoped PostgREST integration."""

import asyncio
import re
from dataclasses import dataclass
from http.cookiejar import Cookie, CookieJar, DefaultCookiePolicy
from time import monotonic
from typing import ClassVar, Literal
from uuid import UUID

import httpx2 as httpx
import jwt
from jwt.exceptions import PyJWTError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.api.schemas import Account, Assurance, is_synthetic_email

RpcName = Literal[
    "appointment_schedule",
    "guest_import",
    "initialize_patient_account",
    "initialize_caregiver_account",
    "list_security_audit",
    "get_operational_account",
    "suspend_account",
    "reinstate_account",
    "get_account",
    "get_patient_profile",
    "save_patient_profile",
    "get_consent_state",
    "list_consent_history",
    "grant_consent",
    "revoke_consent",
]
KID = re.compile(r"[A-Za-z0-9_-]{1,128}")
MAX_TOKEN_LENGTH = 8192
JWKS_TTL = 120
JWKS_COOLDOWN = 10


class _RejectCookies(DefaultCookiePolicy):
    def set_ok(self, cookie: Cookie, request: object) -> bool:
        return False


def client_for_supabase(transport: httpx.AsyncBaseTransport | None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(5.0, connect=2.0),
        limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
        cookies=CookieJar(policy=_RejectCookies()),
    )


class AuthMethod(BaseModel):
    model_config = ConfigDict(strict=True)
    method: str
    timestamp: int = Field(gt=0)


class Claims(BaseModel):
    primary_method: ClassVar[str] = "otp"
    model_config = ConfigDict(strict=True)
    sub: str
    session_id: str
    email: str
    role: Literal["authenticated"]
    is_anonymous: bool
    aal: Assurance
    amr: list[AuthMethod]
    exp: int
    iat: int
    nbf: int | None = None

    @field_validator("sub", "session_id")
    @classmethod
    def canonical_uuid(cls, value: str) -> str:
        if str(UUID(value)) != value:
            raise ValueError("Expected a canonical UUID")
        return value

    @model_validator(mode="after")
    def valid_session(self) -> "Claims":
        methods = {entry.method for entry in self.amr}
        if (
            not self.accepts_email(self.email)
            or self.is_anonymous is not False
            or not 0 < self.exp - self.iat <= 600
            or self.primary_method not in methods
            or (self.aal == "aal2" and "totp" not in methods)
        ):
            raise ValueError("Expected a session with the configured method and assurance")
        return self

    @staticmethod
    def accepts_email(email: str) -> bool:
        return is_synthetic_email(email)


@dataclass(frozen=True, repr=False)
class Caller:
    bearer: str
    claims: Claims


class Supabase:
    claims_type = Claims

    def __init__(self, client: httpx.AsyncClient, origin: str, publishable_key: str) -> None:
        self.client = client
        self.origin = origin
        self.issuer = f"{origin}/auth/v1"
        self.publishable_key = publishable_key
        self.keys: dict[str, jwt.PyJWK] = {}
        self.keys_expire = 0.0
        self.next_key_fetch = 0.0
        self.key_lock = asyncio.Lock()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        body: dict | None = None,
        caller: Caller | None = None,
        rpc: bool = False,
    ) -> httpx.Response:
        headers = {"apikey": self.publishable_key, "Accept": "application/json"}
        if caller is not None:
            headers["Authorization"] = f"Bearer {caller.bearer}"
        if rpc:
            headers["Content-Profile"] = "app_api"
        try:
            async with asyncio.timeout(6):
                return await self.client.request(
                    method, f"{self.origin}{path}", headers=headers, json=body
                )
        except (TimeoutError, httpx.RequestError):
            raise ServiceError(Failure.UNAVAILABLE) from None

    @staticmethod
    def _json(response: httpx.Response) -> object:
        try:
            return response.json()
        except (ValueError, RecursionError):
            raise ServiceError(Failure.UNAVAILABLE) from None

    async def _signing_key(self, kid: str) -> jwt.PyJWK:
        async with self.key_lock:
            now = monotonic()
            if now < self.keys_expire and kid in self.keys:
                return self.keys[kid]
            if now >= self.next_key_fetch:
                self.next_key_fetch = now + JWKS_COOLDOWN
                response = await self._request("GET", "/auth/v1/.well-known/jwks.json")
                if response.status_code != 200:
                    raise ServiceError(Failure.UNAVAILABLE)
                payload = self._json(response)
                raw_keys = payload.get("keys") if isinstance(payload, dict) else None
                if not isinstance(raw_keys, list) or len(raw_keys) > 32:
                    raise ServiceError(Failure.UNAVAILABLE)
                keys = {}
                for raw in raw_keys:
                    if not isinstance(raw, dict) or (
                        raw.get("kty"),
                        raw.get("crv"),
                        raw.get("alg"),
                    ) != (
                        "EC",
                        "P-256",
                        "ES256",
                    ):
                        continue
                    key_id = raw.get("kid")
                    if (
                        not isinstance(key_id, str)
                        or not KID.fullmatch(key_id)
                        or key_id in keys
                        or "d" in raw
                        or raw.get("use", "sig") != "sig"
                        or raw.get("key_ops", ["verify"]) != ["verify"]
                    ):
                        raise ServiceError(Failure.UNAVAILABLE)
                    try:
                        keys[key_id] = jwt.PyJWK.from_dict(raw, algorithm="ES256")
                    except (PyJWTError, ValueError, TypeError):
                        raise ServiceError(Failure.UNAVAILABLE) from None
                if not keys:
                    raise ServiceError(Failure.UNAVAILABLE)
                self.keys = keys
                self.keys_expire = monotonic() + JWKS_TTL
            if monotonic() >= self.keys_expire:
                raise ServiceError(Failure.UNAVAILABLE)
            key = self.keys.get(kid)
            if key is None:
                raise ServiceError(Failure.UNAUTHENTICATED)
            return key

    async def verify_token(self, token: str) -> Caller:
        try:
            if len(token) > MAX_TOKEN_LENGTH or not re.fullmatch(
                r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+){2}", token
            ):
                raise ValueError
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            if (
                header.get("alg") != "ES256"
                or header.get("typ") != "JWT"
                or not isinstance(kid, str)
                or not KID.fullmatch(kid)
                or {"jku", "jwk", "x5u", "x5c", "crit"}.intersection(header)
            ):
                raise ValueError
            key = await self._signing_key(kid)
            payload = jwt.decode(
                token,
                key,
                algorithms=["ES256"],
                issuer=self.issuer,
                audience="authenticated",
                options={"require": ["iss", "aud", "exp", "iat", "sub"], "strict_aud": True},
            )
            if "nbf" in payload and type(payload["nbf"]) is not int:
                raise ValueError
            return Caller(token, self.claims_type.model_validate(payload))
        except (PyJWTError, ValidationError, ValueError, TypeError, OverflowError, RecursionError):
            raise ServiceError(Failure.UNAUTHENTICATED) from None

    async def request_otp(
        self, email: str, *, create_user: bool = True, registration: str | None = None
    ) -> None:
        body = {"email": email, "create_user": create_user}
        if create_user and registration is not None:
            body["data"] = {"ezcare_registration": registration}
        response = await self._request("POST", "/auth/v1/otp", body=body)
        # Give the same acknowledgement for account-specific denials and throttling.
        if response.status_code not in {200, 204, 400, 403, 422, 429}:
            raise ServiceError(Failure.UNAVAILABLE)

    async def verify_otp(self, email: str, code: str) -> Caller:
        response = await self._request(
            "POST",
            "/auth/v1/verify",
            body={"email": email, "token": code, "type": "email"},
        )
        if response.status_code == 429:
            raise ServiceError(Failure.RATE_LIMIT)
        if response.status_code in {400, 401, 403, 404, 422}:
            raise ServiceError(Failure.INVALID_CODE)
        if response.status_code != 200:
            raise ServiceError(Failure.UNAVAILABLE)
        payload = self._json(response)
        token = payload.get("access_token") if isinstance(payload, dict) else None
        if not isinstance(token, str):
            raise ServiceError(Failure.UNAVAILABLE)
        caller = await self.verify_token(token)
        if caller.claims.email.lower() != email or caller.claims.aal != "aal1":
            raise ServiceError(Failure.UNAUTHENTICATED)
        return caller

    async def logout(self, caller: Caller) -> None:
        response = await self._request("POST", "/auth/v1/logout?scope=local", caller=caller)
        if response.status_code != 204:
            raise ServiceError(Failure.UNAVAILABLE)

    async def rpc[Result](
        self,
        name: RpcName,
        caller: Caller,
        result: type[Result],
        body: dict | None = None,
    ) -> Result:
        response = await self._request(
            "POST", f"/rest/v1/rpc/{name}", body=body or {}, caller=caller, rpc=True
        )
        failures = {
            401: Failure.UNAUTHENTICATED,
            403: Failure.DENIED,
            409: Failure.CONFLICT,
            429: Failure.RATE_LIMIT,
        }
        if response.status_code == 400:
            payload = self._json(response)
            if isinstance(payload, dict) and payload.get("code") == "22023":
                raise ServiceError(Failure.INVALID)
        if response.status_code != 200:
            raise ServiceError(failures.get(response.status_code, Failure.UNAVAILABLE))
        try:
            return TypeAdapter(result).validate_python(self._json(response))
        except ValidationError:
            raise ServiceError(Failure.UNAVAILABLE) from None

    async def account(self, caller: Caller, *, initialize: bool = False) -> Account:
        account = await self.rpc(
            "initialize_patient_account" if initialize else "get_account", caller, Account
        )
        claims = caller.claims
        if (
            str(account.account_id) != claims.sub
            or account.status != "active"
            or account.assurance_level != claims.aal
            or (account.role in {"doctor", "admin"} and claims.aal != "aal2")
        ):
            raise ServiceError(Failure.DENIED)
        return account
