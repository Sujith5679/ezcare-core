"""Mocked integration/safety checks. These are never reported as actual Groq execution."""

import asyncio
import json
import time
from uuid import uuid4

import pytest
from ezcare_gateway import (
    CONTRACT_VERSION,
    ErrorCode,
    Gateway,
    GatewayRequest,
    ProviderFailure,
    ProviderResult,
)
from fastapi.testclient import TestClient

from ezcare_core.hybrid_intake import HybridIntakeAgent, candidates
from ezcare_core.phase_c.application import application
from ezcare_core.phase_c.retrieval import E5Configuration, may_share
from ezcare_core.phase_c.runtime import PIN, LiveRuntime
from ezcare_core.private_chat_demo import SimulatedStaff


class InjectedProvider:
    name = "groq"

    def __init__(self, fault=None):
        self.fault, self.calls = fault, []

    def prepare(self, request, settings):
        async def invoke(seconds):
            self.calls.append(request)
            if self.fault:
                raise self.fault
            if request.task == "clinical_intake_extract":
                text = json.loads(request.messages[1].content)["utterance"]
                output = {
                    "extracts": [e.model_dump(mode="json") for e in candidates(text, None)],
                    "question_field": None,
                }
            elif request.task == "grounded_medical_knowledge":
                output = {"disposition": "answer", "evidence_ids": [c.id for c in request.context]}
            elif request.task == "chat_intent_live":
                output = {"intent": "application_assistance"}
            else:
                output = {"message": "Hello! I can help you explore the synthetic intake panel."}
            return ProviderResult(output, 40, 20)

        return invoke

    async def __aexit__(self, *args):
        pass


def runtime(tmp_path, provider=None):
    r = LiveRuntime(
        authorization=PIN,
        free_tier_confirmed=True,
        provider=provider or InjectedProvider(),
        home=tmp_path,
    )
    # Test-only pacing avoids waiting; production reads the unchanged pinned manifest.
    r.policy = {**r.policy, "limits": {**r.policy["limits"], "minimum_interval_seconds": 0}}
    return r


@pytest.mark.parametrize(
    "authorization,free,model",
    [("wrong", True, None), (PIN, False, None), (PIN, True, "openai/gpt-oss-120b")],
)
def test_permit_free_plan_and_model_switch_are_closed(tmp_path, authorization, free, model):
    with pytest.raises((ValueError, ProviderFailure)):
        LiveRuntime(
            authorization=authorization,
            free_tier_confirmed=free,
            model=model,
            provider=InjectedProvider(),
            home=tmp_path,
        )


def request(text="SYNTHETIC hello"):
    return GatewayRequest(
        contract_version=CONTRACT_VERSION,
        request_id=str(uuid4()),
        task="synthetic_conversation",
        messages=[{"role": "user", "content": text}],
        output_schema={
            "type": "object",
            "properties": {"message": {"type": "string"}},
            "required": ["message"],
            "additionalProperties": False,
        },
    )


def test_durable_reservation_expiry_and_secret_free_metrics(tmp_path):
    r = runtime(tmp_path)
    result = asyncio.run(
        Gateway(
            r.settings("phase-c"), r, request_hook=lambda _: True, response_hook=lambda *_: True
        ).run(request())
    )
    assert result.status == "ok"
    data = r._read()
    assert len(data["calls"]) == 1 and data["calls"][0]["input_tokens"] == 40
    assert "SYNTHETIC hello" not in r.path.read_text(encoding="utf-8")
    data["expires_epoch"] = time.time() - 1
    r._save(data)
    with pytest.raises(ProviderFailure):
        r.check()


@pytest.mark.parametrize(
    "text",
    ["synthetic@example.test", "profile_id: synthetic", "12345678-1234-1234-1234-123456789abc"],
)
def test_identifiers_and_raw_record_keys_never_reach_provider(tmp_path, text):
    provider = InjectedProvider()
    r = runtime(tmp_path, provider)
    with pytest.raises(ProviderFailure):
        r.prepare(request(text), r.settings("phase-c"))
    assert not provider.calls


def test_private_app_live_tasks_grounding_intake_and_emergency(tmp_path):
    provider = InjectedProvider()
    r = runtime(tmp_path, provider)
    staff = SimulatedStaff()
    with TestClient(application(r, staff)) as client:
        headers = {"Authorization": "Bearer " + staff.token}
        history = client.get("/api/v1/chat", headers=headers).json()

        def send(text, **fields):
            nonlocal history
            result = client.post(
                "/api/v1/chat/messages",
                headers=headers,
                json=dict(
                    conversation_id=history["conversation_id"],
                    revision=history["revision"],
                    turn_id=str(uuid4()),
                    message=text,
                    **fields,
                ),
            )
            assert result.status_code == 200, result.status_code
            history = result.json()
            return history["turns"][-1]["reply"]

        assert history["inference_mode"] == "live_groq"
        reply = send("SYNTHETIC hello, how can I use this app?")
        assert reply["kind"] == "conversation" and reply["inference_origin"] == "live_groq"
        reply = send("What is asthma? SYNTHETIC learning card")
        assert reply["knowledge"]["answer"] and reply["knowledge"]["usage"]["input_tokens"] == 40
        send("Start synthetic intake", intake_action="start", synthetic_consent=True)
        reply = send("SYNTHETIC headache since breakfast", intake_action="answer")
        assert reply["intake"]["extraction_mode"] == "gateway_assisted"
        count = len(provider.calls)
        reply = send("I cannot breathe")
        assert reply["kind"] == "emergency" and len(provider.calls) == count


def test_rate_limit_never_retries_or_fabricates_success(tmp_path):
    p = InjectedProvider(ProviderFailure(ErrorCode.RATE_LIMITED, transient=True, retry_after=10))
    r = runtime(tmp_path, p)
    result = asyncio.run(
        Gateway(
            r.settings("phase-c"), r, request_hook=lambda _: True, response_hook=lambda *_: True
        ).run(request())
    )
    assert result.status == "error" and result.error.code == ErrorCode.RATE_LIMITED
    assert len(p.calls) == 1 and r._read()["calls"][0]["status"] == "RATE_LIMITED"


def test_intake_failure_preserves_deterministic_facts(tmp_path):
    r = runtime(tmp_path, InjectedProvider(ProviderFailure(ErrorCode.PROVIDER_UNAVAILABLE)))
    agent = HybridIntakeAgent(r)
    state = agent.advance(None, "start", action="start")
    state = asyncio.run(agent.advance_async(state, "SYNTHETIC cough since yesterday"))
    assert state.extraction_mode == "fallback" and state.facts["symptoms"].value


def test_e5_and_external_sharing_are_separate_closed_gates(tmp_path):
    with pytest.raises(PermissionError):
        E5Configuration(tmp_path).adapter(retrieval_authorized=True)
    from ezcare_core.private_chat_demo import fixture_response

    citation = fixture_response().evidence[0].citation
    assert not may_share(citation, {})
    assert not may_share(
        citation,
        {
            (citation.span.document, citation.span.version): {
                "provider": "groq",
                "external_sharing": True,
                "collection": "medical_qa_discussion",
            }
        },
    )


def test_call_cap_survives_restart_and_cannot_renew_permit(tmp_path):
    r = runtime(tmp_path)
    data = r._read()
    data["calls"] = [dict(started_epoch=0, status="unknown") for _ in range(24)]
    r._save(data)
    provider = InjectedProvider()
    restarted = runtime(tmp_path, provider)
    result = asyncio.run(
        Gateway(
            restarted.settings("phase-c"),
            restarted,
            request_hook=lambda _: True,
            response_hook=lambda *_: True,
        ).run(request())
    )
    assert result.status == "error" and result.error.code == ErrorCode.POLICY_BLOCKED
    assert not provider.calls and restarted._read()["expires_epoch"] == data["expires_epoch"]


def test_cancellation_preserves_unknown_reservation_without_retry(tmp_path):
    started = asyncio.Event()

    class Blocking(InjectedProvider):
        def prepare(self, request, settings):
            async def wait(seconds):
                started.set()
                await asyncio.Event().wait()

            return wait

    r = runtime(tmp_path, Blocking())

    async def check():
        task = asyncio.create_task(
            Gateway(
                r.settings("phase-c"), r, request_hook=lambda _: True, response_hook=lambda *_: True
            ).run(request())
        )
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(check())
    calls = r._read()["calls"]
    assert len(calls) == 1 and calls[0]["status"] == "cancelled_or_unknown"
