"""Focused synthetic longitudinal reporting and private escalation checks."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from test_care import lab as lab
from test_care import rls
from test_delivery import ready as ready
from test_monitoring import consent, create, decision, request, sql
from test_monitoring import monitored as monitored
from test_review import decide, state

from ezcare_core.monitoring.recovery_rules import public_report, summarize


def report(progress="unknown", symptoms="unknown", effects="none", status="completed", number=1):
    return dict(
        id=f"observation-{number}",
        job_id=f"job-{number}",
        recorded_at=f"2026-12-17T10:0{number}:00Z",
        status=status,
        answers={}
        if status == "declined"
        else dict(progress=progress, symptoms=symptoms, side_effects=effects, adherence="unknown"),
    )


@pytest.mark.parametrize(
    "progress,symptoms,expected",
    [
        ("unknown", "unknown", "insufficient_information"),
        ("improving", "less severe", "reported_improvement"),
        ("unchanged", "same", "unchanged_symptoms"),
        ("worse", "worsening", "reported_deterioration"),
        ("not worse", "no worsening", "insufficient_information"),
        ("if I get worse", "might worsen", "insufficient_information"),
        ("was worse yesterday but better today", "unknown", "insufficient_information"),
    ],
)
def test_literal_reporting_negation_uncertainty_and_conflict(progress, symptoms, expected):
    result = public_report({"observations": [report(progress, symptoms)]})
    assert result["reported_status"] == expected
    assert result["clinical_recovery"] == "unknown" and not result["treatment_changes_enabled"]
    assert "findings" not in result and "not proof of safety" in result["uncertainty"]


@pytest.mark.parametrize(
    "effect,flag",
    [("none", False), ("no new rash", False), ("unknown", False), ("new fictional rash", True)],
)
def test_potential_effects_remain_reports_not_causal_conclusions(effect, flag):
    result = summarize({"observations": [report(effects=effect)]})
    assert any(f["kind"] == "potential_side_effects" for f in result["findings"]) == flag


def test_successive_reports_and_missing_answers_never_imply_recovery():
    jobs = [
        dict(
            id=f"job-{i}",
            occurrence=i,
            due_at=i,
            state="completed" if i == 1 else "missed",
            missed_at="2026-12-17T11:00:00Z",
        )
        for i in (1, 2, 3)
    ]
    result = summarize({"observations": [report("better", "improving")], "jobs": jobs})
    assert (
        result["reported_status"] == "insufficient_information" and result["counts"]["missed"] == 2
    )
    flag = next(f for f in result["findings"] if f["kind"] == "repeated_missed")
    assert len(flag["support"]) == 2 and flag["support"][0]["source_reference"].startswith(
        "synthetic:"
    )
    declined = public_report({"observations": [report(status="declined")]})
    assert (
        declined["reported_status"] == "insufficient_information"
        and not declined["timeline"][0]["reports"]
    )


def test_unresolved_concerns_preserve_literal_provenance():
    result = summarize({"observations": [report("still concerned; not resolved", "unchanged")]})
    concern = next(f for f in result["findings"] if f["kind"] == "unresolved_concern")
    assert concern["support"][0]["origin"] == "patient_reported"
    assert concern["support"][0]["verification"] == "unverified"
    assert concern["support"][0]["recorded_at"]


def test_complete_escalation_lifecycle_scope_source_and_missed_reports(monitored, monkeypatch):
    value, m, body = monitored
    body["schedule"]["duration_minutes"] = 5
    view = consent(value, create(value, body))
    pid = view["plan"]["id"]
    value.client.portal.call(m.worker.tick)
    view = request(value, "patient", f"/{pid}").json()

    def checkin(job, progress, symptoms, effects):
        response = request(
            value,
            "patient",
            f"/{pid}/checkins",
            dict(
                operation_id=str(uuid4()),
                expected_revision=view["plan"]["revision"],
                job_id=job,
                status="completed",
                synthetic=True,
                answers=dict(
                    progress=progress,
                    symptoms=symptoms,
                    adherence="SYNTHETIC adherence unknown",
                    side_effects=effects,
                ),
            ),
        )
        assert response.status_code == 200, response.text
        return response.json()

    view = checkin(view["jobs"][0]["id"], "SYNTHETIC symptoms improving", "less severe", "none")
    assert view["progress"]["reported_status"] == "reported_improvement"
    assert "findings" not in view["progress"] and "alerts" not in view
    for who in ("patient", "admin", "alternative"):
        assert request(value, who, f"/{pid}/review").status_code == 403
    second = view["jobs"][1]["id"]
    sql(
        # PostgreSQL bigint casts round fractional epochs; set a strictly past
        # timestamp so this fixture cannot accidentally schedule one second ahead.
        f"update monitoring_private.jobs set due_at=extract(epoch from clock_timestamp())::bigint+300+occurrence where plan_id='{pid}'::uuid and occurrence>=2; update monitoring_private.jobs set due_at=floor(extract(epoch from clock_timestamp()))::bigint-1 where id='{second}'::uuid;"
    )
    value.client.portal.call(m.worker.tick)
    view = request(value, "patient", f"/{pid}").json()
    assert next(j for j in view["jobs"] if j["id"] == second)["state"] == "delivered"
    view = checkin(second, "SYNTHETIC symptoms worse", "worsening", "new fictional rash")
    assert view["progress"]["reported_status"] == "reported_deterioration"
    review = request(value, "doctor", f"/{pid}/review")
    assert review.status_code == 200, review.text
    review = review.json()
    assert len(review["alerts"]) == 2
    again = request(value, "doctor", f"/{pid}/review").json()
    assert [(a["id"], a["revision"]) for a in again["alerts"]] == [
        (a["id"], a["revision"]) for a in review["alerts"]
    ]
    assert (
        rls(
            value, "patient", "select count(*) from monitoring_private.recovery_alerts"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    alert = next(a for a in review["alerts"] if a["kind"] == "worsening")
    ack = None
    for next_state in ("acknowledged", "under_review", "resolved"):
        command = dict(
            operation_id=str(uuid4()),
            alert_id=alert["id"],
            expected_revision=alert["revision"],
            source_sha256=review["source_sha256"],
            state=next_state,
            confirmed=True,
        )
        r = request(value, "doctor", f"/{pid}/alerts", command)
        assert r.status_code == 200, (next_state, r.text)
        if ack is None:
            ack = command
        review = r.json()
        alert = next(a for a in review["alerts"] if a["kind"] == "worsening")
        assert alert["state"] == next_state
    assert request(value, "doctor", f"/{pid}/alerts", ack).status_code == 200
    assert (
        request(
            value, "doctor", f"/{pid}/alerts", {**ack, "operation_id": str(uuid4())}
        ).status_code
        == 409
    )
    for index in (2, 3):
        jid = view["jobs"][index]["id"]
        sql(
            f"update monitoring_private.jobs set state='missed',due_at=extract(epoch from clock_timestamp())::bigint-{4 - index},missed_at=clock_timestamp(),responded_at=null where id='{jid}'::uuid;"
        )
    value.client.portal.call(m.recovery.tick)
    review_response = request(value, "doctor", f"/{pid}/review")
    assert review_response.status_code == 200, review_response.text
    review = review_response.json()
    assert any(a["kind"] == "repeated_missed" for a in review["alerts"])
    assert next(a for a in review["alerts"] if a["kind"] == "worsening")["state"] == "resolved"
    assert request(value, "doctor", f"/{pid}/alerts", ack).status_code == 409
    public = request(value, "patient", f"/{pid}").json()
    assert public["progress"]["reported_status"] == "insufficient_information"
    assert (
        public["progress"]["clinical_recovery"] == "unknown"
        and not public["jobs"][2]["responded_at"]
    )
    assert "assessment" not in public and "source_sha256" not in public
    # Reuse doctor-defined new-plan requests; no automatic schedule/treatment change.
    new_body = {
        **body,
        "operation_id": str(uuid4()),
        "schedule": {
            **body["schedule"],
            "starts_at": datetime.now(UTC).isoformat(),
            "duration_minutes": 1,
        },
    }
    additional = create(value, new_body)
    assert not additional["plan"]["consented"] and not additional["reminders"]
    revoke = request(value, "patient", f"/{pid}/decision", decision(public, "revoke"))
    assert revoke.status_code == 200, revoke.text
    assert (
        sql(f"select count(*) from monitoring_private.recovery_alerts where plan_id='{pid}'::uuid;")
        == b"0"
    )
    assert request(value, "doctor", f"/{pid}/review").status_code == 403
    additional = consent(value, additional)
    second_plan = additional["plan"]["id"]
    assert request(value, "doctor", f"/{second_plan}/review").status_code == 200
    # Existing consultation controls remain authoritative and may invalidate prior release.
    case = dict(id=body["case_id"], revision=body["target"]["assignment_revision"])
    consultation = decide(value, case, state(value, case), "request_consultation")
    assert consultation["consultation"] == "requested"
    assert request(value, "doctor", f"/{second_plan}/review").status_code in (403, 409)

    async def unavailable(*args, **kwargs):
        raise AssertionError("Emergency cannot depend on monitoring database")

    monkeypatch.setattr(m.store, "dispatch", unavailable)
    urgent = request(
        value,
        "patient",
        f"/{pid}/checkins",
        dict(
            operation_id=str(uuid4()),
            expected_revision=1,
            job_id=view["jobs"][4]["id"],
            status="completed",
            synthetic=True,
            answers={"symptoms": "I cannot breathe"},
        ),
    )
    assert urgent.status_code == 200 and urgent.json()["interrupted"]
