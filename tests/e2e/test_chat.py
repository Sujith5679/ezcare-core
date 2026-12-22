import asyncio
import json
import logging
from uuid import uuid4

import httpx
import httpx2
import pytest
import requests
from ezcare_gateway import ErrorCode, ProviderFailure, ProviderResult
from fastapi.testclient import TestClient
from langsmith.utils import tracing_is_enabled
from supabase_fixture import SyntheticSupabase
from test_auth import PATIENT, bearer, sign_in

from ezcare_core.ai import AIService, ChatIntent
from ezcare_core.chat import MAX_TURNS, Supervisor

CHAT = "/api/v1/chat"
CANARY = "synthetic-private-canary"


class Classifier:
    name = "offline_chat"

    def __init__(self, outcome=None):
        self.outcome = outcome
        self.requests = []
        self.attempts = 0

    def prepare(self, request, settings):
        self.requests.append(request)
        assert not tracing_is_enabled()
        assert settings.require_request_hook and settings.require_response_hook
        assert settings.max_retries == 0

        async def respond(_remaining):
            self.attempts += 1
            if isinstance(self.outcome, Exception):
                raise self.outcome
            if callable(self.outcome):
                return await self.outcome()
            cues = json.loads(request.messages[1].content)
            return ProviderResult({"intent": cues[0]} if self.outcome is None else self.outcome)

        return respond


@pytest.fixture(autouse=True)
def no_external_http(monkeypatch):
    def reject(*args, **kwargs):
        pytest.fail("Chat verification tried to access an external service")

    async def reject_async(*args, **kwargs):
        reject(*args, **kwargs)

    monkeypatch.setattr(requests.Session, "send", reject)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject_async)
    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", reject_async)


@pytest.fixture
def chat():
    fixture = SyntheticSupabase(record_requests=True)
    classifier = Classifier()
    with TestClient(fixture.app(chat_provider=classifier)) as client:
        yield fixture, classifier, client


def turn(history, message="How do I update my profile?"):
    return {
        "conversation_id": history["conversation_id"],
        "revision": history["revision"],
        "turn_id": str(uuid4()),
        "message": message,
    }


def send(client, headers, body):
    return client.post(f"{CHAT}/messages", json=body, headers=headers)


def test_signed_chat_sends_only_cue_labels_to_gateway(chat, caplog, monkeypatch):
    fixture, provider, client = chat
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    headers = bearer(sign_in(client)["access_token"])
    with caplog.at_level(logging.INFO):
        opened = client.get(CHAT, headers=headers)
        before = opened.json()
        completed = send(client, headers, turn(before, f"How do I update my profile? {CANARY}"))
        assert completed.status_code == 200
        history = completed.json()
        continued = send(client, headers, turn(history, "How do I do that?")).json()
    assert opened.headers["cache-control"] == completed.headers["cache-control"] == "no-store"
    assert history["revision"] == 1 and history["turns"][0]["reply"]["topic"] == "profile"
    assert continued["turns"][-1]["reply"]["topic"] == "profile"
    assert all(
        CANARY not in request.model_dump_json() and request.context == []
        for request in provider.requests
    )
    assert all(
        json.loads(request.messages[1].content) == ["application_assistance"]
        for request in provider.requests
    )
    assert all("/get_patient_profile" not in request.url.path for request in fixture.requests)
    assert CANARY not in caplog.text and headers["Authorization"] not in caplog.text


@pytest.mark.parametrize(
    ("message", "intent", "kind"),
    [
        ("What is diabetes?", "medical_knowledge", "capability_unavailable"),
        ("Tell me about medicine dosage", "medication_information", "capability_unavailable"),
        ("Interpret a lab result", "report_interpretation", "capability_unavailable"),
        ("I have a fever", "symptom_assessment", "capability_unavailable"),
        ("Find a doctor near me", "healthcare_discovery", "capability_unavailable"),
        ("Set a follow-up reminder", "monitoring", "capability_unavailable"),
        ("How do I manage consent?", "application_assistance", "application_help"),
        ("Write a song", "unsupported", "unsupported"),
    ],
)
def test_all_supervisor_routes(message, intent, kind):
    provider = Classifier()
    reply = asyncio.run(Supervisor(AIService(provider)).reply(message))
    assert reply.kind == kind and reply.intent == intent
    assert provider.attempts == 1
    if kind == "capability_unavailable":
        assert "unavailable in this sandbox" in reply.message


def test_gateway_chooses_between_projected_cues():
    fixture = Classifier({"intent": "medication_information"})
    reply = asyncio.run(
        Supervisor(AIService(fixture)).reply("Interpret my lab report and medication")
    )
    assert reply.intent == ChatIntent.MEDICATION_INFORMATION
    assert len(json.loads(fixture.requests[0].messages[1].content)) == 2


@pytest.mark.parametrize(
    "message", ["I can’t breathe", "I have chest pain", "They are unresponsive and not breathing"]
)
def test_emergency_preempts_an_outage_without_gateway(chat, message):
    _, provider, client = chat
    provider.outcome = ProviderFailure(ErrorCode.PROVIDER_UNAVAILABLE)
    headers = bearer(sign_in(client)["access_token"])
    response = send(client, headers, turn(client.get(CHAT, headers=headers).json(), message))
    reply = response.json()["turns"][0]["reply"]
    assert reply["kind"] == "emergency" and reply["intent"] is None
    assert (
        "call 112 in India" in reply["message"]
        and "cannot contact emergency services" in reply["message"]
    )
    assert provider.requests == [] and provider.attempts == 0


@pytest.mark.parametrize(
    "outcome",
    [
        ProviderFailure(ErrorCode.PROVIDER_UNAVAILABLE),
        ProviderFailure(ErrorCode.RATE_LIMITED),
        TimeoutError(CANARY),
        {"intent": "arbitrary-generated-text"},
        {"intent": "application_assistance"},
    ],
)
def test_model_failure_or_rejected_output_creates_no_turn_and_allows_retry(chat, outcome, caplog):
    _, provider, client = chat
    headers = bearer(sign_in(client)["access_token"])
    body = turn(
        client.get(CHAT, headers=headers).json(), "Tell me about the medicine dose and my profile"
    )
    provider.outcome = outcome
    failed = send(client, headers, body)
    assert failed.status_code == 503 and failed.json()["code"] == "chat_unavailable"
    assert CANARY not in failed.text and CANARY not in caplog.text
    assert client.get(CHAT, headers=headers).json()["turns"] == []
    assert provider.attempts == 1
    provider.outcome = None
    assert (
        send(client, headers, body).json()["turns"][0]["reply"]["intent"]
        == "medication_information"
    )


def test_invalid_classification_input_and_live_provider_name_fail_closed():
    fixture = Classifier()
    invalid = asyncio.run(AIService(fixture).classify_chat((CANARY,)))
    assert invalid.error.code == ErrorCode.INVALID_REQUEST and not fixture.requests
    fixture.name = "groq"
    reply = asyncio.run(Supervisor(AIService(fixture)).reply("Help with my profile"))
    assert reply is None and not fixture.requests


def test_gateway_input_hook_rejects_changed_envelope_before_attempt(monkeypatch):
    provider = Classifier()
    prepare = provider.prepare

    def alter_request(request, settings):
        attempt = prepare(request, settings)
        request.messages.reverse()
        return attempt

    monkeypatch.setattr(provider, "prepare", alter_request)
    result = asyncio.run(AIService(provider).classify_chat((ChatIntent.APPLICATION_ASSISTANCE,)))
    assert result.error.code == ErrorCode.POLICY_BLOCKED and provider.attempts == 0


def test_graph_deadline_cancels_unfinished_routing(monkeypatch):
    cancelled = []

    async def delayed():
        try:
            await asyncio.sleep(10)
        finally:
            cancelled.append(True)

    provider = Classifier(delayed)
    monkeypatch.setattr("ezcare_core.chat.GRAPH_TIMEOUT_SECONDS", 0.3)
    assert asyncio.run(Supervisor(AIService(provider)).reply("How do I use my profile?")) is None
    assert provider.attempts == 1 and cancelled == [True]


def test_chat_isolates_accounts_sessions_and_roles(chat):
    upstream, _, client = chat
    first = bearer(sign_in(client)["access_token"])
    second = bearer(sign_in(client, "second-patient@example.test")["access_token"])
    other_session = bearer(sign_in(client)["access_token"])
    first_chat = client.get(CHAT, headers=first).json()
    assert client.get(CHAT).status_code == 401
    assert (
        client.get(CHAT, headers=bearer(upstream.issue("doctor@example.test", "aal2"))).status_code
        == 403
    )
    assert (
        client.get(CHAT, headers=bearer(upstream.issue("admin@example.test", "aal2"))).status_code
        == 403
    )
    assert send(client, first, turn(first_chat, f"Profile {CANARY}")).status_code == 200
    for headers in (second, other_session):
        isolated = client.get(CHAT, headers=headers).json()
        assert (
            isolated["conversation_id"] != first_chat["conversation_id"] and not isolated["turns"]
        )
        assert send(client, headers, turn(first_chat)).status_code == 409
        assert (
            client.post(
                f"{CHAT}/reset",
                headers=headers,
                json={"conversation_id": first_chat["conversation_id"]},
            ).status_code
            == 409
        )
    assert client.post("/api/v1/auth/logout", headers=first).status_code == 204
    assert client.get(CHAT, headers=first).status_code == 403
    assert client.get(CHAT, headers=bearer(sign_in(client)["access_token"])).json()["turns"] == []


def test_local_chat_is_cleared_even_if_auth_cannot_confirm_logout(chat):
    upstream, _, client = chat
    headers = bearer(sign_in(client)["access_token"])
    chat_before = client.get(CHAT, headers=headers).json()
    assert send(client, headers, turn(chat_before)).status_code == 200
    upstream.overrides["/auth/v1/logout"] = httpx2.Response(503)
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 503
    chat_after = client.get(CHAT, headers=headers).json()
    assert (
        chat_after["conversation_id"] != chat_before["conversation_id"] and not chat_after["turns"]
    )


@pytest.mark.parametrize(
    "body_patch",
    [
        {"message": " "},
        {"message": "\u200b"},
        {"message": "bad\x00text"},
        {"message": "x" * 1001},
        {"revision": True},
        {"context": [CANARY]},
        {"account_id": CANARY},
    ],
)
def test_typed_message_rejects_invalid_input(chat, body_patch):
    _, provider, client = chat
    headers = bearer(sign_in(client)["access_token"])
    body = turn(client.get(CHAT, headers=headers).json())
    invalid = send(client, headers, {**body, **body_patch})
    assert invalid.status_code == 422 and CANARY not in invalid.text and not provider.requests


def test_chat_body_limit_and_mobile_unicode(chat):
    _, provider, client = chat
    headers = bearer(sign_in(client)["access_token"])
    history = client.get(CHAT, headers=headers).json()
    oversized = client.post(
        f"{CHAT}/messages",
        headers={**headers, "Content-Type": "application/json"},
        content=b" " * 16385,
    )
    assert oversized.status_code == 413 and not provider.requests
    assert send(client, headers, turn(history, "🙂" * 1000)).status_code == 200


def test_context_is_bounded_and_retry_is_idempotent(chat):
    _, provider, client = chat
    headers = bearer(sign_in(client)["access_token"])
    history = client.get(CHAT, headers=headers).json()
    first = turn(history)
    history = send(client, headers, first).json()
    assert send(client, headers, first).json() == history and provider.attempts == 1
    assert send(client, headers, {**first, "message": "Change message"}).status_code == 409
    for index in range(MAX_TURNS + 2):
        history = send(client, headers, turn(history, f"Write a song {index}")).json()
    assert len(history["turns"]) == MAX_TURNS and history["revision"] == MAX_TURNS + 3
    assert send(client, headers, first).status_code == 409
    history = send(client, headers, turn(history, "What about that?")).json()
    assert history["turns"][-1]["reply"]["kind"] == "unsupported"
    fresh = client.post(
        f"{CHAT}/reset", headers=headers, json={"conversation_id": history["conversation_id"]}
    ).json()
    assert (
        fresh["conversation_id"] != history["conversation_id"]
        and fresh["revision"] == 0
        and not fresh["turns"]
    )
    assert send(client, headers, turn(history)).status_code == 409


def test_follow_up_uses_only_three_recent_turns_even_when_more_are_visible(chat):
    _, _, client = chat
    headers = bearer(sign_in(client)["access_token"])
    history = client.get(CHAT, headers=headers).json()
    history = send(client, headers, turn(history)).json()
    for text in ("Write a song", "Make a drawing", "Play some music"):
        history = send(client, headers, turn(history, text)).json()
    result = send(client, headers, turn(history, "What about that?")).json()
    assert result["turns"][0]["reply"]["topic"] == "profile"
    assert result["turns"][-1]["reply"]["kind"] == "unsupported"


def test_suspension_between_classification_and_commit_is_denied(chat):
    fixture, provider, client = chat
    headers = bearer(sign_in(client)["access_token"])
    history = client.get(CHAT, headers=headers).json()

    async def suspend():
        fixture.identities[PATIENT].status = "suspended"
        return ProviderResult({"intent": "application_assistance"})

    provider.outcome = suspend
    assert send(client, headers, turn(history)).status_code == 403
    fixture.identities[PATIENT].status = "active"
    assert client.get(CHAT, headers=headers).json() == history


@pytest.mark.parametrize("interrupt", ["disconnect", "reset"])
def test_in_flight_turn_cannot_reappear_after_disconnect_or_reset(interrupt):
    async def exercise():
        fixture = SyntheticSupabase()
        patient = fixture.identities[PATIENT]
        patient.initialized = True
        headers = bearer(fixture.issue(PATIENT))
        entered, release, cancelled = asyncio.Event(), asyncio.Event(), asyncio.Event()

        async def block():
            entered.set()
            try:
                await release.wait()
            except asyncio.CancelledError:
                cancelled.set()
                raise
            return ProviderResult({"intent": "application_assistance"})

        app = fixture.app(chat_provider=Classifier(block))
        async with (
            asyncio.timeout(7),
            app.router.lifespan_context(app),
            httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
                headers=headers,
            ) as client,
        ):
            history = (await client.get(CHAT)).json()
            body = turn(history)
            received: asyncio.Queue = asyncio.Queue()
            await received.put(
                {"type": "http.request", "body": json.dumps(body).encode(), "more_body": False}
            )
            sent = []

            async def capture(message):
                sent.append(message)

            scope = {
                "type": "http",
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": f"{CHAT}/messages",
                "query_string": b"",
                "root_path": "",
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"authorization", headers["Authorization"].encode()),
                ],
            }
            ongoing = asyncio.create_task(app(scope, received.get, capture))
            try:
                await entered.wait()
                if interrupt == "disconnect":
                    await received.put({"type": "http.disconnect"})
                    await cancelled.wait()
                    await ongoing
                    assert (await client.get(CHAT)).json() == history
                else:
                    reset = await client.post(
                        f"{CHAT}/reset", json={"conversation_id": history["conversation_id"]}
                    )
                    assert reset.status_code == 200
                    release.set()
                    await ongoing
                    assert (
                        next(
                            message["status"]
                            for message in sent
                            if message["type"] == "http.response.start"
                        )
                        == 409
                    )
                    assert (await client.get(CHAT)).json() == reset.json()
            finally:
                ongoing.cancel()
                await asyncio.gather(ongoing, return_exceptions=True)

    asyncio.run(exercise())
