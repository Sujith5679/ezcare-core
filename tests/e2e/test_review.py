"""Focused fictional review, immutable approval and consultation checks."""

from uuid import uuid4

import pytest
from test_care import lab as lab
from test_care import rls

from ezcare_core.care.review_contracts import QUESTIONS


@pytest.fixture
def assigned(lab):
    case, history, document, change = lab.offer()
    case, _, _ = lab.assignment(case)
    return lab, case, history, document, change


def state(lab, case, role="doctor"):
    result = lab.request(role, f"/cases/{case['id']}/review")
    assert result.status_code == 200, result.json()
    return result.json()


def decide(lab, case, current, action, role="doctor", **extra):
    body = dict(
        assignment_revision=case["revision"],
        expected_sequence=current["sequence"],
        operation_id=str(uuid4()),
        action=action,
    )
    if role != "patient":
        body.update(
            revision_id=current["current_revision"]["id"],
            content_sha256=current["current_revision"]["content_sha256"],
            context_reviewed=True,
        )
    result = lab.request(
        role,
        f"/cases/{case['id']}/review/{'patient' if role == 'patient' else 'doctor'}",
        {**body, **extra},
    )
    assert result.status_code == 200, result.json()
    return result.json()


def test_review_modification_information_consultation_and_fresh_approval(assigned):
    lab, case, _, _, _ = assigned
    current = state(lab, case)
    first = current["current_revision"]
    current = decide(lab, case, current, "approve")
    assert current["approval"]["content_sha256"] == first["content_sha256"]
    assert not current["approval"]["release_enabled"]
    current = decide(
        lab,
        case,
        current,
        "modify",
        selection=dict(
            differentials=["pattern_beta"],
            include_investigation=True,
            include_mock_treatment=False,
            note="needs_reconciliation",
        ),
    )
    assert current["approval"] is None and current["current_revision"]["revision"] == 2
    assert current["revision_history"][0]["content_sha256"] == first["content_sha256"]
    current = decide(lab, case, current, "request_information", question="duration")
    patient = state(lab, case, "patient")
    assert (
        "current_revision" not in patient and "approval" not in patient and "audit" not in patient
    )
    request = patient["messages"][-1]
    patient = decide(
        lab,
        case,
        patient,
        "answer_information",
        role="patient",
        request_id=request["id"],
        answer="three_days",
    )
    current = state(lab, case)
    current = decide(lab, case, current, "request_consultation")
    assert current["consultation"] == "requested"
    patient = state(lab, case, "patient")
    patient = decide(lab, case, patient, "accept_consultation", role="patient")
    current = state(lab, case)
    current = decide(lab, case, current, "start_consultation")
    for role, code in [("doctor", "doctor_hello"), ("patient", "patient_no_change")]:
        latest = state(lab, case, role)
        result = lab.request(
            role,
            f"/cases/{case['id']}/consultation/messages",
            dict(
                assignment_revision=case["revision"],
                expected_sequence=latest["sequence"],
                operation_id=str(uuid4()),
                synthetic=True,
                code=code,
            ),
        )
        assert result.status_code == 200, result.json()
    current = state(lab, case)
    current = decide(lab, case, current, "complete_consultation")
    current = decide(lab, case, current, "approve")
    proof = lab.request("doctor", f"/cases/{case['id']}/approval-target")
    assert proof.status_code == 200
    assert (
        proof.json()["review_revision"] == 2
        and proof.json()["assignment_revision"] == case["revision"]
    )
    assert (
        proof.json()["doctor_id"] == lab.identity.claims.sub
        and proof.json()["patient_profile"] == case["patient_profile"]
    )
    assert (
        proof.json()["approved_at"]
        and proof.json()["fictional"]
        and not proof.json()["release_enabled"]
    )
    assert lab.request("patient", f"/cases/{case['id']}/approval-target").status_code == 403
    for role in ("admin", "alternative"):
        assert lab.request(role, f"/cases/{case['id']}/review").status_code == 403
    assert (
        rls(
            lab, "patient", "select count(*) from care_private.review_revisions"
        ).stdout.splitlines()[-1]
        == b"0"
    )
    assert lab.client.post(
        "/api/v1/care/cases/" + case["id"] + "/release", headers=lab.auth, json={}
    ).status_code in (404, 405)


def test_stale_versions_rejection_and_private_content_controls(assigned, monkeypatch):
    case_lab, case, _, _, _ = assigned
    current = state(case_lab, case)
    r = current["current_revision"]
    body = dict(
        assignment_revision=case["revision"],
        expected_sequence=current["sequence"],
        operation_id=str(uuid4()),
        action="approve",
        revision_id=r["id"],
        content_sha256="0" * 64,
        context_reviewed=True,
    )
    assert case_lab.request("doctor", f"/cases/{case['id']}/review/doctor", body).status_code == 409
    body["content_sha256"] = r["content_sha256"]
    assert (
        case_lab.request("patient", f"/cases/{case['id']}/review/doctor", body).status_code == 403
    )
    assert (
        rls(case_lab, "doctor", "update care_private.review_revisions set content='{}'").returncode
        != 0
    )
    current = decide(case_lab, case, current, "approve")
    review = case_lab.client.app.state.care.review
    original_recheck = review.recheck

    async def context_changes_before_delivery(caller, expected):
        await original_recheck(caller, expected)
        await review.store.dispatch(
            expected[0],
            "doctor",
            dict(
                case_id=case["id"],
                assignment_revision=case["revision"],
                expected_sequence=current["sequence"],
                operation_id=str(uuid4()),
                action="request_information",
                revision_id=r["id"],
                content_sha256=r["content_sha256"],
                context_reviewed=True,
                question="duration",
                safe_text=QUESTIONS["duration"],
            ),
        )

    with monkeypatch.context() as patch:
        patch.setattr(review, "recheck", context_changes_before_delivery)
        assert case_lab.request("doctor", f"/cases/{case['id']}/approval-target").status_code == 409
    current = state(case_lab, case)
    current = decide(case_lab, case, current, "reject")
    body.update(expected_sequence=current["sequence"], operation_id=str(uuid4()))
    assert case_lab.request("doctor", f"/cases/{case['id']}/review/doctor", body).status_code == 422
    assert state(case_lab, case, "patient")["review_state"] == "rejected"
    unsafe = dict(
        assignment_revision=case["revision"],
        expected_sequence=current["sequence"],
        operation_id=str(uuid4()),
        synthetic=True,
        text="SYNTHETIC free-form clinical advice is not a permitted fixture",
    )
    assert (
        case_lab.request("doctor", f"/cases/{case['id']}/consultation/messages", unsafe).status_code
        == 422
    )


@pytest.mark.parametrize("changed", ["report", "withdrawal", "reassignment", "suspension"])
def test_effective_approval_closes_on_scope_or_source_drift(assigned, changed):
    case_lab, case, _, document, change = assigned
    current = state(case_lab, case)
    current = decide(case_lab, case, current, "approve")
    if changed == "report":
        assert (
            case_lab.client.post(
                "/api/v1/documents/" + document + "/review",
                headers=case_lab.auth,
                json={
                    **change,
                    "expected_revision": 1,
                    "action": "correct",
                    "finding_index": 0,
                    "field": "value",
                    "replacement": "8.50",
                },
            ).status_code
            == 200
        )
    elif changed == "withdrawal":
        assert (
            case_lab.request(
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
    elif changed == "reassignment":
        new, _, _ = case_lab.assignment(case, "alternative")
        fresh = state(case_lab, new, "alternative")
        assert fresh["approval"] is None and fresh["review_state"] == "pending"
    else:
        assert (
            case_lab.request(
                "admin",
                "/doctors/verify",
                dict(
                    doctor_id=case_lab.identity.claims.sub,
                    expected_revision=2,
                    decision="suspended",
                    reason="SYNTHETIC suspension",
                ),
            ).status_code
            == 200
        )
    assert case_lab.request("doctor", f"/cases/{case['id']}/approval-target").status_code in (
        403,
        409,
    )


def test_emergency_interrupts_without_waiting_for_database_and_blocks_approval(
    assigned, monkeypatch
):
    from ezcare_core.api.errors import Failure, ServiceError

    case_lab, case, _, _, _ = assigned
    current = state(case_lab, case)
    current = decide(case_lab, case, current, "approve")
    patient = state(case_lab, case, "patient")
    review = case_lab.client.app.state.care.review

    async def unavailable(*_):
        raise ServiceError(Failure.UNAVAILABLE)

    with monkeypatch.context() as patch:
        patch.setattr(review.store, "dispatch", unavailable)
        result = case_lab.request(
            "patient",
            f"/cases/{case['id']}/consultation/messages",
            dict(
                assignment_revision=case["revision"],
                expected_sequence=patient["sequence"],
                operation_id=str(uuid4()),
                synthetic=True,
                text="I cannot breathe",
            ),
        )
        assert (
            result.status_code == 200
            and result.json()["emergency"]
            and "112" in result.json()["message"]
        )
    assert case_lab.request("doctor", f"/cases/{case['id']}/approval-target").status_code in (
        403,
        409,
    )
    assert state(case_lab, case)["emergency"]
    assert case["id"] in review.emergency_cases


def test_revoked_approver_session_invalidates_effective_proof(assigned):
    case_lab, case, _, _, _ = assigned
    case, _, _ = case_lab.assignment(case, "alternative")
    current = state(case_lab, case, "alternative")
    current = decide(case_lab, case, current, "approve", role="alternative")
    case_lab.people.people["alternative"][0].active = False
    patient = state(case_lab, case, "patient")
    assert patient["review_state"] == "pending" and "approval" not in patient


def test_patient_profile_change_denies_review_delivery(assigned, monkeypatch):
    case_lab, case, _, _, _ = assigned
    state(case_lab, case, "patient")
    original = case_lab.people.rpc

    async def changed_profile(name, caller, model, *args):
        value = await original(name, caller, model, *args)
        return value.model_copy(update={"id": uuid4()})

    monkeypatch.setattr(case_lab.people, "rpc", changed_profile)
    assert case_lab.request("patient", f"/cases/{case['id']}/review").status_code == 403
