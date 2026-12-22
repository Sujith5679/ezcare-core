"""Focused fictional draft generation, grounding, privacy and lifecycle checks."""

import asyncio
import json
import os
import time
from pathlib import Path
from uuid import uuid4

import pytest
from ezcare_gateway import ProviderResult
from test_clinical_memory import Sandbox

from ezcare_core.drafts.agent import ClinicalDraftAgent, OfflineDraftProvider
from ezcare_core.intake import IntakeAgent
from ezcare_core.triage import TriageAgent

TEXT = "symptoms: SYNTHETIC blue marker pain; onset: yesterday; duration: 2 days; severity: mild; location: left knee; progression: unchanged; associated_symptoms: none reported; medical_history: no reported conditions; allergies: SYNTHETIC allergy fixture; medications: SYNTHETIC medication fixture; risk_factors: no reported exposures"
ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def lab():
    if os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1":
        pytest.skip("Opt-in isolated synthetic PostgreSQL integration")
    with Sandbox() as value:
        value.create("Draft V034")
        value.write("allergies", "SYNTHETIC allergy fixture")
        value.write("current_medications", "SYNTHETIC medication fixture")
        yield value


def prepared(lab):
    upload = lab.client.post(
        "/api/v1/documents",
        headers={**lab.auth, "Content-Type": "text/plain", "X-EzCare-Synthetic": "true"},
        content=(ROOT / "local-data/document-fixtures/synthetic-report.txt").read_bytes(),
    )
    assert upload.status_code == 202
    identity = upload.json()["id"]
    for _ in range(240):
        value = lab.client.get("/api/v1/documents/" + identity, headers=lab.auth).json()
        if value["state"] != "processing":
            break
        time.sleep(0.05)
    assert value["state"] == "ready"
    history = lab.chat(lab.history(), "Review synthetic report", document_id=identity)
    report = history["turns"][-1]["reply"]["report"]
    change = {
        "source_sha256": report["extraction"]["sha256"],
        "expected_revision": 0,
        "action": "confirm",
        "confirm_indices": [0],
    }
    review = lab.client.post(f"/api/v1/documents/{identity}/review", headers=lab.auth, json=change)
    assert review.status_code == 200
    history = lab.chat(history, "Start intake", intake_action="start", synthetic_consent=True)
    history = lab.chat(history, TEXT)
    assert all(f["value"] is not None for f in history["intake"]["facts"].values())
    body = dict(
        intake_action="draft",
        synthetic_consent=True,
        use_memory=True,
        memory_profile=lab.view["active"]["id"],
        memory_revision=lab.view["active"]["revision"],
        report_context=[
            {"document_id": identity, "review_revision": 1, "expires_at": report["expires_at"]}
        ],
    )
    return history, identity, change, body


def generate(lab):
    history, document, change, body = prepared(lab)
    history = lab.chat(history, "Generate synthetic draft", **body)
    result = history["turns"][-1]["reply"]
    assert result["kind"] == "clinical_draft", result
    assert result["draft"]["status"] == "generated", result
    ref = result["draft"]["reference"]
    response = lab.client.get("/api/v1/chat/drafts/" + ref["id"], headers=lab.auth)
    assert response.status_code == 200, response.json()
    return history, document, change, body, ref, response.json()


def test_generation_exact_review_handoff_and_no_body_in_history(lab):
    history, _, _, body, ref, draft = generate(lab)
    assert draft["status"] == "generated" and draft["version"] == 1
    assert len(draft["differential_considerations"]) == 2 and draft["mock_treatment_proposals"]
    assert draft["allergies_and_medications"] and draft["sources"]["consent_epoch"] == 1
    assert draft["sources"]["profile"] == lab.view["active"]["id"]
    assert not draft["patient_delivery_enabled"] and not draft["clinical_execution_enabled"]
    assert "differential_considerations" not in json.dumps(history)
    assert "imaginary display-care" not in json.dumps(history)
    target = draft["review_target"]
    endpoint = "/api/v1/chat/drafts/" + ref["id"] + "/await-review"
    wrong = lab.client.post(
        endpoint, headers=lab.auth, json={"version": 2, "content_sha256": ref["content_sha256"]}
    )
    assert wrong.status_code == 409
    result = lab.client.post(
        endpoint, headers=lab.auth, json={"version": 1, "content_sha256": target["content_sha256"]}
    )
    assert result.status_code == 200 and result.json()["status"] == "awaiting_review"
    assert result.json()["lifecycle"] == ["generated", "awaiting_review"]
    assert result.json()["review_target"] == target and not target["review_actions_enabled"]
    assert "no-store" in result.headers["cache-control"]
    assert lab.client.post(
        endpoint.replace("await-review", "approve"), headers=lab.auth, json={}
    ).status_code in {404, 405}
    newer = lab.chat(history, "Generate synthetic draft", **body)["turns"][-1]["reply"]["draft"][
        "reference"
    ]
    assert newer["version"] == 2 and newer["id"] != ref["id"]
    latest = lab.history()
    latest = lab.chat(latest, "Generate synthetic draft", **body)
    assert latest["turns"][-1]["reply"]["draft"]["reference"]["version"] == 3
    denied = lab.client.post(
        "/api/v1/chat/messages",
        headers=lab.auth,
        json={
            "conversation_id": latest["conversation_id"],
            "revision": latest["revision"],
            "turn_id": str(uuid4()),
            "message": "Generate synthetic draft",
            **body,
        },
    )
    assert denied.status_code == 409


@pytest.mark.parametrize(
    "mutation", ["intake", "report", "delete", "revoke", "profile", "expiry", "catalog"]
)
def test_source_changes_prevent_stale_draft_delivery(lab, mutation, monkeypatch):
    history, document, change, _, ref, _ = generate(lab)
    if mutation == "intake":
        lab.chat(history, "Actually duration was three days")
    elif mutation == "report":
        result = lab.client.post(
            f"/api/v1/documents/{document}/review",
            headers=lab.auth,
            json={
                **change,
                "expected_revision": 1,
                "action": "correct",
                "finding_index": 0,
                "field": "value",
                "replacement": "8.5",
            },
        )
        assert result.status_code == 200
    elif mutation == "delete":
        assert (
            lab.client.delete("/api/v1/documents/" + document, headers=lab.auth).status_code == 204
        )
    elif mutation == "revoke":
        lab.consent("revoke")
    elif mutation == "profile":
        lab.create("Other Draft")
    elif mutation == "expiry":
        from uuid import UUID

        lab.client.app.state.documents.entries[UUID(document)].expires_at = int(time.time()) - 1
    else:
        from ezcare_core.drafts.fixtures import CATALOG

        monkeypatch.setitem(
            CATALOG, "mock_care", ("mock_treatment", "Changed fictional source revision")
        )
    result = lab.client.get("/api/v1/chat/drafts/" + ref["id"], headers=lab.auth)
    assert result.status_code in {403, 409}
    assert (
        "clinical_case_summary" not in result.text and "imaginary display-care" not in result.text
    )


def test_missing_information_abstains_and_emergency_does_not_generate(lab):
    history, _, _, body = prepared(lab)
    history = lab.chat(history, "Correct allergies: unknown")
    history = lab.chat(history, "Generate synthetic draft", **body)
    result = history["turns"][-1]["reply"]["draft"]
    assert (
        result["status"] == "abstained"
        and not result["reference"]
        and "allergies" in result["missing_information"]
    )
    history = lab.chat(history, "I cannot breathe", **body)
    assert history["turns"][-1]["reply"]["kind"] == "emergency"
    assert not lab.client.app.state.chat.drafts.entries


def test_provider_only_receives_fixture_ids_and_cannot_fabricate_citations(lab, monkeypatch):
    history, _, _, body = prepared(lab)
    captured = []

    def prepare(self, request, settings):
        captured.append(request.model_dump(mode="json"))

        async def invoke(_remaining):
            return ProviderResult(
                {
                    "proposal_ids": ["pattern_alpha", "pattern_beta", "mock_panel", "mock_care"],
                    "citation_ids": ["fabricated"] * 4,
                }
            )

        return invoke

    monkeypatch.setattr(OfflineDraftProvider, "prepare", prepare)
    history = lab.chat(history, "Generate synthetic draft", **body)
    assert history["turns"][-1]["reply"]["draft"]["status"] == "abstained"
    raw = json.dumps(captured)
    assert (
        captured
        and "allergy fixture" not in raw
        and body["memory_profile"] not in raw
        and "8.2" not in raw
    )


def test_live_provider_and_missing_evidence_abstain_without_a_clinical_answer():
    class Live:
        name = "groq"

        def prepare(self, *_):
            raise AssertionError("Live provider must not run")

    class Evidence:
        async def answer(self, *_):
            raise AssertionError("Evidence must not run for blocked live provider")

    state = IntakeAgent.advance(None, "start", action="start")
    state = IntakeAgent.advance(state, TEXT)
    from ezcare_core.documents.contracts import ConfirmedReportFinding, ReportReview

    report = ReportReview(
        document_id=uuid4(),
        source_sha256="0" * 64,
        revision=1,
        confirmed_findings=(
            ConfirmedReportFinding(
                finding_index=0,
                test_name="DemoMarkerA",
                value="8.2",
                unit="demoU",
                reference_range="4-7",
                comparison="above_report_range",
                report_flag=None,
            ),
        ),
    )
    memory = {
        "items": [],
        "missing": [],
        "truncated": False,
        "profile_id": str(uuid4()),
        "revision": 1,
    }
    triage = TriageAgent().assess(state, memory=memory, reports=((report, int(time.time()) + 60),))
    result = asyncio.run(
        ClinicalDraftAgent(evidence=Evidence(), provider=Live()).generate(
            None, state, memory, ((report, int(time.time()) + 60),), triage
        )
    )
    assert "authorized offline draft provider" in result["missing"]
    # Missing evidence also abstains with a permitted provider.
    from ezcare_core.knowledge.answers.contracts import AnswerResult

    class Missing:
        async def answer(self, *_):
            return AnswerResult(
                request_id="missing", status="abstained", safety_outcome="research_only"
            )

    result = asyncio.run(
        ClinicalDraftAgent(evidence=Missing(), provider=OfflineDraftProvider()).generate(
            None, state, memory, ((report, int(time.time()) + 60),), triage
        )
    )
    assert "valid source-bound fictional evidence and Gateway selection" in result["missing"]


@pytest.mark.parametrize("changed", ["admin", "patient", "session", "actor", "mfa"])
def test_draft_access_requires_exact_doctor_session_and_mfa(lab, changed, monkeypatch):
    _, _, _, _, ref, _ = generate(lab)
    original = lab.identity.claims
    with monkeypatch.context() as patch:
        if changed in {"admin", "patient"}:
            account = lab.identity.account

            async def other(caller):
                return (await account(caller)).model_copy(update={"role": changed})

            patch.setattr(lab.identity, "account", other)
        else:
            field = {"session": "session_id", "actor": "sub", "mfa": "aal"}[changed]
            patch.setattr(
                lab.identity,
                "claims",
                original.model_copy(update={field: "aal1" if changed == "mfa" else str(uuid4())}),
            )
        denied = lab.client.get("/api/v1/chat/drafts/" + ref["id"], headers=lab.auth)
        assert denied.status_code in {401, 403}
        assert "imaginary display-care" not in denied.text
        if changed in {"admin", "patient"}:
            history = lab.client.get("/api/v1/chat", headers=lab.auth)
            assert history.status_code in {200, 403}
            if history.status_code == 200:
                assert not history.json()["drafts_enabled"] and not history.json()["turns"]
            assert "imaginary display-care" not in history.text


def test_report_correction_during_generation_prevents_commit(lab, monkeypatch):
    history, document, change, body = prepared(lab)
    from uuid import UUID

    from ezcare_core.documents.review import ReviewChange
    from ezcare_core.supabase import Caller

    def prepare(self, request, settings):
        async def invoke(_remaining):
            await lab.client.app.state.documents.review(
                Caller(lab.identity.token, lab.identity.claims),
                UUID(document),
                ReviewChange(
                    **{
                        **change,
                        "action": "correct",
                        "expected_revision": 1,
                        "finding_index": 0,
                        "field": "value",
                        "replacement": "8.50",
                    }
                ),
            )
            payload = json.loads(request.messages[1].content)
            return ProviderResult(
                {"proposal_ids": payload["proposal_ids"], "citation_ids": payload["citation_ids"]}
            )

        return invoke

    monkeypatch.setattr(OfflineDraftProvider, "prepare", prepare)
    result = lab.client.post(
        "/api/v1/chat/messages",
        headers=lab.auth,
        json={
            "conversation_id": history["conversation_id"],
            "revision": history["revision"],
            "turn_id": str(uuid4()),
            "message": "Generate synthetic draft",
            **body,
        },
    )
    assert result.status_code == 409 and not lab.client.app.state.chat.drafts.entries
