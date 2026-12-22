"""Focused family journey and critical authorization checks in isolated PostgreSQL."""

import asyncio
import base64
import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from test_care import Lab
from test_delivery import release
from test_monitoring import consent, create
from test_review import decide, state

from ezcare_core.appointments.store import PostgresAppointmentStore
from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.care.store import PostgresCareStore
from ezcare_core.clinical_memory.postgres import PSQL, PostgresMemoryStore
from ezcare_core.family.contracts import CaregiverCheckin
from ezcare_core.family.store import PostgresFamilyStore
from ezcare_core.monitoring.store import PostgresMonitoringStore
from ezcare_core.private_chat_demo import demo_app


def family_rls(lab, name, query):
    person, role = lab.people.people[name]
    ctx = dict(
        actor=person.claims.sub,
        session=person.claims.session_id,
        role=role,
        aal=person.claims.aal,
        expires=person.claims.exp,
    )
    encoded = base64.b64encode(json.dumps(ctx).encode()).decode()
    script = (
        "begin; set local role ezcare_family_runtime; select set_config('ezcare.family_context',convert_from(decode('"
        + encoded
        + "','base64'),'UTF8'),true) is not null;"
        + query
        + ";rollback;"
    )
    return subprocess.run(PSQL, input=script.encode(), capture_output=True, timeout=8)


class FamilyLab(Lab):
    def __init__(self):
        self.people = SyntheticIdentities(
            {n: str(uuid4()) for n in ("patient", "doctor", "alternative", "admin", "caregiver")}
        )
        self.identity = self.people.people["doctor"][0]
        self.store = PostgresMemoryStore()
        self.client = TestClient(
            demo_app(
                self.people,
                memory_store=self.store,
                care_store=PostgresCareStore(),
                appointment_store=PostgresAppointmentStore(),
                monitoring_store=PostgresMonitoringStore(),
                family_store=PostgresFamilyStore(),
            )
        )
        self.contexts = {}
        self.auth = self.auth_for("doctor")
        self.created, self.view = [], None
        self.location = "SYNTHETIC " + uuid4().hex[:8]

    def auth_for(self, name):
        return {
            **super().auth_for(name),
            **(
                {"X-EzCare-Profile-Context": self.contexts[name]} if self.contexts.get(name) else {}
            ),
        }

    def start(self):
        people = self.people.people
        self.people.people = {n: p for n, p in people.items() if n != "caregiver"}
        try:
            super().start()
        finally:
            self.people.people = people

    def family(self, name, path="/state", body=None, *, status=200):
        r = self.client.request(
            "POST" if body is not None else "GET",
            "/api/v1/family" + path,
            headers=self.auth_for(name),
            **({"json": body} if body is not None else {}),
        )
        assert r.status_code == status, (name, path, r.status_code, r.text)
        if status == 200 and "active" in r.json():
            self.contexts[name] = (r.json()["active"] or {}).get("context")
        return r.json()

    def register(self):
        for name in self.people.people:
            s = self.family(name, "/session", {})
            self.contexts[name] = s.get("family_context")

    def select_family(self, name, pid):
        s = self.family(name)
        return self.family(
            name,
            "/select",
            dict(
                profile_id=pid,
                expected_revision=s.get(
                    "selection_revision", (s["active"] or {}).get("revision", 0)
                ),
                confirmed=True,
            ),
        )

    def consent_family(self, granted=True):
        s = self.family("patient")
        p = next(p for p in s["profiles"] if p["id"] == s["active"]["profile_id"])
        return self.family(
            "patient",
            "/consent",
            dict(
                profile_id=p["id"],
                expected_revision=p["revision"],
                operation_id=str(uuid4()),
                granted=granted,
                confirmed=True,
            ),
        )


@pytest.fixture
def family_lab():
    if os.getenv("EZCARE_TEST_CLINICAL_MEMORY") != "1":
        pytest.skip("Opt-in isolated synthetic PostgreSQL")
    lab = FamilyLab()
    with lab:
        lab.register()
        lab.client.portal.call(lab.client.app.state.monitoring.worker.stop)
        yield lab
        # Preserve all historical artifacts. Random fixture actors expire; erase only
        # their explicitly created clinical memory through its existing consent API.


def test_scoped_family_switching_guardian_revocation_and_emergency(family_lab):
    lab = family_lab
    lab.consent_family()
    original = lab.family("patient")["active"]["profile_id"]
    caregiver = lab.people.people["caregiver"][0].claims.sub
    lab.family(
        "patient",
        "/records",
        dict(
            profile_id=original,
            operation_id=str(uuid4()),
            wording="SYNTHETIC SELF PRIVATE CANARY",
            confirmed=True,
        ),
    )
    dependent = str(uuid4())
    lab.family(
        "patient",
        "/profiles",
        dict(operation_id=dependent, label="SYNTHETIC Dependent", kind="dependent", synthetic=True),
    )
    old_headers = lab.auth_for("patient")
    h = lab.client.get("/api/v1/chat", headers=old_headers).json()
    lab.select_family("patient", dependent)
    assert lab.family("patient", "/workspace")["records"] == []
    assert lab.client.get("/api/v1/chat", headers=old_headers).status_code == 409
    assert (
        lab.client.get("/api/v1/chat", headers=lab.auth_for("patient")).json()["conversation_id"]
        != h["conversation_id"]
    )
    lab.consent_family()
    scopes = ["appointments.read", "contacts.inbox", "emergency.notify"]
    appointment_scope = lab.client.get(
        "/api/v1/appointments", headers=lab.auth_for("patient")
    ).json()
    native = lab.client.post(
        "/api/v1/appointments/consent",
        headers=lab.auth_for("patient"),
        json=dict(
            profile_id=dependent,
            expected_revision=appointment_scope["consent_revision"],
            operation_id=str(uuid4()),
            granted=True,
            confirmed=True,
            synthetic=True,
        ),
    )
    assert native.status_code == 200
    grant = str(uuid4())
    lab.family(
        "patient",
        "/grants",
        dict(
            operation_id=grant,
            profile_id=dependent,
            caregiver_id=caregiver,
            scopes=scopes,
            confirmed=True,
        ),
    )
    lab.select_family("caregiver", dependent)
    assert len(lab.family("caregiver")["profiles"]) == 1
    w = lab.family("caregiver", "/workspace")
    assert not w["records"] and not w["plans"]
    assert (
        family_rls(
            lab, "caregiver", "select count(*) from family_private.records"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    assert (
        family_rls(
            lab, "caregiver", "select count(*) from family_private.profiles"
        ).stdout.splitlines()[-1]
        == b"1"
    )
    assert (
        family_rls(lab, "caregiver", "select count(*) from care_private.payloads").returncode != 0
    )
    assert family_rls(lab, "caregiver", "select count(*) from memory_private.facts").returncode != 0
    assert not any(
        word in json.dumps(w)
        for word in (
            "source_draft",
            "approval_sha256",
            "clinical_case_summary",
            "SELF PRIVATE CANARY",
        )
    )
    for path in ("/patient/profile", "/care/state", "/monitoring", "/chat/memory", "/appointments"):
        assert (
            lab.client.get("/api/v1" + path, headers=lab.auth_for("caregiver")).status_code == 403
        )
    assert lab.family("admin")["profiles"] == []
    lab.family(
        "patient",
        "/contacts",
        dict(
            operation_id=str(uuid4()),
            profile_id=dependent,
            recipient_id=caregiver,
            label="SYNTHETIC Contact",
            opted_in=True,
            in_app=True,
            confirmed=True,
        ),
    )
    body = dict(
        operation_id=str(uuid4()),
        profile_id=dependent,
        context=lab.contexts["patient"],
        message="SYNTHETIC chest pain now",
    )
    emergency = lab.family("patient", "/emergency", body)
    assert emergency["interrupted"] and emergency["external_dispatch"] is False
    assert len(lab.family("caregiver", "/workspace")["notifications"]) == 1, emergency
    lab.family("patient", "/emergency", body)
    assert len(lab.family("caregiver", "/workspace")["notifications"]) == 1
    lab.family(
        "patient",
        "/revoke",
        dict(grant_id=grant, expected_revision=1, operation_id=str(uuid4()), confirmed=True),
    )
    lab.family("caregiver", "/workspace", status=403)
    assert lab.family("caregiver")["profiles"] == []
    assert (
        family_rls(
            lab, "caregiver", "select count(*) from family_private.profiles"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    # Explicitly simulated guardian path; admin receives metadata only.
    request = str(uuid4())
    lab.family(
        "caregiver",
        "/guardian-requests",
        dict(
            operation_id=request,
            profile_id=dependent,
            scopes=["appointments.read"],
            simulated_declaration=True,
            confirmed=True,
        ),
    )
    admin = lab.people.people["admin"][0]
    claims = admin.claims
    admin.claims = claims.model_copy(update={"aal": "aal1"})
    lab.family(
        "admin",
        "/guardian-decisions",
        dict(
            request_id=request,
            expected_revision=1,
            verified=True,
            simulated_only=True,
            confirmed=True,
        ),
        status=403,
    )
    admin.claims = claims
    lab.family(
        "admin",
        "/guardian-decisions",
        dict(
            request_id=request,
            expected_revision=1,
            verified=True,
            simulated_only=True,
            confirmed=True,
        ),
    )
    lab.select_family("caregiver", dependent)
    assert any(
        g["basis"] == "simulated_verified_guardian" for g in lab.family("caregiver")["grants"]
    )
    owner = lab.people.people["patient"][0]
    owner.active = False
    lab.family("caregiver", "/workspace", status=403)
    owner.active = True
    lab.consent_family(False)
    lab.family("caregiver", "/workspace", status=403)
    lab.select_family("patient", original)
    assert "SELF PRIVATE CANARY" in str(lab.family("patient", "/workspace")["records"])
    assert lab.client.get("/api/v1/chat", headers=old_headers).status_code == 409
    lab.select_family("patient", dependent)
    lab.consent_family()
    assert not lab.client.get("/api/v1/appointments", headers=lab.auth_for("patient")).json()[
        "consented"
    ]


def test_caregiver_checkin_keeps_reporter_and_clinical_sources(family_lab):
    lab = family_lab
    dependent = str(uuid4())
    lab.family(
        "patient",
        "/profiles",
        dict(
            operation_id=dependent,
            label="SYNTHETIC Monitored Dependent",
            kind="dependent",
            synthetic=True,
        ),
    )
    lab.select_family("patient", dependent)
    lab.consent_family()
    lab.start()
    case, *_ = lab.offer()
    case, *_ = lab.assignment(case)
    current = decide(lab, case, state(lab, case), "approve")
    release(lab, case, current)
    target = lab.request(
        "doctor", f"/cases/{case['id']}/demo-prescription/monitoring-target"
    ).json()
    plan = create(
        lab,
        dict(
            operation_id=str(uuid4()),
            case_id=case["id"],
            target=target,
            confirmed=True,
            schedule=dict(
                starts_at=(datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
                timezone="Asia/Kolkata",
                frequency_minutes=5,
                duration_minutes=5,
                response_window_minutes=10,
                questions=["progress"],
                reminder_kinds=["followup"],
            ),
        ),
    )
    consent(lab, plan)
    monitoring = lab.client.app.state.monitoring
    lab.client.portal.call(monitoring.worker.tick)
    pid = lab.family("patient")["active"]["profile_id"]
    caregiver = lab.people.people["caregiver"][0].claims.sub
    lab.family(
        "patient",
        "/grants",
        dict(
            operation_id=str(uuid4()),
            profile_id=pid,
            caregiver_id=caregiver,
            scopes=["followups.read", "checkins.write"],
            confirmed=True,
        ),
    )
    lab.select_family("caregiver", pid)
    w = lab.family("caregiver", "/workspace")
    assert len(w["plans"]) == 1, w
    p = w["plans"][0]
    body = dict(
        operation_id=str(uuid4()),
        profile_id=pid,
        plan_id=p["id"],
        job_id=p["jobs"][0]["id"],
        expected_revision=p["revision"],
        status="completed",
        answers={"progress": "SYNTHETIC reported improvement"},
        confirmed=True,
        synthetic=True,
    )
    lab.family("caregiver", "/checkins", body)
    lab.family("caregiver", "/checkins", body)  # Safe exact retry.
    view = lab.client.get("/api/v1/monitoring/" + p["id"], headers=lab.auth_for("patient"))
    assert view.status_code == 200, view.text
    observation = view.json()["observations"][0]
    assert observation["origin"] == "caregiver_reported" and observation["reporter_id"] == caregiver
    assert view.json()["progress"]["timeline"][0]["reports"][0]["origin"] == "caregiver_reported"
    assert (
        lab.client.get(
            "/api/v1/monitoring/" + p["id"] + "/review", headers=lab.auth_for("caregiver")
        ).status_code
        == 403
    )
    lab.consent_family(False)
    lab.family("caregiver", "/checkins", body, status=403)
    lab.consent_family()
    assert (
        next(c for c in lab.request("patient", "/state").json()["cases"] if c["id"] == case["id"])[
            "state"
        ]
        == "invalidated"
    )
    assert lab.request("doctor", f"/cases/{case['id']}/demo-prescription").status_code in (403, 409)


def test_checkin_uses_existing_validation_and_emergency_floor():
    from pydantic import ValidationError

    from ezcare_core.api.errors import Failure, ServiceError
    from ezcare_core.family.contracts import Emergency
    from ezcare_core.family.service import Family

    body = dict(
        operation_id=uuid4(),
        profile_id=uuid4(),
        plan_id=uuid4(),
        job_id=uuid4(),
        expected_revision=1,
        status="declined",
        answers={"progress": "invented"},
        confirmed=True,
        synthetic=True,
    )
    with pytest.raises(ValidationError):
        CaregiverCheckin.model_validate(body)
    f = Family.__new__(Family)

    async def unavailable(*args):
        raise ServiceError(Failure.UNAVAILABLE)

    f.identity = unavailable
    result = asyncio.run(
        f.emergency(
            None,
            Emergency(
                operation_id=uuid4(),
                profile_id=uuid4(),
                context=uuid4(),
                message="SYNTHETIC chest pain now",
            ),
        )
    )
    assert result["interrupted"] and result["notification"] == "not_confirmed"
