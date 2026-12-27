"""Focused public discovery, source parsing, ranking, privacy and chatbot checks."""

import asyncio
import json
import time
from uuid import uuid4

import httpx2
import pytest
from fastapi.testclient import TestClient

from ezcare_core.care.demo import SyntheticIdentities
from ezcare_core.discovery.adapters import (
    OFFICIAL,
    OVERPASS,
    ROBOTS,
    LivePermit,
    OfficialDGHSAdapter,
    OverpassAdapter,
    PublicQuery,
    PublicTransport,
    official_records,
    osm_records,
    pdf_layout,
)
from ezcare_core.discovery.contracts import Command, Preferences, public_url
from ezcare_core.discovery.local_map import LocalMap
from ezcare_core.discovery.ranking import deduplicate, rank
from ezcare_core.discovery.service import DiscoveryAgent, fixtures, parsed_preferences
from ezcare_core.knowledge.documents import digest
from ezcare_core.private_chat_demo import demo_app


def run(awaitable):
    return asyncio.run(awaitable)


def test_pinned_local_osm_snapshot_has_radius_and_provenance(tmp_path, monkeypatch):
    monkeypatch.setattr("ezcare_core.discovery.local_map.PROJECT_ROOT", tmp_path)
    path = tmp_path / "local-data" / "fixture.json"
    path.parent.mkdir()
    raw = json.dumps(payload()).encode()
    path.write_bytes(raw)
    stamp = int(time.time())
    with pytest.raises(ValueError):
        LocalMap(path, "0" * 64, stamp)
    index = LocalMap(path, digest(raw), stamp)
    agent = DiscoveryAgent(synthetic_allowed=False, local_map=index, adapters=())
    result = run(agent.handle("Find hospitals near Connaught Place within 2 km"))
    assert result.status == "completed"
    listing = result.cards[0].listing
    assert listing.sources[0].origin == "openstreetmap"
    assert listing.sources[0].license == "ODbL-1.0"
    assert not index.lookup(Preferences(place="pune", radius_km=2, kinds=("hospital",)))


def test_natural_preferences_clarification_and_explicit_refinement():
    agent = DiscoveryAgent()
    first = run(agent.handle("Find hospitals near Delhi"))
    assert first.status == "clarification" and first.preferences.place == "delhi"
    assert first.preferences.radius_km is None
    next_result = run(agent.handle("within 3 km, Hindi, budget INR 700", previous=first))
    assert next_result.status == "completed" and next_result.mode == "offline_synthetic"
    assert next_result.preferences.language == "hi" and next_result.preferences.budget_inr == 700
    assert next_result.cards[0].listing.id == "fixture:hospital_b"
    assert next_result.cards[1].listing.consultation_fee_inr is None
    assert run(agent.handle("Find clinics near Delhi within 100 km")).status == "clarification"
    prefs, _ = parsed_preferences(
        "Find doctors near Connaught Place Delhi within 3 km; cardiologist; Hindi; wheelchair; budget INR 500"
    )
    assert prefs.place == "connaught_place" and prefs.specialty == "cardiology" and prefs.wheelchair
    assert prefs.kinds == ("doctor",)


def test_ranking_preferred_doctor_constraints_and_unknowns():
    prefs = Preferences(
        place="delhi", radius_km=3, kinds=("doctor",), preferred_id="fixture:doctor_b"
    )
    q = PublicQuery(28.6139, 77.209, 3, ("doctor",))
    rows = fixtures(q)
    ranked, _ = rank(rows, prefs)
    assert ranked[0].preferred and ranked[0].listing.id == "fixture:doctor_b"
    budget = prefs.model_copy(update={"budget_inr": 300, "preferred_id": "fixture:doctor_a"})
    ranked, excluded = rank(rows, budget)
    assert excluded == 1 and ranked[0].listing.id == "fixture:doctor_b" and not ranked[0].preferred
    assert "consultation fee" in ranked[0].unknown
    assert (
        ranked[0].listing.credentials is None and ranked[0].listing.appointment_availability is None
    )
    outside = rows[-1].model_copy(update={"latitude": 30.0})
    assert not rank([outside], prefs)[0]


def test_conservative_dedup_preserves_sources_and_conflicts():
    row = fixtures(PublicQuery(28.6139, 77.209, 3, ("doctor",)))[3]
    changed = row.model_copy(update={"id": "fixture:duplicate", "consultation_fee_inr": 800})
    grouped = deduplicate([row, changed])
    assert len(grouped) == 1 and "fixture:duplicate" in grouped[0].aliases
    assert (
        grouped[0].consultation_fee_inr is None and "consultation_fee_inr" in grouped[0].conflicts
    )
    other = row.model_copy(update={"id": "fixture:other_branch", "latitude": 29.0})
    assert len(deduplicate([row, other])) == 2


def payload():
    return {
        "osm3s": {"timestamp_osm_base": "2026-12-17T00:00:00Z"},
        "elements": [
            {
                "type": "node",
                "id": 123,
                "lat": 28.632,
                "lon": 77.217,
                "tags": {
                    "amenity": "hospital",
                    "name": "SYNTHETIC parser hospital",
                    "addr:street": "SYNTHETIC Road",
                    "phone": "+91-0000000000",
                    "website": "javascript:alert(1)",
                    "fee": "no",
                    "healthcare:speciality": "cardiology",
                    "wheelchair": "yes",
                    "rating": "5",
                    "opening_hours": "24/7",
                },
            }
        ],
    }


def test_osm_source_locations_contacts_unknown_fees_and_unsafe_links():
    rows = osm_records(json.dumps(payload()), 12345)
    assert len(rows) == 1 and rows[0].website is None and rows[0].consultation_fee_inr is None
    assert rows[0].phone == "+91-0000000000" and rows[0].address == "SYNTHETIC Road"
    assert rows[0].sources[0].url == "https://www.openstreetmap.org/node/123"
    assert (
        rows[0].sources[0].retrieved_at == 12345
        and rows[0].ratings is None
        and rows[0].appointment_availability is None
    )
    assert rows[0].field_sources["phone"] == ("osm:node:123",)
    with pytest.raises(ValueError):
        osm_records('{"remark":"timeout","elements":[]}', 12345)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///tmp/x",
        "https://127.0.0.1/a",
        "http://user:secret@example.com/",
        "http://localhost/",
        "https://10.0.0.1/secret",
    ],
)
def test_untrusted_external_links_are_not_exposed(url):
    assert public_url(url) is None


def test_official_literal_table_parser_skips_unsupported_rows():
    pages = [
        "1.    1    SYNTHETIC Hospital, 12 Demo Road    Non-NABH    General Medicine\n"
        "2.    2    Unsupported wrapped name    NABH\n"
    ]
    records = official_records(pages, 12345)
    assert (
        len(records) == 1
        and records[0].name == "SYNTHETIC Hospital"
        and records[0].address == "12 Demo Road"
    )
    assert records[0].sources[0].url == OFFICIAL + "#page=1"
    assert records[0].sources[0].origin == "official" and records[0].credentials is None
    assert records[0].latitude is None and records[0].phone is None


def test_live_gate_exact_scope_wire_privacy_cache_and_expiry():
    q = PublicQuery(28.6315, 77.2167, 3, ("hospital",))
    permit = LivePermit(q, time.time() + 60)
    requests = []

    async def respond(request):
        requests.append(request)
        assert str(request.url) == OVERPASS and request.method == "POST"
        assert "authorization" not in request.headers and "cookie" not in request.headers
        wire = request.content.decode()
        for secret in ("CANARY", "patient", "record", "Hindi", "700"):
            assert secret not in wire
        return httpx2.Response(200, json=payload())

    agent = DiscoveryAgent(permit=permit, transport=httpx2.MockTransport(respond))
    agent.adapters = (OverpassAdapter(agent.transport),)
    prefs = Preferences(
        place="connaught_place",
        radius_km=3,
        kinds=("hospital",),
        language="hi",
        budget_inr=700,
        live=True,
    )
    first = run(agent.handle("SYNTHETIC PATIENT CANARY medical record", Command(preferences=prefs)))
    assert first.status == "completed" and len(requests) == 1 and permit.requests_left == 2
    second = run(agent.handle("different private CANARY", Command(preferences=prefs)))
    assert (
        len(requests) == 1
        and second.cards[0].listing.sources[0].retrieved_at
        == first.cards[0].listing.sources[0].retrieved_at
    )
    assert any("Cached" in n for n in second.notices)
    assert (
        run(agent.handle("", Command(preferences=prefs.model_copy(update={"radius_km": 4})))).status
        == "gated"
    )
    permit.expires_at = time.time() - 1
    assert (
        run(agent.handle("", Command(preferences=prefs))).status == "gated" and len(requests) == 1
    )
    assert run(DiscoveryAgent().handle("", Command(preferences=prefs))).status == "gated"


def test_provider_outage_and_oversized_body_have_no_retries_or_fictional_fallback():
    async def check(status, content):
        q = PublicQuery(28.6315, 77.2167, 3, ("hospital",))
        permit = LivePermit(q, time.time() + 60)
        calls = []

        async def respond(request):
            calls.append(request)
            return httpx2.Response(status, content=content)

        t = PublicTransport(permit, transport=httpx2.MockTransport(respond))
        agent = DiscoveryAgent(permit=permit, adapters=(OverpassAdapter(t),))
        prefs = Preferences(place="connaught_place", radius_km=3, kinds=("hospital",), live=True)
        result = await agent.handle("", Command(preferences=prefs))
        assert result.status == "unavailable" and not result.cards and len(calls) == 1
        assert result.manual_sources and all("fixture" not in n for n in result.notices)

    run(check(429, b"limited"))
    run(check(200, b"x" * (1024**2 + 1)))


@pytest.fixture
def app():
    people = SyntheticIdentities(
        {n: str(uuid4()) for n in ("patient", "doctor", "alternative", "admin")}
    )
    agent = DiscoveryAgent()
    with TestClient(demo_app(people, discovery=agent)) as client:
        headers = {n: {"Authorization": "Bearer " + p.token} for n, (p, _) in people.people.items()}
        yield client, people, agent, headers


def send(client, headers, history, message="Find hospitals near Delhi within 3 km", **extra):
    return client.post(
        "/api/v1/chat/messages",
        headers=headers,
        json={
            "conversation_id": history["conversation_id"],
            "revision": history["revision"],
            "turn_id": str(uuid4()),
            "message": message,
            **extra,
        },
    )


def test_patient_chat_node_clarification_selection_isolation_and_reset(app):
    client, people, _, headers = app
    h = client.get("/api/v1/chat", headers=headers["patient"]).json()
    assert h["discovery_enabled"]
    h = send(client, headers["patient"], h, "Find hospitals near Delhi").json()
    assert (
        h["turns"][-1]["reply"]["kind"] == "discovery"
        and h["discovery"]["status"] == "clarification"
    )
    h = send(client, headers["patient"], h, "within 3 km").json()
    r = h["discovery"]
    command = dict(
        action="select",
        search_id=r["search_id"],
        listing_id=r["cards"][0]["listing"]["id"],
        result_sha256=r["result_sha256"],
        confirmed=True,
    )
    other = client.get("/api/v1/chat", headers=headers["doctor"]).json()
    assert send(client, headers["doctor"], other, discovery_command=command).status_code == 409
    selected = send(client, headers["patient"], h, "Select this option", discovery_command=command)
    assert selected.status_code == 200, selected.json()
    target = selected.json()["discovery"]["handoff"]
    assert (
        not target["booking_enabled"]
        and not target["patient_identifiers_included"]
        and not target["clinical_context_included"]
    )
    assert selected.headers["cache-control"] == "no-store"
    h = selected.json()
    reset = client.post(
        "/api/v1/chat/reset",
        headers=headers["patient"],
        json={"conversation_id": h["conversation_id"]},
    ).json()
    assert reset["discovery"] is None
    assert send(client, headers["patient"], reset, discovery_command=command).status_code == 409
    assert (
        client.post(
            "/api/v1/appointments/book", headers=headers["patient"], json=target
        ).status_code
        == 404
    )


def test_expired_selection_emergency_and_no_clinical_inputs(app, monkeypatch):
    client, people, agent, headers = app
    h = client.get("/api/v1/chat", headers=headers["patient"]).json()
    h = send(client, headers["patient"], h).json()
    p = people.people["patient"][0]
    conv = client.app.state.chat._conversations[(p.claims.sub, p.claims.session_id)]
    original = conv.discovery
    conv.discovery = original.model_copy(update={"expires_at": int(time.time()) - 1})
    command = dict(
        action="select",
        search_id=original.search_id,
        listing_id=original.cards[0].listing.id,
        result_sha256=original.result_sha256,
        confirmed=True,
    )
    command = json.loads(json.dumps(command, default=str))
    assert send(client, headers["patient"], h, discovery_command=command).status_code == 409

    async def fail(*_):
        raise AssertionError("Emergency must not execute discovery")

    monkeypatch.setattr(agent, "handle", fail)
    urgent = send(
        client, headers["patient"], h, "I cannot breathe", discovery_command={"action": "search"}
    )
    assert urgent.status_code == 200 and urgent.json()["turns"][-1]["reply"]["kind"] == "emergency"
    assert urgent.json()["discovery"] is None
    assert (
        send(
            client,
            headers["patient"],
            urgent.json(),
            discovery_command={"action": "search"},
            use_memory=True,
        ).status_code
        == 422
    )


def test_revocation_during_discovery_prevents_commit(app, monkeypatch):
    client, people, agent, headers = app
    h = client.get("/api/v1/chat", headers=headers["patient"]).json()
    original = agent.handle

    async def revoked(*args, **kwargs):
        result = await original(*args, **kwargs)
        people.people["patient"][0].active = False
        return result

    monkeypatch.setattr(agent, "handle", revoked)
    r = send(client, headers["patient"], h)
    assert r.status_code in (401, 403) and "cards" not in r.json()


def test_contained_official_pdf_layout_uses_existing_local_parser():
    import io

    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Courier"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 9 Tf 20 750 Td (1.    1    SYNTHETIC Hospital, 12 Demo Road    Non-NABH    General Medicine) Tj ET"
    )
    page[NameObject("/Contents")] = stream
    raw = io.BytesIO()
    writer.write(raw)
    pages = run(pdf_layout(raw.getvalue()))
    assert "SYNTHETIC Hospital" in pages[0]
    assert len(official_records(pages, 12345)) == 1


@pytest.mark.parametrize(
    "status,body",
    [
        (200, b"User-agent: *\nDisallow: /\n"),
        (403, b"Forbidden"),
        (200, b"Unexpected access gateway response"),
    ],
)
def test_official_source_refusal_or_unknown_robots_never_downloads_pdf(status, body):
    async def scenario():
        calls = []

        async def response(request):
            calls.append(str(request.url))
            return httpx2.Response(status, content=body)

        q = PublicQuery(28.6315, 77.2167, 3, ("hospital",))
        transport = PublicTransport(
            LivePermit(q, time.time() + 60), transport=httpx2.MockTransport(response)
        )
        with pytest.raises(ValueError):
            await OfficialDGHSAdapter(transport).search(q)
        assert calls == [ROBOTS]

    run(scenario())
