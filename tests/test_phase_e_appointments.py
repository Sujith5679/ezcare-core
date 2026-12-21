"""Actual SQL restoration; old proposals, profiles and revoked scopes stay denied."""

from uuid import uuid4

from test_family import family_lab  # noqa: F401 - reuse the existing isolated fixture

from ezcare_core.care.demo import SyntheticIdentities


def test_explicit_new_session_restores_only_consented_owned_records(family_lab):  # noqa: F811
    lab = family_lab
    lab.consent_family()

    def call(path="", body=None, who="patient", expected=200):
        r = lab.client.request(
            "POST" if body is not None else "GET",
            "/api/v1/appointments" + path,
            headers=lab.auth_for(who),
            **({"json": body} if body is not None else {}),
        )
        assert r.status_code == expected, (r.status_code, r.text)
        return r.json()

    state = call()
    pid = state["profile_id"]
    state = call(
        "/consent",
        {
            "profile_id": pid,
            "expected_revision": state["consent_revision"],
            "operation_id": str(uuid4()),
            "granted": True,
            "confirmed": True,
            "synthetic": True,
        },
    )
    h = lab.client.get("/api/v1/chat", headers=lab.auth_for("patient")).json()

    def discover(command):
        nonlocal h
        r = lab.client.post(
            "/api/v1/chat/messages",
            headers=lab.auth_for("patient"),
            json={
                "conversation_id": h["conversation_id"],
                "revision": h["revision"],
                "turn_id": str(uuid4()),
                "message": "Explicit fictional discovery preferences",
                "discovery_command": command,
            },
        )
        assert r.status_code == 200, r.text
        h = r.json()

    discover(
        {"action": "search", "preferences": {"place": "delhi", "radius_km": 3, "kinds": ["clinic"]}}
    )
    d = h["discovery"]
    discover(
        {
            "action": "select",
            "search_id": d["search_id"],
            "listing_id": d["cards"][0]["listing"]["id"],
            "result_sha256": d["result_sha256"],
            "confirmed": True,
        }
    )
    proposed = call(
        "/proposals",
        {
            "profile_id": pid,
            "consent_revision": state["consent_revision"],
            "operation_id": str(uuid4()),
            "action": "book",
            "target": h["discovery"]["handoff"],
            "slot": state["slots"][-1],
        },
    )
    q = proposed["proposals"][0]
    old_confirmation = {
        "profile_id": pid,
        "consent_revision": state["consent_revision"],
        "proposal_id": q["id"],
        "details_sha256": q["details_sha256"],
        "operation_id": str(uuid4()),
        "confirmed": True,
    }
    booked = call("/confirm", old_confirmation)
    assert len(booked["upcoming"]) == 1
    original = booked["upcoming"][0]
    # A different signed synthetic session for the same actor, not an impersonated patient.
    previous = lab.people.people["patient"]
    lab.people.people["old"] = previous
    lab.contexts["old"] = lab.contexts["patient"]
    lab.people.people["patient"] = SyntheticIdentities({"patient": previous[0].claims.sub}).people[
        "patient"
    ]
    lab.family("patient", "/session", {})
    lab.select_family("patient", pid)
    assert not call()["upcoming"]
    preview = call("/resume")
    assert preview["count"] == 1 and not preview["blocked"]
    request = {
        "profile_id": pid,
        "snapshot_sha256": preview["snapshot_sha256"],
        "operation_id": str(uuid4()),
        "confirmed": True,
    }
    altered = dict(request, snapshot_sha256="0" * 64)
    call("/resume", altered, expected=409)
    restored = call("/resume", request)
    assert restored["upcoming"][0]["id"] == original["id"]
    assert restored["upcoming"][0]["revision"] == original["revision"] + 1
    assert not restored["proposals"]
    assert call("/resume", request)["upcoming"] == restored["upcoming"]
    assert not call(who="old")["upcoming"]
    call("/confirm", old_confirmation, who="old", expected=403)
    # Consent withdrawal removes the records; another login cannot revive them.
    call(
        "/consent",
        {
            "profile_id": pid,
            "expected_revision": restored["consent_revision"],
            "operation_id": str(uuid4()),
            "granted": False,
            "confirmed": True,
            "synthetic": True,
        },
    )
    assert call("/resume")["count"] == 0
    call("/resume", request, expected=409)
    call("/resume", who="caregiver", expected=403)
