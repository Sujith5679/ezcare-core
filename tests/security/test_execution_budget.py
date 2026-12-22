"""Synthetic-only amendment and deadline boundary regressions; no medical execution."""

import copy
import json
import math
import time
from unittest.mock import MagicMock

import pytest
import test_selective_execution as fixtures

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.selection import execution
from ezcare_core.knowledge.selection import execution_budget as budget
from ezcare_core.knowledge.selection import execution_db as db
from ezcare_core.knowledge.selection import execution_staging as staging

batch_fixture = fixtures.batch_fixture


@pytest.mark.parametrize("key", sorted(budget.LIMITS))
def test_amendment_cannot_change_any_approved_limit(key):
    changed = budget.LIMITS | {key: budget.LIMITS[key] + 1}
    with pytest.raises(KnowledgeError):
        budget.check_limits(changed, budget.AMENDMENT)


@pytest.mark.parametrize(
    "change", ["old_deadline", "missing", "version", "prior", "extra", "numeric_type"]
)
def test_amendment_requires_exact_version_and_delta(change):
    limits, amendment = copy.deepcopy(budget.LIMITS), copy.deepcopy(budget.AMENDMENT)
    if change == "old_deadline":
        limits["wall_time_minutes"] = 30
    if change == "numeric_type":
        limits["cpu_threads"] = 4.0
    if change == "missing":
        amendment = None
    if change == "version":
        amendment["contract"] = "unknown"
    if change == "prior":
        amendment["previous_executable_sha256"] = "0" * 64
    if change == "extra":
        amendment["changes"]["cpu_threads"] = {"from": 4, "to": 8}
    with pytest.raises(KnowledgeError):
        budget.check_limits(limits, amendment)


def test_budget_delta_is_only_thirty_to_ninety():
    prior = {"limits": budget.LIMITS | {"wall_time_minutes": 30}, "layout": {"synthetic": True}}
    value = prior | {"limits": budget.LIMITS, "resource_budget_amendment": budget.AMENDMENT}
    budget.validate(value, prior, prior)
    assert {k for k in value["limits"] if value["limits"][k] != prior["limits"][k]} == {
        "wall_time_minutes"
    }
    with pytest.raises(KnowledgeError):
        budget.validate(value | {"layout": {"synthetic": False}}, prior, prior)


def test_previous_manifest_preserved_exactly_and_tampering_denied(tmp_path, monkeypatch):
    raw = canonical({"synthetic_fixture": True})
    checksum = digest(raw)
    monkeypatch.setattr(budget, "PREVIOUS", checksum)
    current = tmp_path / "executable-manifest.json"
    current.write_bytes(raw)
    with pytest.raises(KnowledgeError):
        budget.previous(tmp_path)
    budget.previous(tmp_path, preserve=True)
    archive = tmp_path / ("executable-manifest-" + checksum + ".json")
    assert archive.read_bytes() == raw
    current.write_bytes(b"new proposal")
    assert budget.previous(tmp_path) == json.loads(raw)
    archive.write_bytes(b"changed")
    with pytest.raises(KnowledgeError):
        budget.previous(tmp_path, preserve=True)
    assert archive.read_bytes() == b"changed"


def test_ninety_minute_deadline_is_fixed_and_cross_manifest_resume_denied(tmp_path):
    path = tmp_path / "checkpoint.sqlite3"
    checkpoint = execution.Checkpoint(path, "1" * 64, budget.LIMITS, started=1000)
    assert checkpoint.deadline == 6400
    checkpoint.close()
    reopened = execution.Checkpoint(path, "1" * 64, budget.LIMITS, started=9000, existing_only=True)
    assert reopened.deadline == 6400
    with pytest.raises(KnowledgeError):
        reopened.check_deadline()
    reopened.close()
    with pytest.raises(KnowledgeError):
        execution.Checkpoint(path, "2" * 64, budget.LIMITS, existing_only=True)


def test_later_phases_cannot_create_a_new_checkpoint_or_deadline(tmp_path):
    path = tmp_path / "missing.sqlite3"
    with pytest.raises(KnowledgeError):
        execution.Checkpoint(path, "1" * 64, budget.LIMITS, existing_only=True)
    assert not path.exists()


def test_old_manifest_approval_grants_no_amended_scope(tmp_path):
    checksum = "2" * 64
    path = execution.approval_path(tmp_path, budget.PREVIOUS)
    path.parent.mkdir(parents=True)
    path.write_bytes(
        canonical(
            {
                "manifest_sha256": budget.PREVIOUS,
                "owner_confirmed": True,
                "actor": "local_owner",
                "scopes": list(staging.manifests.SCOPES),
            }
        )
    )
    for scope in staging.manifests.SCOPES:
        with pytest.raises(KnowledgeError):
            execution.require_approval(tmp_path, checksum, scope)


@pytest.mark.parametrize("phase", ["batch_validation", "final_validation"])
def test_validation_cannot_commit_or_report_success_after_deadline(batch_fixture, phase):
    value, texts, checkpoint, worker = batch_fixture
    checks = 0

    def batch_check(batch):
        nonlocal checks
        checks += 1
        if phase == "batch_validation" and checks == 2:
            checkpoint.deadline = 0

    def final_check():
        if phase == "final_validation":
            checkpoint.deadline = 0

    with pytest.raises(KnowledgeError):
        execution.run_batches(
            value,
            texts,
            checkpoint,
            worker=worker,
            validate_batch=batch_check,
            validate_current=final_check,
        )
    count = checkpoint.db.execute("select count(*) from vectors").fetchone()[0]
    assert count == (0 if phase == "batch_validation" else len(value["children"]))


def test_vector_transaction_rolls_back_if_deadline_expires_during_commit(batch_fixture):
    value, _, checkpoint, _ = batch_fixture

    def expire(statement):
        if statement.lower().startswith("insert or ignore into vectors"):
            checkpoint.deadline = 0

    checkpoint.db.set_trace_callback(expire)
    with pytest.raises(KnowledgeError):
        checkpoint.commit_batch(value["children"][:1], [[1 / math.sqrt(384)] * 384], value)
    assert checkpoint.db.execute("select count(*) from vectors").fetchone()[0] == 0


def fake_phases(batch_fixture, monkeypatch):
    value, texts, checkpoint, worker = batch_fixture
    execution.run_batches(value, texts, checkpoint, validate_current=lambda: None, worker=worker)
    child = value["children"][0]
    value = value | {
        "inputs": {"a4": "synthetic"},
        "layout": {"child": 384, "parent": 800, "overlap": 10},
        "review_generation": "fixture",
        "sources": [],
        "database_targets": [],
        "smoke_queries": [
            {"focus": "synthetic-marker", "query": "marker", "aspects": ["precautions"]}
        ],
        "bindings": [
            {"child": child["chunk_id"], "focus": "synthetic-marker", "aspect": "precautions"}
        ],
    }
    monkeypatch.setattr(staging, "require_approval", lambda *args: None)
    monkeypatch.setattr(staging.manifests, "validate", lambda *args, **kwargs: (value, {}))

    def open_checkpoint(*args, **kwargs):
        assert kwargs["existing_only"] is True
        return checkpoint

    monkeypatch.setattr(staging, "Checkpoint", open_checkpoint)
    return value, checkpoint


@pytest.mark.parametrize("rollback", [False, True])
def test_expired_activation_and_rollback_make_no_database_attempt(
    batch_fixture, monkeypatch, rollback
):
    _, checkpoint = fake_phases(batch_fixture, monkeypatch)
    checkpoint.deadline = 0
    monkeypatch.setattr(db, "call", lambda *args, **kwargs: pytest.fail("Expired database attempt"))
    with pytest.raises(KnowledgeError):
        staging.activate(checkpoint.path.parent, checkpoint.checksum, rollback=rollback)


def test_activation_uses_original_deadline_and_rejects_late_result(batch_fixture, monkeypatch):
    _, checkpoint = fake_phases(batch_fixture, monkeypatch)
    deadline = checkpoint.deadline

    def invoke(*args, **kwargs):
        assert kwargs["deadline"] == deadline
        checkpoint.deadline = 0
        return [{"activated": True}]

    monkeypatch.setattr(db, "call", invoke)
    with pytest.raises(KnowledgeError):
        staging.activate(checkpoint.path.parent, checkpoint.checksum)


def test_last_smoke_retrieval_cannot_report_success_after_expiry(batch_fixture, monkeypatch):
    from ezcare_core.knowledge.selection import retrieval

    _, checkpoint = fake_phases(batch_fixture, monkeypatch)
    calls = []

    class Service:
        def __init__(self, *args, **kwargs):
            assert callable(kwargs["read"])

        def run(self, request):
            calls.append(request.path)
            if len(calls) == 4:
                checkpoint.deadline = 0
            return {"outcome": "synthetic_fixture"}

    monkeypatch.setattr(staging, "Store", MagicMock())
    monkeypatch.setattr(retrieval, "OfflineRetrieval", Service)
    with pytest.raises(KnowledgeError):
        staging.smoke(checkpoint.path.parent, checkpoint.checksum)
    assert calls == ["structured", "dense", "lexical", "hybrid"]
    assert not (
        staging.run_home(checkpoint.path.parent, checkpoint.checksum) / "smoke-results.json"
    ).exists()


def test_staging_final_validation_expiry_denies_success_receipt(batch_fixture, monkeypatch):
    value, checkpoint = fake_phases(batch_fixture, monkeypatch)
    value["bindings"] = []
    validations = 0

    def validate(*args, **kwargs):
        nonlocal validations
        validations += 1
        if validations == 2:
            checkpoint.deadline = 0
        return value, {}

    monkeypatch.setattr(staging.manifests, "validate", validate)
    monkeypatch.setattr(staging, "register", lambda *args, **kwargs: None)
    monkeypatch.setattr(staging, "Authority", MagicMock())
    monkeypatch.setattr(db, "call", lambda *args, **kwargs: [{}])
    monkeypatch.setattr(
        staging,
        "run_worker",
        lambda *args, **kwargs: (
            {
                "tokens": [8] * len(value["children"]),
                "runtime_identity": value["runtime"],
                "runtime_verified_before_after": True,
                "fixture": False,
                "manifest_sha256": checkpoint.checksum,
            },
            {"peak_tree_bytes": 100},
        ),
    )
    with pytest.raises(KnowledgeError):
        staging.stage(checkpoint.path.parent, checkpoint.checksum)
    assert validations == 2
    assert not (
        staging.run_home(checkpoint.path.parent, checkpoint.checksum) / "staging-results.json"
    ).exists()


@pytest.mark.parametrize("phase", ["stage", "smoke"])
def test_expired_later_phase_makes_no_database_attempt(batch_fixture, monkeypatch, phase):
    _, checkpoint = fake_phases(batch_fixture, monkeypatch)
    checkpoint.deadline = 0
    monkeypatch.setattr(db, "call", lambda *args, **kwargs: pytest.fail("Expired database attempt"))
    with pytest.raises(KnowledgeError):
        getattr(staging, phase)(checkpoint.path.parent, checkpoint.checksum)


def test_final_full_runtime_validation_expiry_denies_embedding_success(batch_fixture, monkeypatch):
    value, texts, checkpoint, _ = batch_fixture
    calls = 0

    def validate(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            assert kwargs["check_runtime"] is True
            checkpoint.deadline = 0
        return value, texts

    monkeypatch.setattr(execution, "require_approval", lambda *args: None)
    monkeypatch.setattr(execution.manifests, "validate", validate)
    monkeypatch.setattr(execution, "Checkpoint", lambda *args, **kwargs: checkpoint)
    monkeypatch.setattr(execution, "run_batches", lambda *args, **kwargs: {})
    with pytest.raises(KnowledgeError):
        execution.execute(checkpoint.path.parent, checkpoint.checksum)
    assert calls == 2
    assert not (
        staging.run_home(checkpoint.path.parent, checkpoint.checksum) / "embedding-results.json"
    ).exists()


@pytest.mark.parametrize("operation", ["stage", "control", "hybrid", "approve_execution"])
def test_database_transaction_guards_both_sides_of_operation(monkeypatch, operation):
    captured = []
    monkeypatch.setattr(
        db, "sql", lambda command, **kwargs: captured.append(command) or b'{"synthetic":true}\n'
    )
    db.call(
        operation,
        [{"synthetic": True}],
        owner=operation == "approve_execution",
        deadline=time.time() + 10,
    )
    script = captured[0]
    before, after = script.split("\\g")
    assert "do $deadline$" in before and "do $deadline$" in after
    assert after.index("do $deadline$") < after.index("commit;")


@pytest.mark.parametrize("deadline", [0, float("nan"), float("inf")])
def test_expired_or_invalid_database_deadline_never_calls_transport(monkeypatch, deadline):
    monkeypatch.setattr(
        db, "sql", lambda *args, **kwargs: pytest.fail("Expired transport attempted")
    )
    with pytest.raises(KnowledgeError):
        db.call("control", [{}], deadline=deadline)
