"""Focused V0.3.2 checks against real isolated PostgreSQL and the existing chat API.

Set EZCARE_TEST_CLINICAL_MEMORY=1 after scripts/prepare_clinical_memory.py.
All fixtures are explicitly synthetic; no external providers or public RAG are used.
"""

import base64
import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from ezcare_core.clinical_memory.context import build_context
from ezcare_core.clinical_memory.postgres import (
    CONTAINER,
    DOCKER,
    PSQL,
    PostgresMemoryStore,
    verify_container,
)
from ezcare_core.private_chat_demo import MockGroq, SimulatedStaff, demo_app

MEMORY = "/api/v1/chat/memory"
CHAT = "/api/v1/chat"
CANARY = "SYNTHETIC-CLINICAL-MEMORY-CANARY"


class Sandbox:
    def __init__(self, actor=None, store=None):
        self.identity = SimulatedStaff(actor_id=actor)
        self.store = store or PostgresMemoryStore()
        self.client = TestClient(demo_app(self.identity, memory_store=self.store))
        self.auth = {"Authorization": f"Bearer {self.identity.token}"}
        self.created = []
        self.view = None

    def __enter__(self):
        self.client.__enter__()
        return self

    def __exit__(self, *args):
        self.identity.active = True
        for profile in self.created:
            selected = self.client.post(
                MEMORY + "/select", headers=self.auth, json={"profile_id": profile}
            )
            if selected.status_code == 200:
                active = selected.json()["active"]
                self.client.post(
                    MEMORY + "/erase",
                    headers=self.auth,
                    json={
                        "profile_id": profile,
                        "operation_id": str(uuid4()),
                        "expected_revision": active["revision"],
                    },
                )
        self.client.__exit__(*args)

    def post(self, path, body):
        result = self.client.post(MEMORY + path, headers=self.auth, json=body)
        assert result.status_code == 200, (path, result.status_code, result.json())
        if "profiles" in result.json():
            self.view = result.json()
        return result.json()

    def create(self, name="Alpha", consent=True):
        profile = self.post(
            "/profiles",
            {"operation_id": str(uuid4()), "label": "SYNTHETIC " + name, "synthetic": True},
        )["profile_id"]
        self.created.append(profile)
        self.select(profile)
        if consent:
            self.consent("grant")
        return profile

    def select(self, profile):
        return self.post("/select", {"profile_id": profile})

    def mutation(self):
        return {
            "profile_id": self.view["active"]["id"],
            "operation_id": str(uuid4()),
            "expected_revision": self.view["active"]["revision"],
        }

    def consent(self, action):
        return self.post(
            "/consent",
            {**self.mutation(), "action": action, "notice_version": "synthetic-clinical-memory-v1"},
        )

    def write(self, category="allergies", value=CANARY, **extra):
        return self.post(
            "/facts",
            {
                **self.mutation(),
                "category": category,
                "key": category,
                "value": value,
                "origin": "patient_reported",
                "source": "Original synthetic person report: " + value,
                "source_ref": "synthetic:test-fixture",
                **extra,
            },
        )

    def history(self):
        result = self.client.get(CHAT, headers=self.auth)
        assert result.status_code == 200
        return result.json()

    def chat(self, history, message, **extra):
        result = self.client.post(
            CHAT + "/messages",
            headers=self.auth,
            json={
                "conversation_id": history["conversation_id"],
                "revision": history["revision"],
                "turn_id": str(uuid4()),
                "message": message,
                **extra,
            },
        )
        assert result.status_code == 200, result.json()
        return result.json()


@pytest.fixture
def lab(monkeypatch):
    if os.environ.get("EZCARE_TEST_CLINICAL_MEMORY") != "1":
        pytest.skip("Opt-in real isolated PostgreSQL memory fixture")

    def no_provider(*args, **kwargs):
        pytest.fail("Clinical memory must not dispatch raw records to a provider")

    monkeypatch.setattr(MockGroq, "prepare", no_provider)
    with Sandbox() as sandbox:
        yield sandbox


def test_consent_create_versioned_correction_conflict_and_erasure(lab, caplog):
    lab.create(consent=False)
    assert not lab.view["records"] and lab.view["context"] is None
    denied = lab.client.post(
        MEMORY + "/facts",
        headers=lab.auth,
        json={
            **lab.mutation(),
            "category": "allergies",
            "key": "allergies",
            "value": CANARY,
            "origin": "patient_reported",
            "source": "Synthetic fixture",
            "source_ref": "synthetic:test",
        },
    )
    assert denied.status_code == 403
    lab.consent("grant")
    lab.write()
    original = lab.view["records"][0]
    assert original["origin"] == "patient_reported" and original["verification"] == "unverified"
    assert original["recorded_at"] and original["observed_at"] and original["consent_epoch"] == 1
    lab.write(value="Corrected fictional allergy", fact_id=original["fact_id"])
    versions = lab.client.get(
        MEMORY + f"/facts/{original['fact_id']}/history", headers=lab.auth
    ).json()["facts"]
    assert [f["revision"] for f in versions] == [1, 2]
    assert versions[0]["value"] == CANARY and versions[1]["value"] == "Corrected fictional allergy"
    assert versions[0]["observed_at"] == versions[1]["observed_at"]
    lab.write(value="Independent conflicting allergy")
    assert all(i["conflicting"] for i in lab.view["context"]["items"])
    assert "allergies" in lab.view["context"]["missing"]
    lab.post("/delete-fact", {**lab.mutation(), "fact_id": original["fact_id"]})
    assert all(r["fact_id"] != original["fact_id"] for r in lab.view["records"])
    assert not lab.client.get(
        MEMORY + f"/facts/{original['fact_id']}/history", headers=lab.auth
    ).json()["facts"]
    assert CANARY not in caplog.text


def test_retry_stale_write_and_profile_switch_binding(lab):
    alpha = lab.create()
    body = {
        **lab.mutation(),
        "category": "allergies",
        "key": "allergies",
        "value": CANARY,
        "origin": "extracted",
        "source": "Synthetic report wording",
        "source_ref": "synthetic:report:page:1",
    }
    lab.post("/facts", body)
    lab.post("/facts", body)
    assert len(lab.view["records"]) == 1
    assert lab.view["records"][0]["verification"] == "review_required"
    stale = {**body, "operation_id": str(uuid4()), "value": "Delayed stale change"}
    assert lab.client.post(MEMORY + "/facts", headers=lab.auth, json=stale).status_code == 409
    lab.create("Beta")
    assert not lab.view["records"]
    assert (
        lab.client.post(
            MEMORY + "/facts", headers=lab.auth, json={**stale, "expected_revision": 1}
        ).status_code
        == 409
    )
    lab.select(alpha)
    assert lab.view["records"][0]["value"] == CANARY


def test_no_implicit_staff_or_cross_session_profile_access(lab):
    alpha = lab.create()
    lab.write()
    with Sandbox() as other:
        assert (
            other.client.post(
                MEMORY + "/select", headers=other.auth, json={"profile_id": alpha}
            ).status_code
            == 403
        )
        assert not other.client.get(MEMORY, headers=other.auth).json()["profiles"]
    with Sandbox(actor=lab.identity.claims.sub) as same_owner:
        unselected = same_owner.client.get(MEMORY, headers=same_owner.auth).json()
        assert unselected["active"] is None and not unselected["records"]
        same_owner.select(alpha)
        assert same_owner.view["records"][0]["value"] == CANARY


def test_complete_intake_reuses_confirmed_history_and_only_explicit_save_persists(lab):
    profile = lab.create()
    for category, value in [
        ("medical_history", "Fictional prior condition"),
        ("allergies", "DEMO-blue rash"),
        ("current_medications", "DEMO-Luma listed"),
        ("risk_factors", "No reported exposures"),
    ]:
        lab.write(category, value)
    history = lab.chat(
        lab.history(),
        "Start synthetic intake",
        intake_action="start",
        synthetic_consent=True,
        use_memory=True,
        memory_profile=profile,
        memory_revision=lab.view["active"]["revision"],
    )
    assert history["intake"]["facts"]["allergies"]["value"] == "DEMO-blue rash"
    assert history["intake"]["facts"]["allergies"]["uncertainty"] == "unverified"
    history = lab.chat(
        history, "I have mild pain in my left knee since yesterday for two days, getting worse."
    )
    assert history["intake"]["pending"] == "associated_symptoms"
    history = lab.chat(history, "No other symptoms reported")
    assert history["intake"]["status"] == "summary"
    assert len(lab.client.get(MEMORY, headers=lab.auth).json()["records"]) == 4
    lab.post(
        "/save-intake",
        {
            **lab.mutation(),
            "conversation_id": history["conversation_id"],
            "revision": history["revision"],
            "fields": ["symptoms"],
        },
    )
    assert len(lab.view["records"]) == 5
    assert any(
        r["category"] == "symptom_assessment" and r["source_ref"].startswith("synthetic:intake:")
        for r in lab.view["records"]
    )


def test_stale_ai_uncertain_and_expired_source_records_are_not_reused(lab):
    profile = lab.create()
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    lab.write("allergies", review_after=past)
    lab.write("medical_history", "Inferred fictional condition", origin="ai_inference")
    lab.write("current_medications", "Old medicine reference", source_expires_at=past)
    lab.write("risk_factors", "Uncertain exposure", uncertainty="unknown")
    assert any(i["stale"] for i in lab.view["context"]["items"])
    assert any(i["source_unavailable"] for i in lab.view["context"]["items"])
    history = lab.chat(
        lab.history(),
        "Start synthetic intake",
        intake_action="start",
        synthetic_consent=True,
        use_memory=True,
        memory_profile=profile,
        memory_revision=lab.view["active"]["revision"],
    )
    for key in ("allergies", "medical_history", "medications", "risk_factors"):
        assert history["intake"]["facts"][key]["origin"] == "unknown"
        assert not history["intake"]["facts"][key]["addressed"]


def test_revocation_invalidates_other_process_chat_cache_and_regrant_does_not_reopen(lab):
    profile = lab.create()
    lab.write()
    history = lab.chat(
        lab.history(),
        "Start synthetic intake",
        intake_action="start",
        synthetic_consent=True,
        use_memory=True,
        memory_profile=profile,
        memory_revision=lab.view["active"]["revision"],
    )
    assert CANARY in json.dumps(history)
    with Sandbox(actor=lab.identity.claims.sub) as owner_session:
        owner_session.select(profile)
        owner_session.consent("revoke")
    cleared = lab.history()
    assert CANARY not in json.dumps(cleared) and cleared["intake"] is None
    lab.view = lab.client.get(MEMORY, headers=lab.auth).json()
    assert not lab.view["records"] and lab.view["context"] is None
    lab.consent("grant")
    assert not lab.view["records"]
    lab.write(value="Newly consented fictional fact")
    assert lab.view["records"][0]["consent_epoch"] == 3


def test_revocation_between_read_and_delivery_releases_no_facts(lab, monkeypatch):
    profile = lab.create()
    lab.write()
    real = lab.store.call

    async def revoke_during_read(identity, active, action, body=None):
        result = await real(identity, active, action, body)
        if action == "read":
            await real(
                identity,
                profile,
                "consent",
                {
                    "operation_id": str(uuid4()),
                    "expected_revision": result["profile"]["revision"],
                    "action": "revoke",
                    "notice_version": "synthetic-clinical-memory-v1",
                },
            )
        return result

    monkeypatch.setattr(lab.store, "call", revoke_during_read)
    result = lab.client.get(MEMORY, headers=lab.auth)
    assert result.status_code == 409 and CANARY not in result.text
    monkeypatch.setattr(lab.store, "call", real)


def test_emergency_during_memory_outage_bypasses_store_and_strips_cached_context(lab, monkeypatch):
    profile = lab.create()
    lab.write()
    history = lab.chat(
        lab.history(),
        "Start synthetic intake",
        intake_action="start",
        synthetic_consent=True,
        use_memory=True,
        memory_profile=profile,
        memory_revision=lab.view["active"]["revision"],
    )

    async def outage(*args, **kwargs):
        raise AssertionError("Emergency must bypass memory outage")

    real = lab.store.call
    monkeypatch.setattr(lab.store, "call", outage)
    history = lab.chat(history, "I cannot breathe")
    assert history["turns"][-1]["reply"]["kind"] == "emergency"
    assert "call 112" in history["turns"][-1]["reply"]["message"]
    assert CANARY not in json.dumps(history)
    monkeypatch.setattr(lab.store, "call", real)


def test_sql_rls_filters_actor_and_active_profile_before_any_read(lab):
    profile = lab.create()
    lab.write()
    context = {
        "actor": str(uuid4()),
        "session": str(uuid4()),
        "role": "doctor",
        "aal": "aal2",
        "expires": lab.identity.claims.exp,
        "profile": profile,
    }
    encoded = base64.b64encode(json.dumps(context).encode()).decode()
    sql = "\n".join(
        [
            "begin;set local role ezcare_memory_runtime;",
            "select set_config('ezcare.memory_context',convert_from(decode($1,'base64'),'UTF8'),true) is not null",
            "\\bind " + encoded,
            "\\g",
            "select count(*) from memory_private.facts;rollback;",
        ]
    )
    result = subprocess.run(PSQL, input=sql.encode(), capture_output=True, timeout=10)
    assert result.returncode == 0 and result.stdout.splitlines()[-1] == b"0"
    result = subprocess.run(
        (
            *DOCKER,
            "exec",
            "--user",
            "postgres",
            CONTAINER,
            "psql",
            "-XqwAt",
            "-U",
            "postgres",
            "-d",
            "ezcare_clinical_synthetic",
            "-c",
            "select count(*) from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='memory_private' and c.relname in ('profiles','facts','consents','operations') and c.relrowsecurity and c.relforcerowsecurity",
        ),
        capture_output=True,
        timeout=10,
    )
    assert result.stdout.strip() == b"4"
    logs = subprocess.run((*DOCKER, "logs", CONTAINER), capture_output=True, timeout=10)
    assert CANARY.encode() not in logs.stdout + logs.stderr
    verify_container()


def test_records_survive_app_restart_and_database_restart(lab):
    profile = lab.create()
    lab.write()
    verify_container()
    for action in ("stop", "start"):
        subprocess.run((*DOCKER, action, CONTAINER), check=True, capture_output=True, timeout=20)
    with Sandbox(actor=lab.identity.claims.sub) as restarted:
        restarted.select(profile)
        assert restarted.view["records"][0]["value"] == CANARY


def test_patient_mfa_revocation_and_verification_assertions_are_denied(lab, monkeypatch):
    lab.create()
    body = {
        **lab.mutation(),
        "category": "allergies",
        "key": "allergies",
        "value": CANARY,
        "origin": "clinician_verified",
        "source": "Synthetic claim",
        "source_ref": "synthetic:claim",
    }
    assert lab.client.post(MEMORY + "/facts", headers=lab.auth, json=body).status_code == 422
    from ezcare_core.api.schemas import Account

    original = lab.identity.account

    async def patient(caller):
        await lab.identity.verify_token(caller.bearer)
        return Account(
            account_id=caller.claims.sub, role="patient", status="active", assurance_level="aal1"
        )

    monkeypatch.setattr(lab.identity, "account", patient)
    assert lab.client.get(MEMORY, headers=lab.auth).status_code == 403
    monkeypatch.setattr(lab.identity, "account", original)
    lab.identity.active = False
    assert lab.client.get(MEMORY, headers=lab.auth).status_code == 401
    lab.identity.active = True


def test_context_is_bounded_relevant_and_rejects_wrong_profile():
    profile = {"id": str(uuid4()), "revision": 1, "consent_epoch": 1}
    now = datetime.now(UTC).isoformat()

    def fact(n, category="medical_history", tags=()):
        return dict(
            profile_id=profile["id"],
            fact_id=str(uuid4()),
            revision=1,
            category=category,
            key=f"fixture_{n}",
            value="Fictional observation",
            origin="patient_reported",
            source="Synthetic fixture",
            source_ref="synthetic:test",
            uncertainty="unverified",
            verification="unverified",
            recorded_at=now,
            observed_at=now,
            review_after=None,
            source_expires_at=None,
            tags=list(tags),
            consent_scope="synthetic_record_storage_and_access",
            consent_epoch=1,
        )

    records = [fact(n) for n in range(25)]
    context = build_context(profile, records)
    assert len(context.items) <= 20 and context.truncated
    assert sum(len(i.fact.model_dump_json()) for i in context.items) <= 12000
    assert not build_context(profile, [fact(1, "report_finding", ["cough"])], "knee pain").items
    assert build_context(profile, [fact(1, "report_finding", ["cough"])], "cough").items
    records[0]["profile_id"] = str(uuid4())
    with pytest.raises(ValueError):
        build_context(profile, records)
