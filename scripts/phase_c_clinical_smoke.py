"""Bounded fictional report/draft handoff; share the Phase C global live permit."""

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[0:0] = [str(ROOT / "tests" / group) for group in ("unit", "integration", "security", "e2e")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization-sha256", required=True)
    parser.add_argument("--free-tier-confirmed", action="store_true")
    args = parser.parse_args()
    from fastapi.testclient import TestClient
    from test_clinical_memory import Sandbox
    from test_drafts import TEXT

    from ezcare_core.phase_c.application import application
    from ezcare_core.phase_c.runtime import LiveRuntime

    runtime = LiveRuntime(
        authorization=args.authorization_sha256, free_tier_confirmed=args.free_tier_confirmed
    )
    lab = Sandbox()
    lab.client = TestClient(application(runtime, lab.identity, memory_store=lab.store))
    results = {}
    with lab:
        lab.create("Phase C original fictional draft")
        lab.write("allergies", "SYNTHETIC allergy fixture")
        lab.write("current_medications", "SYNTHETIC medication fixture")
        upload = lab.client.post(
            "/api/v1/documents",
            headers={**lab.auth, "Content-Type": "text/plain", "X-EzCare-Synthetic": "true"},
            content=(ROOT / "local-data/document-fixtures/synthetic-report.txt").read_bytes(),
        )
        assert upload.status_code == 202
        identity = upload.json()["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            status = lab.client.get("/api/v1/documents/" + identity, headers=lab.auth).json()
            if status["state"] != "processing":
                break
            time.sleep(0.1)
        assert status["state"] == "ready"
        history = lab.chat(lab.history(), "Review synthetic report", document_id=identity)
        report = history["turns"][-1]["reply"]["report"]
        education = report.get("education") or {}
        results["report_explanation"] = bool(education.get("answer") and education.get("citations"))
        results["report_status"] = education.get("status")
        response = lab.client.post(
            f"/api/v1/documents/{identity}/review",
            headers=lab.auth,
            json={
                "source_sha256": report["extraction"]["sha256"],
                "expected_revision": 0,
                "action": "confirm",
                "confirm_indices": [0],
            },
        )
        assert response.status_code == 200
        history = lab.chat(
            history, "Start synthetic intake", intake_action="start", synthetic_consent=True
        )
        # Fully labelled fixture fields require no inference. The separate browser
        # exercise demonstrates genuine model-assisted natural-language extraction.
        agent = lab.client.app.state.chat._supervisor.intake
        provider = agent.provider
        try:
            agent.provider = None
            history = lab.chat(
                history, TEXT.replace("yesterday", "today").replace("2 days", "twenty minutes")
            )
        finally:
            agent.provider = provider
        results["structured_intake_complete"] = all(
            f["value"] is not None for f in history["intake"]["facts"].values()
        )
        results["intake_mode"] = history["intake"]["extraction_mode"]
        history = lab.chat(
            history,
            "Generate fictional software fixture draft",
            intake_action="draft",
            synthetic_consent=True,
            use_memory=True,
            memory_profile=lab.view["active"]["id"],
            memory_revision=lab.view["active"]["revision"],
            report_context=[
                {"document_id": identity, "review_revision": 1, "expires_at": report["expires_at"]}
            ],
        )
        reply = history["turns"][-1]["reply"]
        outcome = reply.get("draft") or {}
        results["draft_status"] = outcome.get("status", reply["kind"])
        results["doctor_draft"] = bool(outcome.get("reference"))
        results["missing"] = outcome.get("missing", [])
        if results["doctor_draft"]:
            response = lab.client.get(
                "/api/v1/chat/drafts/" + outcome["reference"]["id"], headers=lab.auth
            )
            draft = response.json()
            results["exact_live_model_bound"] = (
                response.status_code == 200 and draft["sources"]["model_version"] == runtime.model
            )
            results["clinical_delivery_closed"] = (
                not draft["patient_delivery_enabled"] and not draft["clinical_execution_enabled"]
            )
    (runtime.home / "clinical-results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, indent=2))
    if not all(
        results.get(k)
        for k in (
            "report_explanation",
            "structured_intake_complete",
            "doctor_draft",
            "exact_live_model_bound",
            "clinical_delivery_closed",
        )
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        import traceback

        print(
            json.dumps(
                {
                    "failure_type": type(error).__name__,
                    "locations": [
                        (Path(f.filename).name, f.lineno)
                        for f in traceback.extract_tb(error.__traceback__)
                    ],
                }
            )
        )
        raise SystemExit(2) from None
