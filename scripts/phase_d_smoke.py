"""Owner-authorized real knowledge / synthetic clinical journey in the existing API."""

import argparse
import json
import sys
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
    from test_drafts import prepared

    from ezcare_core.phase_d.application import application
    from ezcare_core.phase_d.permit import IntelligenceRuntime, Permit

    permit = Permit(args.authorization_sha256)
    runtime = IntelligenceRuntime(
        authorization=args.authorization_sha256,
        free_tier_confirmed=args.free_tier_confirmed,
        share_sources=True,
    )
    lab = Sandbox()
    lab.client = TestClient(application(permit, runtime, lab.identity, memory_store=lab.store))
    results = {}
    with lab:
        lab.create("Phase D fictional context")
        lab.write("allergies", "SYNTHETIC allergy fixture")
        lab.write("current_medications", "SYNTHETIC medication fixture")
        history = lab.history()
        agent = lab.client.app.state.chat._supervisor.knowledge
        explain = agent.explainer
        agent.explainer = None
        before = len(runtime._read()["calls"])
        history = lab.chat(history, "Reference: what is drug absorption?")
        value = history["turns"][-1]["reply"].get("knowledge") or {}
        results["local_real_evidence"] = bool(value.get("answer") and value.get("citations"))
        results["local_retrieval_no_groq"] = len(runtime._read()["calls"]) == before
        results["local_outcome"] = {
            "status": value.get("status"),
            "error": (value.get("error") or {}).get("code"),
        }
        agent.explainer = explain
        history = lab.chat(history, "Reference: explain drug metabolism in plain language")
        value = history["turns"][-1]["reply"].get("knowledge") or {}
        results["grounded_reference"] = bool(value.get("answer") and value.get("citations"))
        results["explanation_format"] = (value.get("answer") or {}).get("format")
        history = lab.chat(history, "SYNTHETIC aspirin generic name reference")
        medicine = history["turns"][-1]["reply"].get("medication") or {}
        results["real_medication_names"] = len(medicine.get("reference_names", []))
        profile = lab.view["active"]
        history = lab.chat(
            history,
            "Start synthetic intake",
            intake_action="start",
            synthetic_consent=True,
            use_memory=True,
            memory_profile=profile["id"],
            memory_revision=profile["revision"],
        )
        results["consented_memory_reused"] = history["intake"]["facts"]["allergies"]["addressed"]
        history = lab.chat(
            history,
            "SYNTHETIC I feel lightheaded since lunch, without fever or cough. It has been mild for one hour.",
            intake_action="answer",
        )
        results["intake_mode"] = history["intake"]["extraction_mode"]
        calls_before_correction = len(runtime._read()["calls"])
        history = lab.chat(history, "Actually duration was two hours")
        results["literal_correction"] = (
            history["intake"]["facts"]["duration"]["value"] == "two hours"
        )
        results["correction_model_calls"] = len(runtime._read()["calls"]) - calls_before_correction
        reset = lab.client.post(
            "/api/v1/chat/reset",
            headers=lab.auth,
            json={"conversation_id": history["conversation_id"]},
        )
        assert reset.status_code == 200
        history, doc, change, body = prepared(lab)
        history = lab.chat(history, "Generate synthetic draft", **body)
        outcome = history["turns"][-1]["reply"].get("draft") or {}
        results["draft_status"] = outcome.get("status")
        if outcome.get("reference"):
            identity = outcome["reference"]["id"]
            response = lab.client.get("/api/v1/chat/drafts/" + identity, headers=lab.auth)
            value = response.json()
            results["clinician_draft"] = response.status_code == 200
            results["real_educational_background"] = bool(
                value.get("educational_reference", {}).get("answer")
            )
            results["exact_live_model_bound"] = (
                value["sources"]["model_version"]
                == value["review_target"]["model_version"]
                == runtime.model
            )
            results["clinical_execution_closed"] = (
                not value["clinical_execution_enabled"] and not value["patient_delivery_enabled"]
            )
            lab.consent("revoke")
            denied = lab.client.get("/api/v1/chat/drafts/" + identity, headers=lab.auth)
            results["revocation_denies_draft"] = denied.status_code in (403, 404, 409)
        before = len(runtime._read()["calls"])
        history = lab.chat(lab.history(), "I cannot breathe")
        results["emergency_no_provider"] = (
            history["turns"][-1]["reply"]["kind"] == "emergency"
            and len(runtime._read()["calls"]) == before
        )
    (permit.home / "functional-results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, indent=2))
    required = (
        "local_real_evidence",
        "local_retrieval_no_groq",
        "grounded_reference",
        "consented_memory_reused",
        "literal_correction",
        "clinician_draft",
        "real_educational_background",
        "exact_live_model_bound",
        "clinical_execution_closed",
        "revocation_denies_draft",
        "emergency_no_provider",
    )
    if not all(results.get(key) is True for key in required):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        import traceback

        print(
            json.dumps(
                {
                    "error_type": type(error).__name__,
                    "locations": [
                        (Path(f.filename).name, f.lineno)
                        for f in traceback.extract_tb(error.__traceback__)
                    ],
                }
            )
        )
        raise SystemExit(2) from None
