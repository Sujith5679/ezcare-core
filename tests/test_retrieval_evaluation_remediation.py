"""Focused F01–F09 regressions. All evidence, labels and vectors here are synthetic."""

import json
import sqlite3
from types import SimpleNamespace

import pytest
from test_hybrid_retrieval import dependencies
from test_retrieval_evaluation import HASH, approved_fixture, labels, metric, span
from test_selective_knowledge import indexed_fixture
from test_structured_knowledge import fake_authority

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation import dataset, encoding, execution, preflight
from ezcare_core.knowledge.evaluation.authorization import home
from ezcare_core.knowledge.evaluation.comparisons import ABLATIONS, BASELINES, planned_queries
from ezcare_core.knowledge.evaluation.contracts import Assessment, Hit
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.retrieval.contracts import Config, Request
from ezcare_core.knowledge.selection import execution_resources
from ezcare_core.knowledge.selection.retrieval import OfflineRequest, OfflineRetrieval
from ezcare_core.knowledge.structured.store import Store


def test_each_child_keeps_its_associations_in_the_same_publication(tmp_path):
    service, _ = dependencies.__wrapped__(tmp_path)
    service.metadata = lambda row: ("https://example.test/", {"associations": [row["id"]]})
    result = service.run(
        Request("SYNTHETIC fixture", ("clinical_guidelines",)),
        Config(dense="exact", lexical="off", top_k=3),
    )
    assert [p.publication["associations"] for p in result.passages] == [["a"], ["b"], ["c"]]


def test_unit_cutoff_follows_deduplication_and_keeps_all_child_spans():
    a = Hit(evidence="A", span=span(start=0, end=5))
    b = Hit(evidence="B", span=span("synthetic:second"))
    selected = execution.select_units([a] * 25 + [b], 2)
    assert len(selected) == 26 and selected[-1] == b
    assert metric(labels(), selected)["semantic"]["recall@5"] == pytest.approx(2 / 3)


def test_delivered_context_has_the_same_coverage_basis_as_structured_pointer():
    child = Hit(evidence="A", span=span(start=0, end=2), context_spans=(span(),))
    full = Hit(evidence="A", span=span(), context_spans=(span(),))
    partial, complete = metric(labels(), [child])["semantic"], metric(labels(), [full])["semantic"]
    assert partial.pop("representation_span_recall") < complete.pop("representation_span_recall")
    assert partial == complete


def test_whole_context_skips_an_oversized_unit_without_discarding_later_units():
    large = Hit(evidence="A", span=span(), context_spans=(span(end=100),))
    small = Hit(evidence="B", span=span("synthetic:second"), context_spans=(span(end=10),))
    assert execution.select_units([large, small], 2, budget=10) == [small]


def test_vector_context_budget_has_a_typed_nonfailure_outcome(tmp_path):
    root, values, _, _, read, _ = indexed_fixture.__wrapped__(tmp_path)
    access = SimpleNamespace(
        verify_request=lambda q: {},
        scope_store=lambda s, q: s,
        embedding_space="synthetic",
        generation=lambda: HASH,
    )
    with Store(root) as store:
        result = OfflineRetrieval(
            root,
            store,
            authority=fake_authority(values),
            verify_inputs=lambda *_: None,
            embedding=lambda *_: [1.0],
            read=read,
            evaluation_access=access,
        ).run(
            OfflineRequest(
                topic="Fever",
                query="SYNTHETIC fixture",
                path="dense",
                aspects=("precautions",),
                context_characters=1,
            )
        )
    assert result["outcome"] == "context_limited"
    assert execution.retrieval_outcome(result) == "context_limited"


def adjudication():
    row = labels(origin="independent", reviewer="synthetic reviewer", receipt_sha256=HASH)
    assessment = Assessment(
        topic="direct",
        aspect="direct",
        stance="neutral",
        population="uncertain",
        jurisdiction="uncertain",
        negation="absent",
        uncertainty="present",
        context="sufficient",
    )
    item = row.items[0].model_copy(
        update={"assessment": assessment, "aspects_reviewed": True, "context_reviewed": True}
    )
    item = item.model_copy(
        update={
            "span": span().model_copy(update={"sha256": digest(b"0123456789")}),
            "required_context": (digest(b"0123456789"),),
        }
    )
    row = row.model_copy(update={"items": (item,)})
    return {
        "origin": "independent",
        "leakage_review": "independently_cleared",
        "reviewer": "synthetic reviewer",
        "receipt_sha256": HASH,
        "dataset_sha256": HASH,
        "generation": row.generation,
        "judgments": [row.model_dump(mode="json")],
    }


@pytest.mark.parametrize(
    "defect", ["valid", "duplicate", "assessment", "aspects", "context", "partition", "hash"]
)
def test_all_judgments_are_preflighted_before_retrieval(tmp_path, defect):
    data = adjudication()
    item = data["judgments"][0]["items"][0]
    if defect == "duplicate":
        data["judgments"] *= 2
    elif defect == "assessment":
        item["assessment"]["population"] = None
    elif defect in {"aspects", "context"}:
        item[defect + "_reviewed"] = False
    elif defect == "partition":
        item["span"]["document"] = "synthetic:frozen"
    elif defect == "hash":
        item["span"]["sha256"] = HASH
    manifest = {
        "suite_payload_sha256": HASH,
        "review_generation": data["generation"],
        "source_authority": {"a4": {}},
        "source_identities": [
            {"source": {"document_id": "synthetic:source"}, "quality_hash": HASH}
        ],
    }
    phase = {
        "evaluation_questions": [
            {
                "id": "Q",
                "allowed_sources": ["synthetic:source"],
                "source_versions": {"synthetic:source": "version-1"},
            }
        ]
    }

    class Authority:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def load(self, *_):
            return None, None, {1}, {1: "0123456789"}

    if defect == "valid":
        assert (
            dataset.preflight_judgments(
                tmp_path,
                manifest,
                phase,
                data,
                {"adjudication_sha256": digest(canonical(data))},
                authority=Authority,
            )["Q"].origin
            == "independent"
        )
        return
    with pytest.raises(KnowledgeError):
        dataset.preflight_judgments(
            tmp_path,
            manifest,
            phase,
            data,
            {"adjudication_sha256": digest(canonical(data))},
            authority=Authority,
        )


def checkpoint(tmp_path, monkeypatch):
    manifest, checksum, receipt, _ = approved_fixture(tmp_path)
    phase = manifest["phases"][0]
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
    folder = home(tmp_path) / ("queries-" + checksum + "-baseline20")
    folder.mkdir()
    path = folder / "queries.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute("create table meta(payload text)")
        db.execute("create table queries(id text primary key,state text,payload text)")
        db.execute("insert into meta values(?)", (canonical(receipt).decode(),))
        db.execute("insert into queries values('Q','complete',?)", (json.dumps(payload),))
    monkeypatch.setattr(encoding, "require_receipt", lambda *a, **kw: (receipt, phase))
    monkeypatch.setattr(encoding, "validate", lambda *a, **kw: manifest)
    return manifest, checksum, receipt, phase, path, payload


@pytest.mark.parametrize(
    "defect", ["vector_hash", "identity", "model", "nan", "runtime", "receipt", "extra"]
)
def test_completed_query_checkpoint_is_verified_before_reuse(tmp_path, monkeypatch, defect):
    manifest, checksum, receipt, phase, path, payload = checkpoint(tmp_path, monkeypatch)
    assert len(encoding.load_queries(tmp_path, manifest, checksum, phase)) == 1
    if defect == "vector_hash":
        payload["vector_sha256"] = HASH
    elif defect == "identity":
        payload["identity"] = HASH
    elif defect == "model":
        payload["model"] = "bge_m3"
    elif defect == "runtime":
        payload["runtime_sha256"] = HASH
    elif defect == "nan":
        payload["vector"][0] = float("nan")
    with sqlite3.connect(path) as db:
        if defect == "receipt":
            db.execute("update meta set payload='{}'")
        elif defect == "extra":
            db.execute("insert into queries values('foreign','complete','{}')")
        else:
            db.execute("update queries set payload=?", (json.dumps(payload),))
    with pytest.raises(KnowledgeError):
        encoding.load_queries(tmp_path, manifest, checksum, phase, receipt=receipt)
    if defect not in {"receipt", "extra"}:
        with pytest.raises(KnowledgeError):
            encoding.generate_queries(tmp_path, checksum, phase["id"])


def test_query_and_retrieval_cannot_reset_the_shared_deadline(tmp_path, monkeypatch):
    manifest, checksum, receipt, phase, _, _ = checkpoint(tmp_path, monkeypatch)
    with pytest.raises(KnowledgeError, match="same immutable run deadline"):
        encoding.load_queries(
            tmp_path, manifest, checksum, phase, receipt=receipt | {"deadline_epoch": 1101}
        )


@pytest.mark.parametrize("method", BASELINES + ABLATIONS)
def test_real_runner_orchestrates_every_method_with_common_unit_limits(method):
    calls = []
    case = {"query": "Find blue marker; also locate green folder.", "indexed_units": 2}
    hit = Hit(evidence="A", span=span())

    def search(query, selected):
        calls.append((query, selected))
        return {"outcome": "candidate_evidence"}, [hit] * 21

    result = execution.run_case(case, method, search, limit=5)
    assert result["outcome"] == "candidate_evidence"
    assert len({h.evidence for h in result["hits"]}) == 1
    assert [q for q, _ in calls] == planned_queries(case["query"], method)


def test_corrective_stops_when_enough_units_and_index_gap_performs_no_query():
    case = {"query": "Please find blue marker evidence", "indexed_units": 5}
    hits = [Hit(evidence=str(n), span=span()) for n in range(5)]
    calls = []

    def search(*args):
        calls.append(args)
        return {"outcome": "candidate_evidence"}, hits

    assert len(execution.run_case(case, "corrective", search)["attempts"]) == 1
    result = execution.run_case(
        case | {"indexed_units": 0},
        "dense_exact",
        lambda *_: pytest.fail("Queried an empty index scope"),
    )
    assert result["outcome"] == "index_scope_empty"


def test_unknown_failure_and_reranker_failure_never_become_absence_or_semantic_zeros():
    for result in (
        {"outcome": "new_unknown_failure"},
        {
            "outcome": "candidate_evidence",
            "results": {"diagnostics": [{"code": "reranking_timeout"}]},
        },
    ):
        outcome = execution.retrieval_outcome(result)
        assert outcome not in execution.SUCCESS
        assert metric(labels(), [], outcome=outcome)["semantic"] is None


def test_database_preflight_rejects_drift_before_reader_opens(tmp_path, monkeypatch):
    monkeypatch.setattr(preflight, "inspect_database", lambda root: {"changed": True})
    with pytest.raises(KnowledgeError, match="immutable index proof changed"):
        preflight.verify_database(tmp_path, {"database_proof": {"changed": False}})


@pytest.mark.parametrize("defect", ["deadline", "memory", "storage"])
def test_worker_checks_budgets_again_after_communicate(tmp_path, monkeypatch, defect):
    done = False

    class Process:
        returncode = 0

        def communicate(self, *args, **kwargs):
            nonlocal done
            done = True
            return b"{}", b""

        def poll(self):
            return 0

    job = SimpleNamespace(
        peak_memory=lambda: 101 if done and defect == "memory" else 1, close=lambda: None
    )
    monkeypatch.setattr(execution_resources.subprocess, "Popen", lambda *a, **kw: Process())
    monkeypatch.setattr(execution_resources, "MemoryJob", lambda *a: job)
    monkeypatch.setattr(execution_resources, "memory_bytes", lambda *a: 1)
    monkeypatch.setattr(
        execution_resources,
        "directory_bytes",
        lambda *a: 101 if done and defect == "storage" else 1,
    )
    monkeypatch.setattr(
        execution_resources.time, "time", lambda: 101 if done and defect == "deadline" else 1
    )
    with pytest.raises(KnowledgeError, match="completed outside"):
        execution_resources.run_worker(
            [], {}, deadline=100, memory_limit=100, storage_path=tmp_path, storage_limit=100
        )


def test_functional_phase_runs_all_methods_resumes_and_rejects_corrupt_results(
    tmp_path, monkeypatch
):
    question = {
        "id": "Q",
        "query": "Find blue marker; also locate green folder.",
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
        "methods": list(BASELINES + ABLATIONS),
        "evaluation_questions": [question],
        "candidate_depth": 100,
        "context_characters": 32000,
        "top_k": 5,
        "collections": ["clinical_guidelines", "biomedical_research", "medical_references"],
        "maximum_retrieval_calls": 20,
        "maximum_reranker_pairs": 20,
    }
    manifest = {"suite_file": "suite.json", "suite_payload_sha256": HASH, "review_generation": HASH}
    (tmp_path / "suite.json").write_text("{}")
    query_path = home(tmp_path) / ("queries-" + HASH + "-synthetic") / "queries.sqlite3"
    query_path.parent.mkdir(parents=True)
    query_path.write_bytes(b"SYNTHETIC CHECKPOINT, NO REAL VECTORS")
    monkeypatch.setattr(execution, "PROJECT_ROOT", tmp_path)
    validations, calls, pairs = [], [], []
    monkeypatch.setattr(
        execution, "validate", lambda *a, **kw: validations.append(True) or manifest
    )
    monkeypatch.setattr(execution, "require_receipt", lambda *a: ({"deadline_epoch": 1e20}, phase))
    monkeypatch.setattr(execution, "verify_database", lambda *a: {"synthetic": True})
    monkeypatch.setattr(execution, "load_queries", lambda *a, **kw: {})
    monkeypatch.setattr(execution, "Store", lambda *a: SimpleStore())
    monkeypatch.setattr(execution, "evidence_hits", lambda *a: [Hit(evidence="A", span=span())])
    monkeypatch.setattr(
        execution,
        "EvaluationAccess",
        lambda *a, **kw: SimpleNamespace(
            embedding_space="synthetic",
            method=kw["method"],
            query_vector=None,
            read=None,
            generation=lambda: HASH,
        ),
    )

    class SimpleStore:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

    class Reader:
        def __init__(self, *a, **kw):
            self.kw = kw

        def run(self, request):
            method = self.kw["evaluation_access"].method
            calls.append((method, request.query, self.kw["retrieval_config"]))
            if method == "minilm":
                self.kw["scorer"](request.query, ["SYNTHETIC blue marker"], 1)
            return {"outcome": "candidate_evidence"}

    class Scorer:
        def __init__(self, *_):
            pass

        def __call__(self, *args):
            pairs.append(args)
            return [1.0]

        def close(self):
            pass

    monkeypatch.setattr(execution, "OfflineRetrieval", Reader)
    report = execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=Scorer)
    assert report["status"] == "passed" and report["counts"]["successful"] == 9
    assert report["counts"]["retrieval_calls"] == len(calls) and len(pairs) == 1
    assert len(validations) == 2  # Full model/cohort closure at phase boundaries, not each variant.
    assert all(c.top_k == c.dense_depth == c.lexical_depth == 100 for _, _, c in calls)
    ledger = home(tmp_path) / ("results-" + HASH + "-synthetic") / "results.sqlite3"
    with sqlite3.connect(ledger) as db:
        rows = [json.loads(p) for (p,) in db.execute("select payload from results")]
    assert all(r["metrics"]["semantic"] is None for r in rows)
    prior = len(calls)
    assert (
        execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=Scorer)["status"]
        == "passed"
    )
    assert len(calls) == prior
    with sqlite3.connect(ledger) as db:
        db.execute("update results set payload='{}' where id='Q:dense_exact'")
    with pytest.raises(KnowledgeError, match="corrupt result"):
        execution.evaluate_phase(tmp_path, HASH, "synthetic", scorer_factory=Scorer)
