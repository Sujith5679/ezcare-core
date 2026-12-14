"""G integration: real HTTP/graphs/Gateway contracts, fictional retrieval and providers."""

import asyncio
from uuid import uuid4

import httpx
import httpx2
import pytest
from ezcare_gateway import ErrorCode, ProviderFailure
from fastapi.testclient import TestClient
from test_grounded_answers import FixtureProvider, FixtureRetrieval, setup

from ezcare_core.chat import ChatMessage, ChatService, Supervisor
from ezcare_core.config import Settings
from ezcare_core.main import create_app
from ezcare_core.private_chat_demo import SimulatedStaff, demo_app


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    async def reject(*args, **kwargs):
        pytest.fail("G verification attempted network I/O")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", reject)
    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", reject)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)


def app_for(agent, service, *, enabled=True):
    return create_app(
        Settings(_env_file=None),
        supabase_service=service,
        knowledge_factory=(lambda _: agent) if enabled else None,
    )


def send(client, service, history, text):
    return client.post(
        "/api/v1/chat/messages",
        headers={"Authorization": f"Bearer {service.caller.bearer}"},
        json={
            "conversation_id": history["conversation_id"],
            "revision": history["revision"],
            "turn_id": str(uuid4()),
            "message": text,
        },
    )


def history(client, service):
    return client.get("/api/v1/chat", headers={"Authorization": f"Bearer {service.caller.bearer}"})


def test_http_supervisor_f_e5_gateway_and_follow_up_with_no_replay():
    agent, service, retrieval, provider = setup()
    with TestClient(app_for(agent, service)) as client:
        initial = history(client, service).json()
        response = send(client, service, initial, "What is asthma?")
        assert response.status_code == 200
        turn = response.json()["turns"][0]
        result = turn["reply"]["knowledge"]
        assert turn["reply"]["kind"] == "medical_knowledge"
        assert result["status"] == "completed" and result["patient_delivery_enabled"] is False
        assert result["answer"]["statements"][0]["citation_id"] == result["citations"][0]["id"]
        assert "not children" in result["answer"]["statements"][0]["text"]
        replay = client.post(
            "/api/v1/chat/messages",
            json={
                **{k: turn[k] for k in ("turn_id", "revision", "message")},
                "conversation_id": initial["conversation_id"],
            },
            headers={"Authorization": f"Bearer {service.caller.bearer}"},
        )
        assert replay.json() == response.json() and provider.calls == 1
        follow = send(client, service, response.json(), "What about precautions?")
        assert (
            follow.status_code == 200
            and follow.json()["turns"][-1]["reply"]["knowledge"]["status"] == "completed"
        )
        assert retrieval.calls[-1].query == "About asthma: What about precautions?"
        assert len(retrieval.calls) == provider.calls == 2
        assert history(client, service).json() == follow.json()
        changed = send(client, service, follow.json(), "What is diabetes?").json()
        unrelated = send(client, service, changed, "What about precautions?").json()
        assert unrelated["turns"][-1]["reply"]["kind"] != "medical_knowledge"
        assert provider.calls == 2


@pytest.mark.parametrize(
    "role,aal,enabled,expected",
    [
        ("patient", "aal1", True, 200),
        ("doctor", "aal1", True, 403),
        ("doctor", "aal2", False, 403),
        ("admin", "aal2", True, 200),
    ],
)
def test_http_role_mfa_and_feature_gates(role, aal, enabled, expected):
    agent, service, retrieval, provider = setup(role=role, aal=aal)
    with TestClient(app_for(agent, service, enabled=enabled)) as client:
        initial = history(client, service)
        assert initial.status_code == expected
        if role == "patient":
            reply = send(client, service, initial.json(), "What is asthma?").json()["turns"][0][
                "reply"
            ]
            assert reply["kind"] == "capability_unavailable" and reply["knowledge"] is None
        assert not retrieval.calls and provider.calls == 0


@pytest.mark.parametrize(
    "text,kind,status",
    [
        ("What is asthma? I cannot breathe", "emergency", None),
        ("What is asthma? Prescribe treatment for me", "medical_knowledge", "denied"),
        ("What is asthma? " + "a" * 400, "medical_knowledge", "invalid"),
    ],
)
def test_emergency_personalized_and_oversized_questions_do_not_use_tools(text, kind, status):
    agent, service, retrieval, provider = setup()
    with TestClient(app_for(agent, service)) as client:
        reply = send(client, service, history(client, service).json(), text).json()["turns"][-1][
            "reply"
        ]
        assert reply["kind"] == kind
        if status:
            assert reply["knowledge"]["status"] == status
        assert not retrieval.calls and provider.calls == 0


def test_downgraded_role_cannot_replay_or_fetch_prior_medical_history():
    agent, service, _, _ = setup()
    with TestClient(app_for(agent, service)) as client:
        old = send(client, service, history(client, service).json(), "What is asthma?").json()
        service.role = "patient"
        assert send(client, service, old, "What is asthma?").status_code == 403
        fresh = history(client, service).json()
        assert fresh["turns"] == [] and fresh["conversation_id"] != old["conversation_id"]


def test_client_cannot_supply_profile_or_medical_authorization_state():
    agent, service, retrieval, provider = setup()
    with TestClient(app_for(agent, service)) as client:
        initial = history(client, service).json()
        response = client.post(
            "/api/v1/chat/messages",
            headers={"Authorization": f"Bearer {service.caller.bearer}"},
            json={
                "conversation_id": initial["conversation_id"],
                "revision": 0,
                "turn_id": str(uuid4()),
                "message": "What is asthma?",
                "active_profile_id": str(uuid4()),
                "medical_allowed": True,
            },
        )
        assert response.status_code == 422
        assert not retrieval.calls and provider.calls == 0


def test_revocation_after_provider_discards_complete_answer():
    agent, service, _, provider = setup()

    def revoke(request):
        service.role = "patient"
        return {"disposition": "answer", "evidence_ids": [request.context[0].id]}

    provider.output = revoke
    with TestClient(app_for(agent, service)) as client:
        result = send(client, service, history(client, service).json(), "What is asthma?")
        assert result.status_code == 403
        assert history(client, service).json()["turns"] == []


@pytest.mark.parametrize(
    "output,status",
    [
        ({"disposition": "answer", "evidence_ids": ["fabricated"]}, "unavailable"),
        (ProviderFailure(ErrorCode.PROVIDER_TIMEOUT), "timeout"),
    ],
)
def test_bad_provider_output_or_failure_never_releases_medical_content(output, status):
    agent, service, _, _ = setup(provider=FixtureProvider(output))
    with TestClient(app_for(agent, service)) as client:
        reply = send(client, service, history(client, service).json(), "What is asthma?").json()[
            "turns"
        ][-1]["reply"]
        assert reply["knowledge"]["status"] == status
        assert reply["knowledge"]["answer"] is None and reply["knowledge"]["citations"] == []


def test_cancellation_reaches_f_and_leaves_no_partial_turn():
    async def exercise():
        entered = asyncio.Event()

        class Waiting(FixtureRetrieval):
            async def retrieve(self, request, check, deadline, stop):
                self.stop = stop
                entered.set()
                await asyncio.Future()

        retrieval = Waiting()
        agent, service, _, _ = setup(retriever=retrieval)
        chat = ChatService(Supervisor(knowledge=agent))
        initial = chat.history(service.caller, medical_allowed=True)

        async def allowed():
            return None

        message = ChatMessage(
            conversation_id=initial.conversation_id,
            turn_id=uuid4(),
            revision=0,
            message="What is asthma?",
        )
        task = asyncio.create_task(
            chat.reply(service.caller, message, allowed, medical_allowed=True)
        )
        await asyncio.wait_for(entered.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert retrieval.stop.is_set()
        assert not chat.history(service.caller, medical_allowed=True).turns
        chat.close()

    asyncio.run(exercise())


def test_explicit_demo_attach_source_answer_missing_evidence_and_logout():
    service = SimulatedStaff()
    headers = {"Authorization": f"Bearer {service.token}"}
    with TestClient(demo_app(service)) as client:
        assert (
            client.post(
                "/api/v1/auth/session", headers={"Authorization": "Bearer invalid"}
            ).status_code
            == 401
        )
        session = client.post("/api/v1/auth/session", headers=headers)
        assert session.status_code == 200 and session.json()["account"]["assurance_level"] == "aal2"
        initial = client.get("/api/v1/chat", headers=headers).json()
        for message, status in [
            ("What is asthma?", "completed"),
            ("What is asthma? missing evidence", "abstained"),
        ]:
            response = client.post(
                "/api/v1/chat/messages",
                headers=headers,
                json={
                    "conversation_id": initial["conversation_id"],
                    "revision": initial["revision"],
                    "turn_id": str(uuid4()),
                    "message": message,
                },
            )
            assert response.status_code == 200
            initial = response.json()
            assert initial["turns"][-1]["reply"]["knowledge"]["status"] == status
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
        assert client.get("/api/v1/chat", headers=headers).status_code == 401


def test_application_shutdown_closes_owned_retrieval_adapter():
    agent, service, retrieval, _ = setup()
    closed = []
    retrieval.close = lambda: closed.append(True)
    with TestClient(app_for(agent, service)):
        assert not closed
    assert closed == [True]
