"""Real local patient/Auth/SQL: discovery → book → reschedule → restore → cancel."""

import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from phase_e_journey import Journey

from ezcare_core.local_auth import application

HOME = Path(__file__).resolve().parents[1] / "local-data/phase-e"


def main():
    results = {}
    email = "phasee.booking." + uuid4().hex[:8] + "@example.test"
    with TestClient(application(), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        j.login("patient", email)
        scope = j.call("patient", "GET", "/appointments")
        pid = scope["profile_id"]
        scope = j.call("patient", "POST", "/appointments/consent", {"profile_id": pid, "expected_revision": scope["consent_revision"],
            "operation_id": str(uuid4()), "granted": True, "confirmed": True, "synthetic": True})
        h = j.call("patient", "GET", "/chat")

        def send(command):
            nonlocal h
            h = j.call("patient", "POST", "/chat/messages", {"conversation_id": h["conversation_id"], "revision": h["revision"],
                "turn_id": str(uuid4()), "message": "Explicit fictional discovery preferences", "discovery_command": command})

        send({"action": "search", "preferences": {"place": "delhi", "radius_km": 3, "kinds": ["clinic"]}})
        d = h["discovery"]
        send({"action": "select", "search_id": d["search_id"], "listing_id": d["cards"][0]["listing"]["id"], "result_sha256": d["result_sha256"], "confirmed": True})

        def confirm(value):
            q = value["proposals"][0]
            return j.call("patient", "POST", "/appointments/confirm", {"profile_id": pid, "consent_revision": value["consent_revision"], "proposal_id": q["id"],
                "details_sha256": q["details_sha256"], "operation_id": str(uuid4()), "confirmed": True})

        proposed = j.call("patient", "POST", "/appointments/proposals", {"profile_id": pid, "consent_revision": scope["consent_revision"],
            "operation_id": str(uuid4()), "action": "book", "target": h["discovery"]["handoff"], "slot": scope["slots"][-1]})
        booked = confirm(proposed)
        assert len(booked["upcoming"]) == 1
        ap = booked["upcoming"][0]
        proposed = j.call("patient", "POST", "/appointments/proposals", {"profile_id": pid, "consent_revision": booked["consent_revision"], "operation_id": str(uuid4()),
            "action": "reschedule", "appointment_id": ap["id"], "expected_revision": ap["revision"], "slot": scope["slots"][-2]})
        changed = confirm(proposed)
        ap = changed["upcoming"][0]
        assert ap["state"] == "rescheduled"
        results["genuine_discovery_booking_rescheduling"] = True
        old_headers = j.auth_for("patient")
        j.call("patient", "POST", "/auth/logout", expected=204)
    # New application lifespan and fresh Auth session; no cached capability.
    with TestClient(application(), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        j.login("patient", email)
        assert not j.call("patient", "GET", "/appointments")["upcoming"]
        preview = j.call("patient", "GET", "/appointments/resume")
        assert preview["count"] == 1 and not preview["blocked"]
        restored = j.call("patient", "POST", "/appointments/resume", {"profile_id": pid, "snapshot_sha256": preview["snapshot_sha256"],
            "operation_id": str(uuid4()), "confirmed": True})
        current = restored["upcoming"][0]
        assert current["id"] == ap["id"] and current["revision"] == ap["revision"] + 1
        assert client.get("/api/v1/appointments", headers=old_headers).status_code in {401,403}
        results["explicit_fresh_session_restoration"] = True
        proposed = j.call("patient", "POST", "/appointments/proposals", {"profile_id": pid, "consent_revision": restored["consent_revision"], "operation_id": str(uuid4()),
            "action": "cancel", "appointment_id": current["id"], "expected_revision": current["revision"]})
        q = proposed["proposals"][0]
        cancelled = j.call("patient", "POST", "/appointments/confirm", {"profile_id": pid, "consent_revision": proposed["consent_revision"], "proposal_id": q["id"],
            "details_sha256": q["details_sha256"], "operation_id": str(uuid4()), "confirmed": True})
        assert cancelled["past"][0]["state"] == "cancelled" and not cancelled["upcoming"]
        results["confirmed_cancellation_and_history"] = True
        j.call("patient", "POST", "/auth/logout", expected=204)
    (HOME / "appointment-results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results), flush=True)


if __name__ == "__main__":
    main()
