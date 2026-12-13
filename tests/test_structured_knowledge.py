"""Synthetic E2 source-pointer, context, review and lookup boundary tests."""

import json

import pytest
from pydantic import ValidationError

from ezcare_core.knowledge.documents import Section, canonical, content_hash, digest
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.structured import authority as auth
from ezcare_core.knowledge.structured import importer
from ezcare_core.knowledge.structured.contracts import (
    VERSION,
    Association,
    Context,
    Evidence,
    Lookup,
    Range,
    Source,
)
from ezcare_core.knowledge.structured.ranking import rank
from ezcare_core.knowledge.structured.service import Service
from ezcare_core.knowledge.structured.store import Store


def sample(identity="a", docid="fixture:one", text=None):
    parent = "Only fictional adults; the invented marker is uncertain."
    text = (
        text
        or "Fever is a fictional label, also called FictionalFever. Do not alter the synthetic value 2.5 mg."
    )
    source = Source(
        document_id=docid,
        source="fixture",
        source_version="version-1",
        normalized_path="datasets/fixture/processed/one.jsonl",
        normalized_hash="b" * 64,
        raw_path="datasets/fixture/raw/one.xml",
        raw_hash="c" * 64,
    )
    doc = {
        "title": "Fictional source",
        "sections": [Section(text=parent).model_dump(), Section(text=text).model_dump()],
        "language": "en",
        "source_url": "https://fixture.example.test/reference",
        "attribution": "Synthetic fixture",
        "jurisdiction": "international",
        "content_sha256": content_hash(
            "Fictional source", (Section(text=parent), Section(text=text))
        ),
    }
    result = {
        "reference": source.model_dump(),
        "source_publisher": "Synthetic publisher",
        "pipeline_version": "a4.1",
        "normalized_structure": [{"section": 1, "parent": None}, {"section": 2, "parent": 1}],
        "original_content_sha256": doc["content_sha256"],
        "cleaned_content_sha256": doc["content_sha256"],
        "evidence": {
            "license": "cc_by_4_0",
            "publication_type": "guidelines",
            "license_url": "https://fixture.example.test/license",
            "published_on": "2026-01-01",
            "revised_on": None,
        },
    }
    record = Evidence(
        id=identity * 64,
        source=source,
        section=2,
        start=0,
        end=len(text),
        offset_basis="a4_cleaned_section_unicode_characters",
        span_hash=digest(text.encode()),
        section_hash=digest(text.encode()),
        original_content_hash=doc["content_sha256"],
        cleaned_content_hash=doc["content_sha256"],
        quality_hash=digest(canonical(result)),
        source_type="guidelines",
        collection="professional_reference",
        publisher="Synthetic publisher",
        source_url=doc["source_url"],
        attribution=doc["attribution"],
        license="cc_by_4_0",
        license_url=result["evidence"]["license_url"],
        operations=("offline_lookup", "source_context_inspection"),
        published_on="2026-01-01",
        revised_on=None,
        language="en",
        jurisdiction="international",
        qualifications=(Range(start=0, end=len(text), sha256=digest(text.encode())),),
        cues=(),
        context=Context(
            start=0,
            end=len(text),
            ancestors=(1,),
            section_hashes={"1": digest(parent.encode()), "2": digest(text.encode())},
        ),
    )
    return record, doc, result, {1, 2}, {1: parent, 2: text}


@pytest.fixture
def fixture_registry(tmp_path):
    values = [
        sample(),
        sample(
            "d",
            "fixture:two",
            "Fever is a fictional label. The invented marker is not positive; this is not clinical evidence.",
        ),
    ]
    associations = [
        Association(
            id=digest(canonical([r.id, aspect])), evidence=r.id, focus="fever", aspect=aspect
        )
        for r, *_ in values
        for aspect in ("definition", "precautions")
    ]
    topics = [{"id": "topic-003", "name": "Fever"}, {"id": "topic-021", "name": "Gastroenteritis"}]
    focuses = [
        {
            "id": "fever",
            "name": "Fever",
            "catalogue_links": ["topic-003"],
            "link_relation": "engineering_label_equivalence",
        },
        {
            "id": "vomiting",
            "name": "Vomiting",
            "catalogue_links": ["topic-021"],
            "link_relation": "related_catalogue_scope_not_equivalent",
        },
    ]
    meta = {"contract": VERSION, "inputs": {"a4": {"artifact_checksum": "fixture"}}}
    with Store(tmp_path, writable=True) as store:
        store.initialize(meta, topics, focuses, [r for r, *_ in values], associations)
    return tmp_path, values, associations


def fake_authority(values, *, fail=None, final_fail=False):
    class Access:
        calls = 0
        elapsed_ms = 0.1
        inspect = auth.Authority.inspect
        ancestors = staticmethod(auth.Authority.ancestors)

        def __init__(self, root, expected):
            pass

        def __enter__(self):
            type(self).calls += 1
            if final_fail and type(self).calls > 1:
                raise auth.Unavailable("stale_a4_authority")
            return self

        def __exit__(self, *_):
            pass

        def load(self, source, quality_hash):
            if fail:
                raise auth.Unavailable(fail)
            row = next(v for v in values if v[0].source.document_id == source.document_id)
            return row[1:]

    return Access


def lookup(root, values, request=None, **kwargs):
    with Store(root) as store:
        return Service(
            root, store, authority=fake_authority(values, **kwargs), verify_inputs=lambda *_: None
        ).lookup(request or Lookup(topic="fever"))


def count(result):
    return sum(len(rows) for rows in result["results"].values())


@pytest.mark.parametrize(
    "field,value",
    [
        ("clinical_review", "approved"),
        ("population_review", "clinically_validated"),
        ("start", True),
        ("section", 0),
        ("operations", ("answer_generation",)),
    ],
)
def test_contract_cannot_promote_clinical_or_unrestricted_use(field, value):
    record, *_ = sample()
    with pytest.raises(ValidationError):
        Evidence.model_validate(record.model_dump() | {field: value})


def test_registry_has_pointers_and_no_medical_excerpt_cache(fixture_registry):
    root, values, _ = fixture_registry
    with Store(root) as store:
        payloads = [r[0] for r in store.db.execute("select payload from evidence")]
        assert all('"text"' not in p and '"source_excerpt"' not in p for p in payloads)
        assert all(v[4][2] not in "".join(payloads) for v in values)


@pytest.mark.parametrize("name", ["fever", "Fever", "focus:fever", "topic-003"])
def test_exact_topic_and_multiple_aspect_lookup(fixture_registry, name):
    root, values, _ = fixture_registry
    result = lookup(root, values, Lookup(topic=name, aspects=("definition", "precautions")))
    assert result["outcome"] == "candidate_evidence" and count(result) == 4
    assert result["clinical_review"] == "pending" and result["verified_medical_knowledge"] is False


@pytest.mark.parametrize(
    "query_case",
    [
        Lookup(topic="topic-021"),
        Lookup(topic="MS"),
        Lookup(topic="unknown"),
        Lookup(topic="fever", language="hi"),
        Lookup(topic="fever", language="ta"),
        Lookup(topic="fever", collections=("patient_education",)),
        Lookup(topic="fever", versions=("obsolete",)),
        Lookup(topic="fever", sources=("wrong",)),
        Lookup(topic="fever", population="child"),
        Lookup(topic="fever", jurisdiction="IN"),
        Lookup(topic="fever", accepted_only=True),
    ],
)
def test_unavailable_scope_never_fabricates_evidence(fixture_registry, query_case):
    root, values, _ = fixture_registry
    result = lookup(root, values, query_case)
    assert count(result) == 0 and result["missing_aspects"]


def test_qualification_and_ancestor_context_must_fit_without_truncation(fixture_registry):
    root, values, _ = fixture_registry
    result = lookup(root, values, Lookup(topic="fever", context_characters=1))
    assert count(result) == 0 and result["context_characters"] == 0
    assert "insufficient_context_budget" in str(result["missing_aspects"])


def test_held_ancestor_is_not_reconstructed_from_a_cached_excerpt(fixture_registry):
    root, values, _ = fixture_registry
    record, doc, finding, allowed, safe = values[0]
    values[0] = (record, doc, finding, {2}, {2: safe[2]})
    values[1] = (values[1][0], values[1][1], values[1][2], {2}, {2: values[1][4][2]})
    result = lookup(root, values)
    assert count(result) == 0 and "required_context_unavailable" in str(result["missing_aspects"])


def test_duplicate_aspects_share_one_context_budget(fixture_registry):
    root, values, _ = fixture_registry
    needed = sum(map(len, values[0][4].values()))
    result = lookup(
        root,
        values,
        Lookup(
            topic="fever", aspects=("definition", "precautions"), limit=1, context_characters=needed
        ),
    )
    assert count(result) == 2 and result["context_characters"] == needed


def test_possible_conflicts_remain_independent_sources(fixture_registry):
    root, values, _ = fixture_registry
    result = lookup(root, values, Lookup(topic="fever", aspects=("definition",)))
    assert {r["evidence"]["source"]["document_id"] for r in result["results"]["definition"]} == {
        "fixture:one",
        "fixture:two",
    }
    assert all(
        r["ranking_dimensions"]["conflicting_evidence"].startswith("not_assessed")
        for r in result["results"]["definition"]
    )


def test_optional_original_context_is_unique_and_bounded(fixture_registry):
    root, values, _ = fixture_registry
    needed = sum(map(len, values[0][4].values()))
    with Store(root) as store:
        result = Service(
            root, store, authority=fake_authority(values), verify_inputs=lambda *_: None
        ).lookup(
            Lookup(
                topic="fever",
                aspects=("definition", "precautions"),
                limit=1,
                context_characters=needed,
            ),
            include_text=True,
        )
    assert count(result) == 2
    assert sum(len(part["text"]) for part in result["source_context"]) == needed
    assert result["context_characters"] == needed
    assert "source_excerpt" not in json.dumps(result)
    assert all(
        "text" not in part
        for rows in result["results"].values()
        for row in rows
        for part in row["resolution"]["context"]
    )


def test_final_authority_failure_discards_optional_context_pool(fixture_registry):
    root, values, _ = fixture_registry
    with Store(root) as store:
        result = Service(
            root,
            store,
            authority=fake_authority(values, final_fail=True),
            verify_inputs=lambda *_: None,
        ).lookup(Lookup(topic="fever"), include_text=True)
    assert result["outcome"] == "authority_or_source_unavailable"
    assert result["results"] == {} and "source_context" not in result
    assert result["context_characters"] == 0


@pytest.mark.parametrize(
    "code",
    [
        "withdrawn_superseded_or_stale_source",
        "current_eligibility_or_permission_denied",
        "normalized_content_integrity_failure",
        "body_privacy_or_section_gate",
    ],
)
def test_source_invalidation_never_exposes_cached_content(fixture_registry, code):
    root, values, _ = fixture_registry
    result = lookup(root, values, fail=code)
    assert count(result) == 0 and "source_excerpt" not in json.dumps(result)


def test_final_authority_change_discards_every_returned_reference(fixture_registry):
    root, values, _ = fixture_registry
    result = lookup(root, values, final_fail=True)
    assert result["outcome"] == "authority_or_source_unavailable" and result["results"] == {}


@pytest.mark.parametrize("state", ["withdrawn", "superseded"])
def test_registry_lifecycle_blocks_lookup_and_survives_reopen(fixture_registry, state):
    root, values, _ = fixture_registry
    with Store(root, writable=True) as store:
        store.invalidate(values[0][0].id, state, "source_" + state, confirmed=True)
    result = lookup(root, values, Lookup(topic="fever", aspects=("definition",)))
    assert count(result) == 1
    assert result["results"]["definition"][0]["evidence"]["id"] == values[1][0].id


@pytest.mark.parametrize(
    "decision,reason",
    [
        ("accept", "direct_source_relevance"),
        ("reject", "wrong_topic"),
        ("uncertain", "uncertain_scope"),
        ("context-required", "context_missing"),
    ],
)
def test_technical_review_is_explicit_revision_bound_and_not_clinical(
    fixture_registry, decision, reason
):
    root, values, associations = fixture_registry
    with Store(root, writable=True) as store:
        _, _, revision = store.evidence(associations[0].evidence)
        with pytest.raises(KnowledgeError):
            store.review(associations[0].id, decision, reason, revision)
        with pytest.raises(KnowledgeError):
            store.review(associations[0].id, decision, reason, "stale", confirmed=True)
        receipt = store.review(associations[0].id, decision, reason, revision, confirmed=True)
        assert receipt["clinical_review"] == "pending"
    result = lookup(
        root,
        values,
        Lookup(
            topic="fever", aspects=(associations[0].aspect,), accepted_only=decision == "accept"
        ),
    )
    assert all(
        row["evidence"]["clinical_review"] == "pending"
        for rows in result["results"].values()
        for row in rows
    )


def test_forged_technical_acceptance_without_receipt_fails(fixture_registry):
    root, _, associations = fixture_registry
    with Store(root, writable=True) as store:
        store.db.execute(
            "update associations set decision='accept' where id=?", (associations[0].id,)
        )
    with Store(root) as store, pytest.raises(KnowledgeError):
        store.associations("fever", ("definition", "precautions"))


@pytest.mark.parametrize(
    "aspect",
    [
        "management",
        "prevention",
        "warning_signs",
        "precautions",
        "diagnostic_information",
        "causes",
    ],
)
def test_ranking_does_not_universally_prefer_narrative_reviews(aspect):
    record, *_ = sample()
    systematic = record.model_copy(update={"source_type": "systematic_reviews"})
    narrative = record.model_copy(update={"source_type": "review_articles"})
    assert rank(systematic, aspect, "pending")[0] < rank(narrative, aspect, "pending")[0]


def test_definition_profile_can_prioritize_textbook_without_generalizing():
    record, *_ = sample()
    textbook = record.model_copy(update={"source_type": "nursing_textbook"})
    systematic = record.model_copy(update={"source_type": "systematic_reviews"})
    assert rank(textbook, "definition", "pending")[0] < rank(systematic, "definition", "pending")[0]
    assert rank(textbook, "management", "pending")[0] > rank(systematic, "management", "pending")[0]


def test_verified_synonym_requires_source_proof_and_no_automatic_import(fixture_registry):
    root, values, _ = fixture_registry
    record = values[0][0]
    text = values[0][4][2]
    value = {
        "alias": "FictionalFever",
        "focus": "fever",
        "relation": "publisher_synonym",
        "status": "verified",
        "evidence": record.id,
        "section": 2,
        "source_range": (0, len(text)),
        "source_range_hash": digest(text.encode()),
        "review_status": "verified_publisher_terminology",
        "reviewer": "synthetic_owner",
    }
    with Store(root, writable=True) as store:
        with pytest.raises(KnowledgeError):
            store.terminology(value)
        store.terminology(value, confirmed=True)
    result = lookup(root, values, Lookup(topic="FictionalFever", aspects=("definition",)))
    assert result["topic_resolution"] == "verified_synonym" and count(result) == 2


def test_corrupt_source_metadata_or_qualification_hash_is_denied():
    record, doc, result, allowed, safe = sample()
    access = fake_authority([(record, doc, result, allowed, safe)])(None, None)
    for changed in [
        record.model_copy(update={"jurisdiction": "IN"}),
        record.model_copy(update={"publisher": "Forged publisher"}),
        record.model_copy(update={"span_hash": "0" * 64}),
        record.model_copy(update={"qualifications": (Range(start=0, end=1, sha256="0" * 64),)}),
    ]:
        with pytest.raises(auth.Unavailable):
            access.inspect(changed, 100000)


@pytest.mark.parametrize(
    "state",
    [
        "license_restricted",
        "privacy_review_required",
        "withdrawn_or_superseded",
        "requires_source_currency_review",
    ],
)
def test_a4_gate_runs_before_any_medical_file_read(tmp_path, monkeypatch, state):
    record, *_ = sample()
    gate = auth.Authority(tmp_path, {})
    gate.current, gate.db = {record.source.document_id: record.source.model_dump()}, None
    monkeypatch.setattr(
        auth.quality,
        "document_quality",
        lambda *_: {"reference": record.source.model_dump(), "eligibility": state},
    )
    monkeypatch.setattr(
        auth.quality, "_get_record", lambda *_: pytest.fail("A held medical body was opened.")
    )
    with pytest.raises(auth.Unavailable):
        gate.load(record.source, record.quality_hash)


def test_changed_import_manifest_is_rejected(tmp_path):
    home = tmp_path / "corpus/recovery-e1.2"
    home.mkdir(parents=True)
    receipt = {
        "a4_authority": {"artifact_checksum": "fixture"},
        "artifacts": {"evidence.jsonl": {"sha256": "0" * 64}},
    }
    (home / "results.json").write_bytes(canonical(receipt))
    (home / "selected-corpus.json").write_bytes(b"{}")
    meta = {"inputs": importer.inputs(tmp_path)}
    importer.validate_inputs(tmp_path, meta)
    (home / "selected-corpus.json").write_bytes(b'{"changed":true}')
    with pytest.raises(KnowledgeError):
        importer.validate_inputs(tmp_path, meta)


def test_positive_source_version_and_collection_filter(fixture_registry):
    root, values, _ = fixture_registry
    result = lookup(
        root,
        values,
        Lookup(
            topic="fever",
            aspects=("definition",),
            sources=("fixture",),
            versions=("version-1",),
            collections=("professional_reference",),
        ),
    )
    assert count(result) == 2
    selected = lookup(
        root, values, Lookup(topic="fever", aspects=("definition",), sources=("fixture:one",))
    )
    assert count(selected) == 1


def test_changed_operation_permission_is_not_overridden_by_source_validity(fixture_registry):
    root, values, _ = fixture_registry
    with Store(root, writable=True) as store:
        for r, *_ in values:
            changed = r.model_copy(update={"operations": ("source_context_inspection",)})
            data = canonical(changed.model_dump(mode="json"))
            store.db.execute(
                "update evidence set payload=?,sha=? where id=?",
                (data.decode(), digest(data), r.id),
            )
    result = lookup(root, values)
    assert count(result) == 0 and "operation_not_permitted" in str(result["missing_aspects"])


def test_ambiguous_verified_term_never_selects_a_topic(fixture_registry):
    root, values, _ = fixture_registry
    text = values[0][4][2]
    with Store(root, writable=True) as store:
        for focus in ("fever", "vomiting"):
            store.terminology(
                {
                    "alias": "FictionalFever",
                    "focus": focus,
                    "relation": "publisher_synonym",
                    "status": "verified",
                    "evidence": values[0][0].id,
                    "section": 2,
                    "source_range": (0, len(text)),
                    "source_range_hash": digest(text.encode()),
                    "review_status": "verified_publisher_terminology",
                    "reviewer": "synthetic_owner",
                },
                confirmed=True,
            )
    result = lookup(root, values, Lookup(topic="FictionalFever"))
    assert result["topic_resolution"] == "ambiguous_verified_terminology" and count(result) == 0


def test_corrupt_verified_term_source_range_is_withheld(fixture_registry):
    root, values, _ = fixture_registry
    text = values[0][4][2]
    with Store(root, writable=True) as store:
        store.terminology(
            {
                "alias": "FictionalFever",
                "focus": "fever",
                "relation": "publisher_synonym",
                "status": "verified",
                "evidence": values[0][0].id,
                "section": 2,
                "source_range": (0, len(text)),
                "source_range_hash": "0" * 64,
                "review_status": "verified_publisher_terminology",
                "reviewer": "synthetic_owner",
            },
            confirmed=True,
        )
    result = lookup(root, values, Lookup(topic="FictionalFever"))
    assert count(result) == 0 and result["outcome"] == "authority_or_source_unavailable"


def test_unicode_topics_and_language_schema_do_not_generate_translations():
    record, *_ = sample()
    assert Evidence.model_validate(record.model_dump() | {"language": "hi"}).language == "hi"
    assert Evidence.model_validate(record.model_dump() | {"language": "ta"}).language == "ta"
    assert Lookup(topic="தமிழ்", language="ta").topic == "தமிழ்"
    assert Lookup(topic="हिंदी", language="hi").language == "hi"


@pytest.mark.parametrize(
    "fields",
    [
        {"operation": "answer_generation"},
        {"operation": "clinical_use"},
        {"aspects": ()},
        {"aspects": ("definition", "definition")},
        {"context_characters": -1},
    ],
)
def test_lookup_request_rejects_unrestricted_or_invalid_operations(fields):
    with pytest.raises(ValidationError):
        Lookup.model_validate({"topic": "fever"} | fields)


def test_cli_validation_errors_do_not_echo_the_query(fixture_registry, capsys):
    from ezcare_core.knowledge.cli import main

    root, _, _ = fixture_registry
    code = main(
        ["--data-root", str(root), "structured", "lookup", "SYNTHETIC_QUERY_CANARY", "--limit", "0"]
    )
    output = capsys.readouterr()
    assert code == 1 and "SYNTHETIC_QUERY_CANARY" not in output.err + output.out


def test_changed_import_never_resets_review_decisions(fixture_registry):
    root, values, associations = fixture_registry
    with Store(root, writable=True) as store:
        meta = store.metadata()
        _, _, revision = store.evidence(associations[0].evidence)
        store.review(associations[0].id, "reject", "wrong_topic", revision, confirmed=True)
        assert store.initialize(meta, [], [], [], []) is False
        with pytest.raises(KnowledgeError):
            store.initialize(meta | {"changed": True}, [], [], [], [])
        assert (
            store.db.execute(
                "select decision from associations where id=?", (associations[0].id,)
            ).fetchone()[0]
            == "reject"
        )


def test_safety_queue_is_prioritized_with_revisions_but_no_approval(fixture_registry):
    root, _, _ = fixture_registry
    with Store(root) as store:
        rows = store.queue()
    assert [row["aspect"] for row in rows[:2]] == ["precautions", "precautions"]
    assert all(row["decision"] == "pending" and row["clinical_review"] == "pending" for row in rows)
    assert all(len(row["revision"]) == 64 for row in rows)


def test_existing_collection_vocabulary_does_not_infer_indian_applicability(fixture_registry):
    root, values, _ = fixture_registry
    result = lookup(
        root,
        values,
        Lookup(topic="fever", aspects=("definition",), collections=("clinical_guidelines",)),
    )
    assert count(result) == 2
    denied = lookup(root, values, Lookup(topic="fever", collections=("indian_healthcare",)))
    assert count(denied) == 0
