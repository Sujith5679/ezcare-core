import json
import logging
import time
from types import SimpleNamespace
from uuid import uuid4

import httpx2 as httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from supabase_fixture import CODE, SCOPE, SyntheticSupabase

from ezcare_core.config import Settings
from ezcare_core.local_auth import BrowserAuth, LocalSupabase
from ezcare_core.main import create_app
from ezcare_core.supabase import client_for_supabase

API = "/api/v1"
PATIENT = "patient@example.test"
CONSENT = f"{API}/patient/consent/{SCOPE}"
PROFILE = f"{API}/patient/profile"
PROFILE_INPUT = {
    "display_name": "Demo Person",
    "date_of_birth": "1955-06-18",
    "preferred_language": "en",
}


@pytest.fixture
def auth():
    fixture = SyntheticSupabase(record_requests=True)
    with TestClient(fixture.app()) as client:
        yield fixture, client


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def otp(client, email=PATIENT):
    return client.post(f"{API}/auth/otp", json={"email": email})


def verify(client, email=PATIENT, code=CODE):
    return client.post(f"{API}/auth/verify", json={"email": email, "code": code})


def sign_in(client, email=PATIENT):
    assert otp(client, email).status_code == 202
    result = verify(client, email)
    assert result.status_code == 200
    return result.json()


def test_default_auth_is_off():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert otp(client).status_code == 503
        assert client.get(f"{API}/health").status_code == 200


def test_application_code_only_registers_on_explicit_signup_and_never_falls_back(monkeypatch):
    monkeypatch.setenv("EZCARE_LOCAL_ENVIRONMENT", "clean")
    monkeypatch.setenv("EZCARE_LOCAL_AUTH_MODE", "otp")
    monkeypatch.setattr(
        "ezcare_core.local_auth.product_email", lambda: SimpleNamespace(enabled=True)
    )
    calls = []

    def upstream(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200)

    service = LocalSupabase(
        client_for_supabase(httpx.MockTransport(upstream)), "http://127.0.0.1:55325", "unused"
    )
    app = create_app(supabase_service=service, browser_auth=True, clinical_fixtures=False)
    app.state.local_auth = BrowserAuth(service, app)
    with TestClient(app) as client:
        endpoint = f"{API}/auth/local/code"
        headers = {"Origin": "http://127.0.0.1:5173"}
        body = {"email": "Member@sample.org", "purpose": "doctor"}
        assert client.post(endpoint, json=body | {"intent": "register"}).status_code == 403
        for intent in ("register", "sign_in", "recover"):
            assert (
                client.post(endpoint, headers=headers, json=body | {"intent": intent}).status_code
                == 202
            )
        assert calls == [
            {
                "email": "member@sample.org",
                "create_user": True,
                "data": {"ezcare_registration": "doctor"},
            },
            {"email": "member@sample.org", "create_user": False},
            {"email": "member@sample.org", "create_user": False},
        ]
        assert (
            client.post(
                endpoint, headers=headers, json={"email": PATIENT, "intent": "register"}
            ).status_code
            == 422
        )
        service.email_enabled = False
        assert (
            client.post(endpoint, headers=headers, json=body | {"intent": "register"}).status_code
            == 503
        )
        assert len(calls) == 3


def test_otp_initializes_account_ignores_metadata_and_returns_only_access(auth, caplog):
    upstream, client = auth
    with caplog.at_level(logging.INFO):
        requested = otp(client, " PATIENT@example.test ")
        response = verify(client)
    assert requested.status_code == 202 and not requested.content
    assert response.status_code == 200
    session = response.json()
    assert set(session) == {"access_token", "expires_at", "account"}
    assert session["account"] == upstream.identities[PATIENT].account("aal1")
    assert response.headers["cache-control"] == "no-store" and "set-cookie" not in response.headers
    assert [request.url.path for request in upstream.requests] == [
        "/auth/v1/otp",
        "/auth/v1/verify",
        "/auth/v1/.well-known/jwks.json",
        "/rest/v1/rpc/initialize_patient_account",
    ]
    assert (
        upstream.requests[-1].headers["authorization"]
        == bearer(session["access_token"])["Authorization"]
    )
    assert upstream.requests[0].headers.get("authorization") is None
    assert all(
        value not in caplog.text
        for value in (PATIENT, "private-refresh-fixture", session["access_token"])
    )
    first_account = session["account"]
    assert sign_in(client)["account"] == first_account


@pytest.mark.parametrize("outcome", ["wrong", "replayed", "expired", "unknown"])
def test_otp_failures_are_uniform(auth, outcome):
    upstream, client = auth
    email = "unassigned@example.test" if outcome == "unknown" else PATIENT
    assert otp(client, email).status_code == 202
    if outcome == "expired":
        upstream.otp_deadlines[email] = time.monotonic() - 1
    if outcome == "replayed":
        assert verify(client, email).status_code == 200
    response = verify(client, email, "111111" if outcome == "wrong" else CODE)
    assert response.status_code == 401 and response.json()["code"] == "invalid_code"
    assert "private-otp-detail" not in response.text and email not in response.text


@pytest.mark.parametrize("status", [200, 400, 403, 422, 429])
def test_otp_request_does_not_disclose_account_specific_errors(auth, status):
    upstream, client = auth
    upstream.overrides["/auth/v1/otp"] = httpx.Response(status, text="private-enumeration-canary")
    response = otp(client)
    assert response.status_code == 202 and not response.content


def test_otp_rate_limit_and_non_synthetic_inputs(auth):
    upstream, client = auth
    upstream.overrides["/auth/v1/verify"] = httpx.Response(429, text="private-rate-limit-canary")
    limited = verify(client)
    assert limited.status_code == 429 and limited.json()["code"] == "rate_limit"
    assert "canary" not in limited.text
    calls = len(upstream.requests)
    assert otp(client, "sample@example.com").status_code == 422
    assert verify(client, code=" 246810 ").status_code == 422
    assert (
        client.post(f"{API}/auth/otp", json={"email": PATIENT, "role": "admin"}).status_code == 422
    )
    assert len(upstream.requests) == calls


@pytest.mark.parametrize(
    "changes",
    [
        {"iss": "http://127.0.0.1:55438/auth/v1"},
        {"aud": "anon"},
        {"aud": ["authenticated"]},
        {"role": "service_role"},
        {"is_anonymous": True},
        {"is_anonymous": 0},
        {"sub": "invalid"},
        {"session_id": None},
        {"email": "sample@example.com"},
        {"exp": 1},
        {"exp": None},
        {"iat": 1},
        {"nbf": 4000000000},
        {"aal": "other"},
        {"aal": "aal2"},
        {"amr": []},
        {"amr": [{"method": "otp", "timestamp": "1"}]},
    ],
)
def test_rejects_bad_signed_claims_before_any_rpc(auth, changes):
    upstream, client = auth
    before = len(upstream.requests)
    token = upstream.issue(PATIENT, **changes)
    response = client.get(f"{API}/account", headers=bearer(token))
    assert response.status_code == 401 and response.json()["code"] == "unauthenticated"
    assert all(not request.url.path.startswith("/rest/") for request in upstream.requests[before:])


@pytest.mark.parametrize(
    "kind",
    ["absent", "malformed", "other-signature", "hs256", "header-url", "unknown-key", "wrong-type"],
)
def test_rejects_untrusted_bearers_and_key_sources(auth, kind):
    upstream, client = auth
    payload = jwt.decode(upstream.issue(PATIENT), options={"verify_signature": False})
    token = "broken.token"
    if kind == "other-signature":
        token = jwt.encode(
            payload,
            ec.generate_private_key(ec.SECP256R1()),
            algorithm="ES256",
            headers={"kid": upstream.kid},
        )
    elif kind == "hs256":
        token = jwt.encode(
            payload,
            "synthetic-data-for-hmac-test-only",
            algorithm="HS256",
            headers={"kid": upstream.kid},
        )
    elif kind in {"header-url", "unknown-key", "wrong-type"}:
        extras = {
            "header-url": {"jku": "http://127.0.0.1:55438/keys"},
            "unknown-key": {"kid": "unknown"},
            "wrong-type": {"typ": "JWS"},
        }
        token = jwt.encode(
            payload, upstream.key, algorithm="ES256", headers={"kid": upstream.kid, **extras[kind]}
        )
    response = client.get(f"{API}/account", headers={} if kind == "absent" else bearer(token))
    assert response.status_code == 401
    assert all(
        request.url.path == "/auth/v1/.well-known/jwks.json" for request in upstream.requests
    )


def test_jwks_rotation_is_bounded_and_expired_cache_fails_closed(auth, monkeypatch):
    upstream, client = auth
    clock = [100.0]
    monkeypatch.setattr("ezcare_core.supabase.monotonic", lambda: clock[0])
    first = sign_in(client)
    upstream.rotate_key()
    second = upstream.issue(PATIENT)
    assert client.get(f"{API}/account", headers=bearer(second)).status_code == 401

    def key_reads():
        return sum(request.url.path.endswith("/jwks.json") for request in upstream.requests)

    assert key_reads() == 1
    clock[0] += 11
    assert client.get(f"{API}/account", headers=bearer(second)).status_code == 200
    assert client.get(f"{API}/account", headers=bearer(first["access_token"])).status_code == 401
    assert key_reads() == 2
    clock[0] += 121
    upstream.overrides["/auth/v1/.well-known/jwks.json"] = httpx.Response(
        503, text="private-jwks-canary"
    )
    assert client.get(f"{API}/account", headers=bearer(second)).status_code == 503
    assert client.get(f"{API}/account", headers=bearer(second)).status_code == 503
    assert key_reads() == 3


def test_otp_rejects_token_for_other_identity_and_elevated_auth_response(auth):
    upstream, client = auth
    for token in (upstream.issue("second-patient@example.test"), upstream.issue(PATIENT, "aal2")):
        upstream.overrides["/auth/v1/verify"] = httpx.Response(200, json={"access_token": token})
        assert verify(client).status_code == 401
    assert all(not request.url.path.startswith("/rest/") for request in upstream.requests)


@pytest.mark.parametrize("role", ["doctor", "admin"])
def test_privileged_roles_only_have_own_aal2_summary(auth, role):
    upstream, client = auth
    email = f"{role}@example.test"
    assert otp(client, email).status_code == 202
    assert verify(client, email).status_code == 403
    assert upstream.requests[-1].url.path == "/auth/v1/logout"
    assert client.get(f"{API}/account", headers=bearer(upstream.issue(email))).status_code == 403
    headers = bearer(upstream.issue(email, "aal2"))
    assert client.get(f"{API}/account", headers=headers).json()["role"] == role
    assert client.get(PROFILE, headers=headers).status_code == 403
    assert client.get(CONSENT, headers=headers).status_code == 403
    for path in ("admin/suspend", "admin/audit", "auth/factors", "auth/token", "clinical/review"):
        assert client.post(f"{API}/{path}", headers=headers).status_code == 404
    assert not any(
        request.url.path.endswith("/get_patient_profile") for request in upstream.requests
    )


def test_profile_body_allowlist_and_two_callers_remain_isolated(auth):
    upstream, client = auth
    first = bearer(sign_in(client)["access_token"])
    second = bearer(sign_in(client, "second-patient@example.test")["access_token"])
    assert client.get(PROFILE, headers=first).json() is None
    denied = {
        **PROFILE_INPUT,
        "account_id": upstream.identities["second-patient@example.test"].account_id,
    }
    assert client.put(PROFILE, headers=first, json=denied).status_code == 422
    assert (
        client.put(
            PROFILE, headers=first, json={**PROFILE_INPUT, "date_of_birth": "9999-01-01"}
        ).status_code
        == 422
    )
    assert (
        client.put(PROFILE, headers=first, json={**PROFILE_INPUT, "date_of_birth": 1}).status_code
        == 422
    )
    assert client.get(CONSENT, headers=first).status_code == 403
    saved = client.put(
        PROFILE, headers=first, json={**PROFILE_INPUT, "display_name": "  Demo Person  "}
    )
    assert saved.status_code == 200
    assert saved.json()["display_name"] == "Demo Person" and "account_id" not in saved.json()
    updated = client.put(
        PROFILE, headers=first, json={**PROFILE_INPUT, "display_name": "Updated Demo"}
    )
    assert updated.json()["id"] == saved.json()["id"]
    assert client.get(PROFILE, headers=second).json() is None
    assert client.get(f"{PROFILE}/{saved.json()['id']}", headers=second).status_code == 404
    impersonation = bearer(
        upstream.issue(PATIENT, user_metadata={"role": "admin", "account_id": str(uuid4())})
    )
    assert client.get(f"{API}/account", headers=impersonation).json()["role"] == "patient"
    writes = [
        request
        for request in upstream.requests
        if request.url.path.endswith("/save_patient_profile")
    ]
    assert len(writes) == 2
    assert json.loads(writes[0].content) == {
        "p_name": "Demo Person",
        "p_birth_date": "1955-06-18",
        "p_language": "en",
    }
    assert all(request.headers["authorization"] == first["Authorization"] for request in writes)


def test_consent_scope_revision_receipt_conflict_and_history(auth):
    upstream, client = auth
    headers = bearer(sign_in(client)["access_token"])
    assert client.put(PROFILE, headers=headers, json=PROFILE_INPUT).status_code == 200
    assert client.get(CONSENT, headers=headers).json()["revision"] == "0"
    grant = {"operation_id": str(uuid4()), "expected_revision": "0", "notice_version": "v1"}
    revoke = {"operation_id": str(uuid4()), "expected_revision": "1", "notice_version": "v1"}
    upstream.event_id = 2**53
    saved = client.post(f"{CONSENT}/grant", headers=headers, json=grant)
    assert saved.status_code == 200 and saved.json()["state"]["granted"] is True
    event_id = saved.json()["state"]["latest_event"]["id"]
    assert event_id == str(2**53 + 1)
    assert (
        client.post(f"{CONSENT}/revoke", headers=headers, json=revoke).json()["state"]["granted"]
        is False
    )
    replay = client.post(f"{CONSENT}/grant", headers=headers, json=grant).json()
    assert replay["receipt"] == saved.json()["receipt"] and replay["state"]["revision"] == "2"
    assert client.post(f"{CONSENT}/revoke", headers=headers, json=grant).status_code == 409
    assert (
        client.post(
            f"{CONSENT}/grant", headers=headers, json={**grant, "operation_id": str(uuid4())}
        ).status_code
        == 409
    )
    page = client.get(f"{CONSENT}/history?limit=1", headers=headers).json()
    assert page["history"][0]["grant_event_id"] == event_id
    page = client.get(
        f"{CONSENT}/history?before={page['history'][0]['id']}", headers=headers
    ).json()
    assert [event["id"] for event in page["history"]] == [event_id]
    assert client.get(f"{CONSENT}/history?limit=101", headers=headers).status_code == 422
    assert client.get(f"{CONSENT}/history?patient_id=other", headers=headers).status_code == 422
    assert client.get(f"{API}/patient/consent/wrong-scope", headers=headers).status_code == 422
    assert (
        client.post(
            f"{CONSENT}/grant", headers=headers, json={**grant, "expected_revision": 0}
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"{CONSENT}/grant", headers=headers, json={**grant, "expected_revision": str(2**63)}
        ).status_code
        == 422
    )


def test_logout_revokes_just_the_callers_session_and_suspension_rechecks(auth):
    upstream, client = auth
    first = bearer(sign_in(client)["access_token"])
    second = bearer(sign_in(client)["access_token"])
    assert client.post(f"{API}/auth/logout", headers=first).status_code == 204
    assert client.get(PROFILE, headers=first).status_code == 403
    assert client.get(PROFILE, headers=second).status_code == 200
    upstream.identities[PATIENT].status = "suspended"
    assert client.put(PROFILE, headers=second, json=PROFILE_INPUT).status_code == 403
    assert not any(
        request.url.path.endswith("/save_patient_profile") for request in upstream.requests
    )


@pytest.mark.parametrize(
    "failure", ["redirect", "timeout", "invalid-json", "invalid-account", "cookie"]
)
def test_upstream_failures_stay_sanitized_and_destinations_fixed(auth, failure):
    upstream, client = auth
    session = sign_in(client)
    origin = "/rest/v1/rpc/get_account"
    if failure == "redirect":
        upstream.overrides[origin] = httpx.Response(
            307, headers={"Location": "https://example.test/steal"}
        )
    elif failure == "timeout":
        upstream.overrides[origin] = httpx.ReadTimeout("private-upstream-detail")
    elif failure == "invalid-json":
        upstream.overrides[origin] = httpx.Response(200, text="private-upstream-detail")
    elif failure == "invalid-account":
        upstream.overrides[origin] = httpx.Response(
            200, json={**session["account"], "account_id": str(uuid4())}
        )
    else:
        upstream.overrides[origin] = httpx.Response(
            200, json=session["account"], headers={"Set-Cookie": "auth=private-canary; Path=/"}
        )
    response = client.get(PROFILE, headers=bearer(session["access_token"]))
    assert response.status_code == {"invalid-account": 403, "cookie": 200}.get(failure, 503)
    assert all(value not in response.text for value in ("private-", session["access_token"]))
    assert "set-cookie" not in response.headers
    assert all(
        request.url.host == "127.0.0.1" and "cookie" not in request.headers
        for request in upstream.requests
    )
    assert sum(request.url.path == origin for request in upstream.requests) == 1


def test_cors_allows_json_and_bearer_only_for_explicit_origins(auth):
    _, client = auth
    headers = {
        "Origin": "http://127.0.0.1:5173",
        "Access-Control-Request-Method": "PUT",
        "Access-Control-Request-Headers": "authorization, content-type",
    }
    response = client.options(PROFILE, headers=headers)
    assert (
        response.status_code == 200 and "access-control-allow-credentials" not in response.headers
    )
    assert (
        client.options(PROFILE, headers={**headers, "Origin": "https://example.test"}).status_code
        == 400
    )
    assert (
        client.options(
            PROFILE, headers={**headers, "Access-Control-Request-Method": "PATCH"}
        ).status_code
        == 400
    )
    # Temporary document deletion was enabled in V0.2.4. CORS preflight is
    # application-wide; an allowed method does not create a patient-profile route.
    assert (
        client.options(
            PROFILE, headers={**headers, "Access-Control-Request-Method": "DELETE"}
        ).status_code
        == 200
    )
    assert client.delete(PROFILE).status_code == 405
    assert (
        client.options(
            PROFILE, headers={**headers, "Access-Control-Request-Headers": "x-role"}
        ).status_code
        == 400
    )
