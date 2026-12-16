"""Focused distinct-identity onboarding/matching/assignment checks on isolated PostgreSQL."""

import base64
import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_clinical_memory import Sandbox
from test_drafts import generate

from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.care.store import PostgresCareStore
from ezcare_core.clinical_memory.postgres import PSQL, PostgresMemoryStore
from ezcare_core.private_chat_demo import demo_app


def rls(lab, name, query):
    person, role = lab.people.people[name]
    context = {
        "actor": person.claims.sub,
        "session": person.claims.session_id,
        "role": role,
        "aal": person.claims.aal,
        "expires": person.claims.exp,
    }
    encoded = base64.b64encode(json.dumps(context).encode()).decode()
    script = (
        "\\set VERBOSITY sqlstate\nbegin;set local role ezcare_care_runtime;select set_config('ezcare.care_context',convert_from(decode('"
        + encoded
        + "','base64'),'UTF8'),true) is not null;"
        + query
        + ";rollback;"
    )
    return subprocess.run(PSQL, input=script.encode(), capture_output=True)


class Lab(Sandbox):
    def __init__(self):
        self.people = SyntheticIdentities(
            {n: str(uuid4()) for n in ("patient", "doctor", "alternative", "admin")}
        )
        self.identity = self.people.people["doctor"][0]
        self.store = PostgresMemoryStore()
        self.client = TestClient(
            demo_app(self.people, memory_store=self.store, care_store=PostgresCareStore())
        )
        self.auth = self.auth_for("doctor")
        self.created = []
        self.view = None
        self.location = "SYNTHETIC " + uuid4().hex[:8]

    def auth_for(self, name):
        return {"Authorization": "Bearer " + self.people.people[name][0].token}

    def request(self, name, path, body=None):
        return self.client.request(
            "POST" if body is not None else "GET",
            "/api/v1/care" + path,
            headers=self.auth_for(name),
            **({"json": body} if body is not None else {}),
        )

    def start(self):
        for name in self.people.people:
            assert self.request(name, "/state").status_code == 200
        for name, fee in [("doctor", 300), ("alternative", 100)]:
            now = datetime.now(UTC)
            profile = dict(
                expected_revision=0,
                synthetic=True,
                display_name="SYNTHETIC " + name,
                qualifications="SYNTHETIC degree",
                registration="SYNTHETIC-DEMO",
                specialties=["general_medicine"],
                languages=["en", "hi"],
                location=self.location,
                fee_inr=fee,
                available_from=(now - timedelta(minutes=1)).isoformat(),
                available_until=(now + timedelta(hours=1)).isoformat(),
            )
            assert self.request(name, "/doctors/profile", profile).status_code == 200
            decision = dict(
                doctor_id=self.people.people[name][0].claims.sub,
                expected_revision=1,
                decision="simulated_verified",
                reason="Fictional demo only",
            )
            assert self.request("admin", "/doctors/verify", decision).status_code == 200

    def offer(self):
        self.create("Care source")
        self.write("allergies", "SYNTHETIC allergy fixture")
        self.write("current_medications", "SYNTHETIC medication fixture")
        history, doc, change, body, ref, draft = generate(self)
        queued = self.client.post(
            "/api/v1/chat/drafts/" + ref["id"] + "/await-review",
            headers=self.auth,
            json={"version": ref["version"], "content_sha256": ref["content_sha256"]},
        )
        assert queued.status_code == 200
        offer = self.request(
            "doctor",
            "/offers",
            {
                "operation_id": str(uuid4()),
                "patient_id": self.people.people["patient"][0].claims.sub,
                "target": queued.json()["review_target"],
            },
        )
        assert offer.status_code == 200, offer.json()
        return offer.json(), history, doc, change

    def preferences(self):
        return dict(
            specialty="general_medicine",
            language="en",
            max_fee_inr=500,
            preferred_doctor=self.identity.claims.sub,
            location=self.location,
        )

    def assignment(self, case, name="doctor"):
        state = self.request("patient", "/state").json()
        matches = self.request(
            "patient",
            f"/cases/{case['id']}/matches",
            {
                "profile_id": state["profile_id"],
                "expected_revision": case["revision"],
                "preferences": self.preferences(),
            },
        )
        assert matches.status_code == 200, matches.json()
        chosen = next(
            d
            for d in matches.json()["eligible"]
            if d["id"] == self.people.people[name][0].claims.sub
        )
        body = dict(
            operation_id=str(uuid4()),
            profile_id=state["profile_id"],
            expected_revision=case["revision"],
            preferences=self.preferences(),
            doctor_id=chosen["id"],
            doctor_revision=chosen["revision"],
            verification_revision=chosen["verification_revision"],
            target=case["target"],
            confirmed=True,
            consent_scope="synthetic_case_assignment",
        )
        assigned = self.request("patient", f"/cases/{case['id']}/assign", body)
        assert assigned.status_code == 200, assigned.json()
        return assigned.json(), body, matches.json()


@pytest.fixture
def lab():
    if os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1":
        pytest.skip("Opt-in isolated PostgreSQL fixture")
    value = Lab()
    with value:
        value.start()
        yield value
        actors = ",".join("'" + p.claims.sub + "'" for p, _ in value.people.people.values())
        sql = f"begin; delete from care_private.cases where creator in({actors}) or patient_id in({actors}); delete from care_private.verifications where doctor_id in({actors}); delete from care_private.doctors where id in({actors}); delete from care_private.actors where id in({actors}); commit;"
        result = subprocess.run(PSQL, input=sql.encode(), capture_output=True)
        assert result.returncode == 0


def test_onboarding_preference_confirmation_assignment_and_reassignment(lab):
    case, _, _, _ = lab.offer()
    assert "clinical_case_summary" not in json.dumps(lab.request("patient", "/state").json())
    assigned, body, matches = lab.assignment(case)
    assert (
        matches["eligible"][0]["preferred"] and matches["eligible"][0]["profile"]["fee_inr"] == 300
    )
    assert lab.request("doctor", f"/cases/{case['id']}").status_code == 200
    for role in ("patient", "admin", "alternative"):
        assert lab.request(role, f"/cases/{case['id']}").status_code in (403, 409)
    assert not lab.request("admin", "/state").json()["cases"]
    for role, count in [("patient", 0), ("admin", 0), ("alternative", 0), ("doctor", 1)]:
        result = rls(lab, role, "select count(*) from care_private.payloads")
        assert result.returncode == 0 and result.stdout.splitlines()[-1] == str(count).encode()
    assert rls(lab, "alternative", "select count(*) from memory_private.facts").returncode != 0
    reassigned, _, _ = lab.assignment(assigned, "alternative")
    assert lab.request("doctor", f"/cases/{case['id']}").status_code == 403
    assert lab.request("alternative", f"/cases/{case['id']}").status_code == 200
    end = lab.request(
        "patient",
        f"/cases/{case['id']}/end",
        {
            "operation_id": str(uuid4()),
            "profile_id": case["patient_profile"],
            "expected_revision": reassigned["revision"],
            "action": "withdrawn",
        },
    )
    assert end.status_code == 200
    assert lab.request("alternative", f"/cases/{case['id']}").status_code == 403


@pytest.mark.parametrize("change", ["report", "consent", "suspension", "patient_logout", "restart"])
def test_stale_sources_and_authorization_close_case_access(lab, change):
    case, history, document, review = lab.offer()
    case, _, _ = lab.assignment(case)
    if change == "report":
        result = lab.client.post(
            "/api/v1/documents/" + document + "/review",
            headers=lab.auth,
            json={
                **review,
                "expected_revision": 1,
                "action": "correct",
                "finding_index": 0,
                "field": "value",
                "replacement": "8.50",
            },
        )
        assert result.status_code == 200
    elif change == "consent":
        lab.consent("revoke")
    elif change == "suspension":
        assert (
            lab.request(
                "admin",
                "/doctors/verify",
                dict(
                    doctor_id=lab.identity.claims.sub,
                    expected_revision=2,
                    decision="suspended",
                    reason="SYNTHETIC suspension",
                ),
            ).status_code
            == 200
        )
    elif change == "patient_logout":
        assert (
            lab.client.post("/api/v1/auth/logout", headers=lab.auth_for("patient")).status_code
            == 204
        )
    else:
        lab.client.app.state.care.origins.clear()
    result = lab.request("doctor", f"/cases/{case['id']}")
    assert result.status_code in (403, 409) and "clinical_case_summary" not in result.text


def test_confirmation_target_and_profile_are_mandatory(lab):
    case, _, _, _ = lab.offer()
    state = lab.request("patient", "/state").json()
    query = dict(profile_id=state["profile_id"], expected_revision=0, preferences=lab.preferences())
    matches = lab.request("patient", f"/cases/{case['id']}/matches", query).json()
    d = matches["eligible"][0]
    body = {
        **query,
        "operation_id": str(uuid4()),
        "doctor_id": d["id"],
        "doctor_revision": d["revision"],
        "verification_revision": d["verification_revision"],
        "target": case["target"],
        "confirmed": True,
        "consent_scope": "synthetic_case_assignment",
    }
    for updated, expected in [
        ({"confirmed": False}, 422),
        ({"profile_id": str(uuid4())}, 409),
        ({"target": {**case["target"], "content_sha256": "0" * 64}}, 409),
    ]:
        assert (
            lab.request("patient", f"/cases/{case['id']}/assign", {**body, **updated}).status_code
            == expected
        )
    assert lab.request("doctor", f"/cases/{case['id']}").status_code == 403


def test_verification_mfa_and_no_self_verification(lab):
    decision = dict(
        doctor_id=lab.identity.claims.sub,
        expected_revision=2,
        decision="simulated_verified",
        reason="Must be admin",
    )
    assert lab.request("doctor", "/doctors/verify", decision).status_code == 403
    for name in ("doctor", "admin"):
        person = lab.people.people[name][0]
        old = person.claims
        person.claims = old.model_copy(update={"aal": "aal1"})
        assert lab.request(name, "/state").status_code == 403
        person.claims = old
    bad = lab.request("admin", "/doctors/verify", {**decision, "decision": "suspended"})
    assert bad.status_code == 200
    doctors = bad.json()["doctors"]
    assert next(d for d in doctors if d["id"] == lab.identity.claims.sub)["status"] == "suspended"


def test_matching_unknown_availability_and_preferences_are_not_inferred():
    from ezcare_core.care.contracts import Preferences
    from ezcare_core.care.service import Care

    now = datetime.now(UTC)
    identity = str(uuid4())
    profile = {
        "specialties": ["general_medicine"],
        "languages": ["en"],
        "fee_inr": 100,
        "location": "SYNTHETIC DemoCity",
        "available_from": (now - timedelta(minutes=1)).isoformat(),
        "available_until": (now + timedelta(minutes=10)).isoformat(),
    }
    doctors = [
        {
            "id": identity,
            "status": "simulated_verified",
            "profile": {**profile, "available_from": None, "available_until": None},
        },
        {
            "id": str(uuid4()),
            "status": "simulated_verified",
            "profile": {**profile, "fee_inr": 600},
        },
        {"id": str(uuid4()), "status": "simulated_verified", "profile": profile},
    ]
    result = Care.rank(
        doctors,
        Preferences(
            specialty="general_medicine", language="en", max_fee_inr=500, preferred_doctor=identity
        ),
        now=now,
    )
    assert len(result["eligible"]) == 1 and not result["eligible"][0]["preferred"]
    assert any(
        "Availability unknown" in reason for d in result["excluded"] for reason in d["reasons"]
    )
    assert any("Fee exceeds" in reason for d in result["excluded"] for reason in d["reasons"])
