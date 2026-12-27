"""Provision the two owner-requested demo logins only in isolated test storage."""

import argparse
import asyncio
import json
import os
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

EMAILS = {"patient": "patient@ezcare.test", "doctor": "doctor@ezcare.test"}
ORIGIN = {"Origin": "http://127.0.0.1:5173"}
AUTH = "/auth/local"


class RoleClient:
    def __init__(self, client):
        self.client = client
        self.headers = {}
        self.cookies = {}

    def request(self, method, path, **kwargs):
        self.client.cookies = self.cookies
        headers = {**self.headers, **kwargs.pop("headers", {})}
        result = self.client.request(method, path, headers=headers, **kwargs)
        self.cookies = self.client.cookies
        return result

    def get(self, path):
        return self.request("GET", path)

    def post(self, path, **kwargs):
        return self.request("POST", path, **kwargs)


def load_secret_file(path):
    if not path.exists():
        with path.open("x", encoding="utf-8") as output:
            json.dump({role: {"password": secrets.token_urlsafe(27)} for role in EMAILS}, output)
    return json.loads(path.read_text(encoding="utf-8"))


def save_file(path, credentials):
    pending = path.with_name(path.name + ".pending")
    pending.write_text(json.dumps(credentials), encoding="utf-8")
    pending.replace(path)


def show_credentials(credentials):
    for role, email in EMAILS.items():
        print(f"{email}  password {credentials[role]['password']}")
    print("Doctor TOTP setup key: " + credentials["doctor"]["totp_secret"])


def call(client, method, path, body=None, *, status=200):
    response = client.request(
        method, "/api/v1" + path, **({"json": body} if body is not None else {})
    )
    if response.status_code != status:
        raise RuntimeError(
            f"Demo step {method} {path.split('/')[1]} returned HTTP {response.status_code}."
        )
    return response.json() if response.content else None


def login(client, role, entry, persist):
    from operate_phase_e import provision
    from phase_e_staff_smoke import totp

    body = {"email": EMAILS[role], "purpose": role, "password": entry["password"]}
    response = client.post("/api/v1" + AUTH + "/login", json=body)
    if response.status_code == 401 and "account" not in entry:
        value = call(client, "POST", AUTH + "/register", body)
    elif response.status_code == 200:
        value = response.json()
    else:
        raise RuntimeError(f"Demo {role} sign-in failed. Existing credentials were left intact.")
    if role == "doctor":
        for attempt in range(2):
            if not value.get("mfa_required"):
                raise RuntimeError("Expected actual doctor MFA.")
            verified = next((f for f in value["factors"] if f["status"] == "verified"), None)
            if verified is None:
                if not entry.get("factor_id"):
                    factor = call(client, "POST", AUTH + "/enroll", {})
                    entry.update(factor_id=factor["factor_id"], totp_secret=factor["secret"])
                    persist()
            elif verified["id"] != entry.get("factor_id"):
                raise RuntimeError(
                    "A different authenticator is already enrolled. No changes were made."
                )
            factor = {"factor_id": entry["factor_id"], "code": totp(entry["totp_secret"])}
            result = client.post("/api/v1" + AUTH + "/mfa", json=factor)
            if result.status_code == 401:
                time.sleep(31 - time.time() % 30)
                value = call(client, "POST", AUTH + "/login", body)
                result = client.post(
                    "/api/v1" + AUTH + "/mfa", json={**factor, "code": totp(entry["totp_secret"])}
                )
            if result.status_code != 200:
                raise RuntimeError(f"Demo TOTP failed (HTTP {result.status_code}).")
            value = result.json()
            if not value.get("provisioning_required"):
                break
            if attempt or "account" in entry:
                raise RuntimeError("Existing demo role is unavailable. No role was changed.")
            asyncio.run(provision(value["operator_proof"], "doctor"))
            time.sleep(31 - time.time() % 30)
            value = call(client, "POST", AUTH + "/login", body)
    session = value["session"]
    account = session["account"]["account_id"]
    if session["account"]["role"] != role or entry.get("account", account) != account:
        raise RuntimeError("Unexpected demo identity or role.")
    entry["account"] = account
    persist()
    client.headers["Authorization"] = "Bearer " + session["access_token"]
    if session.get("family_context"):
        client.headers["X-EzCare-Profile-Context"] = session["family_context"]
    return account


def approve_fixture(doctor, registration):
    from ezcare_core.clinical_memory.postgres import CONTAINER, DATABASE, DOCKER, verify_container
    from ezcare_core.local_environment import environment

    if environment().name != "test" or CONTAINER != "ezcare-test-clinical":
        raise RuntimeError("The fictional approval is restricted to test storage.")
    verify_container()
    target = str(UUID(doctor))
    if registration != "SYNTHETIC-EZCARE-DEMO":
        raise RuntimeError("Unexpected fictional registry reference.")
    sql = f"""
update care_private.verifications v
   set status='simulated_verified', revision=v.revision+1, history=v.history||jsonb_build_array(
       jsonb_build_object('actor','local-test-fixture-owner','status','simulated_verified',
       'reason','Fictional local demo only. No NMC registry review.', 'recorded_at',clock_timestamp()))
  from care_private.doctors d
 where v.doctor_id=d.id and v.doctor_id='{target}' and v.status='pending'
   and d.data->>'registration'='SYNTHETIC-EZCARE-DEMO';
"""
    subprocess.run(
        [
            *DOCKER,
            "exec",
            "-i",
            "--user",
            "postgres",
            CONTAINER,
            "psql",
            "-Xqw",
            "-v",
            "ON_ERROR_STOP=1",
            "-d",
            DATABASE,
            "-f",
            "-",
        ],
        input=sql.encode(),
        capture_output=True,
        check=True,
        timeout=10,
    )


def prepare_demo_profiles(patient, doctor, doctor_id):
    profile = call(patient, "GET", "/patient/profile")
    if profile is None:
        call(
            patient,
            "PUT",
            "/patient/profile",
            {
                "display_name": "Demo Patient",
                "date_of_birth": "1990-01-01",
                "preferred_language": "en",
            },
        )
    listing = call(doctor, "GET", "/care/state")
    existing = next((item for item in listing["doctors"] if item["id"] == doctor_id), None)
    if existing and existing["status"] in {"rejected", "suspended"}:
        raise RuntimeError(
            "The fictional profile is on hold. Existing review history was preserved."
        )
    if existing is None or datetime.fromisoformat(
        existing["profile"]["available_until"]
    ) <= datetime.now(UTC):
        now = datetime.now(UTC)
        call(
            doctor,
            "POST",
            "/care/doctors/profile",
            {
                "expected_revision": existing["revision"] if existing else 0,
                "synthetic": True,
                "display_name": "SYNTHETIC Demo Doctor",
                "qualifications": "SYNTHETIC local demonstration",
                "registration": "SYNTHETIC-EZCARE-DEMO",
                "specialties": ["general_medicine"],
                "languages": ["en"],
                "location": "SYNTHETIC EzCare",
                "fee_inr": 0,
                "available_from": now.isoformat(),
                "available_until": (now + timedelta(days=6)).isoformat(),
            },
        )
    approve_fixture(doctor_id, "SYNTHETIC-EZCARE-DEMO")
    listing = call(doctor, "GET", "/care/state")
    entry = next(item for item in listing["doctors"] if item["id"] == doctor_id)
    if entry["status"] != "simulated_verified":
        raise RuntimeError("Fictional doctor directory approval could not be confirmed.")
    return entry


def prepare_overview_records(patient):
    """Keep the opt-in walkthrough readings separate from exact-version case sources."""
    label = "SYNTHETIC Dashboard walkthrough"
    memory = call(patient, "GET", "/chat/memory")
    record_set = next((row for row in memory["profiles"] if row["label"] == label), None)
    created = record_set is None
    if created:
        record_set = call(
            patient,
            "POST",
            "/chat/memory/profiles",
            {
                "operation_id": str(uuid4()),
                "label": label,
                "synthetic": True,
            },
        )
    profile = record_set.get("profile_id") or record_set["id"]
    memory = call(patient, "POST", "/chat/memory/select", {"profile_id": profile})
    active = memory["active"]
    if created:
        memory = call(
            patient,
            "POST",
            "/chat/memory/consent",
            {
                "profile_id": profile,
                "operation_id": str(uuid4()),
                "expected_revision": active["revision"],
                "action": "grant",
                "notice_version": "synthetic-clinical-memory-v1",
            },
        )
    if not memory["active"]["consent"]:
        print(
            "Dashboard record set has no active consent. Its consent and records were preserved.",
            flush=True,
        )
        return
    for category, key, value in (
        ("observation", "blood_pressure", "118/77 mmHg (fictional)"),
        ("observation", "heart_rate", "68 bpm (fictional)"),
        ("observation", "weight", "70.4 kg (fictional)"),
        ("observation", "blood_oxygen", "98% (fictional)"),
        ("current_medications", "demo_pill", "Fictional medication placeholder"),
        (
            "document_reference",
            "demo_report",
            "Fictional report reference for the dashboard walkthrough",
        ),
    ):
        reference = f"synthetic:workspace-overview-{key}"
        if any(row["source_ref"] == reference or row["key"] == key for row in memory["records"]):
            continue
        # Re-running preserves existing and explicitly removed facts. The initial
        # walkthrough can be populated only during creation of its own record set.
        if not created:
            break
        call(
            patient,
            "POST",
            "/chat/memory/facts",
            {
                "profile_id": profile,
                "operation_id": str(uuid4()),
                "expected_revision": memory["active"]["revision"],
                "category": category,
                "key": key,
                "value": value,
                "origin": "patient_reported",
                "source": "Opt-in fictional dashboard walkthrough",
                "source_ref": reference,
            },
        )
        memory = call(patient, "GET", "/chat/memory")
    print("Dashboard walkthrough record set is available in Medical Records.", flush=True)


def create_case(patient, doctor, entry):
    # Reuse actual V0.3 intake, consented memory, retained handoff and exact-version assignment.
    family = call(patient, "GET", "/family/state")
    active = next(
        item for item in family["profiles"] if item["id"] == family["active"]["profile_id"]
    )
    if not active["consented"]:
        family = call(
            patient,
            "POST",
            "/family/consent",
            {
                "profile_id": active["id"],
                "operation_id": str(uuid4()),
                "expected_revision": active["revision"],
                "granted": True,
                "confirmed": True,
            },
        )
        patient.headers["X-EzCare-Profile-Context"] = family["active"]["context"]
    directory = call(patient, "GET", "/care/state")
    packets = call(doctor, "GET", "/care/sources")["packets"]
    for case in directory["cases"]:
        if (
            case["state"] in {"offered", "assigned"}
            and case["creator"] == entry["id"]
            and any(
                packet["case_id"] == case["id"] and packet["source_current"] for packet in packets
            )
        ):
            assign_case(patient, doctor, entry, directory, case)
            print(
                "Existing fictional assignment reconfirmed without recreating the case.", flush=True
            )
            return
    memory = call(patient, "GET", "/chat/memory")
    # Existing owned records remain intact. Select the walkthrough's own record.
    label = "SYNTHETIC EzCare demo case"
    existing = next((item for item in memory["profiles"] if item["label"] == label), None)
    created = existing or call(
        patient,
        "POST",
        "/chat/memory/profiles",
        {"operation_id": str(uuid4()), "label": label, "synthetic": True},
    )
    profile_id = created.get("profile_id") or created.get("id")
    memory = call(patient, "POST", "/chat/memory/select", {"profile_id": profile_id})
    if not memory["active"]["consent"]:
        memory = call(
            patient,
            "POST",
            "/chat/memory/consent",
            {
                "profile_id": profile_id,
                "expected_revision": memory["active"]["revision"],
                "operation_id": str(uuid4()),
                "action": "grant",
                "notice_version": "synthetic-clinical-memory-v1",
            },
        )
    chat = call(patient, "GET", "/chat")
    for message, extra in (
        ("Start synthetic intake", {"intake_action": "start", "synthetic_consent": True}),
        (
            "symptoms: SYNTHETIC blue marker pain; onset: yesterday; duration: 2 days; severity: mild; location: left knee; progression: unchanged; associated_symptoms: none reported; medical_history: no reported conditions; allergies: SYNTHETIC allergy fixture; medications: SYNTHETIC medication fixture; risk_factors: no reported exposures",
            {},
        ),
    ):
        chat = call(
            patient,
            "POST",
            "/chat/messages",
            {
                "conversation_id": chat["conversation_id"],
                "revision": chat["revision"],
                "turn_id": str(uuid4()),
                "message": message,
                **extra,
            },
        )
    fixture = (
        Path(__file__).resolve().parents[1] / "local-data/document-fixtures/synthetic-report.txt"
    )
    upload = patient.post(
        "/api/v1/documents",
        headers={"Content-Type": "text/plain", "X-EzCare-Synthetic": "true"},
        content=fixture.read_bytes(),
    )
    if upload.status_code != 202:
        raise RuntimeError(f"Fictional report upload returned HTTP {upload.status_code}.")
    document = upload.json()["id"]
    for _ in range(40):
        if call(patient, "GET", "/documents/" + document)["state"] != "processing":
            break
        time.sleep(0.1)
    transcription = call(patient, "GET", f"/documents/{document}/transcription")
    review = call(
        patient,
        "POST",
        f"/documents/{document}/review",
        {
            "action": "confirm",
            "expected_revision": 0,
            "source_sha256": transcription["extraction"]["sha256"],
            "confirm_indices": [0],
        },
    )
    retained = call(
        patient,
        "POST",
        "/care/sources",
        {
            "operation_id": str(uuid4()),
            "conversation_id": chat["conversation_id"],
            "revision": chat["revision"],
            "memory_profile": memory["active"]["id"],
            "memory_revision": memory["active"]["revision"],
            "doctor_id": entry["id"],
            "doctor_revision": entry["revision"],
            "verification_revision": entry["verification_revision"],
            "report_context": [{"document_id": document, "review_revision": review["revision"]}],
            "confirmed": True,
            "retain_confirmed_transcriptions": True,
        },
    )
    generated = call(doctor, "POST", f"/care/sources/{retained['packets'][0]['id']}/generate", {})
    if not generated.get("case_id"):
        missing = (generated.get("outcome") or {}).get("missing_information", [])
        raise RuntimeError(f"Fictional draft could not be generated: {', '.join(missing)}")
    case = next(
        item
        for item in call(patient, "GET", "/care/state")["cases"]
        if item["id"] == generated["case_id"]
    )
    assign_case(patient, doctor, entry, directory, case)
    print("Fictional intake, retained draft and consented assignment verified.", flush=True)


def assign_case(patient, doctor, entry, directory, case):
    call(
        patient,
        "POST",
        f"/care/cases/{case['id']}/assign",
        {
            "operation_id": str(uuid4()),
            "profile_id": directory["profile_id"],
            "expected_revision": case["revision"],
            "preferences": {
                "specialty": "general_medicine",
                "language": "en",
                "max_fee_inr": 0,
                "preferred_doctor": entry["id"],
            },
            "doctor_id": entry["id"],
            "doctor_revision": entry["revision"],
            "verification_revision": entry["verification_revision"],
            "target": case["target"],
            "confirmed": True,
            "consent_scope": "synthetic_case_assignment",
        },
    )
    call(doctor, "GET", f"/care/cases/{case['id']}/review")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--case",
        action="store_true",
        help="Confirm creation of a synthetic consented walkthrough case",
    )
    parser.add_argument(
        "--show-private",
        action="store_true",
        help="Display secrets only in your interactive terminal",
    )
    parser.add_argument(
        "--overview", action="store_true", help="Opt in to separate fictional dashboard readings"
    )
    args = parser.parse_args()
    if args.show_private and not sys.stdout.isatty():
        parser.error(
            "Display credentials only in your interactive owner terminal. Do not redirect output."
        )
    os.environ.update(EZCARE_LOCAL_ENVIRONMENT="test", EZCARE_LOCAL_AUTH_MODE="password")
    from ezcare_core.local_auth import application
    from ezcare_core.local_environment import environment

    path = environment().home / "demo-accounts.json"
    credentials = load_secret_file(path)
    if (
        args.show_private
        and not args.case
        and not args.overview
        and all(credentials[role].get("account") for role in EMAILS)
    ):
        show_credentials(credentials)
        return

    def persist():
        save_file(path, credentials)

    app = application()
    with TestClient(app, headers=ORIGIN) as client:
        patient, doctor = RoleClient(client), RoleClient(client)
        login(patient, "patient", credentials["patient"], persist)
        doctor_id = login(doctor, "doctor", credentials["doctor"], persist)
        entry = prepare_demo_profiles(patient, doctor, doctor_id)
        call(doctor, "GET", "/patient/profile", status=403)
        call(patient, "GET", "/admin/operations", status=403)
        print(
            "Persistent test patient and doctor logins, doctor MFA, and role isolation verified.",
            flush=True,
        )
        if args.case:
            create_case(patient, doctor, entry)
        if args.overview:
            prepare_overview_records(patient)
    if args.show_private:
        show_credentials(credentials)


if __name__ == "__main__":
    main()
