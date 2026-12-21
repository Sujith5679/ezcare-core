"""Focused Phase E privacy and actual isolated PostgreSQL checks."""

import asyncio
import json
import os
import time
from types import SimpleNamespace
from uuid import uuid4

import httpx2
import pytest

from ezcare_core.api.conversations import Save
from ezcare_core.api.errors import ServiceError
from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.chat import Supervisor
from ezcare_core.conversations import Conversations, PostgresConversations
from ezcare_core.hybrid_intake import HybridIntakeAgent
from ezcare_core.knowledge.answers.authorization import Denied, Snapshot
from ezcare_core.local_auth import SourceOwnerAuthorization
from ezcare_core.local_transport import DockerLocalTransport
from ezcare_core.phase_e_live import PIN, PhaseERuntime
from ezcare_core.supabase import Caller


def test_no_client_transcripts_or_reasoning_accepted():
    with pytest.raises(ValueError):
        Save.model_validate({"epoch": 1, "turns": [{"reasoning": "private"}]})


def test_patient_collection_capability_cannot_assess_or_draft():
    async def run():
        supervisor = Supervisor(intake=HybridIntakeAgent(None))
        result = await supervisor.reply_authorized(
            None,
            "Start synthetic intake",
            intake_allowed=True,
            intake_action="start",
            synthetic_consent=True,
        )
        assert result.kind == "intake" and not result.intake.clinical_use_enabled
        for action in ("triage", "draft"):
            with pytest.raises(ServiceError):
                await supervisor.reply_authorized(
                    None,
                    "SYNTHETIC summary",
                    intake_allowed=True,
                    intake_state=result.intake,
                    intake_action=action,
                )
        emergency = await supervisor.reply_authorized(
            None,
            "I cannot breathe",
            intake_allowed=True,
            intake_state=result.intake,
            intake_action="answer",
        )
        assert emergency.kind == "emergency"

    asyncio.run(run())


def test_temporary_source_authorization_binds_owned_active_profile():
    async def run():
        service = SyntheticIdentities(
            {"patient": str(uuid4()), "admin": str(uuid4()), "caregiver": str(uuid4())}
        )
        selected = {"id": str(uuid4()), "owned": True, "revision": 1}

        class Family:
            async def selection(self, caller, *, consent=False):
                assert consent
                return {"profile_id": selected["id"], "revision": 1}, selected

        service.family = Family()
        auth = SourceOwnerAuthorization(service)
        person = service.people["patient"][0]
        first = await auth.snapshot(Caller(person.token, person.claims), None)
        selected["id"] = str(uuid4())
        assert await auth.snapshot(Caller(person.token, person.claims), None) != first
        selected["owned"] = False
        with pytest.raises(Denied):
            await auth.snapshot(Caller(person.token, person.claims), None)
        for name in ("admin", "caregiver"):
            p = service.people[name][0]
            with pytest.raises(Denied):
                await auth.snapshot(Caller(p.token, p.claims), None)

    asyncio.run(run())


def test_archive_excludes_source_bodies_and_drafts():
    async def run():
        service = SyntheticIdentities({"patient": str(uuid4()), "doctor": str(uuid4())})
        person = service.people["patient"][0]
        caller = Caller(person.token, person.claims)
        payloads = []

        class Store:
            async def call(self, identity, profile, action, body=None):
                payloads.append((action, body))
                return {"revision": 1}

        turn = SimpleNamespace(
            turn_id=uuid4(),
            message="SYNTHETIC generate a draft",
            reply=SimpleNamespace(
                kind="clinical_draft",
                message="PRIVATE-DRAFT-CANARY",
                inference_origin="deterministic",
            ),
        )
        chat = SimpleNamespace(
            _find=lambda c: SimpleNamespace(turns=[turn], conversation_id=uuid4(), revision=1)
        )
        archive = Conversations(service, chat, Store())
        await archive.save(caller, 1)
        assert "PRIVATE-DRAFT-CANARY" not in str(payloads)
        assert payloads[0][1]["turns"][0]["source_content_retained"] is False
        doctor = service.people["doctor"][0]
        with pytest.raises(ServiceError):
            await archive.scope(Caller(doctor.token, doctor.claims))

    asyncio.run(run())


def test_local_transport_rejects_unapproved_hosts_before_processes():
    async def run():
        transport = DockerLocalTransport()
        async with httpx2.AsyncClient(transport=transport) as client:
            with pytest.raises(httpx2.ConnectError):
                await client.get("https://example.org/medical")
            with pytest.raises(httpx2.ConnectError):
                await client.get("http://127.0.0.1:9999/")

    asyncio.run(run())


def test_closed_live_batch_cannot_reopen_even_before_its_original_deadline(tmp_path):
    from ezcare_gateway import ErrorCode, ProviderFailure

    (tmp_path / "receipt.json").write_text(
        json.dumps(
            {
                "manifest_sha256": PIN,
                "model": "openai/gpt-oss-20b",
                "expires_epoch": time.time() + 300,
                "execution_closed": True,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ProviderFailure) as error:
        PhaseERuntime(
            authorization=PIN,
            free_tier_confirmed=True,
            model="openai/gpt-oss-20b",
            provider=object(),
            home=tmp_path,
        )
    assert error.value.code == ErrorCode.POLICY_BLOCKED


@pytest.mark.skipif(
    os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1",
    reason="Requires the existing isolated PostgreSQL fixture",
)
def test_actual_history_rls_consent_session_profile_and_deletion():
    async def run():
        store = PostgresConversations()
        actor, profile, cid = map(str, (uuid4(), uuid4(), uuid4()))
        identity = Snapshot(actor, str(uuid4()), "patient", "aal1", int(time.time()) + 300)
        pref = await store.call(identity, profile, "list")
        pref = await store.call(
            identity, profile, "consent", {"revision": pref["revision"], "enabled": True}
        )
        await store.call(
            identity,
            profile,
            "save",
            {
                "id": cid,
                "epoch": pref["revision"],
                "title": "SYNTHETIC history",
                "revision": 1,
                "turns": [{"user": "SYNTHETIC hello", "assistant": "Application help only"}],
            },
        )
        other = Snapshot(str(uuid4()), str(uuid4()), "patient", "aal1", identity.expires_at)
        with pytest.raises(ServiceError):
            await store.call(other, profile, "get", {"id": cid})
        with pytest.raises(ServiceError):
            await store.call(identity, str(uuid4()), "get", {"id": cid})
        doctor = Snapshot(actor, identity.session, "doctor", "aal2", identity.expires_at)
        with pytest.raises(ServiceError):
            await store.call(doctor, profile, "get", {"id": cid})
        expired = Snapshot(actor, identity.session, "patient", "aal1", int(time.time()) - 1)
        with pytest.raises(ServiceError):
            await store.call(expired, profile, "get", {"id": cid})
        fresh = Snapshot(actor, str(uuid4()), "patient", "aal1", identity.expires_at)
        assert (await store.call(fresh, profile, "get", {"id": cid}))[
            "title"
        ] == "SYNTHETIC history"
        await store.call(
            fresh, profile, "consent", {"revision": pref["revision"], "enabled": False}
        )
        with pytest.raises(ServiceError):
            await store.call(fresh, profile, "get", {"id": cid})

    asyncio.run(run())


@pytest.mark.skipif(
    os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1",
    reason="Requires the existing isolated PostgreSQL fixture",
)
def test_saved_history_merges_windows_without_duplicates_or_partial_overflow():
    async def run():
        store = PostgresConversations()
        actor, profile, cid = map(str, (uuid4(), uuid4(), uuid4()))
        identity = Snapshot(actor, str(uuid4()), "patient", "aal1", int(time.time()) + 300)
        pref = await store.call(identity, profile, "list")
        pref = await store.call(
            identity, profile, "consent", {"revision": pref["revision"], "enabled": True}
        )
        turns = [{"id": str(uuid4()), "user": f"SYNTHETIC exchange {n}"} for n in range(33)]

        async def save(window, revision):
            return await store.call(
                identity,
                profile,
                "save",
                {
                    "id": cid,
                    "epoch": pref["revision"],
                    "title": "SYNTHETIC merge",
                    "revision": revision,
                    "turns": window,
                },
            )

        try:
            await save(turns[:8], 1)
            window = [{**turns[6], "user": "SYNTHETIC corrected wording"}, *turns[7:14]]
            await save(window, 2)
            await save(window, 2)
            retained = (await store.call(identity, profile, "get", {"id": cid}))["turns"]
            assert [t["id"] for t in retained] == [t["id"] for t in turns[:14]]
            assert retained[6]["user"] == "SYNTHETIC corrected wording"
            await save(turns[14:32], 3)
            with pytest.raises(ServiceError):
                await save(turns[32:], 4)
            assert len((await store.call(identity, profile, "get", {"id": cid}))["turns"]) == 32
        finally:
            await store.call(
                identity,
                profile,
                "consent",
                {
                    "revision": pref["revision"],
                    "enabled": False,
                },
            )

    asyncio.run(run())
