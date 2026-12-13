"""Synthetic E3 rights, layout, manifest, partition and reused retrieval boundaries."""

import json
from types import SimpleNamespace

import pytest
from test_structured_knowledge import fake_authority, sample

from ezcare_core.knowledge.benchmark_chunks import proxy_tokens
from ezcare_core.knowledge.benchmark_corpus import Passage
from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.eligibility import Eligibility, Scope, collections, permit
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.selection import cli, evaluation, index, planning
from ezcare_core.knowledge.selection.retrieval import OfflineRequest, OfflineRetrieval
from ezcare_core.knowledge.structured.contracts import Association
from ezcare_core.knowledge.structured.store import Store


@pytest.mark.parametrize(
    "operation",
    ["embed", "index_activate", "redistribute", "answer", "clinical_execute", "unknown"],
)
def test_unapproved_operation_never_opens_source(operation):
    record, *_ = sample()

    class NoSource:
        def inspect(self, *_):
            pytest.fail("Unauthorized operation opened source content")

    with pytest.raises(KnowledgeError):
        Eligibility(NoSource()).check(record, scope=Scope(operation=operation))


@pytest.mark.parametrize(
    "license",
    [
        "unknown",
        "cc_by_nc_4_0",
        "cc_by_nd_4_0",
        "nlm_us_public_domain_summaries",
        "nih_agency_text",
        "cc_by_4_0_conflict",
    ],
)
def test_unknown_conflicting_or_held_rights_fail_closed(license):
    record, *_ = sample()
    with pytest.raises(KnowledgeError):
        permit(record.model_copy(update={"license": license}), "pending", "current")


@pytest.mark.parametrize("decision", ["pending", "uncertain", "context-required", "reject"])
def test_technical_mode_does_not_promote_candidates(decision):
    record, *_ = sample()
    with pytest.raises(KnowledgeError):
        permit(record, decision, "current", Scope(mode="technical"))


@pytest.mark.parametrize(
    "decision", ["pending", "accept", "uncertain", "context-required", "reject"]
)
def test_no_technical_decision_enables_clinical_mode(decision):
    record, *_ = sample()
    with pytest.raises(KnowledgeError):
        permit(record, decision, "current", Scope(mode="clinical"))


@pytest.mark.parametrize("state", ["withdrawn", "superseded", "unknown"])
def test_lifecycle_blocks_all_reference_operations(state):
    record, *_ = sample()
    with pytest.raises(KnowledgeError):
        permit(record, "accept", state)


@pytest.mark.parametrize(
    "collection",
    ["patient_education", "indian_healthcare", "medical_terminology", "medication_knowledge"],
)
def test_collections_cannot_be_inferred_from_affiliation_or_topic(collection):
    record, *_ = sample()
    with pytest.raises(KnowledgeError):
        permit(record, "pending", "current", Scope(collections=(collection,)))
    assert collection not in collections(record)


def test_attribution_and_operation_eligibility_are_mandatory():
    record, *_ = sample()
    for changes in ({"attribution": ""}, {"operations": ()}, {"license_url": ""}):
        with pytest.raises(KnowledgeError):
            permit(record.model_copy(update=changes), "pending", "current")


@pytest.mark.parametrize(
    "kind,collection",
    [
        ("review_articles", "patient_education"),
        ("review_articles", "professional_reference"),
        ("unknown", "biomedical_research"),
    ],
)
def test_misclassified_sources_are_denied_even_without_collection_filter(kind, collection):
    record, *_ = sample()
    record = record.model_copy(update={"source_type": kind, "collection": collection})
    assert not collections(record)
    with pytest.raises(KnowledgeError):
        permit(record, "pending", "current")


def test_technical_acceptance_retains_pending_clinical_status():
    record, *_ = sample()
    permit(record, "accept", "current", Scope(mode="technical"))
    assert record.clinical_review == "pending"


def test_context_budget_and_held_source_never_use_cached_excerpt():
    values = [sample()]
    access = fake_authority(values)(None, None)
    with pytest.raises(KnowledgeError):
        Eligibility(access).check(values[0][0], budget=1)
    access = fake_authority(values, fail="current_eligibility_or_permission_denied")(None, None)
    with pytest.raises(KnowledgeError):
        Eligibility(access).check(values[0][0])


def test_layout_C_reuses_complete_source_units_and_links_ancestors():
    record, _, _, _, safe = sample()
    passages = [
        Passage(
            record.source.document_id,
            record.source.source_version,
            i,
            text,
            "body",
            "",
            "Fictional",
            "guidelines",
            "fixture",
        )
        for i, text in safe.items()
    ]
    stats, designs, source = planning.chunk_designs(passages, [record], proxy_tokens)
    assert stats["C"]["complete_context_linked_records"] == [record.id]
    for child in designs["C"]:
        assert child.text == source[child.document, child.section].text[child.start : child.end]
        assert child.tokens <= 384
    assert stats["B"]["complete_context_linked_records"] == []


def test_oversized_protected_table_is_withheld_instead_of_truncated():
    record, _, _, _, safe = sample()
    table = "Column One | Column Two\n" + ("Fictional | " + "marker " * 600 + "\n") * 2
    record = record.model_copy(update={"start": 0, "end": len(table)})
    parts = [
        Passage(
            record.source.document_id,
            record.source.source_version,
            2,
            table,
            "body",
            "",
            "Fixture",
            "guidelines",
            "fixture",
        ),
        Passage(
            record.source.document_id,
            record.source.source_version,
            1,
            safe[1],
            "body",
            "",
            "Fixture",
            "guidelines",
            "fixture",
        ),
    ]
    stats, designs, _ = planning.chunk_designs(parts, [record], proxy_tokens)
    assert not designs["C"] and not stats["C"]["represented_records"]
    assert stats["A"]["protected_unit_holds"]["held_oversize_table"] > 0


def manifest():
    return {
        "contract": planning.VERSION,
        "layout": planning.LAYOUT,
        "mode": "offline_candidate",
        "state": "prepared_awaiting_owner_authorization",
        "policy": planning.POLICY,
        "implementation": planning.implementation_pins(),
        "permissions": dict.fromkeys(
            [
                "real_embeddings",
                "medical_index_activation",
                "publisher_requests",
                "provider_calls",
                "clinical_use",
            ],
            False,
        ),
        "sources": [{"source": {"document_id": "synthetic:e3-one"}}],
        "children": [
            {
                "chunk_id": "1" * 64,
                "document_id": "synthetic:e3-one",
                "tokens": 12,
                "vector_sha256": None,
                "required_context": [{"section": 1}],
            }
        ],
        "model": {
            "name": "bge_small",
            "dimension": 384,
            "artifacts": [planning.pins()["bge_small"]],
            "execution_authorized": False,
        },
        "limits": {
            "maximum_children": 1,
            "maximum_embedding_tokens": 12,
            "maximum_new_vector_bytes": 1544,
            "maximum_model_download_bytes": 0,
            "maximum_database_bytes": 256 * 1024**2,
        },
    }


def test_exact_preparation_manifest_validates_without_execution_permission():
    value = manifest()
    result = planning.validate_manifest(value, digest(canonical(value)))
    assert result["children"] == 1 and result["real_execution_authorized"] is False


@pytest.mark.parametrize("mutation", ["version", "hash", "bounds", "held", "valid"])
def test_prepared_child_revalidates_exact_permitted_canonical_slice(mutation):
    source = {"document_id": "synthetic:e3-one", "source_version": "v1"}
    text = "Only fictional adults. The marker is uncertain."
    child = {
        "document_id": source["document_id"],
        "source_version": "v1",
        "section": 2,
        "parent_start": 0,
        "start": 0,
        "end": len(text),
        "parent_end": len(text),
        "text_sha256": digest(text.encode()),
    }
    safe = {2: text}
    if mutation == "version":
        child["source_version"] = "v2"
    if mutation == "hash":
        child["text_sha256"] = "0" * 64
    if mutation == "bounds":
        child["parent_end"] = len(text) - 1
    if mutation == "held":
        safe = {}
    if mutation == "valid":
        planning.validate_child(child, source, safe)
    else:
        with pytest.raises(KnowledgeError):
            planning.validate_child(child, source, safe)


@pytest.mark.parametrize(
    "change",
    [
        "hash",
        "clinical",
        "permission",
        "dimension",
        "model",
        "duplicate",
        "child_tokens",
        "context",
        "download",
        "vector_checksum",
        "code_pin",
    ],
)
def test_manifest_tampering_and_unapproved_scope_are_denied(change):
    value = manifest()
    if change == "hash":
        expected = "0" * 64
    else:
        if change == "clinical":
            value["mode"] = "clinical"
        if change == "permission":
            value["permissions"]["real_embeddings"] = True
        if change == "dimension":
            value["model"]["dimension"] = 1024
        if change == "model":
            value["model"]["name"] = "bge_m3"
        if change == "duplicate":
            value["children"].append(value["children"][0])
        if change == "child_tokens":
            value["children"][0]["tokens"] = 999
        if change == "context":
            value["children"][0]["required_context"] = []
        if change == "download":
            value["limits"]["maximum_model_download_bytes"] = 1
        if change == "vector_checksum":
            value["children"][0]["vector_sha256"] = "a" * 64
        if change == "code_pin":
            value["implementation"] = {}
        expected = digest(canonical(value))
    with pytest.raises(KnowledgeError):
        planning.validate_manifest(value, expected)


def test_related_publications_and_passages_cannot_cross_partition_families():
    def source(identity, title="Unique source", content="x", sections=(), ids=None):
        return {
            "id": identity,
            "title": title,
            "content_hash": content,
            "section_hashes": sections,
            "source_url": "https://fixture.example.test/" + identity,
            "identifiers": ids or {},
        }

    rows = [
        source("a", title="Fictional marker consensus in adults", content="1"),
        source("b", title="Updated fictional marker consensus in adults", content="2"),
        source("c", title="Different publication", content="3", ids={"doi": "same-doi"}),
        source("d", title="Unrelated title", content="4", ids={"doi": "same-doi"}),
        source("e", content="5", sections=("same-passage-hash",)),
        source("f", content="6", sections=("same-passage-hash",)),
    ]
    groups = evaluation.families(rows)
    assert groups["a"] == groups["b"] and groups["c"] == groups["d"] and groups["e"] == groups["f"]


def test_prepared_suite_has_disjoint_sources_families_and_null_judgments():
    from ezcare_core.knowledge.registry import PROJECT_ROOT

    suite = json.loads((PROJECT_ROOT / "data/evaluation/selection/e3-suite.json").read_bytes())
    by_partition = {
        part: {doc for doc, p in suite["source_partition"].items() if p == part}
        for part in ("development", "frozen")
    }
    assert not by_partition["development"] & by_partition["frozen"]
    assert not {suite["source_families"][doc] for doc in by_partition["development"]} & {
        suite["source_families"][doc] for doc in by_partition["frozen"]
    }
    assert set(suite["development_inspected_sources"]) <= by_partition["development"]
    assert len(suite["questions"]) == 320
    assert len({q["focus"] for q in suite["questions"]}) == 20
    for q in suite["questions"]:
        assert set(q["allowed_sources"]) <= by_partition[q["partition"]]
        assert q["judgments"] is None


@pytest.fixture
def indexed_fixture(tmp_path):
    values = [sample(docid="synthetic:e3-one")]
    r = values[0][0]
    association = Association(id="9" * 64, evidence=r.id, focus="fever", aspect="precautions")
    meta = {
        "contract": "ezcare.medical-evidence.v1",
        "inputs": {"a4": {"artifact_checksum": "fixture"}},
    }
    with Store(tmp_path, writable=True) as store:
        store.initialize(
            meta,
            [{"id": "topic-003", "name": "Fever"}],
            [
                {
                    "id": "fever",
                    "name": "Fever",
                    "catalogue_links": ["topic-003"],
                    "link_relation": "engineering_label_equivalence",
                }
            ],
            [r],
            [association],
        )
    body = values[0][4][2]
    row = {
        "id": "b" * 64,
        "body": body,
        "score": 1.0,
        "doc": r.source.document_id,
        "version": r.source.source_version,
        "ordinal": 2,
        "start_at": 0,
        "end_at": len(body),
        "pstart": 0,
        "pend": len(body),
        "parent_text": body,
        "parent_tokens": 30,
        "parent": "c" * 64,
        "section_id": "d" * 64,
        "sha": r.span_hash,
        "clinical_review": "pending",
        "license": r.license,
        "version_id": "e" * 64,
        "source": "fixture",
        "evidence": "guidelines",
        "specialty": "fixture",
        "title": "Fixture",
        "heading": "Marker",
        "jurisdiction": "international",
        "collections": ["clinical_guidelines"],
        "association_ids": [association.id],
    }
    calls = []

    def read(p):
        calls.append(p)
        action = p["action"]
        if action == "state":
            result = {
                "collections": [{"id": "clinical_guidelines", "documents": 1}],
                "denied_count": 0,
                "eligible_sections_without_children": 0,
            }
        elif action == "terms":
            result = {"matches": [], "relationships": []}
        elif action in {"exact", "lexical", "context"}:
            result = [row.copy()]
        elif action == "assert":
            result = True
        else:
            pytest.fail("Unexpected retrieval action")
        return {"manifest": "f" * 64, "snapshot": "a" * 64, "result": result}

    return tmp_path, values, association, row, read, calls


def run_indexed(fixture, request, *, authority=None, generation=None, synthetic=True):
    root, values, _, _, read, _ = fixture
    with Store(root) as store:
        return OfflineRetrieval(
            root,
            store,
            authority=authority or fake_authority(values),
            verify_inputs=lambda *_: None,
            synthetic=synthetic,
            embedding=lambda *_: [0.125] * 384,
            read=read,
            generation=generation or (lambda: "a" * 64),
        ).run(request)


@pytest.mark.parametrize("path", ["dense", "lexical", "hybrid"])
def test_common_adapter_uses_existing_retrieval_and_complete_source_context(indexed_fixture, path):
    result = run_indexed(
        indexed_fixture,
        OfflineRequest(
            topic="fever", query="fictional marker", path=path, aspects=("precautions",)
        ),
    )
    assert result["outcome"] == "candidate_evidence"
    assert len(result["results"]["passages"]) == 1
    assert len(result["source_context"]) == 2
    assert all(
        "mode" in call and call["aspects"] == ("precautions",) for call in indexed_fixture[-1]
    )
    assert result["context_characters"] == sum(
        len(part["text"]) for part in result["source_context"]
    )
    assert all("child_text" not in row for row in result["results"]["passages"])


@pytest.mark.parametrize("mode", ["offline_candidate", "technical", "clinical"])
def test_real_vector_path_remains_disabled_without_any_provider_attempt(indexed_fixture, mode):
    result = run_indexed(
        indexed_fixture, OfflineRequest(topic="fever", path="dense", mode=mode), synthetic=False
    )
    assert result["results"] == {} and not indexed_fixture[-1]


@pytest.mark.parametrize(
    "failure",
    ["budget", "held", "final", "source_slice", "review_generation", "reject", "technical_pending"],
)
def test_indexed_evidence_cannot_escape_current_scope_or_context(indexed_fixture, failure):
    root, values, association, row, _, _ = indexed_fixture
    request = OfflineRequest(topic="fever", path="hybrid", aspects=("precautions",))
    authority = None
    generation = None
    if failure == "budget":
        request = request.model_copy(update={"context_characters": 1})
    if failure == "held":
        authority = fake_authority(values, fail="current_eligibility_or_permission_denied")
    if failure == "final":
        authority = fake_authority(values, final_fail=True)
    if failure == "source_slice":
        row["parent_text"] = "Excluded medical-content canary"
    if failure == "technical_pending":
        request = request.model_copy(update={"mode": "technical"})
    if failure == "review_generation":
        counter = iter(["a" * 64, "a" * 64, "a" * 64, "b" * 64])

        def generation():
            return next(counter, "b" * 64)

    if failure == "reject":
        with Store(root, writable=True) as store:
            revision = store.evidence(association.evidence)[2]
            store.review(association.id, "reject", "wrong_topic", revision, confirmed=True)
    result = run_indexed(indexed_fixture, request, authority=authority, generation=generation)
    assert result["outcome"] == "current_source_review_or_context_unavailable"
    assert result["results"] == {} and result["source_context"] == []
    assert "Excluded medical-content canary" not in json.dumps(result)


def test_every_returned_slice_is_checked_even_when_C_caches_publication_metadata(indexed_fixture):
    root, values, _, row, read, _ = indexed_fixture

    def duplicate(p):
        result = read(p)
        if p["action"] in {"exact", "lexical", "context"}:
            corrupt = row | {"id": "0" * 64, "parent_text": "held-content canary"}
            result["result"] = [row.copy(), corrupt]
        return result

    with Store(root) as store:
        result = OfflineRetrieval(
            root,
            store,
            authority=fake_authority(values),
            verify_inputs=lambda *_: None,
            synthetic=True,
            embedding=lambda *_: [0.125] * 384,
            read=duplicate,
            generation=lambda: "a" * 64,
        ).run(OfflineRequest(topic="fever", path="hybrid", aspects=("precautions",)))
    assert result["results"] == {} and result["source_context"] == []


def test_experimental_transport_never_addresses_active_B2_database(monkeypatch):
    seen = []
    monkeypatch.setattr(
        index.pilot_db,
        "docker",
        lambda args, data: seen.append((args, data)) or b'{"result":true}\n',
    )
    assert index.call("hybrid", [{"action": "state"}]) == [{"result": True}]
    args, data = seen[0]
    assert args[args.index("-d") + 1] == "ezcare_e3_fixture"
    assert b"set local role ezcare_e3_read" in data
    assert b"selection_private.hybrid" in data


def test_invalid_cli_request_is_sanitized(tmp_path):
    args = SimpleNamespace(
        data_root=tmp_path,
        selection_action="lookup",
        topic="secret-canary",
        query="canary",
        path="illegal",
        mode="offline_candidate",
        aspect=None,
        collection=[],
    )
    with pytest.raises(KnowledgeError) as error:
        cli.run(args)
    assert "secret-canary" not in str(error.value)
