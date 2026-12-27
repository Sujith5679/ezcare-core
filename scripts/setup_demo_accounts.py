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
JOURNEY_EMAILS = {"patient": "patient2@ezcare.test", "doctor": "doctor2@ezcare.test"}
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


def show_credentials(credentials, emails=EMAILS):
    for role, email in emails.items():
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


def login(client, role, entry, persist, emails=EMAILS):
    from operate_phase_e import provision
    from phase_e_staff_smoke import totp

    body = {"email": emails[role], "purpose": role, "password": entry["password"]}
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
    if registration not in {"SYNTHETIC-EZCARE-DEMO", "SYNTHETIC-EZCARE-JOURNEY"}:
        raise RuntimeError("Unexpected fictional registry reference.")
    sql = f"""
update care_private.verifications v
   set status='simulated_verified', revision=v.revision+1, history=v.history||jsonb_build_array(
       jsonb_build_object('actor','local-test-fixture-owner','status','simulated_verified',
       'reason','Fictional local demo only. No NMC registry review.', 'recorded_at',clock_timestamp()))
  from care_private.doctors d
 where v.doctor_id=d.id and v.doctor_id='{target}' and v.status='pending'
   and d.data->>'registration'='{registration}';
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


def prepare_demo_profiles(patient, doctor, doctor_id, *, journey=False):
    registration = "SYNTHETIC-EZCARE-JOURNEY" if journey else "SYNTHETIC-EZCARE-DEMO"
    profile = call(patient, "GET", "/patient/profile")
    if profile is None:
        call(
            patient,
            "PUT",
            "/patient/profile",
            {
                "display_name": "Journey Patient" if journey else "Demo Patient",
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
                "display_name": "SYNTHETIC Journey Doctor" if journey else "SYNTHETIC Demo Doctor",
                "qualifications": "SYNTHETIC local demonstration",
                "registration": registration,
                "specialties": ["general_medicine"],
                "languages": ["en"],
                "location": "SYNTHETIC EzCare",
                "fee_inr": 0,
                "available_from": now.isoformat(),
                "available_until": (now + timedelta(days=6)).isoformat(),
            },
        )
    approve_fixture(doctor_id, registration)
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


def create_case(patient, doctor, entry, *, journey=False, followup=False):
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
    memory = call(patient, "GET", "/chat/memory")
    label = "SYNTHETIC Journey follow-up case" if followup else "SYNTHETIC EzCare demo case"
    existing = next((item for item in memory["profiles"] if item["label"] == label), None)
    directory = call(patient, "GET", "/care/state")
    packets = call(doctor, "GET", "/care/sources")["packets"]
    for case in directory["cases"]:
        if (
            case["state"] in {"offered", "assigned"}
            and case["creator"] == entry["id"]
            and (not journey or (existing and case["source_profile"] == existing["id"]))
            and any(
                packet["case_id"] == case["id"] and packet["source_current"] for packet in packets
            )
        ):
            if journey and case["state"] == "assigned":
                call(
                    patient,
                    "POST",
                    f"/care/cases/{case['id']}/reconfirm",
                    {
                        "operation_id": str(uuid4()),
                        "expected_revision": case["revision"],
                        "confirmed": True,
                    },
                )
                call(doctor, "GET", f"/care/cases/{case['id']}/review")
            else:
                assign_case(patient, doctor, entry, directory, case)
            print(
                "Existing fictional assignment reconfirmed without recreating the case.", flush=True
            )
            return case["id"]
    # Existing owned records remain intact. Select the walkthrough's own record.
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
    if chat.get("intake") is not None:
        chat = call(patient, "POST", "/chat/reset", {"conversation_id": chat["conversation_id"]})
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
    filename = "synthetic-table-v033.png" if journey else "synthetic-report.txt"
    fixture = Path(__file__).resolve().parents[1] / "local-data/document-fixtures" / filename
    upload = patient.post(
        "/api/v1/documents",
        headers={
            "Content-Type": "image/png" if journey else "text/plain",
            "X-EzCare-Synthetic": "true",
        },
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
    return case["id"]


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


def prepare_journey_conversation(patient, doctor, case_id):
    path = f"/care/cases/{case_id}"
    review = call(doctor, "GET", f"{path}/review")

    def decision(who, action):
        nonlocal review
        packet = {
            "assignment_revision": review["assignment_revision"],
            "expected_sequence": review["sequence"],
            "operation_id": str(uuid4()),
            "action": action,
        }
        if who is doctor:
            revision = review["current_revision"]
            packet.update(
                revision_id=revision["id"],
                content_sha256=revision["content_sha256"],
                context_reviewed=True,
            )
        call(who, "POST", f"{path}/review/{'doctor' if who is doctor else 'patient'}", packet)
        review = call(doctor, "GET", f"{path}/review")

    if review["consultation"] == "none":
        decision(doctor, "request_consultation")
    if review["consultation"] == "requested":
        decision(patient, "accept_consultation")
    if review["consultation"] == "accepted":
        decision(doctor, "start_consultation")
    if review["consultation"] == "active":
        for who, note in (
            (
                doctor,
                "I have reviewed the sample transcription. Has the blue marker changed since yesterday?",
            ),
            (patient, "Thank you. The blue marker is unchanged in this practice case."),
        ):
            if any(item["text"] == note for item in review["messages"]):
                continue
            call(
                who,
                "POST",
                f"{path}/consultation/messages",
                {
                    "assignment_revision": review["assignment_revision"],
                    "expected_sequence": review["sequence"],
                    "operation_id": str(uuid4()),
                    "synthetic": True,
                    "note": note,
                },
            )
            review = call(doctor, "GET", f"{path}/review")
    print("Journey consultation and two persisted sample messages verified.", flush=True)


def prepare_journey_appointment(patient):
    current = call(patient, "GET", "/appointments")
    if current["upcoming"] or current["past"] or current["proposals"]:
        return
    preview = call(patient, "GET", "/appointments/resume")
    if preview["count"]:
        print(
            "Existing journey appointment requires explicit resumption in the browser.", flush=True
        )
        return
    if not current["consented"]:
        current = call(
            patient,
            "POST",
            "/appointments/consent",
            {
                "profile_id": current["profile_id"],
                "expected_revision": current["consent_revision"],
                "operation_id": str(uuid4()),
                "granted": True,
                "confirmed": True,
                "synthetic": True,
            },
        )
    chat = call(patient, "GET", "/chat")

    def discover(value):
        nonlocal chat
        chat = call(
            patient,
            "POST",
            "/chat/messages",
            {
                "conversation_id": chat["conversation_id"],
                "revision": chat["revision"],
                "turn_id": str(uuid4()),
                "message": "Search sample appointment locations",
                "discovery_command": value,
            },
        )
        return chat["discovery"]

    found = discover(
        {
            "action": "search",
            "preferences": {"place": "delhi", "radius_km": 3, "kinds": ["clinic"], "live": False},
        }
    )
    selected = discover(
        {
            "action": "select",
            "search_id": found["search_id"],
            "listing_id": found["cards"][0]["listing"]["id"],
            "result_sha256": found["result_sha256"],
            "confirmed": True,
        }
    )
    proposed = call(
        patient,
        "POST",
        "/appointments/proposals",
        {
            "profile_id": current["profile_id"],
            "consent_revision": current["consent_revision"],
            "operation_id": str(uuid4()),
            "action": "book",
            "target": selected["handoff"],
            "slot": current["slots"][-1],
        },
    )
    item = proposed["proposals"][0]
    booked = call(
        patient,
        "POST",
        "/appointments/confirm",
        {
            "profile_id": current["profile_id"],
            "consent_revision": proposed["consent_revision"],
            "operation_id": str(uuid4()),
            "proposal_id": item["id"],
            "details_sha256": item["details_sha256"],
            "confirmed": True,
        },
    )
    if not booked["upcoming"]:
        raise RuntimeError("Journey booking was not confirmed.")
    print("Persistent simulated journey appointment confirmed.", flush=True)


def prepare_journey_followup(patient, doctor, case_id, client, *, replace_paused=False):
    history = call(patient, "GET", "/monitoring/history")
    plans = [plan for plan in history["plans"] if plan["case_id"] == case_id]
    plan_ids = {plan["id"] for plan in plans}
    if any(row["plan_id"] in plan_ids for row in history["observations"]):
        print("Retained journey follow-up observations already exist.", flush=True)
        return
    if plans and not (
        replace_paused and len(plans) == 1 and plans[0]["state"] in {"paused", "expired"}
    ):
        print(
            "Retained journey follow-up plan found. Its state is " + plans[0]["state"], flush=True
        )
        return
    case_path = f"/care/cases/{case_id}"
    current = call(doctor, "GET", case_path + "/review")
    revision = current["current_revision"]
    assignment = current["assignment_revision"]
    if current["review_state"] == "pending":
        current = call(
            doctor,
            "POST",
            case_path + "/review/doctor",
            {
                "assignment_revision": assignment,
                "expected_sequence": current["sequence"],
                "operation_id": str(uuid4()),
                "action": "approve",
                "revision_id": revision["id"],
                "content_sha256": revision["content_sha256"],
                "context_reviewed": True,
            },
        )
    delivery = current["demo_delivery"]
    if delivery["status"] != "released":
        if delivery["status"] != "prepared":
            delivery = call(
                doctor,
                "POST",
                case_path + "/demo-prescription/prepare",
                {
                    "assignment_revision": assignment,
                    "expected_review_sequence": current["sequence"],
                    "review_revision_id": revision["id"],
                    "review_content_sha256": revision["content_sha256"],
                    "operation_id": str(uuid4()),
                },
            )
        call(
            doctor,
            "POST",
            case_path + "/demo-prescription/release",
            {
                "assignment_revision": assignment,
                "prescription_id": delivery["prescription"]["prescription_id"],
                "artifact_sha256": delivery["artifact_sha256"],
                "expected_revision": delivery["revision"],
                "operation_id": str(uuid4()),
                "confirmed": True,
                "approval_sha256": delivery["approval_sha256"],
            },
        )
    target = call(doctor, "GET", case_path + "/demo-prescription/monitoring-target")
    view = call(
        doctor,
        "POST",
        "/monitoring",
        {
            "operation_id": str(uuid4()),
            "case_id": case_id,
            "target": target,
            "confirmed": True,
            "schedule": {
                "starts_at": (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
                "timezone": "Asia/Kolkata",
                "frequency_minutes": 5,
                "duration_minutes": 10,
                "response_window_minutes": 10,
                "questions": ["progress", "symptoms"],
                "reminder_kinds": ["followup"],
            },
        },
    )
    plan = view["plan"]
    path = f"/monitoring/{plan['id']}"
    call(
        patient,
        "POST",
        path + "/decision",
        {
            "operation_id": str(uuid4()),
            "expected_revision": plan["revision"],
            "plan_sha256": plan["plan_sha256"],
            "action": "consent",
            "confirmed": True,
            "in_app_reminders": True,
        },
    )
    client.portal.call(client.app.state.monitoring.worker.tick)
    deadline = time.monotonic() + 55
    job = None
    while time.monotonic() < deadline:
        view = call(patient, "GET", path)
        job = next((row for row in view["jobs"] if row["state"] == "delivered"), None)
        if job or view["plan"]["state"] not in {"scheduled", "active"}:
            break
        time.sleep(1)
    if job is None:
        raise RuntimeError(
            "The authorized simulated follow-up did not deliver in the worker window."
        )
    call(
        patient,
        "POST",
        path + "/checkins",
        {
            "operation_id": str(uuid4()),
            "expected_revision": view["plan"]["revision"],
            "job_id": job["id"],
            "status": "completed",
            "synthetic": True,
            "answers": {
                "progress": "Reported improvement in this fictional follow-up.",
                "symptoms": "The fictional blue marker is less noticeable.",
            },
        },
    )
    call(doctor, "GET", path + "/review")
    print(
        "Persistent simulated care plan, reminder, check-in and progress review verified.",
        flush=True,
    )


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
        "--journey",
        action="store_true",
        help="Use only patient2 and doctor2 in isolated test storage",
    )
    parser.add_argument(
        "--overview", action="store_true", help="Opt in to separate fictional dashboard readings"
    )
    parser.add_argument(
        "--replace-paused-followup",
        action="store_true",
        help="Create one replacement for a paused or expired sample plan without observations",
    )
    args = parser.parse_args()
    if args.replace_paused_followup and not args.journey:
        parser.error("A sample follow-up replacement requires --journey.")
    if args.show_private and not sys.stdout.isatty():
        parser.error(
            "Display credentials only in your interactive owner terminal. Do not redirect output."
        )
    os.environ.update(EZCARE_LOCAL_ENVIRONMENT="test", EZCARE_LOCAL_AUTH_MODE="password")
    from ezcare_core.local_auth import application
    from ezcare_core.local_environment import environment

    emails = JOURNEY_EMAILS if args.journey else EMAILS
    path = environment().home / ("journey-accounts.json" if args.journey else "demo-accounts.json")
    credentials = load_secret_file(path)
    if (
        args.show_private
        and not args.case
        and not args.overview
        and not args.replace_paused_followup
        and all(credentials[role].get("account") for role in EMAILS)
    ):
        show_credentials(credentials, emails)
        return

    def persist():
        save_file(path, credentials)

    app = application()
    with TestClient(app, headers=ORIGIN) as client:
        patient, doctor = RoleClient(client), RoleClient(client)
        login(patient, "patient", credentials["patient"], persist, emails)
        doctor_id = login(doctor, "doctor", credentials["doctor"], persist, emails)
        entry = prepare_demo_profiles(patient, doctor, doctor_id, journey=args.journey)
        call(doctor, "GET", "/patient/profile", status=403)
        call(patient, "GET", "/admin/operations", status=403)
        print(
            "Persistent test patient and doctor logins, doctor MFA, and role isolation verified.",
            flush=True,
        )
        if args.case or args.journey:
            case_id = create_case(patient, doctor, entry, journey=args.journey)
            if args.journey:
                prepare_journey_conversation(patient, doctor, case_id)
                prepare_journey_appointment(patient)
                followup_id = create_case(patient, doctor, entry, journey=True, followup=True)
                (path.parent / "journey-references.json").write_text(
                    json.dumps(
                        {
                            "case": case_id,
                            "followup_case": followup_id,
                        },
                        indent=2,
                    ),
                    encoding="utf-8",
                )
                prepare_overview_records(patient)
                prepare_journey_followup(
                    patient,
                    doctor,
                    followup_id,
                    client,
                    replace_paused=args.replace_paused_followup,
                )
        if args.overview and not args.journey:
            prepare_overview_records(patient)
    if args.show_private:
        show_credentials(credentials, emails)


if __name__ == "__main__":
    main()
