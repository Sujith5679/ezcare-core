"""Consented fictional clinician session using the approved real-reference scope."""

import argparse
import asyncio
import json
from uuid import uuid4

from fastapi.testclient import TestClient
from phase_e_journey import Journey

from ezcare_core.phase_f.application import application
from ezcare_core.phase_f.permit import PIN, IntelligenceRuntime, Permit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--free-tier-confirmed", action="store_true")
    parser.add_argument("--historical-reference", action="store_true")
    args = parser.parse_args()
    if args.authorization != PIN or not args.free_tier_confirmed:
        parser.error("Current exact authorization and free-only confirmation required")
    permit = Permit(PIN)
    runtime = IntelligenceRuntime(
        permit=permit, authorization=PIN, free_tier_confirmed=True, share_sources=True
    )
    result = {}
    try:
        with TestClient(
            application(permit, runtime), headers={"Origin": "http://127.0.0.1:5173"}
        ) as client:
            j = Journey(client)
            j.login("doctor", "phasee.doctor@example.test")
            created = j.call(
                "doctor",
                "POST",
                "/chat/memory/profiles",
                {
                    "operation_id": str(uuid4()),
                    "label": "SYNTHETIC Phase F evidence " + uuid4().hex[:6],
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
            history = j.call("doctor", "GET", "/chat")

            def send(text):
                nonlocal history
                history = j.call(
                    "doctor",
                    "POST",
                    "/chat/messages",
                    {
                        "conversation_id": history["conversation_id"],
                        "revision": history["revision"],
                        "turn_id": str(uuid4()),
                        "message": text,
                    },
                )
                return history["turns"][-1]["reply"]

            before = len(runtime._read()["calls"])
            response = send(
                "asthma"
                if args.historical_reference
                else "Reference: explain drug metabolism in plain language"
            )
            knowledge = response.get("knowledge") or {}
            result["genuine_mfa_consented_real_reference"] = bool(
                knowledge.get("answer") and knowledge.get("citations")
            )
            result["status"] = knowledge.get("status")
            result["format"] = (knowledge.get("answer") or {}).get("format")
            result["provider_calls"] = len(runtime._read()["calls"]) - before
            result["source_citations"] = len(knowledge.get("citations", []))
            before = len(runtime._read()["calls"])
            response = send("I cannot breathe")
            result["emergency_without_provider"] = (
                response["kind"] == "emergency" and len(runtime._read()["calls"]) == before
            )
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
        (
            permit.home
            / (
                "clinical-historical-results.json"
                if args.historical_reference
                else "clinical-results.json"
            )
        ).write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result), flush=True)
    finally:
        asyncio.run(runtime.close())


if __name__ == "__main__":
    main()
