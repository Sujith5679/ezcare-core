"""Focused real PostgreSQL appointment lifecycle and critical authorization checks."""

import base64
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ezcare_core.appointments.service import Appointments
from ezcare_core.appointments.store import PostgresAppointmentStore
from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.clinical_memory.postgres import PSQL
from ezcare_core.private_chat_demo import demo_app

pytestmark = pytest.mark.skipif(
    os.getenv("EZCARE_TEST_APPOINTMENTS") != "1", reason="Requires isolated synthetic PostgreSQL"
)
BASE = "/api/v1/appointments"


class Lab:
    def __init__(self):
        self.people = SyntheticIdentities({n: str(uuid4()) for n in ("patient", "doctor", "admin")})
        other = SyntheticIdentities({"patient": str(uuid4())}).people["patient"]
        self.people.people["other"] = other
        self.client = TestClient(
            demo_app(self.people, appointment_store=PostgresAppointmentStore())
        )
        # Retained demos may hold a fictional time. Read fixture times only and
        # choose free ones; never erase another demonstration's records.
        query = "select coalesce(json_agg(to_char(slot at time zone 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS\"Z\"')),'[]') from appointment_private.reservations where provider_id='fixture:hospital_a' and expires>extract(epoch from clock_timestamp());"
        result = subprocess.run(PSQL, input=query.encode(), capture_output=True, check=True)
        occupied = json.loads(result.stdout)
        self.slots = tuple(s for s in Appointments.slots() if s not in occupied)
        assert len(self.slots) >= 2, "Need two free fictional times; retain existing records."

    def auth(self, who="patient"):
        return {"Authorization": "Bearer " + self.people.people[who][0].token}

    def get(self, who="patient"):
        return self.client.get(BASE, headers=self.auth(who))

    def post(self, path, body, who="patient"):
        return self.client.post(BASE + path, headers=self.auth(who), json=body)

    def consent(self, who="patient", granted=True):
        s = self.get(who).json()
        r = self.post(
            "/consent",
            dict(
                profile_id=s["profile_id"],
                expected_revision=s["consent_revision"],
                operation_id=str(uuid4()),
                granted=granted,
                confirmed=True,
                synthetic=True,
            ),
            who,
        )
        assert r.status_code == 200, r.text
        return r.json()

    def select(self, who="patient", kinds=("hospital",)):
        h = self.client.get("/api/v1/chat", headers=self.auth(who)).json()

        def send(command):
            nonlocal h
            r = self.client.post(
                "/api/v1/chat/messages",
                headers=self.auth(who),
                json=dict(
                    conversation_id=h["conversation_id"],
                    revision=h["revision"],
                    turn_id=str(uuid4()),
                    message="Explicit discovery preferences",
                    discovery_command=command,
                ),
            )
            assert r.status_code == 200, r.text
            h = r.json()

        send(dict(action="search", preferences=dict(place="delhi", radius_km=3, kinds=kinds)))
        d = h["discovery"]
        send(
            dict(
                action="select",
                search_id=d["search_id"],
                listing_id=d["cards"][0]["listing"]["id"],
                result_sha256=d["result_sha256"],
                confirmed=True,
            )
        )
        return h["discovery"]["handoff"]

    def proposal(self, action="book", who="patient", ap=None, slot=None, target=None):
        s = self.get(who).json()
        body = dict(
            profile_id=s["profile_id"],
            consent_revision=s["consent_revision"],
            operation_id=str(uuid4()),
            action=action,
        )
        if action == "book":
            body["target"] = target or self.select(who)
        else:
            body.update(appointment_id=ap["id"], expected_revision=ap["revision"])
        if action != "cancel":
            body["slot"] = slot or self.slots[0]
        r = self.post("/proposals", body, who)
        assert r.status_code == 200, r.text
        return r.json(), body

    def confirmation(self, state, who="patient"):
        q = state["proposals"][0]
        return dict(
            profile_id=state["profile_id"],
            consent_revision=state["consent_revision"],
            proposal_id=q["id"],
            details_sha256=q["details_sha256"],
            operation_id=str(uuid4()),
            confirmed=True,
        )

    def book(self, who="patient"):
        s, _ = self.proposal(who=who)
        r = self.post("/confirm", self.confirmation(s), who)
        assert r.status_code == 200, r.text
        return r.json()


@pytest.fixture
def lab():
    value = Lab()
    with value.client:
        yield value
        # Delete only facts/reservations generated by this test's random synthetic actors.
        actors = [p.claims.sub for p, _ in value.people.people.values()]
        encoded = base64.b64encode(json.dumps(actors).encode()).decode()
        script = (
            "begin;"
            + "".join(
                f"delete from appointment_private.{table} where actor::text in(select jsonb_array_elements_text(convert_from(decode('{encoded}','base64'),'UTF8')::jsonb));"
                for table in (
                    "reservations",
                    "events",
                    "operations",
                    "proposals",
                    "appointments",
                    "scopes",
                )
            )
            + "commit;"
        )
        assert subprocess.run(PSQL, input=script.encode(), capture_output=True).returncode == 0


def test_complete_booking_management_and_exact_idempotency(lab):
    lab.consent()
    s, request = lab.proposal()
    assert s["upcoming"] == [] and s["proposals"][0]["state"] == "proposed"
    retry = lab.post("/proposals", request)
    assert retry.status_code == 200 and len(retry.json()["proposals"]) == 1
    body = lab.confirmation(s)
    assert lab.post("/confirm", {**body, "details_sha256": "0" * 64}).status_code == 409
    r = lab.post("/confirm", body)
    assert r.status_code == 200, r.text
    s = r.json()
    ap = s["upcoming"][0]
    assert ap["state"] == "booked" and "SIMULATED" in ap["label"]
    assert lab.post("/confirm", body).json()["upcoming"] == s["upcoming"]
    assert lab.post("/confirm", {**body, "operation_id": str(uuid4())}).status_code == 409
    s, _ = lab.proposal("reschedule", ap=ap, slot=lab.slots[1])
    r = lab.post("/confirm", lab.confirmation(s))
    assert r.status_code == 200, r.text
    updated = r.json()["upcoming"][0]
    assert (
        updated["revision"] == 2
        and updated["state"] == "rescheduled"
        and updated["slot"] != ap["slot"]
    )
    s, _ = lab.proposal("cancel", ap=updated)
    r = lab.post("/confirm", lab.confirmation(s))
    assert r.status_code == 200, r.text
    assert r.json()["upcoming"] == [] and r.json()["past"][0]["state"] == "cancelled"
    assert r.headers["cache-control"] == "no-store"
    # Same consent/session survives an application restart; records are not process memory.
    with TestClient(
        demo_app(lab.people, appointment_store=PostgresAppointmentStore())
    ) as restarted:
        assert restarted.get(BASE, headers=lab.auth()).json()["past"][0]["revision"] == 3


def test_unknown_receipt_reconciliation_no_retry_and_cross_actor_slot_conflict(lab):
    lab.consent()
    lab.consent("other")
    lab.client.app.state.appointments.outcome = "delayed"
    s, _ = lab.proposal()
    r = lab.post("/confirm", lab.confirmation(s))
    assert r.status_code == 200, r.text
    unknown = r.json()
    assert not unknown["upcoming"] and unknown["proposals"][0]["state"] == "unknown"
    lab.client.app.state.appointments.outcome = "success"
    other = lab.book("other")
    assert not other["upcoming"] and other["proposals"][0]["state"] == "failed"
    body = dict(
        profile_id=s["profile_id"],
        consent_revision=s["consent_revision"],
        proposal_id=s["proposals"][0]["id"],
        confirmed=True,
    )
    r = lab.post("/reconcile", body)
    assert r.status_code == 200, r.text
    assert r.json()["upcoming"][0]["state"] == "booked"
    assert lab.post("/reconcile", body).json()["upcoming"] == r.json()["upcoming"]


def test_concurrent_confirmation_and_atomic_reschedule_failure(lab):
    lab.consent()
    lab.consent("other")
    a, _ = lab.proposal()
    b, _ = lab.proposal(who="other")
    with ThreadPoolExecutor(2) as pool:
        results = list(
            pool.map(
                lambda x: lab.post("/confirm", lab.confirmation(x[0]), x[1]),
                ((a, "patient"), (b, "other")),
            )
        )
    assert all(r.status_code == 200 for r in results), [r.text for r in results]
    assert sorted(r.json()["proposals"][0]["state"] for r in results) == ["booked", "failed"]
    winner = "patient" if results[0].json()["upcoming"] else "other"
    s = lab.get(winner).json()
    ap = s["upcoming"][0]
    lab.client.app.state.appointments.outcome = "failure"
    proposed, _ = lab.proposal("reschedule", who=winner, ap=ap, slot=lab.slots[1])
    r = lab.post("/confirm", lab.confirmation(proposed), winner)
    assert r.status_code == 200 and r.json()["upcoming"][0] == ap
    assert r.json()["proposals"][0]["state"] == "failed"


def test_consent_revocation_and_profile_role_isolation(lab):
    attached = lab.client.post(BASE + "/session", headers=lab.auth())
    assert attached.status_code == 200 and attached.json()["appointments_enabled"] is True
    assert lab.client.post(BASE + "/session", headers=lab.auth("doctor")).status_code == 403
    assert lab.get("doctor").status_code == 403 and lab.get("admin").status_code == 403
    lab.consent()
    s = lab.book()
    ap = s["upcoming"][0]
    other = lab.get("other").json()
    assert not other["upcoming"] and not other["proposals"]
    assert (
        lab.post(
            "/proposals",
            dict(
                profile_id=s["profile_id"],
                consent_revision=s["consent_revision"],
                operation_id=str(uuid4()),
                action="cancel",
                appointment_id=ap["id"],
                expected_revision=1,
            ),
            "other",
        ).status_code
        == 403
    )
    lab.consent(granted=False)
    revoked = lab.get().json()
    assert not revoked["consented"] and not revoked["proposals"] and not revoked["upcoming"]
    lab.consent()
    assert lab.post("/confirm", lab.confirmation(s)).status_code == 403


def test_stale_selection_details_slots_and_emergency_without_database(lab, monkeypatch):
    lab.consent()
    s, body = lab.proposal()
    target = lab.select(kinds=("clinic",))
    assert lab.post("/confirm", lab.confirmation(s)).status_code == 409
    assert (
        lab.post(
            "/proposals",
            {
                **body,
                "operation_id": str(uuid4()),
                "target": target,
                "slot": "2020-01-01T00:00:00Z",
            },
        ).status_code
        == 422
    )
    assert lab.post("/confirm", {**lab.confirmation(s), "confirmed": False}).status_code == 422
    assert lab.post("/confirm", {**lab.confirmation(s), "confirmed": 1}).status_code == 422

    async def fail(*args, **kwargs):
        raise AssertionError("Emergency cannot depend on database")

    monkeypatch.setattr(lab.client.app.state.appointments.store, "call", fail)
    r = lab.post("/emergency", {"message": "I cannot breathe"})
    assert r.status_code == 200 and r.json()["kind"] == "emergency"
    assert lab.post("/confirm", lab.confirmation(s)).status_code == 409


def test_expired_proposal_and_chat_node(lab):
    lab.consent()
    s, _ = lab.proposal()
    person = lab.people.people["patient"][0]
    conv = lab.client.app.state.chat._conversations[(person.claims.sub, person.claims.session_id)]
    conv.discovery = conv.discovery.model_copy(
        update={
            "handoff": conv.discovery.handoff.model_copy(
                update={"expires_at": int(time.time()) - 1}
            )
        }
    )
    assert lab.post("/confirm", lab.confirmation(s)).status_code == 409
    h = lab.client.get("/api/v1/chat", headers=lab.auth()).json()
    r = lab.client.post(
        "/api/v1/chat/messages",
        headers=lab.auth(),
        json=dict(
            conversation_id=h["conversation_id"],
            revision=h["revision"],
            turn_id=str(uuid4()),
            message="Show my appointments",
        ),
    )
    assert r.status_code == 200, r.text
    assert r.json()["turns"][-1]["reply"]["kind"] == "appointment"
    assert "details_sha256" not in json.dumps(r.json())


def test_database_rls_session_and_profile_boundaries(lab):
    lab.consent()
    s = lab.book()
    person = lab.people.people["patient"][0]

    def query(profile, session, actor=None):
        context = {
            "actor": actor or person.claims.sub,
            "session": session,
            "profile": profile,
            "role": "patient",
            "aal": "aal1",
            "expires": person.claims.exp,
        }
        encoded = base64.b64encode(json.dumps(context).encode()).decode()
        script = (
            "begin;set local role ezcare_appointment_runtime;select set_config('ezcare.appointment_context',convert_from(decode('"
            + encoded
            + "','base64'),'UTF8'),true) is not null;select count(*) from appointment_private.appointments;rollback;"
        )
        r = subprocess.run(PSQL, input=script.encode(), capture_output=True)
        assert r.returncode == 0
        return r.stdout.splitlines()[-1]

    assert query(s["profile_id"], person.claims.session_id) == b"1"
    assert query(str(uuid4()), person.claims.session_id) == b"0"
    assert query(s["profile_id"], str(uuid4())) == b"0"
    assert query(s["profile_id"], person.claims.session_id, str(uuid4())) == b"0"
    # Active-profile drift is rechecked against the owning application RPC.
    original = lab.people.rpc

    async def switched(*args, **kwargs):
        result = await original(*args, **kwargs)
        return result.model_copy(update={"id": uuid4()})

    lab.people.rpc = switched
    assert lab.post("/confirm", lab.confirmation(s)).status_code == 403


def test_real_listing_manual_handoff_only_without_network(lab):
    from ezcare_core.discovery.contracts import Source

    lab.consent()
    lab.select()
    person = lab.people.people["patient"][0]
    conv = lab.client.app.state.chat._conversations[(person.claims.sub, person.claims.session_id)]
    result = conv.discovery
    card = result.cards[0]
    source = Source(
        id="mock:official",
        url="https://dgehs.delhi.gov.in/dghs/important-links",
        retrieved_at=int(time.time()),
        attribution="Mocked official-source response; no live request",
        license="source policy",
        license_url="https://dgehs.delhi.gov.in/dghs/copyright-policy",
        origin="official",
    )
    listing = card.listing.model_copy(
        update={
            "id": "official:mock",
            "name": "Mocked source hospital",
            "website": "https://dgehs.delhi.gov.in/",
            "phone": None,
            "sources": (source,),
        }
    )
    handoff = result.handoff.model_copy(
        update={"listing_id": listing.id, "synthetic": False, "source_urls": (source.url,)}
    )
    conv.discovery = result.model_copy(
        update={
            "mode": "live_read_only",
            "cards": (card.model_copy(update={"listing": listing}),),
            "handoff": handoff,
        }
    )
    s = lab.get().json()
    assert s["manual_handoff"]["website"] == listing.website
    assert s["manual_handoff"]["phone"] is None and not s["real_booking_enabled"]
    assert not s["slots"]
    r = lab.post(
        "/proposals",
        dict(
            profile_id=s["profile_id"],
            consent_revision=s["consent_revision"],
            operation_id=str(uuid4()),
            action="book",
            target=handoff.model_dump(mode="json"),
            slot=lab.slots[0],
        ),
    )
    assert r.status_code == 403


def test_patient_cannot_book_two_different_providers_at_the_same_time(lab):
    lab.consent()
    first = lab.book()
    target = lab.select(kinds=("clinic",))
    s, _ = lab.proposal(target=target, slot=first["upcoming"][0]["slot"])
    r = lab.post("/confirm", lab.confirmation(s))
    assert r.status_code == 200 and r.json()["proposals"][0]["state"] == "failed"
    assert r.json()["upcoming"] == first["upcoming"]


def test_stale_management_revision_and_future_handoff(lab):
    lab.consent()
    s = lab.book()
    ap = s["upcoming"][0]
    a, _ = lab.proposal("cancel", ap=ap)
    b, _ = lab.proposal("reschedule", ap=ap, slot=lab.slots[1])
    r = lab.post("/confirm", lab.confirmation(b))
    assert r.status_code == 200
    assert lab.post("/confirm", lab.confirmation(a)).status_code == 409
    target = lab.client.get(BASE + f"/{ap['id']}/monitoring-target", headers=lab.auth())
    assert target.status_code == 200 and target.json()["appointment"]["revision"] == 2
    assert target.json()["scheduling_enabled"] is False
    assert (
        lab.client.get(
            BASE + f"/{ap['id']}/monitoring-target", headers=lab.auth("other")
        ).status_code
        == 403
    )
