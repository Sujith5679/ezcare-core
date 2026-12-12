"""B1 offline fixtures for eligibility, boundaries and model-independent evidence."""

import math
import struct
import time
from collections import Counter
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge import benchmark, benchmark_corpus
from ezcare_core.knowledge.benchmark_artifacts import ApprovedRedirects, pins
from ezcare_core.knowledge.benchmark_chunks import _span_counter, make_chunks, proxy_tokens
from ezcare_core.knowledge.benchmark_corpus import Passage, allowed_sections
from ezcare_core.knowledge.benchmark_dense import PROFILES, QWEN_DIMS, DenseEncoder, vectorize
from ezcare_core.knowledge.benchmark_eval import BM25, metrics, query_set, verify_queries
from ezcare_core.knowledge.registry import KnowledgeError


def result(state="restricted_sections"):
    return {
        "eligibility": state,
        "eligibility_reasons": ["restricted_sections"] if state == "restricted_sections" else [],
        "evidence": {
            "clinical_review": "pending",
            "license": "cc_by_4_0",
            "correction_status": "unknown",
            "retraction_status": "not_flagged_by_access_service",
            "expression_of_concern_status": "unknown",
        },
        "findings": dict.fromkeys(
            (
                "dated_over_decade",
                "future_publication_year",
                "correction_notice",
                "empty_text",
                "encoding_sections",
                "whole_document_privacy_marker",
            ),
            False,
        ),
        "normalized_structure": [
            {"section": 1, "parent": None},
            {"section": 2, "parent": None},
            {"section": 3, "parent": 2},
            {"section": 4, "parent": None},
        ],
        "section_holds": [{"section": 2, "reasons": ["visual_fidelity_review"]}]
        if state == "restricted_sections"
        else [],
        "source_analysis": {"visual_sections": [2] if state == "restricted_sections" else []},
    }


def passage(text, doc="fictional:1", section=1, title="", scope="restricted_sections"):
    return Passage(doc, "version-1", section, text, "body", "", title, "guidelines", scope)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r["eligibility_reasons"].append("requires_source_currency_review"),
        lambda r: r.pop("eligibility_reasons"),
        lambda r: r["evidence"].update(license="cc_by_nc_sa_3_0_igo"),
        lambda r: r["evidence"].update(retraction_status="notice_present"),
        lambda r: r["findings"].update(encoding_sections=1),
        lambda r: r["section_holds"][0].update(reasons=["explicit_patient_identifier"]),
        lambda r: r["source_analysis"].pop("visual_sections"),
        lambda r: r["source_analysis"].update(visual_sections=[]),
        lambda r: r["normalized_structure"][3].update(parent=5),
    ],
)
def test_every_secondary_eligibility_gate_fails_closed(mutate):
    item = result()
    mutate(item)
    assert allowed_sections(item) is None


def test_held_section_and_its_descendant_are_excluded():
    assert allowed_sections(result()) == [1, 4]
    assert allowed_sections(result("offline_synthetic_evaluation")) == [1, 2, 3, 4]
    receipt = result("offline_synthetic_evaluation")
    receipt["source_analysis"] = {
        "format": "book_archive_receipt",
        "source_availability": "approved_normalized_scope_only",
    }
    assert allowed_sections(receipt) == [1, 2, 3, 4]


@pytest.mark.parametrize("strategy", sorted(benchmark.STRATEGIES))
def test_chunking_preserves_medical_units_and_has_no_held_parent(strategy):
    plain = (
        "Synthetic warning: Do not replace 2.5 mg with 2–5 µg. "
        "However, 1.2 mmol/L is a separate invented value. "
        "This is an exercise in preserving published numbers."
    )
    parts = [
        passage(("Fictional brief. " + plain + "\n\n") * 10),
        passage("Independent follow-up.", section=4),
    ]
    chunks, reported = make_chunks(parts, strategy=strategy, size=128, overlap=20, parent=800)
    assert chunks and reported["max_tokens"] <= 128
    assert benchmark.check_spans(chunks, parts)["held_content_leakage"] == 0
    assert all(c.section in {1, 4} and "HELD" not in c.text for c in chunks)
    assert any("Do not replace 2.5 mg with 2–5 µg." in c.text for c in chunks)
    assert not any("However," in c.text and "2–5 µg." not in c.text for c in chunks)


def test_table_rows_link_to_header_and_large_table_is_held():
    table = "Fictional example\nItem | Lab value (mmol/L)\nBlue | 1.5\nPurple | 2.5\nIllustrative values."
    chunks, stats = make_chunks([passage(table)], strategy="adaptive", size=128)
    assert stats["table_chunks"] == 1
    assert "Lab value (mmol/L)" in chunks[0].text
    assert "Purple | 2.5" in chunks[0].text
    _, stats = make_chunks(
        [passage(table + ("\nAdded item | 2.5" * 300))], strategy="structure", size=128
    )
    assert stats["held_oversize_table"] == 1


def test_span_token_index_matches_retokenizing_even_inside_tokens():
    source = "The fictional dose is 2.75 mg.\nHowever, keep 2–5 µg in one unit."
    measure = _span_counter(source, "Sample 6", proxy_tokens)
    for left in range(len(source)):
        for right in range(left, len(source) + 1):
            assert measure(left, right) == proxy_tokens(source[left:right], "Sample 6")
            assert measure(left, right, False) == proxy_tokens(source[left:right])


def test_benchmark_rejects_held_slice_and_restricted_title():
    p = passage("Test passage.")
    chunks, _ = make_chunks([p], strategy="structure", size=128)
    with pytest.raises(KnowledgeError):
        benchmark.check_spans(chunks, [passage("Different text.")])
    p = passage("Test passage.", title="Suspicious inherited title")
    chunks, _ = make_chunks([p], strategy="structure", size=128)
    with pytest.raises(KnowledgeError):
        benchmark.check_spans(chunks, [p])


def test_known_relevance_is_section_and_offset_specific():
    p = passage("The invented blue tile is an example issued only for a local unit test.")
    chunks, _ = make_chunks([p], strategy="structure", size=128)
    q = {
        "judgments": [
            {
                "document_id": p.document,
                "section": 1,
                "start": 0,
                "end": 12,
                "grade": 2,
                "aspect": "definition",
            }
        ],
        "required_aspects": ["definition"],
        "hard_negatives": [],
        "sufficiency": "known_positive",
    }
    m = metrics(q, [chunks[0], chunks[0]])
    assert m["passage_recall@1"] == m["document_recall@1"] == m["ndcg@10"] == m["mrr"] == 1
    assert m["precision@5"] == 0.2
    assert BM25(chunks).search("blue tile")[0][0] == 0


def test_queries_are_reproducible_with_disjoint_labeled_document_families():
    parts = [
        passage(
            "Hypertension is a term in this fictional study of older adults. However the evidence did not show a consistent result.",
            doc=f"fictional:{i}",
        )
        for i in range(50)
    ]
    families = {f"fictional:{i}": f"family:{i // 2}" for i in range(50)}
    study = query_set(parts, 20261211, families)
    assert study == query_set(parts, 20261211, families)
    assert 200 <= len(study) <= 300
    verify_queries(study, parts)
    row = next(r for r in study if r["judgments"])
    row["judgments"][0]["end"] = 999999
    with pytest.raises(ValueError, match="anchor"):
        verify_queries(study, parts)


def test_model_registry_uses_distinct_medcpt_encoders_and_qwen_dimensions():
    configured = pins()
    assert len(configured) == 5
    assert configured["medcpt_query"]["revision"] != configured["medcpt_article"]["revision"]
    assert PROFILES["medcpt"]["scoring"] == "inner" and not PROFILES["medcpt"]["normalize"]
    assert PROFILES["medcpt"]["query_limit"] == 64
    assert QWEN_DIMS == (256, 384, 512, 768, 1024)
    assert sum(file["size"] for item in configured.values() for file in item["files"]) <= 5 * 2**30


def test_input_over_token_limit_stops_before_loading():
    enc = object.__new__(DenseEncoder)
    enc.name = "medcpt"
    enc.profile = PROFILES["medcpt"]
    enc.lengths = lambda pairs, role: [65]
    enc._load = lambda role: pytest.fail("must stop before model loading")
    with pytest.raises(KnowledgeError, match="token limit"):
        enc.encode([("A synthetic input", "")], "query")


def test_restricted_evidence_omits_inherited_titles_and_held_text(monkeypatch):
    accepted = result()
    accepted["original_content_sha256"] = "fixture-original"
    fixture = {
        "document_id": "fictional:1",
        "title": "HELD TITLE",
        "content_sha256": "fixture-original",
        "clinical_review": "pending",
        "license_id": "cc_by_4_0",
        "sections": [
            {"heading": "HELD LABEL", "text": "Eligible opening paragraph."},
            {"heading": None, "text": "HELD MARKER"},
            {"heading": None, "text": "Held descendant."},
            {"heading": None, "text": "Adjacent excerpt contains HELD MARKER."},
        ],
    }
    accepted["section_transformations"] = []
    accepted["evidence"]["publication_type"] = "guidelines"
    monkeypatch.setattr(benchmark_corpus.quality, "_get_record", lambda *args: fixture)
    spans = list(
        benchmark_corpus._passages(
            None,
            {"document_id": "fictional:1", "source_version": "fixture"},
            accepted,
            allowed_sections(accepted),
        )
    )
    assert len(spans) == 1 and spans[0].section == 1
    assert not spans[0].title and not spans[0].heading and "HELD" not in spans[0].text


@pytest.mark.parametrize(
    ("text", "blocked"),
    [
        ("Patient no. 42 described a fictional incident.", True),
        ("A 51-year-old fictional adult appears in an example.", True),
        ("The quotation is attributed to FGD 6 in this test fixture.", True),
        ("The fictional study population comprised 76 adults aged 30 to 66.", False),
    ],
)
def test_individual_narrative_holds_the_whole_publication(monkeypatch, text, blocked):
    accepted = result()
    accepted["original_content_sha256"] = "fixture-original"
    accepted["section_transformations"] = []
    accepted["evidence"]["publication_type"] = "review_articles"
    fixture = {
        "document_id": "fictional:1",
        "title": "A fictional review",
        "content_sha256": "fixture-original",
        "clinical_review": "pending",
        "license_id": "cc_by_4_0",
        "sections": [
            {"heading": None, "text": "This is an otherwise eligible opening paragraph."},
            {"heading": None, "text": "Held visual marker."},
            {"heading": None, "text": "Held descendant."},
            {"heading": None, "text": text},
        ],
    }
    monkeypatch.setattr(benchmark_corpus.quality, "_get_record", lambda *args: fixture)
    rejections = Counter()
    spans = list(
        benchmark_corpus._passages(
            None,
            {"document_id": "fictional:1", "source_version": "fixture"},
            accepted,
            allowed_sections(accepted),
            rejections,
        )
    )
    assert len(spans) == (0 if blocked else 2)
    assert rejections["published_individual_narrative_or_quotation"] == int(blocked)


def test_model_download_cdn_redirect_blocks_an_unapproved_host():
    with pytest.raises(KnowledgeError, match="redirect"):
        ApprovedRedirects().redirect_request(
            None, None, 302, None, {}, "https://example.invalid/model"
        )


def test_frozen_validation_requires_exact_configuration(tmp_path):
    conf = {"split": "held_out", "strategy": "structure", "size": 128, "identity": "synthetic"}
    with pytest.raises(KnowledgeError):
        benchmark._freeze_allowed(tmp_path, conf)
    benchmark._write_json(
        tmp_path,
        ("manifests", "frozen.json"),
        {"configurations": [{**conf, "split": "development"}]},
    )
    benchmark._freeze_allowed(tmp_path, conf)
    with pytest.raises(KnowledgeError):
        benchmark._freeze_allowed(tmp_path, {**conf, "size": 256})


def test_download_is_blocked_without_explicit_cli_flag(tmp_path):
    with pytest.raises(KnowledgeError, match="approved"):
        benchmark.run(
            SimpleNamespace(data_root=tmp_path, action="download", approve_download=False)
        )


class FixtureVector(tuple):
    @property
    def shape(self):
        return (len(self),)

    def astype(self, *_args, **_kwargs):
        return self

    def tobytes(self):
        return struct.pack(f"<{len(self)}f", *self)


class FixtureEncoder:
    name = "fixture"
    profile = {"dimension": 2}

    def __init__(self, identity):
        self.identity = identity
        self.calls = 0
        self.np = SimpleNamespace(
            frombuffer=lambda raw, dtype: FixtureVector(struct.unpack("<2f", raw)),
            isfinite=lambda value: SimpleNamespace(
                all=lambda: all(math.isfinite(x) for x in value)
            ),
            stack=tuple,
        )

    def encode(self, inputs, role):
        self.calls += 1
        return [
            FixtureVector((len(text), len(title) + (role == "query"))) for text, title in inputs
        ]


def test_embedding_cache_is_transactional_resumable_and_configuration_scoped(tmp_path):
    initial = FixtureEncoder("exact-profile-one")
    kwargs = {"batch": 1, "deadline": time.monotonic() + 30, "max_cache_mib": 8}
    samples = [("fictional sample one", "approved title"), ("second synthetic sample", "")]
    expected, first = vectorize(tmp_path, initial, samples[:1], "passage", **kwargs)
    assert first["computed"] == 1
    continued, stats = vectorize(tmp_path, initial, samples, "passage", **kwargs)
    assert stats["cache_hits"] == stats["computed"] == 1
    assert continued[:1] == expected
    different = FixtureEncoder("exact-profile-two")
    _, isolated = vectorize(tmp_path, different, samples, "passage", **kwargs)
    assert isolated["cache_hits"] == 0 and isolated["computed"] == 2
    with pytest.raises(KnowledgeError, match="time budget"):
        vectorize(tmp_path, initial, samples, "query", **(kwargs | {"deadline": 0}))
    with pytest.raises(KnowledgeError, match="byte budget"):
        vectorize(tmp_path, initial, samples, "query", **(kwargs | {"max_cache_mib": 0}))
