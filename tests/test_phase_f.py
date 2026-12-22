"""Targeted Phase F fixes; reuse the existing domain stores and fixtures."""

import asyncio
import io
import os
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.conversations import Conversations, PostgresConversations
from ezcare_core.knowledge.answers.authorization import Snapshot


def test_archive_exact_target_rejects_stale_conversation_before_storage():
    current = SimpleNamespace(conversation_id=uuid4(), revision=3)
    chat = SimpleNamespace(_find=lambda _: current)
    archive = Conversations(None, chat, None)

    async def run():
        for cid, revision in ((uuid4(), 3), (current.conversation_id, 2)):
            with pytest.raises(ServiceError) as error:
                await archive.save(None, 1, conversation_id=cid, revision=revision)
            assert error.value.failure is Failure.CHAT_CHANGED

    asyncio.run(run())


@pytest.mark.skipif(
    os.getenv("EZCARE_TEST_CLINICAL_MEMORY") != "1", reason="Isolated synthetic PostgreSQL required"
)
def test_actual_optional_autosave_revocation_deletion_and_profile_isolation():
    async def run():
        store = PostgresConversations()
        actor, profile, cid = (str(uuid4()) for _ in range(3))
        identity = Snapshot(actor, str(uuid4()), "patient", "aal1", int(time.time()) + 300)
        pref = await store.call(identity, profile, "list")
        assert not pref["automatic"] and not pref["enabled"]
        with pytest.raises(ServiceError):
            await store.call(
                identity,
                profile,
                "automatic",
                {"enabled": True, "revision": pref["revision"], "confirmed": True},
            )
        pref = await store.call(
            identity, profile, "consent", {"enabled": True, "revision": pref["revision"]}
        )
        epoch = pref["revision"]
        with pytest.raises(ServiceError):
            await store.call(
                identity,
                profile,
                "automatic",
                {"enabled": True, "revision": epoch, "confirmed": False},
            )
        pref = await store.call(
            identity, profile, "automatic", {"enabled": True, "revision": epoch, "confirmed": True}
        )
        body = {
            "id": cid,
            "epoch": pref["revision"],
            "revision": 1,
            "title": "SYNTHETIC autosave",
            "automatic": True,
            "turns": [
                {
                    "id": str(uuid4()),
                    "user": "SYNTHETIC public app help",
                    "assistant": "Application help",
                }
            ],
        }
        try:
            with pytest.raises(ServiceError):
                await store.call(identity, profile, "save", {**body, "epoch": epoch})
            await store.call(identity, profile, "save", body)
            fresh = Snapshot(actor, str(uuid4()), "patient", "aal1", identity.expires_at)
            assert (await store.call(fresh, profile, "list"))["automatic"]
            assert (await store.call(fresh, profile, "get", {"id": cid}))["turns"] == body["turns"]
            with pytest.raises(ServiceError):
                await store.call(fresh, str(uuid4()), "get", {"id": cid})
            await store.call(fresh, profile, "delete", {"id": cid})
            with pytest.raises(ServiceError):
                await store.call(fresh, profile, "save", {**body, "revision": 2})
            assert not (await store.call(fresh, profile, "list"))["conversations"]
            # An explicit manual save is a new user action, not automatic revival.
            await store.call(fresh, profile, "save", {**body, "automatic": False})
            pref = await store.call(
                fresh,
                profile,
                "automatic",
                {"enabled": False, "revision": pref["revision"], "confirmed": True},
            )
            assert pref["enabled"] and not pref["automatic"]
            pref = await store.call(
                fresh, profile, "consent", {"enabled": False, "revision": pref["revision"]}
            )
            assert not pref["automatic"] and not pref["conversations"]
            pref = await store.call(
                fresh, profile, "consent", {"enabled": True, "revision": pref["revision"]}
            )
            assert not pref["automatic"] and not pref["conversations"]
        finally:
            latest = await store.call(identity, profile, "list")
            await store.call(
                identity, profile, "consent", {"enabled": False, "revision": latest["revision"]}
            )

    asyncio.run(run())


def test_new_permit_counters_and_closure_do_not_reopen_old_scopes(tmp_path):
    from ezcare_core.phase_f.permit import PIN, Permit

    with pytest.raises(PermissionError):
        Permit("old-or-unapproved", home=tmp_path)
    permit = Permit(PIN, home=tmp_path)
    permit.count("query_embeddings", 24)
    with pytest.raises(PermissionError):
        permit.count("query_embeddings")
    permit.close_execution()
    with pytest.raises(PermissionError):
        Permit(PIN, home=tmp_path).check()


def test_historical_topics_include_human_aliases_without_source_scope_expansion():
    from ezcare_core.phase_f.application import historical_topics

    topics = historical_topics(
        {
            "sources": [{"source": {"document_id": "synthetic:one"}}],
            "bindings": [{"focus": "common-cold"}, {"focus": "fever"}, {"focus": "fever"}],
        }
    )
    assert len(topics) == 2
    assert topics[0].aliases == ("common-cold", "common cold")
    assert all(topic.sources == ("synthetic:one",) for topic in topics)


def test_composite_sources_preserve_the_history_execution_lease():
    from ezcare_core.phase_f.application import SourceRouter

    permit = object()
    source = SimpleNamespace(close=lambda: None)
    combined = SourceRouter(source, permit=permit)
    assert combined.permit is permit
    combined.close()


@pytest.mark.parametrize("method,attempts", [("GET", 2), ("POST", 1), ("PUT", 1), ("DELETE", 1)])
def test_local_connection_recovery_is_bounded_and_never_replays_mutations(
    monkeypatch, method, attempts
):
    import httpx2

    from ezcare_core.local_transport import DockerLocalTransport

    class Process:
        def __init__(self, response):
            self.stdin = io.BytesIO()
            self.stdout = io.BytesIO(response)
            self.stderr = io.BytesIO()

        def poll(self):
            return None

        def kill(self):
            pass

        def wait(self, **_):
            return 0

    processes = []

    def spawn(*_, **__):
        response = (
            b""
            if not processes
            else b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n{}"
        )
        process = Process(response)
        processes.append(process)
        return process

    monkeypatch.setattr("ezcare_core.local_transport.subprocess.Popen", spawn)

    async def run():
        transport = DockerLocalTransport()
        transport.verified = True
        async with httpx2.AsyncClient(transport=transport) as client:
            if method == "GET":
                assert (
                    await client.request(method, "http://127.0.0.1:55324/fixture")
                ).status_code == 200
            else:
                with pytest.raises(httpx2.ConnectError):
                    await client.request(method, "http://127.0.0.1:55324/fixture")

    asyncio.run(run())
    assert len(processes) == attempts


@pytest.mark.skipif(
    os.getenv("EZCARE_TEST_CLINICAL_MEMORY") != "1", reason="Isolated synthetic PostgreSQL required"
)
def test_parent_profile_withdrawal_erases_archive_and_never_revives_autosave():
    from ezcare_core.family.store import PostgresFamilyStore

    async def run():
        identity = Snapshot(str(uuid4()), str(uuid4()), "patient", "aal1", int(time.time()) + 300)
        pid = str(uuid4())
        family, history = PostgresFamilyStore(), PostgresConversations()
        state = await family.call(identity, None, "register", {"default_profile": pid})
        await family.call(
            identity,
            pid,
            "select",
            {
                "profile_id": pid,
                "expected_revision": state["selection_revision"],
                "confirmed": True,
            },
        )

        async def consent(revision, granted):
            return await family.call(
                identity,
                pid,
                "consent",
                {
                    "profile_id": pid,
                    "expected_revision": revision,
                    "granted": granted,
                    "confirmed": True,
                    "operation_id": str(uuid4()),
                },
            )

        await consent(0, True)
        pref = await history.call(identity, pid, "consent", {"revision": 0, "enabled": True})
        pref = await history.call(
            identity,
            pid,
            "automatic",
            {"revision": pref["revision"], "enabled": True, "confirmed": True},
        )
        await history.call(
            identity,
            pid,
            "save",
            {
                "id": str(uuid4()),
                "epoch": pref["revision"],
                "revision": 1,
                "title": "SYNTHETIC profile archive",
                "turns": [{"id": str(uuid4()), "user": "SYNTHETIC source narrative"}],
                "automatic": True,
            },
        )
        await consent(1, False)
        with pytest.raises(ServiceError):
            await history.call(identity, pid, "list")
        await consent(2, True)
        fresh = await history.call(identity, pid, "list")
        assert not fresh["automatic"] and not fresh["enabled"] and not fresh["conversations"]
        assert fresh["revision"] > pref["revision"]

    asyncio.run(run())


def test_official_directory_keeps_unknown_coordinates_fees_and_credentials():
    from ezcare_core.discovery.official_html import official_html_records

    rows = official_html_records(
        b"<table><tr><th>S.NO</th><th>NAME OF HOSPITAL</th><th>ADDRESS</th><th>CONTACT NO</th></tr><tr><td>1</td><td>SYNTHETIC Hospital</td><td>SYNTHETIC Road</td><td>Unknown</td></tr></table>",
        int(time.time()),
    )
    assert len(rows) == 1
    assert rows[0].phone is rows[0].latitude is rows[0].longitude is None
    assert rows[0].consultation_fee_inr is rows[0].credentials is None
    assert rows[0].sources[0].origin == "official"


def test_public_transport_enforces_whole_call_deadline():
    import httpx2

    from ezcare_core.phase_d.public import PublicSources

    class Permit:
        policy = {
            "public_network": {
                "requests": [{"method": "GET", "url": "https://example.test/data"}],
                "timeout_seconds": 0.02,
            }
        }

        def consume(self, *args):
            pass

        def charge(self, *args):
            pass

        def public_result(self, *args, **kwargs):
            self.outcome = args[1]

    permit = Permit()

    async def slow(_request):
        await asyncio.sleep(0.2)
        return httpx2.Response(200, content=b"public fictional source")

    async def run():
        source = PublicSources(permit, transport=httpx2.MockTransport(slow))
        with pytest.raises(ValueError):
            await source.fetch("https://example.test/data")
        assert permit.outcome == "timeout"

    asyncio.run(run())


def test_short_rotated_and_adjacent_synthetic_tables_remain_literal():
    from PIL import Image

    from ezcare_core.documents.analysis import fields
    from ezcare_core.documents.contracts import Extraction, Page
    from ezcare_core.documents.ocr import TesseractOCR, executable
    from scripts.phase_f_ocr import fixtures

    if executable() is None:
        pytest.skip("Local OCR installation required")
    for name, path, _, _, _ in fixtures():
        if name not in {"rotated", "two_columns"}:
            continue
        with Image.open(path) as image:
            page = Page.model_validate(TesseractOCR().image(image, 1))
        findings = fields(Extraction(sha256="synthetic", pages=(page,)))[0]
        assert len(findings) == (4 if name == "two_columns" else 2)
        assert {f.value.text for f in findings} == {"8.25", "0.25"}
        assert all(f.comparison == "not_compared" for f in findings)
        if name == "rotated":
            assert page.rotation == 90
