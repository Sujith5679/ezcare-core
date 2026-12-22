"""New E4 adapter, reservation, snapshot and read-only regression boundaries."""

import json
import sqlite3
import time
from types import SimpleNamespace

import pytest
from test_retrieval_evaluation import HASH, approved_fixture, suite

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation import adapter, authorization, encoding
from ezcare_core.knowledge.evaluation.adapter import (
    COMPARISON_COLLECTIONS,
    CandidateStore,
    EvaluationAccess,
)
from ezcare_core.knowledge.evaluation.execution import retrieval_outcome
from ezcare_core.knowledge.evaluation.history import E31
from ezcare_core.knowledge.evaluation.profiling import Profile
from ezcare_core.knowledge.registry import PROJECT_ROOT, KnowledgeError
from ezcare_core.knowledge.selection import execution_manifest
from ezcare_core.knowledge.selection.retrieval import OfflineRequest


def test_common_scope_filters_associations_before_either_retriever_ranks():
    original = SimpleNamespace(
        associations=lambda *a, **kw: [
            (SimpleNamespace(id="A", evidence="allowed"), "pending"),
            (SimpleNamespace(id="B", evidence="other-partition"), "pending"),
        ]
    )
    scoped = CandidateStore(original, {"allowed"})
    assert [a.id for a, _ in scoped.associations("topic", ("precautions",))] == ["A"]
    assert CandidateStore(original, set()).associations("topic", ()) == []


@pytest.mark.parametrize(
    "change",
    [
        {"query": "A new query"},
        {"topic": "focus:another-topic"},
        {"allowed_sources": ("hold",)},
        {"path": "lexical"},
        {"source": "dev"},
        {"context_characters": 1},
        {"aspects": ("warning_signs",)},
        {"limit": 10},
    ],
)
def test_e4_request_cannot_expand_partition_query_or_comparison_conditions(
    tmp_path, monkeypatch, change
):
    value = suite()
    manifest = {"phases": [], "suite_payload_sha256": HASH, "review_generation": HASH}
    phase = {
        "model": "bge_small",
        "partition": "development",
        "evaluation_questions": [value["questions"][0]],
        "methods": ["dense_exact"],
    }
    monkeypatch.setattr(adapter, "validate", lambda *a, **kw: manifest)
    adjudication = {
        "origin": "independent",
        "leakage_review": "independently_cleared",
        "reviewer": "independent-reviewer",
        "receipt_sha256": HASH,
        "dataset_sha256": HASH,
        "generation": HASH,
    }
    monkeypatch.setattr(
        adapter,
        "require_receipt",
        lambda *a: ({"adjudication_sha256": digest(canonical(adjudication))}, phase),
    )
    access = EvaluationAccess(
        tmp_path,
        HASH,
        "baseline20",
        "dev:Q",
        value,
        adjudication,
        method="dense_exact",
        profile=Profile(),
    )
    request = OfflineRequest(
        topic="focus:topic",
        query="Find evidence about topic",
        path="dense",
        allowed_sources=("dev",),
        aspects=("definition",),
        limit=20,
        collections=COMPARISON_COLLECTIONS,
    )
    with pytest.raises(KnowledgeError):
        access.verify_request(request.model_copy(update=change))


def test_worker_query_reservation_is_consumed_once_and_cannot_change_deadline(tmp_path):
    manifest, checksum, receipt, _ = approved_fixture(tmp_path)
    folder = authorization.home(tmp_path) / ("queries-" + checksum + "-baseline20")
    folder.mkdir()
    with sqlite3.connect(folder / "queries.sqlite3") as db:
        db.execute("create table meta(payload text)")
        db.execute("create table queries(id text primary key,state text,payload text)")
        db.execute("insert into meta values(?)", (canonical(receipt).decode(),))
        db.execute("insert into queries values('Q','reserved',null)")
    inputs = manifest["phases"][0]["query_inputs"]
    encoding.claim_inputs(tmp_path, checksum, "baseline20", receipt, inputs)
    with pytest.raises(KnowledgeError):
        encoding.claim_inputs(tmp_path, checksum, "baseline20", receipt, inputs)
    with pytest.raises(KnowledgeError):
        encoding.claim_inputs(
            tmp_path, checksum, "baseline20", receipt | {"deadline_epoch": 1200}, inputs
        )


def test_valid_separately_reviewed_query_binds_exact_pre_ranking_scope(tmp_path, monkeypatch):
    value = suite()
    manifest = {"suite_payload_sha256": HASH, "review_generation": HASH}
    adjudication = {
        "origin": "independent",
        "leakage_review": "independently_cleared",
        "reviewer": "independent-reviewer",
        "receipt_sha256": HASH,
        "dataset_sha256": HASH,
        "generation": HASH,
    }
    phase = {
        "model": "bge_small",
        "partition": "development",
        "methods": ["dense_exact"],
        "evaluation_questions": [value["questions"][0]],
    }
    old = {
        "sources": [{"source": {"document_id": "dev", "source_version": "1"}}],
        "children": [{"chunk_id": "child", "document_id": "dev"}],
        "bindings": [
            {
                "child": "child",
                "focus": "topic",
                "aspect": "definition",
                "evidence": "unit",
                "association": "A",
            }
        ],
    }
    monkeypatch.setattr(adapter, "validate", lambda *a, **kw: manifest)
    monkeypatch.setattr(adapter, "original", lambda *a: old)
    monkeypatch.setattr(
        adapter,
        "require_receipt",
        lambda *a: ({"adjudication_sha256": digest(canonical(adjudication))}, phase),
    )
    access = EvaluationAccess(
        tmp_path,
        HASH,
        "baseline20",
        "dev:Q",
        value,
        adjudication,
        method="dense_exact",
        profile=Profile(),
    )
    request = OfflineRequest(
        topic="focus:topic",
        query="Find evidence about topic",
        path="dense",
        allowed_sources=("dev",),
        aspects=("definition",),
        limit=20,
        collections=COMPARISON_COLLECTIONS,
    )
    assert access.verify_request(request) == old
    assert access.read_scope == {
        "focus": "topic",
        "aspects": ("definition",),
        "associations": {"A"},
    }
    assert access.scope_store(SimpleNamespace(), request).evidence_ids == {"unit"}


def test_missing_reservation_does_not_open_an_encoder(tmp_path):
    with pytest.raises(KnowledgeError):
        encoding.claim_inputs(tmp_path, HASH, "baseline20", {}, [{"id": "Q"}])


def test_read_only_e4_transport_keeps_existing_index_and_separates_server_time(
    tmp_path, monkeypatch
):
    seen = []
    monkeypatch.setattr(adapter, "require_receipt", lambda *a: ({}, {}))
    monkeypatch.setattr(
        adapter.execution_db,
        "sql",
        lambda command, **kwargs: (
            seen.append(command)
            or json.dumps({"response": {"manifest": E31, "result": []}, "server_ms": 0}).encode()
        ),
    )
    access = EvaluationAccess(
        tmp_path, HASH, "baseline20", "Q", suite(), {}, method="dense_exact", profile=Profile()
    )
    access.manifest = {}
    access.receipt = {"deadline_epoch": time.time() + 100}
    access.read_scope = {"focus": "topic", "aspects": ("definition",), "associations": {"A"}}
    payload = {
        "focus": "topic",
        "aspects": ["definition"],
        "associations": ["A"],
        "mode": "offline_candidate",
        "config": access.embedding_space,
        "collections": COMPARISON_COLLECTIONS,
    }
    assert (
        access.read(payload | {"action": "exact", "query": "untrusted '$body$'; DROP TABLE x;"})[
            "manifest"
        ]
        == E31
    )
    assert "begin read only;set local role ezcare_e31_read;" in seen[0]
    assert "DROP TABLE" not in seen[0]
    assert "rollback;" in seen[0]
    assert access.profile.report()["dense_ranking"]["calls"] == 1


def test_read_only_index_identity_mismatch_is_not_returned(tmp_path, monkeypatch):
    monkeypatch.setattr(adapter, "require_receipt", lambda *a: ({}, {}))
    monkeypatch.setattr(
        adapter.execution_db,
        "sql",
        lambda *a, **kw: b'{"response":{"manifest":"foreign"},"server_ms":0}',
    )
    access = EvaluationAccess(
        tmp_path, HASH, "baseline20", "Q", suite(), {}, method="dense_exact", profile=Profile()
    )
    access.manifest, access.receipt = {}, {"deadline_epoch": time.time() + 100}
    access.read_scope = {"focus": "topic", "aspects": ("definition",), "associations": {"A"}}
    with pytest.raises(KnowledgeError):
        access.read(
            {
                "action": "state",
                "focus": "topic",
                "aspects": ["definition"],
                "associations": ["A"],
                "mode": "offline_candidate",
                "config": access.embedding_space,
                "collections": COMPARISON_COLLECTIONS,
            }
        )


def test_stale_implementation_denies_before_runtime_or_source_loading(tmp_path, monkeypatch):
    value = {
        "contract": authorization.CONTRACT,
        "implementation": {"old.py": HASH},
        "index_access": "read_only_existing_candidate",
        "execution_approved": False,
    }
    target = authorization.home(tmp_path)
    target.mkdir(parents=True)
    (target / "proposal.json").write_bytes(canonical(value))
    monkeypatch.setattr(authorization, "implementation", lambda: {"new.py": HASH})
    with pytest.raises(KnowledgeError, match="implementation changed"):
        authorization.validate(tmp_path, digest(canonical(value)))


def test_current_tree_does_not_silently_revalidate_historical_e31_pins():
    with pytest.raises(KnowledgeError, match="manifest/code pins changed"):
        execution_manifest.validate(PROJECT_ROOT / "data", E31, check_runtime=False)


@pytest.mark.parametrize(
    "reason",
    ["insufficient_context_budget", "permission_denied", "source_withdrawn", "held_context"],
)
def test_withheld_evidence_is_not_normalized_to_successful_missing_evidence(reason):
    assert retrieval_outcome(
        {
            "outcome": "unavailable_or_insufficient_evidence",
            "missing_aspects": {"warning_signs": [reason]},
        }
    ) == (
        "context_limited" if reason == "insufficient_context_budget" else "source_integrity_failure"
    )


def test_validated_empty_search_can_be_scored_as_absence_but_authority_failure_cannot():
    assert (
        retrieval_outcome({"outcome": "unavailable_or_insufficient_evidence"}) == "missing_evidence"
    )
    assert (
        retrieval_outcome({"outcome": "authority_or_source_unavailable"})
        == "source_integrity_failure"
    )
