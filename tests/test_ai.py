import asyncio
import json
import logging
from dataclasses import replace
from uuid import UUID

import httpx
import pytest
from ezcare_gateway import (
    CONTRACT_VERSION,
    ErrorCode,
    ErrorResponse,
    GatewayResponse,
    GroqProvider,
    ProviderResult,
    SuccessResponse,
)
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from ezcare_core import ai
from ezcare_core.ai import DEFAULT_MODEL, SYNTHETIC_SHAPE_TASK, AIService, AISettings
from ezcare_core.config import Settings
from ezcare_core.main import create_app

KEY_CANARY = "fixture-provider-credential"
ERROR_CANARY = "private-upstream-detail"


class FixtureProvider:
    name = "groq"

    def __init__(self, candidate=None):
        self.candidate = (
            ProviderResult({"label": "circle"}, 23, 4) if candidate is None else candidate
        )
        self.prepared = []
        self.attempts = []

    def prepare(self, request, settings):
        self.prepared.append((request, settings))

        async def invoke(remaining_seconds):
            self.attempts.append(remaining_seconds)
            return self.candidate

        return invoke


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def reject_network(*args, **kwargs):
        pytest.fail("AI verification attempted unmocked network I/O")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject_network)
    for name in ("MODEL_ID", "TIMEOUT_MS", "MAX_INPUT_TOKENS", "MAX_OUTPUT_TOKENS"):
        monkeypatch.delenv(f"EZCARE_AI_{name}", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


def run(provider, settings=None, task=SYNTHETIC_SHAPE_TASK):
    return asyncio.run(AIService(provider, settings).run(task))


def assert_error(result, expected):
    assert isinstance(result, ErrorResponse) and result.status == "error"
    assert result.contract_version == "0.1" and result.error.code is expected
    assert TypeAdapter(GatewayResponse).validate_json(result.model_dump_json()) == result
    assert not hasattr(result, "output")
    assert all(canary not in result.model_dump_json() for canary in (KEY_CANARY, ERROR_CANARY))


def test_core_constructs_and_consumes_versioned_structured_response(monkeypatch):
    # Gateway environment knobs cannot turn off Core's mandatory policy or retry bound.
    monkeypatch.setenv("EZCARE_REQUIRE_REQUEST_HOOK", "false")
    monkeypatch.setenv("EZCARE_REQUIRE_RESPONSE_HOOK", "false")
    monkeypatch.setenv("EZCARE_MAX_RETRIES", "2")
    monkeypatch.setenv("GROQ_API_KEY", KEY_CANARY)
    provider = FixtureProvider()
    response = run(
        provider, AISettings(timeout_ms=2500, max_input_tokens=2048, max_output_tokens=96)
    )
    assert isinstance(response, SuccessResponse) and response.output == {"label": "circle"}
    assert TypeAdapter(GatewayResponse).validate_json(response.model_dump_json()) == response
    assert response.usage.model_dump() == {"input_tokens": 23, "output_tokens": 4}
    request, settings = provider.prepared[0]
    assert request.contract_version == CONTRACT_VERSION == "0.1"
    assert request.task == SYNTHETIC_SHAPE_TASK and UUID(request.request_id).version == 4
    assert response.request_id == request.request_id
    assert response.model.model_dump() == {
        "provider": "groq",
        "model_id": DEFAULT_MODEL,
        "policy_version": "0.1",
    }
    assert request.context == [] and KEY_CANARY not in request.model_dump_json()
    assert request.output_schema["additionalProperties"] is False
    assert settings.require_request_hook is settings.require_response_hook is True
    assert settings.max_retries == 0 and settings.allowed_model_ids == frozenset({DEFAULT_MODEL})
    assert (settings.timeout_ms, settings.max_input_tokens, settings.max_output_tokens) == (
        2500,
        2048,
        96,
    )
    assert len(provider.attempts) == 1 and 0 < provider.attempts[0] <= 2.5


def test_unregistered_task_cannot_forward_user_or_auth_data():
    provider = FixtureProvider()
    assert_error(run(provider, task=KEY_CANARY), ErrorCode.INVALID_REQUEST)
    assert provider.prepared == [] and provider.attempts == []


def broken_hook(*_args):
    raise RuntimeError(ERROR_CANARY)


@pytest.mark.parametrize(
    ("update", "code", "attempts"),
    [
        ({"prompt": "A different synthetic instruction."}, ErrorCode.POLICY_BLOCKED, 0),
        ({"request_hook": None}, ErrorCode.POLICY_ERROR, 0),
        ({"request_hook": broken_hook}, ErrorCode.POLICY_ERROR, 0),
        ({"response_hook": None}, ErrorCode.POLICY_ERROR, 0),
        ({"response_hook": broken_hook}, ErrorCode.POLICY_ERROR, 1),
    ],
)
def test_mandatory_guardrails_fail_closed(monkeypatch, caplog, update, code, attempts):
    provider = FixtureProvider()
    original = ai._TASKS[SYNTHETIC_SHAPE_TASK]
    monkeypatch.setitem(ai._TASKS, SYNTHETIC_SHAPE_TASK, replace(original, **update))
    with caplog.at_level(logging.DEBUG):
        assert_error(run(provider), code)
    assert len(provider.attempts) == attempts and ERROR_CANARY not in caplog.text


@pytest.mark.parametrize(
    ("candidate", "code"),
    [
        ({"label": "square"}, ErrorCode.POLICY_BLOCKED),
        ({"label": ERROR_CANARY}, ErrorCode.INVALID_OUTPUT),
        ({"label": "circle", "debug": ERROR_CANARY}, ErrorCode.INVALID_OUTPUT),
        (["circle"], ErrorCode.INVALID_OUTPUT),
    ],
)
def test_structured_output_is_checked_before_delivery(candidate, code):
    provider = FixtureProvider(ProviderResult(candidate))
    assert_error(run(provider), code)
    assert len(provider.attempts) == 1


@pytest.fixture
def mock_groq(monkeypatch):
    def install(respond):
        def client(**options):
            return httpx.AsyncClient(transport=httpx.MockTransport(respond), **options)

        monkeypatch.setattr("ezcare_gateway.groq_provider.DefaultAsyncHttpxClient", client)

    return install


def run_groq(settings=None, *, key=KEY_CANARY):
    async def invoke():
        async with GroqProvider(key) as provider:
            return await AIService(provider, settings).run(SYNTHETIC_SHAPE_TASK)

    return asyncio.run(invoke())


def test_rejected_input_never_reaches_groq_transport(monkeypatch, mock_groq):
    mock_groq(lambda _request: pytest.fail("A rejected request must not dispatch"))
    original = ai._TASKS[SYNTHETIC_SHAPE_TASK]
    monkeypatch.setitem(
        ai._TASKS, SYNTHETIC_SHAPE_TASK, replace(original, prompt="Another fixture.")
    )
    assert_error(run_groq(), ErrorCode.POLICY_BLOCKED)


def completion(content):
    return httpx.Response(
        200,
        json={
            "id": "synthetic-completion",
            "object": "chat.completion",
            "created": 0,
            "model": DEFAULT_MODEL,
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": content},
                }
            ],
        },
    )


def test_groq_adapter_dispatches_only_fixed_nonclinical_content(mock_groq, caplog):
    requests = []

    def respond(request):
        requests.append(request)
        return completion('{"label":"circle"}')

    mock_groq(respond)
    with caplog.at_level(logging.DEBUG):
        result = run_groq(AISettings(max_output_tokens=128))
    assert result.status == "ok" and result.output == {"label": "circle"}
    assert result.usage.model_dump() == {"input_tokens": None, "output_tokens": None}
    assert len(requests) == 1
    request = requests[0]
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY_CANARY}"
    assert request.headers["x-stainless-retry-count"] == "0"
    body = json.loads(request.content)
    assert body["model"] == DEFAULT_MODEL and body["max_completion_tokens"] == 128
    assert body["response_format"] == {"type": "json_object"}
    assert body["stream"] is False and body["tool_choice"] == "none" and "tools" not in body
    assert len(body["messages"]) == 2 and [m["role"] for m in body["messages"]] == [
        "system",
        "user",
    ]
    assert (
        body["messages"][1]["content"]
        == "A fictional tile has a round edge and no corners. Return its shape."
    )
    assert KEY_CANARY not in request.content.decode() and KEY_CANARY not in caplog.text
    assert "fictional tile" not in caplog.text


@pytest.mark.parametrize(
    ("outcome", "code"),
    [
        (401, ErrorCode.CONFIGURATION_ERROR),
        (429, ErrorCode.RATE_LIMITED),
        (503, ErrorCode.PROVIDER_UNAVAILABLE),
        (httpx.ReadTimeout, ErrorCode.PROVIDER_TIMEOUT),
        (httpx.ConnectError, ErrorCode.PROVIDER_UNAVAILABLE),
        ("invalid-json", ErrorCode.INVALID_OUTPUT),
    ],
)
def test_groq_failures_are_typed_sanitized_and_never_retried(mock_groq, caplog, outcome, code):
    calls = []

    def respond(request):
        calls.append(request)
        if isinstance(outcome, int):
            return httpx.Response(
                outcome, json={"error": {"message": ERROR_CANARY}}, headers={"Retry-After": "1"}
            )
        if isinstance(outcome, str):
            return completion(ERROR_CANARY)
        raise outcome(ERROR_CANARY, request=request)

    mock_groq(respond)
    with caplog.at_level(logging.DEBUG):
        assert_error(run_groq(), code)
    assert len(calls) == 1 and calls[0].url.host == "api.groq.com"
    assert ERROR_CANARY not in caplog.text and KEY_CANARY not in caplog.text


@pytest.mark.parametrize(
    ("key", "budget", "code"),
    [
        (None, 8192, ErrorCode.CONFIGURATION_ERROR),
        (KEY_CANARY, 10, ErrorCode.INVALID_REQUEST),
    ],
)
def test_missing_credentials_or_too_small_input_budget_never_dispatches(
    mock_groq, key, budget, code
):
    mock_groq(lambda _request: pytest.fail("A preflight failure must not dispatch"))
    assert_error(run_groq(AISettings(max_input_tokens=budget), key=key), code)


@pytest.mark.parametrize(
    "config",
    [
        {"model_id": ERROR_CANARY},
        {"timeout_ms": 0},
        {"timeout_ms": 10_001},
        {"max_input_tokens": 8193},
        {"max_output_tokens": 513},
    ],
)
def test_rejects_unapproved_model_and_out_of_bounds_settings(config):
    with pytest.raises(ValidationError) as exc:
        AISettings(**config)
    assert ERROR_CANARY not in str(exc.value)


def test_the_exercise_has_no_http_endpoint():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.post("/api/v1/ai", json={"task": SYNTHETIC_SHAPE_TASK}).status_code == 404
        assert all(
            "ai" not in route.split("/") for route in client.get("/openapi.json").json()["paths"]
        )
