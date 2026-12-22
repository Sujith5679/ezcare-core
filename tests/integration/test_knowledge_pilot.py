import base64
import json
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge import pilot_cli, pilot_db, pilot_plan
from ezcare_core.knowledge.registry import KnowledgeError


def test_pilot_pins_only_the_approved_cohort():
    approved = pilot_plan.cohort()
    assert len(approved) == len(set(approved)) == 200
    assert "ncbi_bookshelf:nbk610445:ans" in approved


def test_model_registry_disambiguates_matching_dimensions_and_scoring():
    rows = pilot_plan.configs()
    assert {(r["id"], r["dimension"], r["metric"]) for r in rows} == {
        (pilot_plan.MODEL, 384, "cosine"),
        ("medcpt-768-reference", 768, "inner"),
        ("bge_m3-1024-reference", 1024, "cosine"),
        ("qwen3_embedding-384-reference", 384, "cosine"),
        ("qwen3_embedding-512-reference", 512, "cosine"),
        ("qwen3_embedding-1024-reference", 1024, "cosine"),
    }
    assert all(r["contract"]["artifacts"][0]["revision"] for r in rows)


def test_index_and_vector_keys_bind_layout_and_exact_text():
    model = pilot_plan.MODEL
    key = pilot_plan.identity
    layout = {"child": 384, "parent": 800, "overlap": 10}
    assert key(model, layout, "renal") == key(model, dict(reversed(list(layout.items()))), "renal")
    assert key(model, layout, "renal") != key(model, {**layout, "parent": 1000}, "renal")
    assert key(model, layout, "renal") != key(model, layout, "renal.")


def test_socket_argument_binds_payload_outside_the_sql(monkeypatch):
    request = {"action": "lexical", "query": "A child's fictional marker"}

    def capture(sql):
        bound = next(line[6:] for line in sql.splitlines() if line.startswith("\\bind "))
        assert json.loads(base64.b64decode(bound)) == request
        assert request["query"] not in sql
        assert "set local role ezcare_knowledge_read" in sql
        assert "decode($1" in sql
        return b"[]\n"

    monkeypatch.setattr(pilot_db, "sql", capture)
    assert pilot_db.call("read", [request]) == [[]]


def test_cli_rejects_results_if_live_authority_changes(monkeypatch, tmp_path):
    authority = iter(("before", "after"))
    monkeypatch.setattr(pilot_db, "verify_container", lambda: None)
    monkeypatch.setattr(pilot_plan, "authority", lambda root: next(authority))
    monkeypatch.setattr(pilot_db, "call", lambda *args: [[{"body": "held result"}]])
    request = SimpleNamespace(
        data_root=tmp_path,
        action="lexical",
        query="fictional query",
        k=3,
        **dict.fromkeys(pilot_cli.FILTERS),
    )
    with pytest.raises(KnowledgeError, match="changed"):
        pilot_cli.run(request)


@pytest.mark.parametrize(
    "state",
    ("privacy_review_required", "license_restricted", "withdrawn_or_superseded", "quarantined"),
)
def test_pilot_does_not_open_documents_with_a4_holds(state, monkeypatch, tmp_path):
    doc = "synthetic:held"
    reference = {"source_version": "fixture-v1"}
    finding = {"reference": reference, "eligibility": state, "eligibility_reasons": [state]}
    row = {"pipeline": pilot_plan.quality.VERSION, "payload_hash": "f" * 64}
    cursor = SimpleNamespace(fetchone=lambda: row)
    source_db = SimpleNamespace(execute=lambda *args: cursor)

    @contextmanager
    def snapshot(root):
        yield {"artifact_checksum": "a" * 64}, source_db, {doc: reference}

    monkeypatch.setattr(pilot_plan, "cohort", lambda: [doc])
    monkeypatch.setattr(pilot_plan.quality, "_payload", lambda _: finding)
    monkeypatch.setattr(pilot_plan.benchmark_corpus, "audited_snapshot", snapshot)
    monkeypatch.setattr(
        pilot_plan.benchmark_corpus,
        "_passages",
        lambda *args: pytest.fail("Pilot attempted to open held evidence."),
    )
    _, gates, docs, passages, skipped = pilot_plan._collect(tmp_path, True)
    assert not gates[0]["accepted"] and gates[0]["reasons"] == [state]
    assert not docs and not passages and skipped[state] == 1
