"""Focused synthetic monitoring against real isolated PostgreSQL; no external providers."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from test_care import lab as lab
from test_care import rls
from test_delivery import ready as ready
from test_delivery import release
from test_review import decide, state

from ezcare_core.api.errors import Failure, ServiceError
from ezcare_core.clinical_memory.postgres import PSQL
from ezcare_core.monitoring.contracts import Schedule
from ezcare_core.monitoring.service import Capability, Monitoring
from ezcare_core.monitoring.store import PostgresMonitoringStore
from ezcare_core.monitoring.worker import LocalWorker

BASE = "/api/v1/monitoring"


@pytest.mark.parametrize("mismatch", ["actor", "session", "profile"])
def test_actor_session_and_profile_filter_precede_source_retrieval(mismatch):
    async def scenario():
        expected = SimpleNamespace(actor="owner", session="session")
        caller = SimpleNamespace(
            actor="outsider" if mismatch == "actor" else "owner",
            session="other" if mismatch == "session" else "session",
        )

        async def identity(*args):
            return SimpleNamespace(role="patient")

        async def profile(*args):
            return "wrong-profile" if mismatch == "profile" else "profile"

        m = Monitoring.__new__(Monitoring)
        m.care = SimpleNamespace(
            identity=identity,
            profile=profile,
            chat=SimpleNamespace(_key=lambda c: (c.actor, c.session)),
        )
        m.capabilities = {
            "plan": Capability(None, expected, SimpleNamespace(patient_profile="profile"))
        }

        async def forbidden(*args):
            raise AssertionError("Unauthorized retrieval attempted")

        m.validate = forbidden
        with pytest.raises(ServiceError) as result:
            await m.guard(caller, "plan")
        assert result.value.failure == Failure.DENIED

    asyncio.run(scenario())


@pytest.mark.parametrize(
    "change",
    [
        {"starts_at": "2026-12-18T10:00:00"},
        {"frequency_minutes": 0},
        {"duration_minutes": 17},
        {"timezone": "Unsupported/Zone"},
    ],
)
def test_schedule_requires_timezone_and_bounded_occurrences(change):
    body = dict(
        starts_at="2026-12-18T10:00:00+05:30",
        timezone="Asia/Kolkata",
        frequency_minutes=1,
        duration_minutes=1,
        questions=["symptoms"],
    )
    with pytest.raises(ValidationError):
        Schedule.model_validate({**body, **change})


def sql(query):
    r = subprocess.run(PSQL, input=query.encode(), capture_output=True)
    assert r.returncode == 0, "Scoped synthetic SQL failed"
    return r.stdout.strip()


@pytest.fixture
def monitored(ready):
    value, case, current, *_ = ready
    release(value, case, current)
    m = Monitoring(value.client.app.state.care, None, PostgresMonitoringStore())
    value.client.app.state.monitoring = m
    value.client.app.state.chat._supervisor.monitoring = m
    target = value.request(
        "doctor", f"/cases/{case['id']}/demo-prescription/monitoring-target"
    ).json()
    body = dict(
        operation_id=str(uuid4()),
        case_id=case["id"],
        target=target,
        confirmed=True,
        schedule=dict(
            starts_at=(datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
            timezone="Asia/Kolkata",
            frequency_minutes=1,
            duration_minutes=1,
            response_window_minutes=10,
            questions=["progress", "adherence", "symptoms", "side_effects"],
            reminder_kinds=["followup", "medication"],
        ),
    )
    yield value, m, body
    value.client.portal.call(m.worker.stop)
    value.client.app.state.monitoring = None


def request(lab, who, path="", body=None):
    return lab.client.request(
        "POST" if body is not None else "GET",
        BASE + path,
        headers=lab.auth_for(who),
        **({"json": body} if body is not None else {}),
    )


def create(lab, body):
    r = request(lab, "doctor", body=body)
    assert r.status_code == 200, r.text
    return r.json()


def decision(view, action, **extra):
    p = view["plan"]
    return dict(
        operation_id=str(uuid4()),
        expected_revision=p["revision"],
        plan_sha256=p["plan_sha256"],
        action=action,
        confirmed=True,
        **extra,
    )


def consent(lab, view, enabled=True):
    r = request(
        lab,
        "patient",
        f"/{view['plan']['id']}/decision",
        decision(view, "consent", in_app_reminders=enabled),
    )
    assert r.status_code == 200, r.text
    return r.json()


def test_complete_plan_reminder_checkin_and_consent_revocation(monitored):
    lab, m, body = monitored
    v = create(lab, body)
    pid = v["plan"]["id"]
    assert not v["plan"]["consented"] and not v["reminders"]
    assert create(lab, body)["plan"]["id"] == pid
    lab.client.portal.call(m.worker.tick)
    assert request(lab, "patient", f"/{pid}").json()["jobs"][0]["state"] == "pending"
    v = consent(lab, v)
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert len(v["reminders"]) == 1 and v["jobs"][0]["state"] == "delivered"
    answer = dict(
        operation_id=str(uuid4()),
        expected_revision=v["plan"]["revision"],
        job_id=v["jobs"][0]["id"],
        status="completed",
        synthetic=True,
        answers={q: "SYNTHETIC reported unknown" for q in body["schedule"]["questions"]},
    )
    r = request(lab, "patient", f"/{pid}/checkins", answer)
    assert r.status_code == 200, r.text
    v = r.json()
    assert v["plan"]["state"] == "completed"
    o = v["observations"][0]
    assert (
        o["origin"] == "patient_reported" and o["verification"] == "unverified" and o["recorded_at"]
    )
    assert request(lab, "patient", f"/{pid}/checkins", answer).status_code == 200
    assert "approval_sha256" not in json.dumps(v) and "source_draft" not in json.dumps(v)
    assert r.headers["cache-control"] == "no-store" and not v["assessment_enabled"]
    future = request(lab, "doctor", f"/{pid}/assessment-input")
    assert (
        future.status_code == 200
        and future.json()["recovery"] == "unknown"
        and not future.json()["assessment_enabled"]
    )
    assert request(lab, "patient", f"/{pid}/assessment-input").status_code == 403
    revoked = request(lab, "patient", f"/{pid}/decision", decision(v, "revoke"))
    assert revoked.status_code == 200, revoked.text
    assert not revoked.json()["observations"] and not revoked.json()["plan"]["consented"]


def test_worker_restart_recovers_lease_without_duplicate_reminder(monitored):
    lab, m, body = monitored
    body["schedule"]["duration_minutes"] = 2
    v = consent(lab, create(lab, body))
    pid = v["plan"]["id"]

    async def claim():
        _, doctor, _ = await m.validate(pid)
        return await m.store.dispatch(doctor, "claim", {"plan_id": pid, "lease_id": str(uuid4())})

    claimed = lab.client.portal.call(claim)
    jid = claimed["job"]["id"]
    sql(
        f"update monitoring_private.jobs set lease_until=extract(epoch from clock_timestamp())::bigint-1 where id='{jid}'::uuid;"
    )
    lab.client.portal.call(m.worker.stop)
    m.worker = LocalWorker(m)
    lab.client.portal.call(m.worker.tick)
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert v["jobs"][0]["attempts"] == 2 and len(v["reminders"]) == 1
    assert (
        sql(
            f"select count(*) from monitoring_private.events where plan_id='{pid}'::uuid and action='simulated_reminder';"
        )
        == b"1"
    )

    second = v["jobs"][1]["id"]
    sql(
        f"update monitoring_private.jobs set due_at=extract(epoch from clock_timestamp())::bigint,attempts=2 where id='{second}'::uuid;"
    )
    claimed = lab.client.portal.call(claim)
    assert claimed["job"]["id"] == second
    sql(
        f"update monitoring_private.jobs set lease_until=extract(epoch from clock_timestamp())::bigint-1 where id='{second}'::uuid;"
    )
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert v["jobs"][1]["state"] == "failed" and v["jobs"][1]["attempts"] == 3
    sql(
        f"update monitoring_private.plans set auth_until=extract(epoch from clock_timestamp())::bigint-1 where id='{pid}'::uuid;"
    )
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert v["plan"]["state"] == "paused" and not v["reminders"]


def test_preferences_pause_revoke_missed_and_expired_plans(monitored):
    lab, m, body = monitored
    v = consent(lab, create(lab, body), False)
    pid = v["plan"]["id"]
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert not v["reminders"] and v["jobs"][0]["state"] == "suppressed"
    r = request(lab, "patient", f"/{pid}/decision", decision(v, "pause"))
    assert r.status_code == 200, r.text
    paused = r.json()
    assert paused["plan"]["state"] == "paused"
    r = request(lab, "doctor", f"/{pid}/decision", decision(paused, "resume"))
    assert r.status_code == 200, r.text
    # Only this test's synthetic plan is advanced beyond its response window.
    sql(
        f"update monitoring_private.jobs set due_at=extract(epoch from clock_timestamp())::bigint-1000 where plan_id='{pid}'::uuid; update monitoring_private.plans set ends_at=extract(epoch from clock_timestamp())::bigint-1000 where id='{pid}'::uuid;"
    )
    lab.client.portal.call(m.worker.tick)
    v = request(lab, "patient", f"/{pid}").json()
    assert v["jobs"][0]["state"] == "missed" and v["plan"]["state"] == "expired"
    assert v["jobs"][0]["responded_at"] is None and v["jobs"][0]["missed_at"]
    assert not v["observations"] and "never evidence of recovery" in v["notice"]


def test_authorization_isolation_stale_source_and_missing_capability(monitored):
    lab, m, body = monitored
    for who in ("patient", "admin", "alternative"):
        assert request(lab, who, body=body).status_code == 403
    v = consent(lab, create(lab, body))
    pid = v["plan"]["id"]
    assert request(lab, "admin", f"/{pid}").status_code == 403
    assert request(lab, "alternative", f"/{pid}").status_code == 403
    assert (
        rls(
            lab, "alternative", "select count(*) from monitoring_private.plans"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    cap = m.capabilities.pop(pid)
    lab.client.portal.call(m.worker.tick)
    assert sql(f"select state from monitoring_private.plans where id='{pid}'::uuid;") == b"paused"
    assert request(lab, "patient", f"/{pid}").status_code == 403
    m.capabilities[pid] = cap
    v = request(lab, "patient", f"/{pid}").json()
    assert request(lab, "patient", f"/{pid}/decision", decision(v, "revoke")).status_code == 200
    assert (
        sql(f"select count(*) from monitoring_private.observations where plan_id='{pid}'::uuid;")
        == b"0"
    )


def test_source_modification_stops_scheduled_delivery(monitored):
    lab, m, body = monitored
    v = consent(lab, create(lab, body))
    pid = v["plan"]["id"]
    case = {"id": body["case_id"], "revision": body["target"]["assignment_revision"]}
    decide(
        lab,
        case,
        state(lab, case),
        "modify",
        selection=dict(
            differentials=["pattern_beta"],
            include_investigation=False,
            include_mock_treatment=False,
            note="needs_reconciliation",
        ),
    )
    lab.client.portal.call(m.worker.tick)
    assert request(lab, "patient", f"/{pid}").status_code in (403, 409)
    assert sql(f"select state from monitoring_private.plans where id='{pid}'::uuid;") == b"paused"
    assert (
        rls(
            lab, "patient", "select count(*) from monitoring_private.observations"
        ).stdout.splitlines()[-1]
        == b"0"
    )


def test_exact_appointment_target_and_source_correction(monitored):
    from test_appointments import Lab as AppointmentLab

    from ezcare_core.appointments.service import Appointments
    from ezcare_core.appointments.store import PostgresAppointmentStore

    lab, m, body = monitored
    appointments = Appointments(lab.people, lab.client.app.state.chat, PostgresAppointmentStore())
    lab.client.app.state.appointments = appointments
    lab.client.app.state.chat._supervisor.appointments = appointments
    m.appointments = appointments
    bridge = AppointmentLab.__new__(AppointmentLab)
    bridge.people = lab.people
    bridge.client = lab.client
    bridge.slots = appointments.slots()
    bridge.consent()
    try:
        booked = bridge.book()
        appointment = booked["upcoming"][0]
        target = lab.client.get(
            "/api/v1/appointments/" + appointment["id"] + "/monitoring-target",
            headers=lab.auth_for("patient"),
        ).json()
        body["schedule"]["reminder_kinds"].append("appointment")
        body["schedule"]["starts_at"] = datetime.now(UTC).isoformat()
        view = create(lab, body)
        pid = view["plan"]["id"]
        consent_body = decision(view, "consent", in_app_reminders=True, appointment_target=target)
        r = request(lab, "patient", f"/{pid}/decision", consent_body)
        assert r.status_code == 200, r.text
        assert r.json()["plan"]["appointment_attached"]
        assert create(lab, body)["plan"]["appointment_attached"]
        proposal, _ = bridge.proposal("reschedule", ap=appointment, slot=booked["slots"][1])
        assert bridge.post("/confirm", bridge.confirmation(proposal)).status_code == 200
        lab.client.portal.call(m.worker.tick)
        assert request(lab, "patient", f"/{pid}").status_code in (403, 409)
        assert (
            sql(f"select state from monitoring_private.plans where id='{pid}'::uuid;") == b"paused"
        )
    finally:
        bridge.consent(granted=False)


def test_emergency_before_database_and_no_external_worker_access(monitored, monkeypatch):
    lab, m, body = monitored
    v = consent(lab, create(lab, body))
    pid = v["plan"]["id"]

    async def fail(*args, **kwargs):
        raise AssertionError("Emergency must not access database")

    monkeypatch.setattr(m.store, "dispatch", fail)
    r = request(
        lab,
        "patient",
        f"/{pid}/checkins",
        dict(
            operation_id=str(uuid4()),
            expected_revision=v["plan"]["revision"],
            job_id=v["jobs"][0]["id"],
            status="completed",
            synthetic=True,
            answers={"symptoms": "I cannot breathe"},
        ),
    )
    assert (
        r.status_code == 200
        and r.json()["interrupted"]
        and r.json()["emergency"]["kind"] == "emergency"
    )
    query = "begin;set local role ezcare_monitoring_worker;select * from monitoring_private.observations;rollback;"
    assert subprocess.run(PSQL, input=query.encode(), capture_output=True).returncode != 0
