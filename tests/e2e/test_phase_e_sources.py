"""Real SQL patient intake → consented packet → existing review/release contracts."""

import json
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from test_delivery import release
from test_drafts import TEXT
from test_family import family_lab  # noqa: F401
from test_monitoring import consent, create
from test_review import decide, state

from ezcare_core.api.errors import ServiceError
from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.care.sources import RetainedSources
from ezcare_core.local_auth import SourceOwnerAuthorization
from ezcare_core.monitoring.worker import LocalWorker

ROOT = Path(__file__).resolve().parents[2]


def test_retained_patient_handoff_generation_release_and_correction(family_lab):  # noqa: F811
    lab = family_lab
    lab.consent_family()
    lab.start()
    app = lab.client.app.state
    app.clinical_memory.patient_family = app.family
    app.chat.synthetic_patient_intake = True
    app.chat.synthetic_patient_documents = True
    app.documents.authorization = SourceOwnerAuthorization(lab.people)
    retained = RetainedSources(app.care)
    app.care.retained_sources = retained
    app.chat.drafts.retained_sources = retained
    app.chat.on_retained_intake_change = retained.intake_changed

    def call(method, path, body=None, who="patient", expected=200, **kwargs):
        r = lab.client.request(
            method,
            "/api/v1" + path,
            headers=lab.auth_for(who),
            **({"json": body} if body is not None else {}),
            **kwargs,
        )
        assert r.status_code == expected, (path, r.status_code, r.text)
        return r.json() if expected != 204 else None

    created = call(
        "POST",
        "/chat/memory/profiles",
        {"operation_id": str(uuid4()), "label": "SYNTHETIC Owned Patient Case", "synthetic": True},
    )
    memory = call("POST", "/chat/memory/select", {"profile_id": created["profile_id"]})
    memory = call(
        "POST",
        "/chat/memory/consent",
        {
            "profile_id": created["profile_id"],
            "expected_revision": memory["active"]["revision"],
            "operation_id": str(uuid4()),
            "action": "grant",
            "notice_version": "synthetic-clinical-memory-v1",
        },
    )
    h = call("GET", "/chat")

    def send(text, **kwargs):
        nonlocal h
        h = call(
            "POST",
            "/chat/messages",
            {
                "conversation_id": h["conversation_id"],
                "revision": h["revision"],
                "turn_id": str(uuid4()),
                "message": text,
                **kwargs,
            },
        )

    send("Start synthetic intake", intake_action="start", synthetic_consent=True)
    send(TEXT)
    data = (ROOT / "local-data/document-fixtures/synthetic-report.txt").read_bytes()
    r = lab.client.post(
        "/api/v1/documents",
        headers={
            **lab.auth_for("patient"),
            "Content-Type": "text/plain",
            "X-EzCare-Synthetic": "true",
        },
        content=data,
    )
    assert r.status_code == 202
    document = r.json()["id"]
    for _ in range(100):
        status = call("GET", "/documents/" + document)
        if status["state"] != "processing":
            break
        time.sleep(0.05)
    transcription = call("GET", f"/documents/{document}/transcription")
    reviewed = call(
        "POST",
        f"/documents/{document}/review",
        {
            "action": "confirm",
            "source_sha256": transcription["extraction"]["sha256"],
            "expected_revision": 0,
            "confirm_indices": [0],
        },
    )
    directory = call("GET", "/care/state")
    doctor = next(d for d in directory["doctors"] if d["id"] == lab.identity.claims.sub)
    listing = call(
        "POST",
        "/care/sources",
        {
            "operation_id": str(uuid4()),
            "conversation_id": h["conversation_id"],
            "revision": h["revision"],
            "memory_profile": memory["active"]["id"],
            "memory_revision": memory["active"]["revision"],
            "doctor_id": doctor["id"],
            "doctor_revision": doctor["revision"],
            "verification_revision": doctor["verification_revision"],
            "report_context": [{"document_id": document, "review_revision": reviewed["revision"]}],
            "confirmed": True,
            "retain_confirmed_transcriptions": True,
        },
    )
    packet = listing["packets"][0]
    assert "clinical_case_summary" not in json.dumps(listing)
    call("GET", "/care/sources", who="admin", expected=403)
    call("POST", f"/care/sources/{packet['id']}/generate", {}, who="alternative", expected=403)
    generated = call("POST", f"/care/sources/{packet['id']}/generate", {}, who="doctor")
    assert generated["status"] == "awaiting_review", generated
    draft = generated["draft"]
    assert draft["sources"]["profile"] == memory["active"]["id"]
    assert draft["clinical_execution_enabled"] is False
    case = next(c for c in call("GET", "/care/state")["cases"] if c["id"] == generated["case_id"])
    case, _, _ = lab.assignment(case)
    current = decide(lab, case, state(lab, case), "approve")
    released = release(lab, case, current)
    assert released["status"] == "released"
    patient = call("GET", f"/care/cases/{case['id']}/demo-prescription")
    assert patient["status"] == "released" and "source_draft" not in json.dumps(patient)
    target = call("GET", f"/care/cases/{case['id']}/demo-prescription/monitoring-target", who="doctor")
    plan = create(lab, {"operation_id": str(uuid4()), "case_id": case["id"], "target": target, "confirmed": True,
        "schedule": {"starts_at": (datetime.now(UTC)-timedelta(seconds=1)).isoformat(), "timezone": "Asia/Kolkata",
            "frequency_minutes": 1, "duration_minutes": 2, "response_window_minutes": 10,
            "questions": ["progress", "symptoms"], "reminder_kinds": ["followup"]}})
    plan = consent(lab, plan)
    m = app.monitoring
    lab.client.portal.call(m.worker.tick)
    pid = plan["plan"]["id"]
    plan = call("GET", "/monitoring/" + pid)
    assert plan["jobs"][0]["state"] == "delivered"
    plan = call("POST", f"/monitoring/{pid}/checkins", {"operation_id": str(uuid4()), "expected_revision": plan["plan"]["revision"],
        "job_id": plan["jobs"][0]["id"], "status": "completed", "synthetic": True,
        "answers": {"progress": "SYNTHETIC reported improvement", "symptoms": "SYNTHETIC blue marker less noticeable"}})
    assert len(call("GET", "/monitoring/history")["observations"]) == 1
    # New worker object recovers durable jobs and does not duplicate a check-in.
    restarted = LocalWorker(m)
    lab.client.portal.call(restarted.tick)
    assert len(call("GET", "/monitoring/history")["observations"]) == 1
    # Drop process-local authorization state and establish distinct fresh
    # sessions for the same owners. No stored bearer or old approval is restored.
    app.care.consenters.clear()
    app.care.review.approvers.clear()
    m.capabilities.clear()
    retained = RetainedSources(app.care)
    app.care.retained_sources = retained
    app.chat.drafts.retained_sources = retained
    app.chat.on_retained_intake_change = retained.intake_changed
    for name in ("patient", "doctor"):
        previous = lab.people.people[name]
        lab.people.people["old_" + name] = previous
        lab.contexts["old_" + name] = lab.contexts.get(name)
        lab.people.people[name] = SyntheticIdentities({name: previous[0].claims.sub}).people[name]
        lab.family(name, "/session", {})
    lab.select_family("patient", case["patient_profile"])
    call("GET", "/care/sources", who="doctor")
    assert len(call("GET", "/monitoring/history")["observations"]) == 1
    call("GET", f"/care/cases/{case['id']}/demo-prescription", expected=403)
    # Explicit exact-target reassignment to the same chosen doctor creates a
    # fresh assignment revision and requires a completely new approval/release.
    case, _, _ = lab.assignment(case)
    current = state(lab, case)
    assert current["review_state"] == "pending" and not current.get("approval")
    current = decide(lab, case, current, "approve")
    again = release(lab, case, current)
    assert again["prescription"]["prescription_id"] != released["prescription"]["prescription_id"]
    lab.client.portal.call(restarted.tick)
    with pytest.raises(ServiceError):
        lab.client.portal.call(m.validate, pid)
    archived = call("GET", "/monitoring/history")
    assert len(archived["observations"]) == 1 and not archived["execution_restored"]
    assert archived["plans"][0]["state"] == "paused"
    # A correction to the original patient medical source invalidates both the
    # retained draft and the new approval/release through SQL source revisions.
    memory = call("POST", "/chat/memory/select", {"profile_id": memory["active"]["id"]})
    call("POST", "/chat/memory/facts", {"profile_id": memory["active"]["id"], "expected_revision": memory["active"]["revision"],
        "operation_id": str(uuid4()), "category": "allergies", "key": "reported_allergy", "value": "SYNTHETIC corrected allergy history",
        "origin": "patient_reported", "source": "Original fictional correction", "source_ref": "synthetic:phase-e-correction"})
    after = call("GET", "/care/sources")
    assert not after["packets"][0]["source_current"]
    call("GET", "/chat/drafts/" + draft["id"], who="doctor", expected=409)
    assert lab.request("patient", f"/cases/{case['id']}/demo-prescription").status_code in {
        403,
        409,
    }
    call("DELETE", f"/care/sources/{packet['id']}")
