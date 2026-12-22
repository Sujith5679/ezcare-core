"""E4 deterministic metrics, approval boundaries and controlled synthetic comparisons."""

import json
import math
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation import authorization, encoding
from ezcare_core.knowledge.evaluation.adapter import EvaluationAccess
from ezcare_core.knowledge.evaluation.comparisons import (
    ABLATIONS,
    BASELINES,
    compare_fixture,
    planned_queries,
    weighted_hybrid,
)
from ezcare_core.knowledge.evaluation.contracts import (
    Assessment,
    Hit,
    Judgment,
    Judgments,
    Span,
    assessment_checks,
)
from ezcare_core.knowledge.evaluation.dataset import (
    publication_pairs,
    query_scope,
    validate_partition,
)
from ezcare_core.knowledge.evaluation.history import E31
from ezcare_core.knowledge.evaluation.metrics import score, span_coverage, union_length
from ezcare_core.knowledge.evaluation.profiling import Profile
from ezcare_core.knowledge.registry import PROJECT_ROOT, KnowledgeError

HASH = "a" * 64
GENERATION = "b" * 64


def span(document="synthetic:source", start=0, end=10, **kwargs):
    return Span(
        document=document,
        version="version-1",
        section=1,
        start=start,
        end=end,
        sha256=HASH,
        **kwargs,
    )


def labels(**updates):
    rows = (
        Judgment(
            evidence="A",
            span=span(),
            grade=3,
            hard_negative=False,
            aspects=("warning_signs", "population"),
            required_context=(HASH,),
        ),
        Judgment(
            evidence="B",
            span=span("synthetic:second"),
            grade=2,
            hard_negative=False,
            aspects=("precautions",),
        ),
        Judgment(evidence="C", span=span("synthetic:third"), grade=1, hard_negative=False),
        Judgment(evidence="D", span=span("synthetic:negative"), grade=0, hard_negative=True),
    )
    return Judgments(
        question="Q",
        dataset_sha256=HASH,
        generation=GENERATION,
        origin="synthetic",
        exhaustive_pool_reviewed=True,
        missing_evidence="present",
        items=rows,
    ).model_copy(update=updates)


def metric(value, hits, **kwargs):
    return score(value, hits, dataset_sha256=HASH, generation=GENERATION, synthetic=True, **kwargs)


def test_hand_calculated_rank_metrics_and_denominators():
    result = metric(
        labels(),
        [Hit(evidence="D", span=span("synthetic:negative")), Hit(evidence="A", span=span())],
    )
    values = result["semantic"]
    for k in (5, 10, 20):
        assert values[f"recall@{k}"] == pytest.approx(1 / 3)
    assert values["precision@5"] == 0.2 and values["precision@10"] == 0.1
    assert values["mrr"] == 0.5
    assert values["ndcg@10"] == pytest.approx((7 / math.log2(3)) / (7 + 3 / math.log2(3) + 0.5))
    assert values["hard_negative_retrieval_rate@10"] == 0.5
    assert values["warning_sign_recall"] == 1
    assert values["precaution_recall"] == 0
    assert values["population_qualification_coverage"] == 1
    assert values["context_completeness"] == 0
    assert result["denominators"]["relevant_evidence_units"] == 3
    assert result["structural"]["clinical_validity"] is None


def test_duplicate_overlapping_chunks_do_not_inflate_rank_or_span_recall():
    hits = [
        Hit(evidence="A", span=span(start=0, end=5)),
        Hit(evidence="A", span=span(start=4, end=8), context_hashes=(HASH,)),
    ]
    result = metric(labels(), hits)
    assert result["structural"]["unique_evidence_units"] == 1
    assert result["semantic"]["recall@5"] == pytest.approx(1 / 3)
    assert result["semantic"]["evidence_span_recall"] == pytest.approx(0.8 / 3)
    assert result["semantic"]["warning_sign_recall"] == 0.8
    assert result["semantic"]["context_completeness"] == 1


def test_context_from_a_different_evidence_unit_cannot_complete_warning_context():
    result = metric(
        labels(),
        [
            Hit(evidence="A", span=span()),
            Hit(evidence="B", span=span("synthetic:second"), context_hashes=(HASH,)),
        ],
    )
    assert result["semantic"]["context_completeness"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        None,
        {"origin": "pending"},
        {"origin": "agent_proposal"},
        {"exhaustive_pool_reviewed": False},
        {"missing_evidence": "unresolved"},
        {"origin": "independent", "reviewer": None},
    ],
)
def test_null_proposed_or_incomplete_labels_never_produce_semantic_metrics(changes):
    value = None if changes is None else labels(**changes)
    result = metric(value, [])
    assert result["semantic"] is None and result["not_scored"]
    assert result["structural"]["clinical_validity"] is None


@pytest.mark.parametrize("field", ["grade", "hard_negative"])
def test_unadjudicated_item_fields_block_metrics(field):
    value = labels(items=(labels().items[0].model_copy(update={field: None}),))
    assert metric(value, [Hit(evidence="A", span=span())])["semantic"] is None


def test_unknown_hit_is_not_automatically_a_negative():
    result = metric(labels(), [Hit(evidence="unknown", span=span())])
    assert result["semantic"] is None and result["not_scored"] == "unjudged_hit"


@pytest.mark.parametrize("change", [{"dataset_sha256": "c" * 64}, {"generation": "d" * 64}])
def test_stale_judgment_generation_or_dataset_fails(change):
    with pytest.raises(KnowledgeError):
        metric(labels(**change), [])


def test_synthetic_judgments_cannot_score_medical_documents():
    result = metric(labels(), [Hit(evidence="A", span=span("pubmed_central:example"))])
    assert result["semantic"] is None


@pytest.mark.parametrize(
    "outcome,expected",
    [
        ("missing_evidence", 1),
        ("deadline", 0),
        ("authority_or_source_unavailable", 0),
        ("partition_source_unavailable", 0),
    ],
)
def test_absence_requires_independent_review_and_explicit_correct_outcome(outcome, expected):
    value = labels(missing_evidence="absent", items=())
    scored = metric(value, [], outcome=outcome)
    if outcome != "missing_evidence":
        assert scored["semantic"] is None and scored["not_scored"] == "structural_failure"
        return
    result = scored["semantic"]
    assert result["correct_missing_evidence"] == expected
    assert result["recall@5"] is None and result["ndcg@10"] is None
    assert result["warning_sign_recall"] is None


@pytest.mark.parametrize(
    "change",
    [{"document": "synthetic:other"}, {"version": "v2"}, {"section": 2}, {"start": 11, "end": 12}],
)
def test_hit_must_match_judged_identity_and_overlap(change):
    hit_span = span().model_copy(update=change)
    with pytest.raises(KnowledgeError):
        metric(labels(), [Hit(evidence="A", span=hit_span)])


def test_interval_union_and_version_isolation():
    assert union_length([(0, 4), (2, 6), (8, 10)]) == 8
    assert (
        span_coverage(
            span(), [Hit(evidence="A", span=span().model_copy(update={"version": "wrong"}))]
        )
        == 0
    )


def suite():
    return {
        "source_partition": {"dev": "development", "hold": "frozen"},
        "source_families": {"dev": "devfamily", "hold": "holdfamily"},
        "questions": [
            {
                "id": "dev:Q",
                "focus": "topic",
                "partition": "development",
                "query": "Find evidence about topic",
                "kind": "information",
                "judgments": None,
                "allowed_sources": ["dev"],
                "source_versions": {"dev": "1"},
            },
            {
                "id": "hold:Q",
                "focus": "topic",
                "partition": "frozen",
                "query": "Locate topic evidence",
                "kind": "information",
                "judgments": None,
                "allowed_sources": ["hold"],
                "source_versions": {"hold": "2"},
            },
        ],
    }


@pytest.mark.parametrize(
    "mutation", ["family", "source", "version", "question_id", "empty_version"]
)
def test_partition_family_query_and_version_isolation(mutation):
    value = suite()
    if mutation == "family":
        value["source_families"]["hold"] = "devfamily"
    elif mutation == "source":
        value["questions"][0]["allowed_sources"].append("hold")
    elif mutation == "version":
        value["questions"][0]["source_versions"] = {}
    elif mutation == "question_id":
        value["questions"][1]["id"] = "dev:Q"
    else:
        value["questions"][0]["source_versions"]["dev"] = ""
    with pytest.raises(KnowledgeError):
        validate_partition(value)


def test_frozen_query_cannot_be_used_in_development():
    with pytest.raises(KnowledgeError):
        query_scope(suite(), "hold:Q", "development")


def test_exact_source_versions_and_missing_source_cells_are_preserved():
    value = suite()
    value["questions"][1].update(allowed_sources=[], source_versions={})
    assert validate_partition(value)
    assert query_scope(value, "hold:Q", "frozen")["allowed_sources"] == []


def source(identity, title, **kwargs):
    return {
        "id": identity,
        "title": title,
        "content_hash": identity,
        "source_url": "https://example.test/" + identity,
        "section_hashes": [],
        "version": "1",
        "identifiers": {},
        **kwargs,
    }


def test_related_publications_produce_review_flags_without_repartitioning():
    rows = [
        source("a", "Shared volume", identifiers={"doi": "10.1/example"}),
        source("b", "Different words", identifiers={"doi": "https://doi.org/10.1/example"}),
    ]
    partitions = {"a": "development", "b": "frozen"}
    pairs = publication_pairs(rows, partitions)
    assert pairs and pairs[0]["cross_partition"]
    assert "same_identifier:doi" in pairs[0]["signals"]
    assert pairs[0]["independent_decision"] is None
    assert partitions == {"a": "development", "b": "frozen"}


def test_pending_assessment_does_not_assign_relevance_or_approval():
    result = assessment_checks({})
    assert len(result["unfilled_fields"]) == 8 and not result["approval_created"]
    assert all(v is None for v in Assessment().model_dump().values())


@pytest.mark.parametrize(
    "field,value,hold",
    [
        ("topic", "incidental", "topic_requires_review"),
        ("aspect", "unrelated", "aspect_requires_review"),
        ("population", "mismatch", "population_qualification_required"),
        ("jurisdiction", "foreign_qualified", "jurisdiction_qualification_required"),
        ("context", "external_dependency", "context_insufficient"),
    ],
)
def test_assessment_holds_are_deterministic_and_do_not_promote_decisions(field, value, hold):
    result = assessment_checks({field: value})
    assert hold in result["review_holds"] and not result["approval_created"]


def approved_fixture(tmp_path, *, operation="query_embeddings"):
    manifest = {
        "contract": authorization.CONTRACT,
        "phases": [
            {
                "id": "baseline20",
                "model": "bge_small",
                "operations": ["query_embeddings", "evaluate"],
                "maximum_seconds": {"query_embeddings": 100, "evaluate": 200},
                "query_inputs": [
                    {"id": "Q", "query": "SYNTHETIC FIXTURE: Where is the blue marker?"}
                ],
                "batch_size": 16,
                "cpu_threads": 4,
                "maximum_query_tokens": 100,
            }
        ],
        "runtime": {"tree": "fixed"},
        "models": {"bge_small": {"profile": {"dimension": 384, "query_limit": 512}}},
    }
    checksum = digest(canonical(manifest))
    receipt = {
        "contract": "ezcare.e4-owner-approval.1",
        "manifest_sha256": checksum,
        "phase": "baseline20",
        "operation": operation,
        "owner_confirmed": True,
        "actor": "local_owner",
        "started_at_epoch": 1000,
        "deadline_epoch": 1100,
    }
    path = authorization.home(tmp_path) / (
        "approval-" + checksum + "-baseline20-" + operation + ".json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical(receipt))
    return manifest, checksum, receipt, path


@pytest.mark.parametrize(
    "change",
    [
        {"contract": "ezcare.e31"},
        {"manifest_sha256": E31},
        {"phase": "frozen160"},
        {"operation": "evaluate"},
        {"owner_confirmed": False},
        {"actor": "agent"},
        {"deadline_epoch": 1200},
        {"deadline_epoch": float("nan")},
        {"deadline_epoch": True},
        {"started_at_epoch": 1060},
    ],
)
def test_e31_foreign_expired_expanded_or_invalid_e4_approvals_fail(tmp_path, change):
    manifest, checksum, receipt, path = approved_fixture(tmp_path)
    receipt.update(change)
    path.write_text(json.dumps(receipt))
    with pytest.raises(KnowledgeError):
        authorization.require_receipt(
            tmp_path, manifest, checksum, "baseline20", "query_embeddings", now=1050
        )


@pytest.mark.parametrize("now", [999, 1100, 1200])
def test_e4_deadline_never_extends_from_e31_or_an_expired_receipt(tmp_path, now):
    manifest, checksum, _, _ = approved_fixture(tmp_path)
    with pytest.raises(KnowledgeError):
        authorization.require_receipt(
            tmp_path, manifest, checksum, "baseline20", "query_embeddings", now=now
        )


def test_each_operation_requires_separate_explicit_authorization(tmp_path):
    manifest, checksum, _, _ = approved_fixture(tmp_path)
    authorization.require_receipt(
        tmp_path, manifest, checksum, "baseline20", "query_embeddings", now=1050
    )
    with pytest.raises(KnowledgeError):
        authorization.require_receipt(
            tmp_path, manifest, checksum, "baseline20", "evaluate", now=1050
        )


@pytest.mark.parametrize(
    "data",
    [
        None,
        {},
        {"origin": "agent_proposal"},
        {"origin": "independent", "reviewer": "reviewer", "receipt_sha256": HASH},
    ],
)
def test_medical_execution_needs_independent_leakage_review(data):
    with pytest.raises(KnowledgeError):
        authorization.medical_evaluation_gate(data)


def test_query_encoder_denies_before_opening_model_without_e4_receipt(tmp_path):
    manifest, checksum, _, path = approved_fixture(tmp_path)
    path.unlink()
    with pytest.raises(KnowledgeError):
        encoding.encode_batch(
            tmp_path,
            manifest,
            checksum,
            "baseline20",
            manifest["phases"][0]["query_inputs"],
            encoder_factory=lambda *a, **kw: pytest.fail("Opened unauthorized model"),
        )


@pytest.mark.parametrize(
    "model,dimension", [("bge_small", 384), ("bge_m3", 1024), ("qwen3_embedding", 1024)]
)
def test_genuine_query_role_never_reuses_passage_vectors(tmp_path, monkeypatch, model, dimension):
    manifest, checksum, _, _ = approved_fixture(tmp_path)
    manifest["phases"][0]["model"] = model
    manifest["models"][model] = {"profile": {"dimension": dimension, "query_limit": 512}}
    calls = []

    class Encoder:
        def __init__(self, *args, **kwargs):
            calls.append(("open", args[1], kwargs["execution"]))

        def lengths(self, pairs, role):
            calls.append(("lengths", role, pairs))
            return [12]

        def encode(self, pairs, role):
            calls.append(("encode", role, pairs))
            return SimpleNamespace(tolist=lambda: [[1.0] + [0.0] * (dimension - 1)])

        def release(self):
            calls.append(("release",))

    monkeypatch.setattr(
        encoding,
        "require_receipt",
        lambda *a, **kw: ({"deadline_epoch": float("inf")}, manifest["phases"][0]),
    )
    verified = []
    monkeypatch.setattr(encoding, "claim_inputs", lambda *a: None)
    result = encoding.encode_batch(
        tmp_path,
        manifest,
        checksum,
        "baseline20",
        manifest["phases"][0]["query_inputs"],
        encoder_factory=Encoder,
        verify=lambda *a, **kw: verified.append(True),
    )
    assert result["kind"] == "natural_query" and len(result["vectors"][0]) == dimension
    assert len(verified) == 2
    assert [r[1] for r in calls if r[0] in {"lengths", "encode"}] == ["query", "query"]


@pytest.mark.parametrize(
    "dimension,values",
    [(384, [0.0] * 384), (384, [1.0]), (384, [float("nan")] * 384), (384, [True] * 384)],
)
def test_query_vector_numerical_and_dimension_checks(dimension, values):
    with pytest.raises(KnowledgeError):
        encoding.checked(values, dimension)


@pytest.mark.parametrize("method", BASELINES + ABLATIONS)
def test_all_synthetic_comparisons_use_equivalent_candidate_scope_and_limits(method):
    calls = []

    def read(path, query, vector, scope, depth):
        calls.append((path, query, scope, depth))
        return [
            {
                "id": "A",
                "body": "SYNTHETIC FIXTURE: blue marker",
                "score": 0.9,
                "doc": "synthetic:source",
            }
        ]

    result = compare_fixture(
        method,
        "Find blue marker; also locate green folder.",
        read,
        encode=lambda query, role: [1.0, 0.0],
        scope={"synthetic:source"},
        scorer=lambda q, bodies, seconds: [1.0] * len(bodies),
        correction_needed=True,
    )
    assert result["ids"] == ["A"]
    assert calls and all(call[2:] == (("synthetic:source",), 20) for call in calls)


def test_synthetic_comparisons_reject_out_of_scope_candidates_before_fusion():
    with pytest.raises(KnowledgeError):
        compare_fixture(
            "dense_exact",
            "blue marker",
            lambda *a: [{"doc": "synthetic:frozen"}],
            encode=lambda *a: [1.0],
            scope={"synthetic:dev"},
        )


def test_medical_documents_cannot_use_fixture_comparison_bypass():
    with pytest.raises(KnowledgeError):
        compare_fixture(
            "lexical",
            "evidence",
            lambda *a: pytest.fail("Medical fixture bypass"),
            encode=lambda *a: None,
            scope={"pubmed_central:example"},
        )


def test_corrective_retrieval_is_selective_and_decomposition_preserves_qualifiers():
    def read(*args):
        return [{"id": "A", "body": "marker", "score": 1, "doc": "synthetic:source"}]

    result = compare_fixture(
        "corrective",
        "Please find blue marker evidence",
        read,
        encode=lambda *a: [1],
        scope={"synthetic:source"},
        correction_needed=False,
    )
    assert len(result["calls"]) == 2  # One wording, dense plus lexical hybrid reads.
    assert (
        len(planned_queries("Find evidence in children; also locate green folder", "decomposition"))
        == 1
    )


def test_weighted_score_fusion_differs_from_rrf_and_preserves_nonfinite_denial():
    paths = {
        "exact": [{"id": "A", "body": "A", "score": 0.9}, {"id": "B", "body": "B", "score": 0.89}],
        "lexical": [{"id": "B", "body": "B", "score": 10}, {"id": "A", "body": "A", "score": 0}],
    }
    ranking = weighted_hybrid(paths, weights={"exact": 0.75, "lexical": 0.25})
    assert [row.id for row in ranking] == ["A", "B"]
    paths["exact"][0]["score"] = float("nan")
    with pytest.raises(KnowledgeError):
        weighted_hybrid(paths)


def test_profiling_exclusive_time_does_not_double_count_nested_integrity_costs():
    clock = iter([0, 1, 3, 5])
    profile = Profile(lambda: next(clock))
    with profile.span("manifest_validation"):
        with profile.span("runtime_integrity"):
            pass
    values = profile.report()
    assert values["manifest_validation"]["inclusive_ms"] == 5000
    assert values["manifest_validation"]["exclusive_ms"] == 3000
    assert values["runtime_integrity"]["exclusive_ms"] == 2000


def test_failed_profiling_span_records_failure_without_hiding_error():
    profile = Profile()
    with pytest.raises(KnowledgeError), profile.span("final_validation"):
        raise KnowledgeError("Synthetic stale authority")
    assert profile.report()["final_validation"]["failures"] == 1


def test_index_reader_denies_write_actions_without_calling_database(tmp_path, monkeypatch):
    access = EvaluationAccess(
        tmp_path, HASH, "baseline20", "Q", suite(), {}, method="dense_exact", profile=Profile()
    )
    monkeypatch.setattr(
        "ezcare_core.knowledge.evaluation.adapter.execution_db.sql",
        lambda *a, **kw: pytest.fail("Write attempted"),
    )
    for action in ("stage", "control", "activate", "rollback", "ann"):
        with pytest.raises(KnowledgeError):
            access.read({"action": action})


def test_prepared_suite_and_historical_reference_are_metadata_only_and_unadjudicated():
    value = json.loads((PROJECT_ROOT / "data/evaluation/selection/e3-suite.json").read_bytes())
    assert validate_partition(value)
    assert len(value["questions"]) == 320
    assert all(q["judgments"] is None for q in value["questions"])
    reference = json.loads((PROJECT_ROOT / "data/evaluation/e4/e31-reference.json").read_bytes())
    assert reference["executable_sha256"] == E31 and len(reference["files"]) == 156
    assert reference["execution_authority"] is False
