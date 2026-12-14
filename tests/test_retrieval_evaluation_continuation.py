"""Focused synthetic continuation checks: provenance, no replay, and remaining budgets."""

import json
import sqlite3
from types import SimpleNamespace

import pytest
from test_retrieval_evaluation import HASH, approved_fixture, span
from test_selective_knowledge import indexed_fixture
from test_structured_knowledge import fake_authority

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation import authorization, continuation, encoding, execution
from ezcare_core.knowledge.evaluation.contracts import Hit, Span
from ezcare_core.knowledge.evaluation.metrics import score
from ezcare_core.knowledge.registry import KnowledgeError


def test_historical_query_provenance_does_not_revive_expired_execution(tmp_path):
    manifest, checksum, receipt, _ = approved_fixture(tmp_path)
    phase = manifest["phases"][0]
    folder = authorization.home(tmp_path) / ("queries-" + checksum + "-baseline20")
    folder.mkdir()
    vector = [1.0] + [0.0] * 383
    payload = {
        "kind": "natural_query",
        "model": "bge_small",
        "vector": vector,
        "identity": digest(canonical(phase["query_inputs"][0])),
        "vector_sha256": digest(canonical(vector)),
        "manifest_sha256": checksum,
        "runtime_sha256": digest(canonical(manifest["runtime"])),
    }
    with sqlite3.connect(folder / "queries.sqlite3") as db:
        db.execute("create table meta(payload text)")
        db.execute("create table queries(id text primary key,state text,payload text)")
        db.execute("insert into meta values(?)", (canonical(receipt).decode(),))
        db.execute("insert into queries values('Q','complete',?)", (json.dumps(payload),))
    before = (folder / "queries.sqlite3").read_bytes()
    with pytest.raises(KnowledgeError):
        encoding.load_queries(tmp_path, manifest, checksum, phase)
    assert encoding.load_queries(tmp_path, manifest, checksum, phase, provenance_only=True) == {
        "Q": vector
    }
    assert (folder / "queries.sqlite3").read_bytes() == before
    with pytest.raises(KnowledgeError):
        authorization.require_receipt(
            tmp_path, manifest, checksum, "baseline20", "query_embeddings"
        )


def test_content_addressed_continuation_denies_encoding_and_unapproved_evaluation(tmp_path):
    value = {
        "contract": authorization.CONTRACT,
        "phases": [
            {
                "id": "engineering6",
                "operations": ["evaluate"],
                "maximum_seconds": {"evaluate": 1582},
            }
        ],
    }
    checksum = digest(canonical(value))
    folder = authorization.home(tmp_path)
    folder.mkdir(parents=True)
    (folder / "proposal.json").write_bytes(b"HISTORICAL, DO NOT REPLACE")
    (folder / ("proposal-" + checksum + ".json")).write_bytes(canonical(value))
    assert authorization.proposal(tmp_path, checksum) == value
    with pytest.raises(KnowledgeError, match="outside the exact E4 phase"):
        execution.run_query_generation(tmp_path, checksum, "engineering6")
    with pytest.raises(KnowledgeError, match="owner approval is missing"):
        execution.run_evaluation(tmp_path, checksum, "engineering6")
    assert not list(folder.glob("results-*")) and not list(folder.glob("queries-*"))
    assert (folder / "proposal.json").read_bytes() == b"HISTORICAL, DO NOT REPLACE"


def test_origin_hashes_reject_changed_inputs_before_loading_checkpoints(tmp_path):
    parent = {"contract": authorization.CONTRACT}
    checksum = digest(canonical(parent))
    folder = authorization.home(tmp_path)
    folder.mkdir(parents=True)
    (folder / ("proposal-" + checksum + ".json")).write_bytes(canonical(parent))
    names = continuation.paths(checksum)
    hashes = {}
    for name in names.values():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_bytes(b"SYNTHETIC artifact")
        hashes[name] = digest(path.read_bytes())
    (folder / names["queries"]).write_bytes(b"CHANGED")
    with pytest.raises(KnowledgeError, match="inputs changed"):
        continuation.verify_origin(
            tmp_path, {"continuation": {"parent_sha256": checksum, "files": hashes}}
        )


def test_remaining_budget_preserves_conditions_and_removes_encoding_operations():
    parent = {
        "phases": [
            {
                "maximum_seconds": {"query_embeddings": 1800, "evaluate": 1800},
                "memory_bytes": 2 * 1024**3,
                "storage_bytes": 64 * 1024**2,
                "maximum_reranker_pairs": 80,
                "passage_embedding_count": 0,
            }
        ]
    }
    phase = continuation.phase_for(parent, 217.755263)
    assert phase["operations"] == ["evaluate"]
    assert phase["maximum_seconds"] == {"evaluate": 1582}
    assert phase["maximum_retrieval_calls"] == 44 and phase["remaining_result_records"] == 52
    assert phase["query_embedding_count"] == phase["passage_embedding_count"] == 0
    assert phase["reused_query_embeddings"] == 10 and phase["maximum_reranker_pairs"] == 80
    assert parent["phases"][0]["maximum_seconds"]["evaluate"] == 1800


@pytest.mark.parametrize("defect", [None, "span", "context", "scope", "metrics", "authority"])
def test_inherited_results_require_current_permitted_source_bytes(tmp_path, monkeypatch, defect):
    root, values, _, _, _, _ = indexed_fixture.__wrapped__(tmp_path)
    record = values[0][0]
    access_type = fake_authority(
        values, fail="permission_denied" if defect == "authority" else None
    )
    with fake_authority(values)(root, {}) as access:
        context = access.inspect(record, 32000)["context"]
    hit = Hit(
        evidence=record.id,
        span=Span(
            document=record.source.document_id,
            version=record.source.source_version,
            section=record.section,
            start=record.start,
            end=record.end,
            sha256=record.span_hash,
        ),
        context_hashes=tuple(p["sha256"] for p in context),
        context_spans=tuple(
            Span(
                document=record.source.document_id,
                version=record.source.source_version,
                section=p["section"],
                start=p["start"],
                end=p["end"],
                sha256=p["sha256"],
            )
            for p in context
            if p["end"] > p["start"]
        ),
    )
    if defect == "span":
        hit = hit.model_copy(update={"span": hit.span.model_copy(update={"sha256": HASH})})
    if defect == "context":
        hit = hit.model_copy(update={"context_spans": ()})
    case = {
        "id": "Q",
        "query": "SYNTHETIC fixture",
        "focus": "fever",
        "aspects": ["precautions"],
        "allowed_sources": [] if defect == "scope" else [record.source.document_id],
        "source_versions": {record.source.document_id: record.source.source_version},
    }
    parent = {
        "suite_payload_sha256": HASH,
        "review_generation": HASH,
        "phases": [
            {
                "evaluation_questions": [case],
                "top_k": 5,
                "collections": ["clinical_guidelines"],
                "context_characters": 32000,
            }
        ],
    }
    metrics = score(None, [hit], dataset_sha256=HASH, generation=HASH)
    metrics["not_scored"] = "nonclinical_functional_experiment"
    if defect == "metrics":
        metrics["semantic"] = {"fake_accuracy": 1}
    value = {
        "question": "Q",
        "method": "structured",
        "manifest_sha256": HASH,
        "purpose": "engineering_functional",
        "outcome": "candidate_evidence",
        "metrics": metrics,
        "hits": [hit.model_dump()],
        "work": {"retrieval_calls": 1, "reranker_pairs": 0},
        "attempts": [
            {"query_sha256": digest(case["query"].encode()), "outcome": "candidate_evidence"}
        ],
    }
    body = canonical(value).decode()
    rows = {"Q:structured": ("Q:structured", "complete", body, digest(body.encode()))}
    monkeypatch.setattr(continuation, "verify_origin", lambda *a: (parent, rows))
    monkeypatch.setattr(continuation, "Authority", access_type)
    monkeypatch.setattr(continuation, "validate_inputs", lambda *a: None)
    manifest = {"continuation": {"parent_sha256": HASH}}
    if defect:
        with pytest.raises(KnowledgeError):
            continuation.inherited_results(root, manifest)
    else:
        assert continuation.inherited_results(root, manifest) == rows


def test_runner_seeds_exact_old_rows_skips_replay_and_counts_only_new_requests(
    tmp_path, monkeypatch
):
    oldsha = "b" * 64
    question = {
        "id": "Q",
        "query": "Find blue marker",
        "focus": "marker",
        "kind": "engineering_search",
        "allowed_sources": ["synthetic:source"],
        "aspects": ["definition"],
        "indexed_units": 1,
    }
    phase = {
        "id": "synthetic",
        "purpose": "engineering_functional",
        "cpu_threads": 1,
        "methods": ["structured", "dense_exact", "lexical"],
        "evaluation_questions": [question],
        "candidate_depth": 100,
        "top_k": 5,
        "context_characters": 32000,
        "collections": ["clinical_guidelines"],
        "maximum_retrieval_calls": 1,
        "maximum_reranker_pairs": 0,
    }
    manifest = {
        "suite_file": "suite.json",
        "suite_payload_sha256": HASH,
        "review_generation": HASH,
        "continuation": {"parent_sha256": oldsha},
    }
    (tmp_path / "suite.json").write_text("{}")
    query = authorization.home(tmp_path) / ("queries-" + oldsha + "-synthetic") / "queries.sqlite3"
    query.parent.mkdir(parents=True)
    query.write_bytes(b"SYNTHETIC immutable query cache")
    inherited = {}
    for method in phase["methods"][:2]:
        body = canonical(
            {
                "question": "Q",
                "method": method,
                "manifest_sha256": oldsha,
                "purpose": "engineering_functional",
                "outcome": "candidate_evidence",
                "metrics": {"semantic": None},
                "hits": [Hit(evidence="A", span=span()).model_dump()],
                "work": {"retrieval_calls": 1, "reranker_pairs": 0},
            }
        ).decode()
        key = "Q:" + method
        inherited[key] = (key, "complete", body, digest(body.encode()))
    monkeypatch.setattr(continuation, "inherited_results", lambda *a: inherited)
    monkeypatch.setattr(execution, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(execution, "validate", lambda *a, **kw: manifest)
    monkeypatch.setattr(execution, "require_receipt", lambda *a: ({"deadline_epoch": 1e20}, phase))
    monkeypatch.setattr(execution, "verify_database", lambda *a: {})
    monkeypatch.setattr(execution, "load_queries", lambda *a, **kw: {})
    monkeypatch.setattr(execution, "evidence_hits", lambda *a: [Hit(evidence="A", span=span())])
    monkeypatch.setattr(
        execution,
        "EvaluationAccess",
        lambda *a, **kw: SimpleNamespace(
            embedding_space="synthetic", query_vector=None, read=None, generation=lambda: HASH
        ),
    )

    class Store:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass

    calls = []

    class Reader:
        def __init__(self, *a, **kw):
            pass

        def run(self, request):
            calls.append(request.path)
            return {"outcome": "candidate_evidence"}

    monkeypatch.setattr(execution, "Store", lambda *a: Store())
    monkeypatch.setattr(execution, "OfflineRetrieval", Reader)

    def scorer(*a):
        return SimpleNamespace(close=lambda: None)

    report = execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=scorer)
    assert calls == ["lexical"] and report["counts"]["retrieval_calls"] == 1
    assert report["counts"]["successful"] == 3 and report["inherited_results"] == 2
    ledger = authorization.home(tmp_path) / ("results-" + HASH + "-synthetic") / "results.sqlite3"
    with sqlite3.connect(ledger) as db:
        for key, row in inherited.items():
            assert db.execute("select * from results where id=?", (key,)).fetchone() == row
    execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=scorer)
    assert calls == ["lexical"]
    with sqlite3.connect(ledger) as db:
        db.execute("delete from results where id='Q:structured'")
    with pytest.raises(KnowledgeError, match="replay is forbidden"):
        execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=scorer)
    assert calls == ["lexical"] and query.read_bytes() == b"SYNTHETIC immutable query cache"
