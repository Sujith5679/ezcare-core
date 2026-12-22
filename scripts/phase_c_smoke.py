"""Owner-authorized synthetic live functional probe. Receipts contain metadata only."""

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
    parser.add_argument(
        "--continue-workflow",
        action="store_true",
        help="Skip already demonstrated greeting; preserve the same global receipt",
    )
    args = parser.parse_args()
    import test_drafts
    from fastapi.testclient import TestClient
    from test_clinical_memory import Sandbox

    from ezcare_core.phase_c.application import application
    from ezcare_core.phase_c.runtime import LiveRuntime

    runtime = LiveRuntime(
        authorization=args.authorization_sha256, free_tier_confirmed=args.free_tier_confirmed
    )
    lab = Sandbox()
    lab.client = TestClient(application(runtime, lab.identity, memory_store=lab.store))
    results = {}
    with lab:
        results["model_availability"] = lab.client.portal.call(runtime.catalog)
        history = lab.history()
        if args.continue_workflow:
            prior = json.loads(
                (runtime.home / "functional-results.json").read_text(encoding="utf-8")
            )
            results["normal_conversation"] = prior.get("normal_conversation") is True
        else:
            history = lab.chat(history, "SYNTHETIC hello, how can I use this private app?")
            reply = history["turns"][-1]["reply"]
            results["normal_conversation"] = (
                reply["kind"] == "conversation" and reply["inference_origin"] == "live_groq"
            )
        history = lab.chat(
            history,
            "SYNTHETIC asthma learning card: what does the blue marker association mean within this fictional vignette?",
        )
        answer = history["turns"][-1]["reply"].get("knowledge")
        results["grounded_outcome"] = (
            {"status": answer.get("status"), "error": (answer.get("error") or {}).get("code")}
            if answer
            else {"status": "missing"}
        )
        results["grounded_answer"] = bool(
            answer and answer.get("answer") and answer.get("citations") and answer.get("usage")
        )
        history = lab.chat(history, "SYNTHETIC DEMO-Luma 10 mg tablet side effects")
        medicine = history["turns"][-1]["reply"].get("medication")
        results["medication"] = bool(
            medicine and medicine.get("education") and medicine["education"].get("answer")
        )
        lab.create("Phase C fictional context")
        lab.write("allergies", "SYNTHETIC allergy fixture")
        lab.write("current_medications", "SYNTHETIC medication fixture")
        history = lab.history()  # Active-profile selection clears the prior conversation.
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
        results["consented_memory_reused"] = "SYNTHETIC allergy fixture" in (
            history["intake"]["facts"]["allergies"]["value"] or ""
        )
        history = lab.chat(
            history,
            "SYNTHETIC I feel a mild headache around my forehead since breakfast, without a cough.",
            intake_action="answer",
        )
        results["adaptive_intake"] = history["intake"][
            "extraction_mode"
        ] == "gateway_assisted" and bool(history["intake"]["question"])
        reset = lab.client.post(
            "/api/v1/chat/reset",
            headers=lab.auth,
            json={"conversation_id": history["conversation_id"]},
        )
        if reset.status_code != 200:
            raise RuntimeError("Synthetic reset failed")
        test_drafts.TEXT = "symptoms: SYNTHETIC blue marker pain; onset: today; duration: twenty minutes; severity: mild; location: left knee; progression: unchanged; associated_symptoms: none reported; medical_history: no reported conditions; allergies: SYNTHETIC allergy fixture; medications: SYNTHETIC medication fixture; risk_factors: no reported exposures"
        captured = []
        original_chat = lab.chat

        def capture(history, message, **extra):
            view = original_chat(history, message, **extra)
            if extra.get("document_id"):
                captured.append(view["turns"][-1]["reply"].get("report"))
            return view

        lab.chat = capture
        history, doc, change, body = test_drafts.prepared(lab)
        # Confirmation retires the earlier unreviewed report turn. Check the
        # explanation received before that intentional history invalidation.
        report_education = captured[-1].get("education") if captured and captured[-1] else None
        results["report_outcome"] = (
            {
                "status": report_education.get("status"),
                "error": (report_education.get("error") or {}).get("code"),
            }
            if report_education
            else {"status": "missing"}
        )
        results["report_explanation"] = bool(report_education and report_education.get("answer"))
        history = lab.chat(history, "Generate synthetic draft", **body)
        outcome = history["turns"][-1]["reply"].get("draft")
        results["doctor_draft"] = bool(outcome and outcome.get("reference"))
        results["draft_missing"] = outcome.get("missing", []) if outcome else ["no draft outcome"]
        if results["doctor_draft"]:
            response = lab.client.get(
                "/api/v1/chat/drafts/" + outcome["reference"]["id"], headers=lab.auth
            )
            draft = response.json()
            results["exact_live_model_bound"] = (
                response.status_code == 200
                and draft["sources"]["model_version"] == runtime.model
                and not draft["patient_delivery_enabled"]
            )
        before = len(runtime._read()["calls"])
        history = lab.chat(history, "I cannot breathe")
        results["emergency_no_model_call"] = (
            history["turns"][-1]["reply"]["kind"] == "emergency"
            and len(runtime._read()["calls"]) == before
        )
    path = runtime.home / "functional-results.json"
    path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
    if not all(
        results.get(key) is True
        for key in (
            "normal_conversation",
            "grounded_answer",
            "medication",
            "consented_memory_reused",
            "adaptive_intake",
            "report_explanation",
            "doctor_draft",
            "exact_live_model_bound",
            "emergency_no_model_call",
        )
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(
            "Synthetic live probe did not complete; inspect metadata receipts. No raw payload/error was logged."
        )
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
