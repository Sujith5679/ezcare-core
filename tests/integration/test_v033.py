"""Focused synthetic emergency, hybrid intake, OCR and triage integration checks."""

import asyncio
import json
import re
import time
from uuid import uuid4

import pytest
from ezcare_gateway import ProviderResult
from fastapi.testclient import TestClient

from ezcare_core.config import Settings
from ezcare_core.documents.analysis import fields
from ezcare_core.documents.contracts import Extraction
from ezcare_core.documents.ocr import executable, image_pages
from ezcare_core.emergency import contextual_screen, screen
from ezcare_core.hybrid_intake import HybridIntakeAgent, OfflineIntakeProvider
from ezcare_core.intake import IntakeAgent
from ezcare_core.main import create_app
from ezcare_core.private_chat_demo import SimulatedStaff, demo_app
from ezcare_core.triage import TriageAgent


@pytest.mark.parametrize(
    "text,urgent",
    [
        ("I cannot breathe", True),
        ("No chest pain", False),
        ("No chest pain but difficulty breathing", True),
        ("Not sure if this is chest pain", True),
        ("My tongue is swollen", True),
        ("Sudden one-sided weakness", True),
        ("I am not breathing", True),
        ("Ｉ ｃａｎｎｏｔ ｂｒｅａｔｈｅ", True),
        ("No difficulty breathing", False),
    ],
)
def test_deterministic_emergency_assertions_and_source_offsets(text, urgent):
    signals = screen(text)
    assert bool(signals) == urgent
    assert all(text[s.start : s.end] == s.matched_text for s in signals)


def test_public_emergency_has_no_auth_database_or_model_dependency():
    with TestClient(create_app(Settings(_env_file=None))) as client:
        result = client.post("/api/v1/safety/emergency", json={"message": "I have chest pressure"})
        assert result.status_code == 200 and result.json()["urgent"]
        assert "112" in result.json()["message"] and not result.json()["clinical_use_enabled"]
        combined = client.post(
            "/api/v1/safety/emergency",
            json={
                "message": "in my chest",
                "current_symptoms": "pain",
                "current_location": "in my chest",
            },
        )
        assert combined.json()["signals"][0]["rule_id"] == "combined_chest_warning"
        assert (
            client.post("/api/v1/safety/emergency", json={"message": "x" * 1001}).status_code == 422
        )
        assert (
            client.options(
                "/api/v1/safety/emergency",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            ).status_code
            == 200
        )
    assert not contextual_screen("not in my chest", "pain", "not in my chest")


class ProposalProvider:
    name = "offline_intake"

    def __init__(self, output):
        self.output = output
        self.requests = []

    def prepare(self, request, settings):
        self.requests.append(request)
        assert (
            settings.max_retries == 0
            and settings.require_request_hook
            and settings.require_response_hook
        )

        async def invoke(_remaining):
            if isinstance(self.output, Exception):
                raise self.output
            return ProviderResult(self.output)

        return invoke


def test_hybrid_gateway_spans_negation_corrections_and_call_cap():
    async def run():
        agent = HybridIntakeAgent(OfflineIntakeProvider())
        state = await agent.advance_async(None, "start", action="start")
        state = await agent.advance_async(
            state, "No cough. I have a headache since lunch for two days."
        )
        assert state.extraction_mode == "gateway_assisted" and state.model_calls == 1
        assert any(o.value == "cough" and o.assertion == "absent" for o in state.observations)
        assert any(o.value == "headache" and o.assertion == "present" for o in state.observations)
        assert state.facts["onset"].value == "since lunch"
        state = await agent.advance_async(state, "Actually duration was three days")
        assert state.facts["duration"].value == "three days"
        assert any(o.field == "duration" and o.superseded for o in state.observations)
        for _ in range(24):
            state = await agent.advance_async(state, "Unknown")
        assert state.turns <= 24 and state.model_calls <= 12

    asyncio.run(run())


@pytest.mark.parametrize(
    "output",
    [
        {
            "extracts": [
                {
                    "field": "symptoms",
                    "start": 999,
                    "end": 1000,
                    "assertion": "present",
                    "correction": False,
                }
            ],
            "question_field": None,
        },
        {"extracts": [], "question_field": None, "diagnosis": "invented diagnosis"},
        TimeoutError(),
    ],
)
def test_invalid_or_failed_provider_uses_deterministic_fallback(output):
    async def run():
        provider = ProposalProvider(output)
        agent = HybridIntakeAgent(provider)
        state = await agent.advance_async(None, "start", action="start")
        state = await agent.advance_async(state, "I have a headache since lunch")
        assert state.extraction_mode == "fallback" and state.model_calls == 1
        assert state.facts["symptoms"].value and provider.requests
        payload = json.loads(provider.requests[0].messages[1].content)
        assert set(payload) == {"utterance", "known_fields"}
        assert provider.requests[0].context == []

    asyncio.run(run())


def test_live_provider_and_negation_reversal_are_rejected():
    async def run():
        fake = ProposalProvider({"extracts": [], "question_field": None})
        fake.name = "groq"
        agent = HybridIntakeAgent(fake)
        state = await agent.advance_async(None, "start", action="start")
        state = await agent.advance_async(state, "I have a cough")
        assert not fake.requests and state.extraction_mode == "fallback"
        reversing = ProposalProvider(
            {
                "extracts": [
                    {
                        "field": "symptoms",
                        "start": 3,
                        "end": 8,
                        "assertion": "present",
                        "correction": False,
                    }
                ],
                "question_field": None,
            }
        )
        agent = HybridIntakeAgent(reversing)
        state = await agent.advance_async(None, "start", action="start")
        state = await agent.advance_async(state, "No cough")
        assert state.extraction_mode == "fallback"
        assert state.observations[0].assertion == "absent"

    asyncio.run(run())


def test_triage_is_uncertain_and_model_cannot_lower_deterministic_emergency():
    assert TriageAgent().assess(None).urgency == "insufficient_information"
    state = IntakeAgent.advance(None, "start", action="start")
    state = IntakeAgent.advance(
        state, "symptoms: headache; severity: severe; progression: worsening"
    )
    result = TriageAgent().assess(state)
    assert result.urgency == "urgent_review" and result.missing_information
    assert not result.patient_delivery_enabled and not result.clinical_use_enabled
    provider = ProposalProvider({"extracts": [], "question_field": None})
    from ezcare_core.chat import Supervisor

    supervisor = Supervisor(intake=HybridIntakeAgent(provider), triage=TriageAgent())
    response = asyncio.run(
        supervisor.reply_authorized(
            None,
            "I have chest pain",
            medical_allowed=True,
            intake_action="answer",
            intake_state=state,
        )
    )
    assert response.kind == "emergency" and not provider.requests

    async def partial_warning():
        agent = HybridIntakeAgent(provider)
        initial = await agent.advance_async(None, "start", action="start")
        observed = await agent.advance_async(initial, "I have pain")
        assert any(o.value == "pain" and o.assertion == "present" for o in observed.observations)
        assert contextual_screen(
            "in my chest", " ".join(o.value for o in observed.observations), "in my chest"
        )

    asyncio.run(partial_warning())


@pytest.fixture(scope="module")
def ocr_fixtures():
    if executable() is None:
        pytest.skip("Approved local Tesseract installation is required")
    from scripts.generate_v033_fixtures import ROOT, main

    if not (ROOT / "synthetic-table-v033.png").is_file():
        main()
    return ROOT


@pytest.mark.parametrize(
    "filename,kind,rotation",
    [
        ("synthetic-table-v033.png", "image", 0),
        ("synthetic-rotated-v033.png", "image", 90),
        ("synthetic-scanned-v033.pdf", "pdf", 0),
    ],
)
def test_actual_open_source_ocr_layout_decimal_uncertainty_confidence_and_positions(
    ocr_fixtures, filename, kind, rotation
):
    extraction = Extraction(sha256="synthetic", pages=image_pages(ocr_fixtures / filename, kind))
    page = extraction.pages[0]
    assert page.method == "tesseract_ocr" and page.rotation == rotation
    findings = fields(extraction)[0]
    assert [(f.test_name.text, f.value.text) for f in findings][:2] == [
        ("DemoMarkerA", "8.25"),
        ("DemoMarkerB", "0.25"),
    ]
    assert findings[2].test_name.text == "DemoMarkerC"
    assert findings[2].report_flag.text == "unreadable"
    # The lossy scanned PDF can misrecognize '?' as '2'. Preserve that genuine
    # raw OCR output, flag it, and withhold arithmetic; never invent its intended value.
    assert findings[2].uncertainty
    assert all(f.comparison == "not_compared" for f in findings)
    assert any(f.confidence is not None and 0 <= f.confidence < 1 for f in findings)
    for line in page.lines:
        for word in line.words:
            assert line.text[word.start : word.end] == word.text
            assert word.confidence is None or 0 <= word.confidence <= 1
            assert word.bbox[0] >= 0 and word.bbox[1] >= 0
            assert word.bbox[0] + word.bbox[2] <= page.width + 0.1
            assert word.bbox[1] + word.bbox[3] <= page.height + 0.1


def test_installed_hindi_model_is_exercised_without_accuracy_claim(ocr_fixtures, monkeypatch):
    monkeypatch.setenv("EZCARE_OCR_LANGUAGES", "eng+hin")
    page = image_pages(ocr_fixtures / "synthetic-hindi-v033.png", "image")[0]
    assert page["language"] == "eng+hin" and any(
        re.search(r"[\u0900-\u097f]", line["text"]) for line in page["lines"]
    )


def test_report_source_corrections_confirmed_context_and_deletion(ocr_fixtures):
    staff = SimulatedStaff()
    auth = {"Authorization": f"Bearer {staff.token}"}
    with TestClient(demo_app(staff)) as client:
        upload = client.post(
            "/api/v1/documents",
            headers={**auth, "Content-Type": "image/png", "X-EzCare-Synthetic": "true"},
            content=(ocr_fixtures / "synthetic-table-v033.png").read_bytes(),
        )
        assert upload.status_code == 202
        identity = upload.json()["id"]
        # The contained worker permits 30 s, with a shared 35 s queue/processing
        # deadline. The former fixed 10 s poll could fail while valid work ran.
        from ezcare_core.documents.pipeline import PROCESSING_SECONDS

        deadline = time.monotonic() + PROCESSING_SECONDS + 1
        while time.monotonic() < deadline:
            status = client.get("/api/v1/documents/" + identity, headers=auth).json()
            if status["state"] != "processing":
                break
            time.sleep(0.05)
        assert status["state"] == "ready"
        history = client.get("/api/v1/chat", headers=auth).json()

        def send(message, **extra):
            nonlocal history
            response = client.post(
                "/api/v1/chat/messages",
                headers=auth,
                json={
                    "conversation_id": history["conversation_id"],
                    "revision": history["revision"],
                    "turn_id": str(uuid4()),
                    "message": message,
                    **extra,
                },
            )
            assert response.status_code == 200, response.json()
            history = response.json()
            return history["turns"][-1]["reply"]

        report = send("Review synthetic report", document_id=identity)["report"]
        sha = report["extraction"]["sha256"]
        corrected = client.post(
            f"/api/v1/documents/{identity}/review",
            headers=auth,
            json={
                "source_sha256": sha,
                "expected_revision": 0,
                "action": "correct",
                "finding_index": 0,
                "field": "value",
                "replacement": "8.50",
            },
        )
        assert (
            corrected.status_code == 200
            and corrected.json()["corrections"][0]["original"] == "8.25"
        )
        assert not corrected.json()["corrections"][0]["clinically_verified"]
        stale = client.post(
            f"/api/v1/documents/{identity}/review",
            headers=auth,
            json={
                "source_sha256": sha,
                "expected_revision": 0,
                "action": "confirm",
                "confirm_indices": [0],
            },
        )
        assert stale.status_code == 409
        confirmed = client.post(
            f"/api/v1/documents/{identity}/review",
            headers=auth,
            json={
                "source_sha256": sha,
                "expected_revision": 1,
                "action": "confirm",
                "confirm_indices": [0, 2],
            },
        ).json()
        assert confirmed["confirmed_findings"][0]["value"] == "8.50"
        assert confirmed["confirmed_findings"][0]["comparison"] == "above_report_range"
        assert confirmed["confirmed_findings"][1]["value"] is None
        assert confirmed["confirmed_findings"][1]["comparison"] == "not_compared"
        send("Start synthetic intake", intake_action="start", synthetic_consent=True)
        send(
            "symptoms: nausea; onset: yesterday; duration: 2 days; severity: mild; location: general; progression: unchanged; associated_symptoms: none; medical_history: none; allergies: none; medications: none; risk_factors: no reported exposures"
        )
        result = send(
            "Assess synthetic urgency",
            intake_action="triage",
            report_context=[
                {
                    "document_id": identity,
                    "review_revision": confirmed["revision"],
                    "expires_at": report["expires_at"],
                }
            ],
        )
        assert result["kind"] == "triage"
        assert any(r["rule_id"] == "report_range" for r in result["triage"]["reasons"])
        assert result["triage"]["report_references"][0]["document_id"] == identity
        assert not result["triage"]["clinical_use_enabled"]
        assert client.delete("/api/v1/documents/" + identity, headers=auth).status_code == 204
        cleared = client.get("/api/v1/chat", headers=auth).json()
        assert all(t["reply"].get("triage") is None for t in cleared["turns"])


def test_triage_reuses_only_authorized_memory_and_never_forwards_records(monkeypatch):
    import os

    if os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1":
        pytest.skip("Opt-in isolated PostgreSQL memory fixture")
    from test_clinical_memory import Sandbox

    requests = []
    original = OfflineIntakeProvider.prepare

    def capture(self, request, settings):
        requests.append(request)
        return original(self, request, settings)

    monkeypatch.setattr(OfflineIntakeProvider, "prepare", capture)
    with Sandbox() as lab:
        profile = lab.create("V033 Context")
        lab.write("allergies", "SYNTHETIC-MEMORY-ONLY-ALLERGY")
        lab.write("current_medications", "SYNTHETIC-MEMORY-ONLY-MEDICATION")
        state = lab.chat(
            lab.history(),
            "Start synthetic intake",
            intake_action="start",
            synthetic_consent=True,
            use_memory=True,
            memory_profile=profile,
            memory_revision=lab.view["active"]["revision"],
        )
        state = lab.chat(state, "I have mild knee pain since yesterday")
        state = lab.chat(
            state,
            "Assess synthetic urgency",
            intake_action="triage",
            use_memory=True,
            memory_profile=profile,
            memory_revision=lab.view["active"]["revision"],
        )
        result = state["turns"][-1]["reply"]["triage"]
        assert result["memory_profile"] == profile and any(
            ref.startswith("memory:") for ref in result["context_used"]
        )
        assert any(r["rule_id"] == "background_context" for r in result["reasons"])
        assert requests and all(
            "SYNTHETIC-MEMORY-ONLY" not in r.model_dump_json()
            and profile not in r.model_dump_json()
            for r in requests
        )
        lab.consent("revoke")
        assert not lab.history()["turns"]
