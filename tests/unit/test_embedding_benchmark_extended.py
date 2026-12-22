"""Offline verification of extended benchmark boundaries and ranking."""

from collections import defaultdict
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge import benchmark as b1
from ezcare_core.knowledge import benchmark_completion as completion
from ezcare_core.knowledge import benchmark_eval as base
from ezcare_core.knowledge import benchmark_extended as extended
from ezcare_core.knowledge import benchmark_extended_eval as ev
from ezcare_core.knowledge import benchmark_targeted as targeted
from ezcare_core.knowledge import benchmark_term_review as term_review
from ezcare_core.knowledge.benchmark_chunks import make_chunks
from ezcare_core.knowledge.benchmark_corpus import Passage
from ezcare_core.knowledge.registry import KnowledgeError


def example(doc, text, *, section=1):
    return Passage(doc, "v1", section, text, "body", "", "", "guidelines", "restricted_sections")


def label(doc, start, end):
    return {
        "document_id": doc,
        "source_version": "v1",
        "section": 1,
        "start": start,
        "end": end,
        "grade": 2,
        "aspect": "warning",
    }


def test_full_section_pool_preserves_every_fixture_section_without_round_robin_cutoff():
    word = "A synthetic statement preserves 2.5 mg and requires 3 mmol/L in this made-up test. "
    eligible = [
        example("first", word * 22),
        example("first", word * 12, section=4),
        example("second", "A fictional distractor with no evidence for the question."),
    ]
    chunks, stats = make_chunks(eligible, strategy="parent_child", size=256, parent=800, overlap=10)
    assert stats["chunks"] == len(chunks) > 3
    assert {(c.document, c.section) for c in chunks} == {("first", 1), ("first", 4), ("second", 1)}
    assert b1.check_spans(chunks, eligible)["held_content_leakage"] == 0
    with pytest.raises(KnowledgeError, match="held or inconsistent"):
        b1.check_spans(chunks, [eligible[0], eligible[2]])


@pytest.mark.parametrize("status", ["absent_fixture", "excluded_fixture"])
def test_availability_keeps_absence_and_exclusion_distinct(status):
    passage = example("a", "A fictional warning in a synthetic document.")
    chunks, _ = make_chunks([passage], strategy="structure", size=256)
    support = ev._case("q", "test", "development", "warning", [label("a", 0, 10)])
    control = ev._case(
        "control", "test", "development", "insufficient_evidence", evidence_state=status
    )
    absent = ev._case("long", "test", "development", "warning", [label("a", 0, 400)])
    result = ev.availability(chunks, [support, control, absent])
    assert result["macro_attainable_recall"] == 0.5
    assert result["rows"]["control"]["state"] == status
    assert result["rows"]["long"]["state"] == "eligible_span_outside_chunk_boundaries"


def test_rrf_uses_ranks_deduplicates_and_has_stable_ties():
    left = [(4, 128), (9, 2), (4, 1)]
    right = [(1, 0.3), (9, 0.25)]
    result = ev.reciprocal_rank_fusion(left, right)
    assert [idx for idx, _ in result] == [9, 1, 4]
    assert result[0][1] == pytest.approx(2 / 62)
    assert len(ev.reciprocal_rank_fusion(left, right, k=1)) == 1


def test_reranking_only_reorders_bounded_supported_prefix():
    original = [(i, 10 - i) for i in range(8)]

    def score(ids):
        assert ids == [0, 1, 2, 3]
        return [1.0, None, 3.0, 2.0]

    ranked = ev.rerank_prefix(original, score, 4)
    assert [i for i, _ in ranked] == [2, 1, 3, 0, 4, 5, 6, 7]
    assert ranked[4:] == original[4:]


def test_reranking_rejects_unbounded_or_mismatched_results():
    with pytest.raises(ValueError, match="bounded"):
        ev.rerank_prefix([(1, 0.2)], lambda ids: pytest.fail("must not score"), 51)
    with pytest.raises(ValueError, match="every candidate"):
        ev.rerank_prefix([(1, 0.2)], lambda ids: [], 1)


def test_deep_reranking_can_move_evidence_from_rank_35_into_rank_10():
    original = [(i, 1 / (i + 1)) for i in range(55)]

    def score(indices):
        return [1.0 if i == 34 else 0.0 for i in indices]

    assert 34 not in {i for i, _ in ev.rerank_prefix(original, score, 20)[:10]}
    result = ev.rerank_prefix(original, score, 50)
    assert result[0] == (34, 1.0)
    assert result[50:] == original[50:]


def test_source_abbreviations_exclude_ambiguous_definitions():
    fixtures = [
        example("one", "Primary open angle glaucoma (POAG) is discussed."),
        example("two", "Novel trial signal (NTS) appeared."),
        example("three", "Novel treatment schedule (NTS) appeared."),
    ]
    ledger = targeted.abbreviations(fixtures)
    assert ledger["POAG"][0] == "primary open angle glaucoma"
    assert ledger["POAG"][1]["source_version"] == "v1"
    assert "NTS" not in ledger


def test_licensed_alias_probe_excludes_obsolete_and_ambiguous_names():
    names = term_review.active_names(
        [
            {
                "name": "First fixture concept",
                "orpha_code": "ORPHA:1",
                "synonyms": ["FC", "Overlap name"],
            },
            {
                "name": "Second fixture concept",
                "orpha_code": "ORPHA:2",
                "synonyms": ["Overlap name"],
            },
            {
                "name": "OBSOLETE: Third fixture concept",
                "orpha_code": "ORPHA:3",
                "synonyms": ["TC"],
            },
        ]
    )
    assert names["fc"] == ("ORPHA:1", "first fixture concept")
    assert "overlap name" not in names
    assert "tc" not in names


def test_source_first_test_rejects_original_judgment_families():
    independent = {
        "cases": [
            {
                "id": "fresh",
                "question": "A different source prompt",
                "category": "warning",
                "language": "en",
                "anchors": [
                    {
                        "document": "fresh",
                        "section": 1,
                        "start": 0,
                        "end": 10,
                        "aspect": "warning",
                        "rationale": "The fixture names the required aspect.",
                    }
                ],
            }
        ]
    }
    original = [ev._case("old", "Original prompt", "development", "warning", [label("old", 0, 10)])]
    passages = [example("fresh", "The anchor is in eligible text.")]
    with pytest.raises(KnowledgeError, match="prior judgments"):
        completion.independent_cases(independent, original, passages, {"old": "f", "fresh": "f"})
    result = completion.independent_cases(independent, original, passages, {})
    assert result[0]["judgments"][0]["source_version"] == "v1"


def test_length_order_is_reversible_and_stable():
    assert ev.order_for_inference([8, 2, 5, 2], 4, False) == [0, 1, 2, 3]
    assert ev.order_for_inference([8, 2, 5, 2], 4, True) == [1, 3, 2, 0]
    assert extended._padded_tokens([17, 33, 41], [0, 1, 2], 2, "reference") == 107
    assert extended._padded_tokens([17, 33, 41], [0, 1, 2], 2, "openvino_gpu") == 192


def test_multilingual_cases_share_exact_labels_and_reserve_families():
    passages = [
        example(
            f"doc:{i}",
            "Diabetes studies reported inconsistent results in India regarding children. "
            "Avoiding bias, a caution concerning diabetes contraindications was recorded in the study. "
            "Hypertension studies did not find identical outcomes for older adults.",
        )
        for i in range(40)
    ]
    families = {p.document: f"family:{i // 2}" for i, p in enumerate(passages)}
    cases = ev.queries(passages, 20261212, families)
    assert ev.queries(passages, 20261212, families) == cases
    families_by_split = defaultdict(set)
    translations = defaultdict(list)
    for c in cases:
        for span in c["judgments"] + c["hard_negatives"]:
            families_by_split[c["split"]].add(families[span["document_id"]])
        if c.get("translation_group"):
            translations[c["translation_group"]].append(c)
    assert translations
    assert families_by_split["development"].isdisjoint(families_by_split["held_out"])
    assert {q["text"] for q in cases if q["split"] == "development"}.isdisjoint(
        {q["text"] for q in cases if q["split"] == "held_out"}
    )
    for rows in translations.values():
        assert {row["language"] for row in rows} == {"en", "hi", "ta", "mixed"}
        assert all(row["judgments"] == rows[0]["judgments"] for row in rows)
    assert base.verify_queries(cases, passages)


def test_pipeline_keeps_b1_history_in_a_distinct_workspace():
    assert extended.FOLDER != b1.FOLDER
    assert extended.POLICY["approval_ceiling"] == "provisional_source_alignment_no_full_index"


def test_cache_identity_includes_profile_batch_and_bucket(monkeypatch):
    monkeypatch.setattr(
        extended,
        "DenseEncoder",
        lambda root, name, threads, execution: SimpleNamespace(
            identity=f"{name}:{threads}:{execution}"
        ),
    )

    def configuration(**extra):
        values = dict(model="bge_m3", threads=4, execution="reference", batch=8, bucket=False)
        values.update(extra)
        return extended._encoder(None, SimpleNamespace(**values)).identity

    assert (
        len(
            {
                configuration(),
                configuration(bucket=True),
                configuration(batch=16),
                configuration(threads=2),
                configuration(execution="ort_extended"),
            }
        )
        == 5
    )


def test_uncertainty_requires_identical_known_queries():
    def scores(values):
        return {
            "rows": [{"id": key, "metrics": {"ndcg@10": value}} for key, value in values.items()]
        }

    assert extended._interval(scores({"a": 1, "b": 0.5}), scores({"a": 0.5, "c": 1})) is None
    interval = extended._interval(scores({"a": 0.5, "b": 0.5}), scores({"a": 0.5, "b": 0.5}))
    assert interval["difference"] == interval["low_95"] == interval["high_95"] == 0
