"""Genuine local Auth + SQL care/appointments/monitoring across process/DB restart.

Original fictional fixtures only. No live inference, downloads or external actions.
"""

import asyncio
import json
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from phase_e_smoke import email_code
from phase_e_staff_smoke import totp

from ezcare_core.clinical_memory.postgres import DOCKER, verify_container
from ezcare_core.local_auth import application

ROOT = Path(__file__).resolve().parents[1]
HOME = ROOT / "local-data/phase-e"
# Reuse the existing development journey helpers and exact contracts, not a new
# evaluator or application. These modules perform no provider calls on import.
sys.path[0:0] = [str(ROOT / "tests" / group) for group in ("unit", "integration", "security", "e2e")]
from test_delivery import release  # noqa: E402
from test_drafts import TEXT  # noqa: E402
from test_review import decide, state  # noqa: E402


class Journey:
    def __init__(self, client):
        self.client, self.headers = client, {}

    def auth_for(self, who):
        return self.headers[who]

    def request(self, who, path, body=None):
        return self.client.request(
            "POST" if body is not None else "GET",
            "/api/v1/care" + path,
            headers=self.auth_for(who),
            **({"json": body} if body is not None else {}),
        )

    def call(self, who, method, path, body=None, expected=200, **kwargs):
        r = self.client.request(
            method,
            "/api/v1" + path,
            headers=self.headers.get(who, {}),
            **({"json": body} if body is not None else {}),
            **kwargs,
        )
        if r.status_code != expected:
            raise RuntimeError(f"{method} {path.split('/')[1]} returned HTTP {r.status_code}")
        return r.json() if expected == 200 or expected == 202 else None

    def login(self, who, email):
        r = self.client.post("/api/v1/auth/otp", json={"email": email})
        assert r.status_code == 202
        r = self.client.post(
            "/api/v1/auth/local/verify",
            json={"email": email, "code": asyncio.run(email_code(email)), "purpose": who},
        )
        assert r.status_code == 200
        value = r.json()
        if who == "doctor":
            fixture = json.loads((HOME / "fictional-staff-auth.json").read_text(encoding="utf-8"))[
                "doctor"
            ]
            r = self.client.post(
                "/api/v1/auth/local/mfa",
                json={"factor_id": fixture["factor"], "code": totp(fixture["secret"])},
            )
            assert r.status_code == 200
            value = r.json()
        session = value["session"]
        assert session["account"]["role"] == who
        self.headers[who] = {"Authorization": "Bearer " + session["access_token"]}
        if who == "doctor":
            assert session["account"]["assurance_level"] == "aal2"
            self.call(who, "GET", "/care/sources")
        else:
            f = self.call(who, "GET", "/family/state")
            pid = f["profiles"][0]["id"]
            f = self.call(
                who,
                "POST",
                "/family/select",
                {
                    "profile_id": pid,
                    "expected_revision": f["selection_revision"],
                    "confirmed": True,
                },
            )
            self.headers[who]["X-EzCare-Profile-Context"] = f["active"]["context"]
            profile = next(p for p in f["profiles"] if p["id"] == pid)
            if not profile["consented"]:
                self.call(
                    who,
                    "POST",
                    "/family/consent",
                    {
                        "profile_id": pid,
                        "expected_revision": profile["revision"],
                        "operation_id": str(uuid4()),
                        "granted": True,
                        "confirmed": True,
                    },
                )
        return session

    def assign(self, case):
        scope = self.call("patient", "GET", "/care/state")
        d = next(
            d for d in scope["doctors"] if d["profile"]["display_name"] == "SYNTHETIC Mira Dev"
        )
        preferences = {
            "specialty": "general_medicine",
            "language": "en",
            "max_fee_inr": 0,
            "preferred_doctor": d["id"],
        }
        matched = self.call(
            "patient",
            "POST",
            f"/care/cases/{case['id']}/matches",
            {
                "profile_id": scope["profile_id"],
                "expected_revision": case["revision"],
                "preferences": preferences,
            },
        )
        assert matched["eligible"][0]["id"] == d["id"]
        return self.call(
            "patient",
            "POST",
            f"/care/cases/{case['id']}/assign",
            {
                "operation_id": str(uuid4()),
                "profile_id": scope["profile_id"],
                "expected_revision": case["revision"],
                "preferences": preferences,
                "doctor_id": d["id"],
                "doctor_revision": d["revision"],
                "verification_revision": d["verification_revision"],
                "target": case["target"],
                "confirmed": True,
                "consent_scope": "synthetic_case_assignment",
            },
        )


def stage_one():
    flags = {}
    with TestClient(application(), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        email = "phasee.journey." + uuid4().hex[:8] + "@example.test"
        j.login("patient", email)
        j.login("doctor", "phasee.doctor@example.test")
        flags["distinct_genuine_otp_mfa"] = True
        print("Genuine patient and doctor sessions ready", flush=True)
        j.call(
            "patient",
            "PUT",
            "/patient/profile",
            {
                "display_name": "SYNTHETIC Continuity Patient",
                "date_of_birth": "1990-01-01",
                "preferred_language": "en",
            },
        )
        created = j.call(
            "patient",
            "POST",
            "/chat/memory/profiles",
            {
                "operation_id": str(uuid4()),
                "label": "SYNTHETIC Continuity Record",
                "synthetic": True,
            },
        )
        memory = j.call(
            "patient", "POST", "/chat/memory/select", {"profile_id": created["profile_id"]}
        )
        memory = j.call(
            "patient",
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
        h = j.call("patient", "GET", "/chat")

        def send(message, **extra):
            nonlocal h
            h = j.call(
                "patient",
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

        send("How do I manage consent?")
        pref = j.call("patient", "GET", "/conversations")
        pref = j.call(
            "patient",
            "POST",
            "/conversations/consent",
            {"enabled": True, "revision": pref["revision"]},
        )
        archive = j.call("patient", "POST", "/conversations/save", {"epoch": pref["revision"]})[
            "conversations"
        ][0]["id"]
        send("Start synthetic intake", intake_action="start", synthetic_consent=True)
        send(TEXT)
        upload = client.post(
            "/api/v1/documents",
            headers={
                **j.auth_for("patient"),
                "Content-Type": "text/plain",
                "X-EzCare-Synthetic": "true",
            },
            content=(ROOT / "local-data/document-fixtures/synthetic-report.txt").read_bytes(),
        )
        assert upload.status_code == 202
        doc = upload.json()["id"]
        for _ in range(40):
            if j.call("patient", "GET", "/documents/" + doc)["state"] != "processing":
                break
            time.sleep(0.1)
        text = j.call("patient", "GET", f"/documents/{doc}/transcription")
        review = j.call(
            "patient",
            "POST",
            f"/documents/{doc}/review",
            {
                "action": "confirm",
                "expected_revision": 0,
                "source_sha256": text["extraction"]["sha256"],
                "confirm_indices": [0],
            },
        )
        directory = j.call("patient", "GET", "/care/state")
        doctor = next(
            d for d in directory["doctors"] if d["profile"]["display_name"] == "SYNTHETIC Mira Dev"
        )
        packets = j.call(
            "patient",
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
                "report_context": [{"document_id": doc, "review_revision": review["revision"]}],
                "confirmed": True,
                "retain_confirmed_transcriptions": True,
            },
        )
        packet = packets["packets"][0]
        generated = j.call("doctor", "POST", f"/care/sources/{packet['id']}/generate", {})
        assert generated["status"] == "awaiting_review"
        case = next(
            c
            for c in j.call("patient", "GET", "/care/state")["cases"]
            if c["id"] == generated["case_id"]
        )
        case = j.assign(case)
        reviewed = decide(j, case, state(j, case), "approve")
        release(j, case, reviewed)
        patient = j.call("patient", "GET", f"/care/cases/{case['id']}/demo-prescription")
        assert patient["status"] == "released" and "source_draft" not in json.dumps(patient)
        flags["patient_source_doctor_review_delivery"] = True
        # Reopening is a read, not a replay of the original offer/assignment.
        assert (
            j.call("doctor", "POST", f"/care/sources/{packet['id']}/generate", {})["case_id"]
            == case["id"]
        )
        print("Genuine consented intake, review and demo delivery passed", flush=True)
        target = j.call(
            "doctor", "GET", f"/care/cases/{case['id']}/demo-prescription/monitoring-target"
        )
        plan = j.call(
            "doctor",
            "POST",
            "/monitoring",
            {
                "operation_id": str(uuid4()),
                "case_id": case["id"],
                "target": target,
                "confirmed": True,
                "schedule": {
                    "starts_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
                    "timezone": "Asia/Kolkata",
                    "frequency_minutes": 1,
                    "duration_minutes": 1,
                    "response_window_minutes": 10,
                    "questions": ["progress", "symptoms"],
                    "reminder_kinds": ["followup"],
                },
            },
        )
        p = plan["plan"]
        plan = j.call(
            "patient",
            "POST",
            f"/monitoring/{p['id']}/decision",
            {
                "operation_id": str(uuid4()),
                "expected_revision": p["revision"],
                "plan_sha256": p["plan_sha256"],
                "action": "consent",
                "confirmed": True,
                "in_app_reminders": True,
            },
        )
        client.portal.call(client.app.state.monitoring.worker.tick)
        # The background worker can already own its bounded tick. A direct tick
        # then correctly skips overlap; observe completion rather than assuming
        # the skipped call delivered synchronously. Never resume a paused plan.
        deadline = time.monotonic() + 90
        while True:
            plan = j.call("patient", "GET", "/monitoring/" + p["id"])
            if plan["jobs"][0]["state"] == "delivered":
                break
            if plan["plan"]["state"] not in {"scheduled", "active"} or time.monotonic() >= deadline:
                raise RuntimeError(
                    "Synthetic reminder did not complete within the current authorized worker window"
                )
            time.sleep(2)
        j.call(
            "patient",
            "POST",
            f"/monitoring/{p['id']}/checkins",
            {
                "operation_id": str(uuid4()),
                "expected_revision": plan["plan"]["revision"],
                "job_id": plan["jobs"][0]["id"],
                "status": "completed",
                "synthetic": True,
                "answers": {
                    "progress": "SYNTHETIC reported improvement",
                    "symptoms": "SYNTHETIC blue marker less noticeable",
                },
            },
        )
        assert len(j.call("patient", "GET", "/monitoring/history")["observations"]) == 1
        flags["genuine_reminder_checkin"] = True
        fixture = {
            "email": email,
            "memory_profile": memory["active"]["id"],
            "packet_id": packet["id"],
            "packet_sha256": packet["snapshot_sha256"],
            "case_id": case["id"],
            "draft_id": generated["draft"]["id"],
            "archive_id": archive,
            "plan_id": p["id"],
            "flags": flags,
        }
        (HOME / "journey-references.json").write_text(json.dumps(fixture), encoding="utf-8")
        for who in ("patient", "doctor"):
            j.call(who, "POST", "/auth/logout", expected=204)


def restore():
    f = json.loads((HOME / "journey-references.json").read_text(encoding="utf-8"))
    flags = f["flags"]
    with TestClient(application(), headers={"Origin": "http://127.0.0.1:5173"}) as client:
        j = Journey(client)
        j.login("patient", f["email"])
        j.login("doctor", "phasee.doctor@example.test")
        assert (
            j.call("patient", "GET", "/conversations/" + f["archive_id"])["id"] == f["archive_id"]
        )
        memory = j.call(
            "patient", "POST", "/chat/memory/select", {"profile_id": f["memory_profile"]}
        )
        assert memory["active"]["consent"]
        listing = j.call("patient", "GET", "/care/sources")
        packet = next(p for p in listing["packets"] if p["id"] == f["packet_id"])
        assert packet["source_current"] and packet["snapshot_sha256"] == f["packet_sha256"]
        private = j.call("doctor", "GET", "/chat/drafts/" + f["draft_id"])
        assert private["id"] == f["draft_id"]
        unavailable = client.get(
            f"/api/v1/care/cases/{f['case_id']}/demo-prescription", headers=j.auth_for("patient")
        )
        assert unavailable.status_code in {403, 409}
        history = j.call("patient", "GET", "/monitoring/history")
        assert len(history["observations"]) == 1 and not history["execution_restored"]
        case = next(
            c for c in j.call("patient", "GET", "/care/state")["cases"] if c["id"] == f["case_id"]
        )
        case = j.assign(case)
        review = state(j, case)
        assert review["review_state"] == "pending" and not review.get("approval")
        review = decide(j, case, review, "approve")
        assert release(j, case, review)["status"] == "released"
        flags.update(
            actual_new_process=True,
            actual_database_restart=True,
            archive_and_medical_persistence=True,
            retained_source_hash_unchanged=True,
            private_draft_reauthorized=True,
            old_release_not_restored=True,
            fresh_assignment_approval_release=True,
            consented_checkin_history=True,
        )
        j.call("patient", "DELETE", "/care/sources/" + f["packet_id"])
        assert client.get(
            "/api/v1/chat/drafts/" + f["draft_id"], headers=j.auth_for("doctor")
        ).status_code in {403, 409}
        flags["packet_deletion_blocks_draft"] = True
        for who in ("patient", "doctor"):
            j.call(who, "POST", "/auth/logout", expected=204)
    (HOME / "journey-results.json").write_text(json.dumps(flags, indent=2), encoding="utf-8")
    print(json.dumps(flags), flush=True)


def restart_databases():
    verify_container()
    for name in ("ezcare-e-db", "ezcare-clinical-memory-v032", "ezcare-e-auth", "ezcare-e-rest"):
        item = json.loads(subprocess.check_output((*DOCKER, "inspect", name)))[0]
        if (
            name != "ezcare-clinical-memory-v032"
            and item["Config"]["Labels"].get("org.ezcare.phase") != "e"
        ):
            raise RuntimeError("Refusing to restart an unowned service")
        subprocess.run(
            (*DOCKER, "restart", "--time", "10", name),
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=35,
        )
    for name in ("ezcare-e-db", "ezcare-clinical-memory-v032"):
        for _ in range(40):
            if (
                subprocess.run(
                    (*DOCKER, "exec", name, "pg_isready"),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ).returncode
                == 0
            ):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("Existing database did not recover; no reset attempted")


if __name__ == "__main__":
    if "--restore" in sys.argv:
        restore()
    else:
        stage_one()
        restart_databases()
        subprocess.run((sys.executable, __file__, "--restore"), check=True, timeout=420)
