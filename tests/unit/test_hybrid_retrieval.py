from dataclasses import replace
from unittest.mock import Mock

import pytest

from ezcare_core.knowledge.benchmark_extended import _scoreable_pairs
from ezcare_core.knowledge.documents import digest
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.retrieval import Config, Request, RetrievalService
from ezcare_core.knowledge.retrieval.query import expansion, preprocess
from ezcare_core.knowledge.retrieval.ranking import fuse, rerank
from ezcare_core.knowledge.retrieval.reranker import MiniLM
from ezcare_core.knowledge.retrieval.service import assemble


@pytest.mark.parametrize(
    "text, normalized, codes",
    [
        ("  Does  not improve\t at ≥5 μg/mL  ", "Does not improve at ≥5 μg/mL", ()),
        ("    x₂  e\u0301 ≤ 0.05\n after 3 days  ", "x₂ é ≤ 0.05 after 3 days", ()),
        ("orpha:58, MeSH:D012345", "orpha:58, MeSH:D012345", ("ORPHA:58", "D012345")),
        ("இது வேலை செய்யவில்லையா?", "இது வேலை செய்யவில்லையா?", ()),
    ],
)
def test_query_preserves_medically_meaningful_forms(text, normalized, codes):
    query = preprocess(text)
    assert (query.original, query.normalized, query.identifiers) == (text, normalized, codes)
    assert len(query.lookups) <= 24


@pytest.mark.parametrize("text", ["", "\x00pain", "👀", "x" * 401])
def test_invalid_queries_are_rejected(text):
    with pytest.raises(KnowledgeError):
        preprocess(text)


def test_expansion_requires_an_unambiguous_eligible_source_association():
    result = expansion(
        {
            "matches": [
                {
                    "term": "PAH",
                    "term_matches": 2,
                    "associated": True,
                    "code": "ORPHA:1",
                    "label": "A",
                },
                {
                    "term": "PAH",
                    "term_matches": 2,
                    "associated": False,
                    "code": "ORPHA:2",
                    "label": "B",
                },
                {
                    "term": "example",
                    "term_matches": 1,
                    "associated": False,
                    "code": "D123456",
                    "label": "C",
                },
                {
                    "term": "example two",
                    "term_matches": 1,
                    "associated": True,
                    "code": "D765432",
                    "label": "D",
                },
            ]
        },
        enabled=True,
    )
    assert result == ({"D765432": {"matched": "example two", "label": "D"}}, ["PAH"])


def _candidate(key, score=0.4):
    return {"id": key, "body": key, "score": score}


def _row(key, body=None, parent="shared"):
    body = body or key
    prefix = "Warning, "
    return {
        "id": key,
        "doc": "synthetic:case",
        "source": "sandbox",
        "version": "v2",
        "version_id": "doc-v2",
        "section_id": "section",
        "ordinal": 2,
        "title": "Fixture",
        "heading": "Synthetic",
        "body": body,
        "sha": digest(body.encode()),
        "license": "cc0_1_0",
        "clinical_review": "pending",
        "start_at": len(prefix),
        "end_at": len(prefix) + len(body),
        "pstart": 0,
        "pend": len(prefix) + len(body),
        "parent_text": prefix + body,
        "parent": parent,
        "parent_tokens": 17,
        "specialty": "fixture",
        "evidence": "guideline",
        "jurisdiction": "IN",
        "collections": ["clinical_guidelines", "indian_healthcare"],
    }


def test_rrf_weighting_stable_order_and_duplicate_votes():
    hits = fuse(
        {
            "exact": [_candidate("b", 0.97), _candidate("b", 100), _candidate("a")],
            "lexical": [_candidate("a", 500), _candidate("b")],
        },
        rank_constant=20,
        weights={"lexical": 2},
    )
    assert [row.id for row in hits] == ["a", "b"]
    assert hits[0].fusion_score == pytest.approx(1 / 22 + 2 / 21)
    assert [(vote.path, vote.rank) for vote in hits[1].contributions] == [
        ("exact", 1),
        ("lexical", 2),
    ]


def test_reranking_leaves_unscored_pairs_and_the_tail_in_place():
    rank = fuse({"exact": [_candidate(key) for key in "abcd"]})
    reordered = rerank(rank, "query", lambda *_: [0.1, None, 0.8], 3, 1)
    assert [entry.id for entry in reordered] == ["c", "b", "a", "d"]


def test_complete_query_passage_tokenization_precedes_pair_selection():
    def tokenize(queries, passages, **opts):
        assert queries == ["why not"] * 3
        assert opts == {"truncation": False, "verbose": False}
        return {"input_ids": [[0] * int(passage) for passage in passages]}

    assert _scoreable_pairs(tokenize, "why not", ["512", "513", "21"]) == [0, 2]


def test_parent_deduplication_and_budget_never_cut_spans():
    rank = fuse({"lexical": [_candidate(key) for key in "abc"]})
    rows = [_row("a", parent="one"), _row("b", parent="one"), _row("c", parent="two")]
    evidence, parents, omitted = assemble(rows, rank, 17, lambda _: ("https://example.test/", {}))
    assert [entry.child_id for entry in evidence] == list("abc")
    assert [parent.id for parent in parents] == ["one"]
    assert parents[0].text == "Warning, a"
    assert omitted == {"two": True}


def test_parent_integrity_detects_stale_or_incompatible_context():
    rank = fuse({"lexical": [_candidate("a")]})
    with pytest.raises(KnowledgeError, match="no longer eligible"):
        assemble([], rank, 50, lambda _: (None, {}))
    with pytest.raises(KnowledgeError, match="integrity"):
        assemble([_row("a") | {"parent_text": "invalid"}], rank, 50, lambda _: (None, {}))


@pytest.fixture
def dependencies(tmp_path):
    calls = []

    def db(request):
        calls.append(request.copy())
        action = request["action"]
        results = {
            "state": {
                "collections": [
                    {"id": "clinical_guidelines", "documents": 2},
                    {"id": "patient_education", "documents": 0},
                    {"id": "indian_healthcare", "documents": 1},
                ],
                "denied_count": 0,
                "eligible_sections_without_children": 0,
            },
            "terms": {"matches": [], "relationships": []},
            "ann": [_candidate("a")],
            "exact": [_candidate("a"), _candidate("b"), _candidate("c")],
            "lexical": [_candidate("b"), _candidate("a")],
            "assert": True,
        }
        outcome = (
            [_row(key, parent=key) for key in request["ids"]]
            if action == "context"
            else results[action]
        )
        return {"manifest": "m", "snapshot": "s", "result": outcome}

    service = RetrievalService(
        tmp_path,
        embedding=lambda *_: [0.1],
        db_read=db,
        authority=lambda: "stamp",
        metadata=lambda _: ("https://example.test/doc", {"audience": "research"}),
    )
    return service, calls


def test_hybrid_dispatch_exact_fallback_retains_all_filters(dependencies):
    service, calls = dependencies
    filters = {"jurisdiction": "IN", "specialty": "fixture", "version": "v2"}
    request = Request(
        "fixture", ("clinical_guidelines", "indian_healthcare"), filters, explain=True
    )
    result = service.run(request, Config(top_k=2, concurrent=True))
    assert [p.child_id for p in result.passages] == ["a", "b"]
    assert result.candidate_counts == {"ann": 1, "exact_fallback": 3, "lexical": 2, "fused": 3}
    for call in calls:
        assert call["collections"] == request.collections
        assert {key: call[key] for key in filters} == filters
    assert result.explanation[-1]["exclusion"] == "outside_top_k"
    assert result.sufficiency == "unassessed"


def test_unavailable_collection_cannot_fall_back_to_unscoped_evidence(dependencies):
    service, calls = dependencies
    result = service.run(Request("Explain simply the fixture"))
    assert result.requested_collections == ("patient_education",)
    assert result.sufficiency == "insufficient_evidence"
    assert not result.passages
    assert {item["action"] for item in calls} == {"state", "terms", "assert"}


def test_low_budget_and_sparse_evidence_are_explicit(dependencies):
    service, _ = dependencies
    result = service.run(Request("cue"), Config(parent_budget=1, dense="off"))
    assert result.sufficiency == "insufficient_evidence"
    assert not result.parents
    assert {"context_budget_exhaustion", "insufficient_candidates"} <= {
        d.code for d in result.diagnostics
    }


def test_reranker_timeout_retains_fused_order(dependencies):
    service, _ = dependencies

    def time_out(*_):
        raise TimeoutError

    service.scorer = time_out
    base = Config(top_k=3)
    original = service.run(Request("fixture"), base)
    fallback = service.run(Request("fixture"), replace(base, rerank_depth=20))
    assert fallback.passages == original.passages
    assert "reranking_timeout" in {d.code for d in fallback.diagnostics}


def test_stale_external_authority_discards_all_evidence(dependencies):
    service, calls = dependencies
    receipts = iter(["current", "changed"])
    service.authority = lambda: next(receipts)
    with pytest.raises(KnowledgeError, match="eligibility changed"):
        service.run(Request("fixture"))
    assert calls[-1]["action"] == "context"


def test_worker_deadline_remains_a_typed_timeout(tmp_path):
    score = MiniLM(tmp_path)
    score.process = Mock()
    score.pipe = Mock()
    score.pipe.poll.return_value = False
    score.queue = Mock()
    score.close = Mock()
    with pytest.raises(TimeoutError):
        score("fixture", ["evidence"], 0.05)
    score.queue.put_nowait.assert_called_once_with(("fixture", ["evidence"]))
    score.close.assert_called_once()


def test_database_snapshot_change_discards_all_evidence(dependencies):
    service, _ = dependencies
    original = service.read

    def changed(payload):
        if payload["action"] == "assert":
            raise KnowledgeError("snapshot changed")
        return original(payload)

    service.read = changed
    with pytest.raises(KnowledgeError, match="snapshot changed"):
        service.run(Request("fixture"))
