"""Register two fictional identities in the test environment and check clean isolation."""

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from uuid import uuid4


def clean_census():
    script = Path(__file__).with_name("prepare_application.py")
    value = subprocess.check_output(
        [sys.executable, str(script), "--environment", "clean", "--census-only"], timeout=45
    )
    return json.loads(value)["rows"]


def main():
    os.environ["EZCARE_LOCAL_ENVIRONMENT"] = "test"
    from fastapi.testclient import TestClient
    from operate_phase_e import provision
    from phase_e_smoke import email_code
    from phase_e_staff_smoke import totp

    from ezcare_core.local_auth import application
    from ezcare_core.local_environment import environment

    baseline = clean_census()
    origin = {"Origin": "http://127.0.0.1:5173"}
    result = {"clean_before": True}
    with TestClient(application(), headers=origin) as client:

        def call(method, path, *, expected=200, headers=None, **kwargs):
            response = client.request(method, "/api/v1" + path, headers=headers, **kwargs)
            if response.status_code != expected:
                raise RuntimeError(
                    f"{method} {path.split('/')[1]} returned HTTP {response.status_code}"
                )
            if response.content:
                return response.json()

        def email_login(email, role, intent="register"):
            call(
                "POST",
                "/auth/local/code",
                expected=202,
                json={"email": email, "intent": intent, "purpose": role},
            )
            otp = asyncio.run(email_code(email))
            return call(
                "POST", "/auth/local/verify", json={"email": email, "code": otp, "purpose": role}
            )

        person_email = f"clean-check-patient-{uuid4().hex[:10]}@example.test"
        account = email_login(person_email, "patient")["session"]
        assert account["account"]["role"] == "patient"
        assert call("GET", "/auth/local/session")["account"] == account["account"]
        headers = {"Authorization": "Bearer " + account["access_token"]}
        family = call("GET", "/family/state", headers=headers)
        profile = family["profiles"][0]
        family = call(
            "POST",
            "/family/select",
            headers=headers,
            json={
                "profile_id": profile["id"],
                "expected_revision": family["selection_revision"],
                "confirmed": True,
            },
        )
        headers["X-EzCare-Profile-Context"] = family["active"]["context"]
        call(
            "POST",
            "/family/consent",
            headers=headers,
            json={
                "profile_id": profile["id"],
                "expected_revision": profile["revision"],
                "operation_id": str(uuid4()),
                "granted": True,
                "confirmed": True,
            },
        )
        call(
            "PUT",
            "/patient/profile",
            headers=headers,
            json={
                "display_name": "SYNTHETIC Preview Patient",
                "date_of_birth": "1990-01-01",
                "preferred_language": "en",
            },
        )
        assert not call("GET", "/care/state", headers=headers)["doctors"]
        chat = call("GET", "/chat", headers=headers)
        assert (
            not chat["turns"]
            and not chat["discovery_enabled"]
            and not chat["synthetic_documents_enabled"]
        )
        pref = call("GET", "/conversations", headers=headers)
        assert not pref["conversations"]
        pref = call(
            "POST",
            "/conversations/consent",
            headers=headers,
            json={"enabled": True, "revision": pref["revision"]},
        )
        chat = call(
            "POST",
            "/chat/messages",
            headers=headers,
            json={
                "conversation_id": chat["conversation_id"],
                "revision": chat["revision"],
                "turn_id": str(uuid4()),
                "message": "How do I manage consent?",
            },
        )
        archives = call(
            "POST",
            "/conversations/save",
            headers=headers,
            json={
                "epoch": pref["revision"],
                "conversation_id": chat["conversation_id"],
                "revision": chat["revision"],
            },
        )
        archive = archives["conversations"][0]["id"]
        assert len(call("GET", "/conversations/" + archive, headers=headers)["turns"]) == 1
        call("POST", "/auth/local/logout", expected=204, json={})
        ended = client.get("/api/v1/conversations", headers=headers)
        assert ended.status_code in {401, 403}
        result.update(patient_otp=True, empty_patient_views=True, consented_archive_retrieval=True)

        doctor_email = f"clean-check-doctor-{uuid4().hex[:10]}@example.test"
        assert email_login(doctor_email, "doctor")["mfa_required"]
        call("GET", "/auth/local/session", expected=401)
        factor = call("POST", "/auth/local/enroll", json={})
        mfa = call(
            "POST",
            "/auth/local/mfa",
            json={"factor_id": factor["factor_id"], "code": totp(factor["secret"])},
        )
        assert mfa["provisioning_required"] and "session" not in mfa
        asyncio.run(provision(mfa["operator_proof"], "doctor"))
        assert email_login(doctor_email, "doctor", intent="sign_in")["mfa_required"]
        # Finish the owner's required fresh session with a new TOTP window.
        time.sleep(31 - time.time() % 30)
        doctor_session = call(
            "POST",
            "/auth/local/mfa",
            json={"factor_id": factor["factor_id"], "code": totp(factor["secret"])},
        )["session"]
        doctor = doctor_session["account"]
        assert doctor["role"] == "doctor" and doctor["assurance_level"] == "aal2"
        staff = {"Authorization": "Bearer " + doctor_session["access_token"]}
        assert call("GET", "/care/state", headers=staff)["cases"] == []
        call("GET", "/conversations/" + archive, headers=staff, expected=403)
        urgent = call("POST", "/safety/emergency", json={"message": "I cannot breathe"})
        assert urgent["urgent"] and not urgent["clinical_use_enabled"]
        result.update(
            doctor_otp_mfa_provisioning=True,
            empty_doctor_queue=True,
            doctor_archive_denial=True,
            deterministic_emergency=True,
        )
    if clean_census() != baseline:
        raise RuntimeError(
            "The clean census changed during verification. Inspect concurrent activity."
        )
    result["clean_after"] = True
    (environment().home / "verification-results.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    main()
