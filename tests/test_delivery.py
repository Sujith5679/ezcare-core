"""Focused synthetic release, idempotency, patient projection and invalidation checks."""

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from test_care import lab as lab
from test_care import rls
from test_review import decide, state

from ezcare_core.care.delivery_contracts import LABEL
from ezcare_core.clinical_memory.postgres import PSQL


@pytest.fixture
def ready(lab):
    case, history, document, change = lab.offer()
    case, _, _ = lab.assignment(case)
    current = decide(lab, case, state(lab, case), "approve")
    return lab, case, current, history, document, change


def path(case, suffix=""):
    return f"/cases/{case['id']}/demo-prescription" + suffix


def prepare(lab, case, current):
    r = current["current_revision"]
    body = dict(
        assignment_revision=case["revision"],
        expected_review_sequence=current["sequence"],
        review_revision_id=r["id"],
        review_content_sha256=r["content_sha256"],
        operation_id=str(uuid4()),
    )
    result = lab.request("doctor", path(case, "/prepare"), body)
    assert result.status_code == 200, result.json()
    return result.json(), body


def confirmation(case, value):
    return dict(
        assignment_revision=case["revision"],
        prescription_id=value["prescription"]["prescription_id"],
        artifact_sha256=value["artifact_sha256"],
        expected_revision=value["revision"],
        operation_id=str(uuid4()),
        confirmed=True,
        approval_sha256=value["approval_sha256"],
    )


def release(lab, case, current):
    value, _ = prepare(lab, case, current)
    result = lab.request("doctor", path(case, "/release"), confirmation(case, value))
    assert result.status_code == 200, result.json()
    return result.json()


def test_exact_release_race_retry_safe_delivery_acknowledgement_and_modification(ready):
    value, case, current, _, _, _ = ready
    preview, body = prepare(value, case, current)
    assert preview["label"] == LABEL and preview["status"] == "prepared"
    assert (
        value.request("doctor", path(case, "/prepare"), body).json()["artifact_sha256"]
        == preview["artifact_sha256"]
    )
    patient = value.request("patient", path(case)).json()
    assert patient["status"] == "not_released" and "prescription" not in patient
    assert (
        rls(
            value, "patient", "select count(*) from care_private.delivery_bodies"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    release_body = confirmation(case, preview)
    assert (
        value.request(
            "doctor", path(case, "/release"), {**release_body, "confirmed": False}
        ).status_code
        == 422
    )
    assert (
        value.request(
            "doctor", path(case, "/release"), {**release_body, "artifact_sha256": "0" * 64}
        ).status_code
        == 409
    )
    for role in ("patient", "admin", "alternative"):
        assert value.request(role, path(case, "/release"), release_body).status_code == 403
    other_body = {**release_body, "operation_id": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(value.request, "doctor", path(case, "/release"), release_body)
        second = pool.submit(value.request, "doctor", path(case, "/release"), other_body)
        responses = [first.result(), second.result()]
    assert sorted(r.status_code for r in responses) == [200, 409], [r.json() for r in responses]
    winner = release_body if responses[0].status_code == 200 else other_body
    assert value.request("doctor", path(case, "/release"), winner).json()["revision"] == 2
    assert (
        value.request(
            "doctor", path(case, "/release"), {**winner, "artifact_sha256": "0" * 64}
        ).status_code
        == 409
    )
    response = value.request("patient", path(case))
    assert response.headers["cache-control"] == "no-store"
    delivered = response.json()
    assert delivered["status"] == "released" and delivered["prescription"]["label"] == LABEL
    assert not any(
        k in delivered for k in ("approval_sha256", "approval", "audit", "current_revision")
    )
    assert "source_draft" not in json.dumps(delivered) and "pattern_alpha" not in json.dumps(
        delivered
    )
    assert not delivered["prescription"]["valid_for_medical_use"]
    assert (
        rls(
            value, "patient", "select count(*) from care_private.delivery_bodies"
        ).stdout.splitlines()[-1]
        == b"1"
    )
    assert (
        rls(
            value, "patient", "select count(*) from care_private.delivery_heads"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    for role in ("admin", "alternative"):
        assert value.request(role, path(case)).status_code == 403
        assert (
            rls(
                value, role, "select count(*) from care_private.delivery_bodies"
            ).stdout.splitlines()[-1]
            == b"0"
        )
    assert (
        rls(value, "doctor", "update care_private.delivery_bodies set content='{}'").returncode != 0
    )
    ack = {k: v for k, v in winner.items() if k != "approval_sha256"}
    ack.update(expected_revision=2, operation_id=str(uuid4()))
    acknowledged = value.request("patient", path(case, "/acknowledge"), ack)
    assert acknowledged.status_code == 200, acknowledged.json()
    assert acknowledged.json()["status"] == "acknowledged" and acknowledged.json()["revision"] == 3
    assert value.request("patient", path(case, "/acknowledge"), ack).json()["revision"] == 3
    assert (
        value.request(
            "patient", path(case, "/acknowledge"), {**ack, "operation_id": str(uuid4())}
        ).status_code
        == 409
    )
    target = value.request("doctor", path(case, "/monitoring-target"))
    assert (
        target.status_code == 200
        and not target.json()["scheduling_enabled"]
        and not target.json()["followups_enabled"]
    )
    assert value.request("patient", path(case, "/monitoring-target")).status_code == 403
    decide(
        value,
        case,
        state(value, case),
        "modify",
        selection=dict(
            differentials=["pattern_beta"],
            include_investigation=False,
            include_mock_treatment=False,
            note="needs_reconciliation",
        ),
    )
    invalid = value.request("patient", path(case))
    assert (
        invalid.status_code == 200
        and invalid.json()["status"] == "invalidated"
        and "prescription" not in invalid.json()
    )
    assert (
        rls(
            value, "patient", "select count(*) from care_private.delivery_bodies"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    fresh = decide(value, case, state(value, case), "approve")
    assert (
        value.request(
            "doctor",
            path(case, "/prepare"),
            {
                **body,
                "expected_review_sequence": fresh["sequence"],
                "review_revision_id": fresh["current_revision"]["id"],
                "review_content_sha256": fresh["current_revision"]["content_sha256"],
                "operation_id": str(uuid4()),
            },
        ).status_code
        == 409
    )


@pytest.mark.parametrize(
    "change", ["report", "consent", "withdrawal", "reassignment", "suspension", "expiry"]
)
def test_delivery_closes_after_source_consent_assignment_suspension_or_expiry(ready, change):
    value, case, current, _, document, review = ready
    release(value, case, current)
    if change == "report":
        assert (
            value.client.post(
                "/api/v1/documents/" + document + "/review",
                headers=value.auth,
                json={
                    **review,
                    "expected_revision": 1,
                    "action": "correct",
                    "finding_index": 0,
                    "field": "value",
                    "replacement": "8.50",
                },
            ).status_code
            == 200
        )
    elif change == "consent":
        value.consent("revoke")
    elif change == "withdrawal":
        assert (
            value.request(
                "patient",
                f"/cases/{case['id']}/end",
                dict(
                    operation_id=str(uuid4()),
                    profile_id=case["patient_profile"],
                    expected_revision=case["revision"],
                    action="withdrawn",
                ),
            ).status_code
            == 200
        )
    elif change == "reassignment":
        value.assignment(case, "alternative")
    elif change == "suspension":
        assert (
            value.request(
                "admin",
                "/doctors/verify",
                dict(
                    doctor_id=value.identity.claims.sub,
                    expected_revision=2,
                    decision="suspended",
                    reason="SYNTHETIC suspension",
                ),
            ).status_code
            == 200
        )
    else:
        q = (
            "update care_private.cases set patient_expires=clock_timestamp()-interval '1 second' where id='"
            + case["id"]
            + "';"
        )
        subprocess.run(PSQL, input=q.encode(), capture_output=True, check=True)
    for role in ("doctor", "patient"):
        result = value.request(role, path(case))
        assert result.status_code in (403, 409) or (
            result.status_code == 200 and "prescription" not in result.json()
        ), result.json()
    assert (
        rls(
            value, "patient", "select count(*) from care_private.delivery_bodies"
        ).stdout.splitlines()[-1]
        == b"0"
    )


def test_live_mfa_profile_and_emergency_outage_guards(ready, monkeypatch):
    from ezcare_core.api.errors import Failure, ServiceError

    value, case, current, _, _, _ = ready
    released = release(value, case, current)
    old = value.identity.claims
    value.identity.claims = old.model_copy(update={"aal": "aal1"})
    assert (
        value.request("doctor", path(case, "/release"), confirmation(case, released)).status_code
        == 403
    )
    value.identity.claims = old
    original = value.people.rpc

    async def changed_profile(name, caller, model, *args):
        p = await original(name, caller, model, *args)
        return p.model_copy(update={"id": uuid4()})

    with monkeypatch.context() as patch:
        patch.setattr(value.people, "rpc", changed_profile)
        assert value.request("patient", path(case)).status_code == 403
    assert value.request("patient", path(case)).status_code == 200

    async def unavailable(*_):
        raise ServiceError(Failure.UNAVAILABLE)

    care = value.client.app.state.care
    with monkeypatch.context() as patch:
        patch.setattr(care.review.store, "dispatch", unavailable)
        patch.setattr(care.delivery.store, "dispatch", unavailable)
        urgent = value.request(
            "patient",
            f"/cases/{case['id']}/consultation/messages",
            dict(
                assignment_revision=case["revision"],
                expected_sequence=current["sequence"],
                operation_id=str(uuid4()),
                synthetic=True,
                text="I cannot breathe",
            ),
        )
        assert (
            urgent.status_code == 200
            and urgent.json()["emergency"]
            and "112" in urgent.json()["message"]
        )
    blocked = value.request("patient", path(case))
    assert blocked.status_code in (403, 409) and "prescription" not in blocked.json()


def test_approval_author_revocation_and_restart_never_reopen_delivery(ready):
    value, case, current, _, _, _ = ready
    release(value, case, current)
    value.identity.active = False
    result = value.request("patient", path(case))
    assert result.status_code in (403, 409) and "prescription" not in result.json()
    value.identity.active = True
    value.client.app.state.care.origins.clear()
    assert value.request("patient", path(case)).status_code == 409


def test_emergency_immediately_after_assignment_blocks_release_before_review_opens(lab):
    import asyncio

    case, _, _, _ = lab.offer()
    case, _, _ = lab.assignment(case)
    care = lab.client.app.state.care
    urgent = lab.request(
        "patient",
        f"/cases/{case['id']}/consultation/messages",
        dict(
            assignment_revision=case["revision"],
            expected_sequence=0,
            operation_id=str(uuid4()),
            synthetic=True,
            text="I cannot breathe",
        ),
    )
    assert urgent.status_code == 200 and urgent.json()["emergency"]
    assert case["id"] in care.review.emergency_cases

    async def finish_audit():
        if care.review.tasks:
            await asyncio.gather(*tuple(care.review.tasks))

    lab.client.portal.call(finish_audit)
    assert (
        rls(lab, "doctor", "select emergency from care_private.review_heads").stdout.splitlines()[
            -1
        ]
        == b"t"
    )
    assert lab.request("patient", path(case)).status_code == 409
    assert (
        lab.request(
            "patient",
            f"/cases/{case['id']}/matches",
            dict(
                profile_id=case["patient_profile"],
                expected_revision=case["revision"],
                preferences=lab.preferences(),
            ),
        ).status_code
        == 409
    )
