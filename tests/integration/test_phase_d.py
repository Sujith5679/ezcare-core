"""Focused Phase D checks with synthetic evidence and mocked network/providers only."""

import asyncio
import json
import time

import httpx2
import pytest
from ezcare_gateway import Gateway, GatewayRequest
from test_phase_c import InjectedProvider

from ezcare_core.documents.analysis import compare
from ezcare_core.hybrid_intake import HybridIntakeAgent, candidates
from ezcare_core.knowledge.answers.contracts import Statement
from ezcare_core.monitoring.recovery_rules import summarize
from ezcare_core.phase_d.permit import PIN, IntelligenceRuntime, Permit
from ezcare_core.phase_d.public import PublicSources
from ezcare_core.phase_d.retrieval import rewrites
from ezcare_core.phase_d.synthesis import anchored


@pytest.mark.parametrize(
    "claim,quote,valid",
    [
        ("According to the source, absorption is a process.", "Absorption is a process.", True),
        ("Absorption always cures disease.", "Absorption is a process.", False),
        ("The process works.", "The process may not work.", False),
        ("The source reports 20 participants.", "The source reports 10 participants.", False),
        ("Absorption is not a process.", "Absorption is a process.", False),
    ],
)
def test_claims_preserve_entities_quantities_and_qualifiers(claim, quote, valid):
    assert anchored(claim, quote) is valid


def test_phase_c_authorization_cannot_open_phase_d(tmp_path):
    from ezcare_core.phase_c.runtime import PIN as old_pin

    with pytest.raises(PermissionError):
        Permit(old_pin, home=tmp_path)


def test_local_budget_is_durable_and_separate_from_groq_sharing(tmp_path):
    p = Permit(PIN, home=tmp_path)
    assert p.read()["expires"] is None
    p.consume("local")
    data = p.read()
    data["local_queries"] = 80
    p.save(data)
    with pytest.raises(PermissionError):
        Permit(PIN, home=tmp_path).consume("local")
    assert p.read()["expires"] == data["expires"]
    runtime = IntelligenceRuntime(
        authorization=PIN,
        free_tier_confirmed=True,
        provider=InjectedProvider(),
        home=tmp_path / "groq",
    )
    with pytest.raises(PermissionError):
        runtime.allow_context([dict(id="source", text="Public source")])


def test_external_sharing_requires_current_dispatch_authority(tmp_path):
    provider = InjectedProvider()
    runtime = IntelligenceRuntime(
        authorization=PIN,
        free_tier_confirmed=True,
        provider=provider,
        home=tmp_path,
        share_sources=True,
    )
    request = GatewayRequest(
        contract_version="0.1",
        request_id="dispatch-test",
        task="grounded_explain",
        messages=[dict(role="user", content="Public source educational explanation")],
        context=[dict(id="source", text="Public absorption reference")],
        output_schema=dict(
            type="object",
            properties={"message": {"type": "string"}},
            required=["message"],
            additionalProperties=False,
        ),
    )
    runtime.allow_context([dict(id="source", text="Public absorption reference")])

    async def deny():
        return False

    runtime.request_checks[request.request_id] = deny
    result = asyncio.run(
        Gateway(
            runtime.settings("phase-d"),
            runtime,
            request_hook=lambda _: True,
            response_hook=lambda *_: True,
        ).run(request)
    )
    assert result.status == "error" and not provider.calls and not runtime._read()["calls"]


def test_public_failure_diagnostics_and_no_repeat(tmp_path):
    calls = []

    def respond(request):
        calls.append(request)
        return httpx2.Response(429, content=b"untrusted body never exposed")

    permit = Permit(PIN, home=tmp_path)
    source = PublicSources(permit, transport=httpx2.MockTransport(respond))
    url = "https://rxnav.nlm.nih.gov/REST/version.json"
    with pytest.raises(ValueError):
        asyncio.run(source.fetch(url))
    with pytest.raises(PermissionError):
        asyncio.run(source.fetch(url))
    assert len(calls) == 1
    row = permit.read()["public_requests"][0]
    assert row["status"] == "rate_limited" and row["http_status"] == 429
    assert "untrusted" not in json.dumps(row)


def test_multi_symptom_negation_and_contextual_question():
    text = "No fever or cough, but my head hurts since breakfast"
    extracted = candidates(text, None)
    assert [(text[e.start : e.end], e.assertion) for e in extracted if e.field == "symptoms"] == [
        ("fever", "absent"),
        ("cough", "absent"),
        ("head hurts", "present"),
    ]
    agent = HybridIntakeAgent()
    state = agent.advance(None, "start", action="start")
    state = asyncio.run(agent.advance_async(state, "SYNTHETIC headache since breakfast"))
    assert state.facts["symptoms"].value and state.question


def test_labelled_intake_does_not_spend_a_model_call():
    class Forbidden:
        name = "offline_intake"

        def prepare(self, *_):
            pytest.fail("Labelled deterministic fields should not dispatch inference")

    agent = HybridIntakeAgent(Forbidden())
    state = agent.advance(None, "start", action="start")
    state = asyncio.run(
        agent.advance_async(
            state, "symptoms: SYNTHETIC cough; onset: today; duration: one hour; severity: mild"
        )
    )
    assert state.model_calls == 0 and state.facts["duration"].value


def test_scientific_number_and_ambiguous_comma_stay_literal():
    assert (
        compare("1.2e3", "unit/L", "1000 - 1400", ocr=False, qualified=False)[0]
        == "within_report_range"
    )
    assert (
        compare("1,200", "unit/L", "1000 - 1400", ocr=False, qualified=False)[0] == "not_compared"
    )
    assert compare("1.2e3", "unit/L", "1000 - 1400", ocr=True, qualified=False)[0] == "not_compared"


def test_latest_recovery_observation_is_not_lost():
    observations = [
        dict(
            id=f"o-{n}",
            job_id=f"j-{n}",
            recorded_at=f"2026-12-18T10:{n:02}:00Z",
            status="completed",
            answers={"progress": "worse" if n == 19 else "same"},
        )
        for n in range(20)
    ]
    value = summarize({"observations": observations})
    assert value["reported_status"] == "reported_deterioration" and value["history_truncated"]
    assert value["timeline"][-1]["observation_id"] == "o-19"


def test_plain_extract_serialization_keeps_legacy_content_hash_shape():
    value = Statement(text="Original source text", citation_id="source", required_context=())
    assert set(value.model_dump()) == {"text", "citation_id", "required_context"}
    assert rewrites("How medicines move")[-1]


def test_global_permit_expiry_also_blocks_groq_after_later_start(tmp_path):
    permit = Permit(PIN, home=tmp_path)
    permit.start()
    data = permit.read()
    data["expires"] = time.time() - 1
    permit.save(data)
    with pytest.raises(PermissionError):
        IntelligenceRuntime(
            authorization=PIN, free_tier_confirmed=True, provider=InjectedProvider(), home=tmp_path
        )


def test_official_pdf_cannot_bypass_robots_at_transport_layer(tmp_path):
    from ezcare_core.discovery.adapters import OFFICIAL

    calls = []

    def respond(request):
        calls.append(request)
        return httpx2.Response(200, content=b"not used")

    permit = Permit(PIN, home=tmp_path)
    source = PublicSources(permit, transport=httpx2.MockTransport(respond))
    with pytest.raises(PermissionError):
        asyncio.run(source.fetch(OFFICIAL))
    assert not calls and not permit.read()["public_requests"]


def test_negated_severity_is_not_promoted_to_positive_fact():
    agent = HybridIntakeAgent()
    state = agent.advance(None, "start", action="start")
    state = asyncio.run(agent.advance_async(state, "SYNTHETIC headache, not severe"))
    assert state.facts["severity"].value is None
    assert any(o.field == "severity" and o.assertion == "absent" for o in state.observations)


def test_reused_extraction_keeps_review_state_and_actor_isolation(tmp_path):
    from uuid import uuid4

    from ezcare_core.documents.contracts import Extraction
    from ezcare_core.documents.service import DocumentService, Entry

    value = Extraction(sha256="same", pages=[dict(number=1, method="plain_text", lines=[])])
    calls = []

    async def parse(*args):
        calls.append(args)
        return value

    async def run():
        service = DocumentService.__new__(DocumentService)
        service.semaphore = asyncio.Semaphore(2)
        service.extractor = parse

        def entry(actor):
            return Entry(
                uuid4(),
                (actor, "session"),
                "authorization-snapshot",
                tmp_path,
                "text/plain",
                int(time.time()) + 100,
                "synthetic_allowlist_only",
                "same",
            )

        original, reused, isolated = entry("a"), entry("a"), entry("b")
        original.extraction, original.review_revision, original.confirmed = value, 3, {0}
        service.entries = {e.id: e for e in (original, reused, isolated)}
        await service.process(reused)
        assert (
            reused.extraction is value
            and reused.review_revision == 0
            and not reused.confirmed
            and not calls
        )
        await service.process(isolated)
        assert len(calls) == 1

    asyncio.run(run())


def test_queued_processing_has_a_total_deadline(tmp_path, monkeypatch):
    from uuid import uuid4

    import ezcare_core.documents.service as documents

    monkeypatch.setattr(documents, "PROCESSING_SECONDS", 0.01)

    async def run():
        service = documents.DocumentService.__new__(documents.DocumentService)
        service.semaphore = asyncio.Semaphore(0)
        entry = documents.Entry(
            uuid4(),
            ("actor", "session"),
            None,
            tmp_path,
            "text/plain",
            int(time.time()) + 100,
            "synthetic_allowlist_only",
            "same",
        )
        service.entries = {entry.id: entry}
        await service.process(entry)
        assert entry.error and entry.extraction is None

    asyncio.run(run())


def test_existing_e5_local_gate_is_independent_of_provider_sharing(tmp_path, monkeypatch):
    import ezcare_core.knowledge.answers.retrieval as retrieval
    from ezcare_core.phase_c.retrieval import E5Configuration

    marker = object()
    monkeypatch.setattr(retrieval, "E5Adapter", lambda root: marker)
    assert (
        E5Configuration(tmp_path, enabled=True, external_sharing_authorized=False).adapter(
            retrieval_authorized=True
        )
        is marker
    )
