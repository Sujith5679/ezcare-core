"""Actual Groq through the existing app, genuine local MFA and original fiction.

Uses only the new shared Phase E permit. No source acquisition or model fallback.
"""

import argparse
import json
import time
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from phase_e_journey import Journey

from ezcare_core.local_auth import application
from ezcare_core.phase_e_live import PhaseERuntime

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--authorization", required=True)
    p.add_argument("--free-tier-confirmed", action="store_true")
    args = p.parse_args()
    runtime = PhaseERuntime(
        authorization=args.authorization, free_tier_confirmed=args.free_tier_confirmed
    )
    results = {}
    with TestClient(application(runtime), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        j.login("doctor", "phasee.doctor@example.test")
        created = j.call(
            "doctor",
            "POST",
            "/chat/memory/profiles",
            {
                "operation_id": str(uuid4()),
                "label": "SYNTHETIC Phase E Live " + uuid4().hex[:6],
                "synthetic": True,
            },
        )
        memory = j.call(
            "doctor", "POST", "/chat/memory/select", {"profile_id": created["profile_id"]}
        )
        memory = j.call(
            "doctor",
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
        h = j.call("doctor", "GET", "/chat")

        def send(message, **extra):
            nonlocal h
            h = j.call(
                "doctor",
                "POST",
                "/chat/messages",
                {
                    "conversation_id": h["conversation_id"],
                    "revision": h["revision"],
                    "turn_id": str(uuid4()),
                    "message": message,
                    **extra,
                },
            )
            return h["turns"][-1]["reply"]

        knowledge = send(
            "SYNTHETIC asthma learning card: explain the blue marker association in this fictional vignette."
        ).get("knowledge")
        results["grounded_answer"] = bool(
            knowledge
            and knowledge.get("answer")
            and knowledge.get("citations")
            and knowledge.get("usage")
        )
        results["grounded_status"] = knowledge.get("status") if knowledge else "unavailable"
        print("Grounded fictional knowledge task finished", flush=True)
        medicine = send("SYNTHETIC DEMO-Luma 10 mg tablet side effects").get("medication")
        results["medication_explanation"] = bool(
            medicine and medicine.get("education") and medicine["education"].get("answer")
        )
        response = client.post(
            "/api/v1/documents",
            headers={
                **j.auth_for("doctor"),
                "Content-Type": "text/plain",
                "X-EzCare-Synthetic": "true",
            },
            content=(ROOT / "local-data/document-fixtures/synthetic-report.txt").read_bytes(),
        )
        assert response.status_code == 202
        document = response.json()["id"]
        for _ in range(60):
            if j.call("doctor", "GET", "/documents/" + document)["state"] != "processing":
                break
            time.sleep(0.1)
        report = send(
            "Explain the synthetic DemoMarkerA report wording.", document_id=document
        ).get("report")
        results["report_explanation"] = bool(
            report and report.get("education") and report["education"].get("answer")
        )
        if report and report.get("extraction"):
            review = j.call(
                "doctor",
                "POST",
                f"/documents/{document}/review",
                {
                    "action": "confirm",
                    "expected_revision": 0,
                    "source_sha256": report["extraction"]["sha256"],
                    "confirm_indices": [0],
                },
            )
            send("Start synthetic intake", intake_action="start", synthetic_consent=True)
            send(
                "symptoms: SYNTHETIC blue marker pain; onset: yesterday; duration: 2 days; severity: mild; location: left knee; progression: unchanged; associated_symptoms: none reported; medical_history: no reported conditions; allergies: no known allergies; medications: none reported; risk_factors: none reported"
            )
            outcome = send(
                "Generate synthetic draft",
                intake_action="draft",
                synthetic_consent=True,
                use_memory=True,
                memory_profile=memory["active"]["id"],
                memory_revision=memory["active"]["revision"],
                report_context=[
                    {
                        "document_id": document,
                        "review_revision": review["revision"],
                        "expires_at": report["expires_at"],
                    }
                ],
            ).get("draft")
            results["clinician_draft"] = bool(outcome and outcome.get("reference"))
            if results["clinician_draft"]:
                ref = outcome["reference"]
                draft = j.call("doctor", "GET", "/chat/drafts/" + ref["id"])
                results["exact_live_model_binding"] = (
                    draft["sources"]["model_version"] == runtime.model
                )
                results["clinical_execution_disabled"] = (
                    draft["clinical_execution_enabled"] is False
                )
        # Only this explicitly created fixture is erased, through its original API.
        current = j.call("doctor", "GET", "/chat/memory")
        j.call(
            "doctor",
            "POST",
            "/chat/memory/erase",
            {
                "profile_id": current["active"]["id"],
                "expected_revision": current["active"]["revision"],
                "operation_id": str(uuid4()),
            },
        )
        (runtime.home / "functional-results.json").write_text(
            json.dumps(results, indent=2), encoding="utf-8"
        )
        print(json.dumps(results), flush=True)


if __name__ == "__main__":
    main()
