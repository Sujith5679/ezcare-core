"""Actual local Auth/SQL privacy, autosave and descriptive request latency checks."""

import json
import time
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from phase_e_journey import Journey
from phase_f_ocr import measurements

from ezcare_core.local_auth import application

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "local-data/phase-f"


def main():
    result = {"synthetic_only": True, "external_provider_calls": 0}
    with TestClient(application(), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        j.login("patient", "phasef." + uuid4().hex[:8] + "@example.test")
        timings = {}
        for endpoint in ("/account", "/family/state", "/conversations", "/chat"):
            samples = []
            for _ in range(5):
                tick = time.perf_counter()
                j.call("patient", "GET", endpoint)
                samples.append(round((time.perf_counter() - tick) * 1000, 2))
            timings[endpoint] = {**measurements(samples), "failures": 0}
        result["request_latency"] = timings
        h = j.call("patient", "GET", "/chat")
        pref = j.call("patient", "GET", "/conversations")
        pref = j.call(
            "patient",
            "POST",
            "/conversations/consent",
            {"enabled": True, "revision": pref["revision"]},
        )
        pref = j.call(
            "patient",
            "POST",
            "/conversations/automatic",
            {"enabled": True, "revision": pref["revision"], "confirmed": True},
        )
        h = j.call(
            "patient",
            "POST",
            "/chat/messages",
            {
                "conversation_id": h["conversation_id"],
                "revision": h["revision"],
                "turn_id": str(uuid4()),
                "message": "SYNTHETIC How do I use the privacy settings?",
            },
        )
        body = {
            "epoch": pref["revision"],
            "conversation_id": h["conversation_id"],
            "revision": h["revision"],
            "automatic": True,
        }
        pref = j.call("patient", "POST", "/conversations/save", body)
        assert len(pref["conversations"]) == 1
        result["genuine_auth_exact_autosave"] = True
        family = j.call("patient", "GET", "/family/state")
        profile = next(p for p in family["profiles"] if p["id"] == family["active"]["profile_id"])

        def consent(revision, granted):
            return j.call(
                "patient",
                "POST",
                "/family/consent",
                {
                    "profile_id": profile["id"],
                    "expected_revision": revision,
                    "operation_id": str(uuid4()),
                    "granted": granted,
                    "confirmed": True,
                },
            )

        family = consent(profile["revision"], False)
        j.call("patient", "GET", "/conversations", expected=403)
        profile = next(p for p in family["profiles"] if p["id"] == profile["id"])
        family = consent(profile["revision"], True)
        j.headers["patient"]["X-EzCare-Profile-Context"] = family["active"]["context"]
        pref = j.call("patient", "GET", "/conversations")
        assert not pref["enabled"] and not pref["automatic"] and not pref["conversations"]
        result["parent_withdrawal_api_denial_and_no_archive_revival"] = True
    result["conditions"] = (
        "Loopback TestClient -> genuine local Supabase Docker transport and isolated PostgreSQL; serial, n=5 per route; no OTP or model latency is implied."
    )
    (HOME / "fullstack-results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
