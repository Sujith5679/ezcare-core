"""E3.1 synthetic executor, exact approval, scope and resource regressions."""

import math
import os
import sys
import time
from types import SimpleNamespace

import pytest
import test_selective_knowledge as selection_fixtures
from test_selective_knowledge import run_indexed

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.selection import (
    execution,
    execution_cli,
    execution_db,
)
from ezcare_core.knowledge.selection import (
    execution_manifest as manifests,
)
from ezcare_core.knowledge.selection import execution_resources as resources
from ezcare_core.knowledge.selection.execution_worker import run as fixture_worker
from ezcare_core.knowledge.selection.retrieval import OfflineRequest

indexed_fixture = selection_fixtures.indexed_fixture


@pytest.fixture
def batch_fixture(tmp_path):
    texts = ["SYNTHETIC FIXTURE: marker " + str(i) for i in range(5)]
    children = [
        {"chunk_id": digest(str(i).encode()), "text_sha256": digest(t.encode()), "tokens": 8}
        for i, t in enumerate(texts)
    ]
    value = {
        "model": {"fixture": True},
        "tokenizer": {"fixture": True},
        "runtime": {"fixture": True},
        "children": children,
        "limits": {
            "maximum_children": 5,
            "maximum_embedding_tokens": 40,
            "batch_size": 2,
            "maximum_new_vector_bytes": 5 * 1544,
            "wall_time_minutes": 30,
            "maximum_process_memory_bytes": 2 * 1024**3,
            "maximum_working_storage_bytes": 512 * 1024**2,
        },
    }
    checkpoint = execution.Checkpoint(
        tmp_path / "vectors.sqlite3", digest(canonical(value)), value["limits"]
    )

    def worker(batch, inputs, deadline):
        return fixture_worker(
            {"kind": "fixture", "texts": inputs, "tokens": [c["tokens"] for c in batch]}
        ), {"seconds": 0.01, "peak_tree_bytes": 32 * 1024**2}

    try:
        yield (
            value,
            dict(zip((c["chunk_id"] for c in children), texts, strict=True)),
            checkpoint,
            worker,
        )
    finally:
        checkpoint.close()


@pytest.mark.parametrize("phase", ["embed", "stage", "activate", "rollback", "smoke"])
def test_no_approval_stops_before_any_model_or_database_attempt(tmp_path, monkeypatch, phase):
    def forbidden(*_args, **_kwargs):
        pytest.fail("Unapproved operation reached dependencies")

    monkeypatch.setattr(manifests, "validate", forbidden)
    args = SimpleNamespace(
        data_root=tmp_path, execution_action=phase, manifest_sha=manifests.HISTORICAL
    )
    with pytest.raises(KnowledgeError, match="approval"):
        execution_cli.run(args)


@pytest.mark.parametrize(
    "mutation", ["wrong_checksum", "wrong_scope", "unconfirmed", "wrong_actor"]
)
def test_approval_is_exact_and_scope_specific(tmp_path, mutation):
    checksum = "a" * 64
    path = execution.approval_path(tmp_path, checksum)
    path.parent.mkdir(parents=True)
    receipt = {
        "manifest_sha256": checksum,
        "scopes": ["embeddings"],
        "actor": "local_owner",
        "owner_confirmed": True,
    }
    if mutation == "wrong_checksum":
        receipt["manifest_sha256"] = "b" * 64
    if mutation == "wrong_scope":
        receipt["scopes"] = ["activate"]
    if mutation == "unconfirmed":
        receipt["owner_confirmed"] = False
    if mutation == "wrong_actor":
        receipt["actor"] = "model"
    path.write_bytes(canonical(receipt))
    with pytest.raises(KnowledgeError):
        execution.require_approval(tmp_path, checksum, "embeddings")


def test_authorize_requires_confirmation_and_never_expands_existing_scope(tmp_path, monkeypatch):
    monkeypatch.setattr(manifests, "validate", lambda *_: ({}, {}))
    checksum = "a" * 64
    with pytest.raises(KnowledgeError):
        execution.authorize(tmp_path, checksum, ["embeddings"])
    manifests.home(tmp_path).mkdir(parents=True)
    execution.authorize(tmp_path, checksum, ["embeddings"], owner_confirmed=True)
    with pytest.raises(KnowledgeError):
        execution.authorize(tmp_path, checksum, ["embeddings", "activate"], owner_confirmed=True)
    assert execution.require_approval(tmp_path, checksum, "embeddings")["scopes"] == ["embeddings"]
    with pytest.raises(KnowledgeError):
        execution.require_approval(tmp_path, checksum, "stage")


@pytest.mark.parametrize(
    "kind", ["dimension", "nan", "inf", "zero", "not_normalized", "boolean", "overflow"]
)
def test_invalid_vectors_are_rejected(kind):
    row = [1.0] + [0.0] * 383
    if kind == "dimension":
        row.pop()
    if kind == "nan":
        row[0] = math.nan
    if kind == "inf":
        row[0] = math.inf
    if kind == "zero":
        row[0] = 0
    if kind == "not_normalized":
        row[0] = 2
    if kind == "boolean":
        row[0] = True
    if kind == "overflow":
        row[0] = 1e300
    with pytest.raises(KnowledgeError):
        execution.checked_vector(row)


def test_float32_binary_identity_is_deterministic():
    value = [1 / math.sqrt(384)] * 384
    first = execution.checked_vector(value)
    assert first == execution.checked_vector(value) and len(first[0]) == 1536


def test_interrupted_run_resumes_and_replay_makes_zero_worker_calls(batch_fixture):
    value, texts, checkpoint, worker = batch_fixture
    calls = 0

    def interrupted(batch, inputs, deadline):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise KnowledgeError("Synthetic worker outage")
        return worker(batch, inputs, deadline)

    with pytest.raises(KnowledgeError):
        execution.run_batches(
            value, texts, checkpoint, validate_current=lambda: None, worker=interrupted
        )
    assert len(checkpoint.existing(value["children"], value)) == 2
    result = execution.run_batches(
        value, texts, checkpoint, validate_current=lambda: None, worker=worker
    )
    assert (
        result["created"] == 3 and result["reused"] == 2 and result["vector_payload_bytes"] == 7720
    )

    def forbidden(*_):
        pytest.fail("Idempotent resume attempted new embeddings")

    replay = execution.run_batches(
        value, texts, checkpoint, validate_current=lambda: None, worker=forbidden
    )
    assert replay["created"] == 0 and replay["reused"] == 5


@pytest.mark.parametrize(
    "when",
    [
        "before",
        "after_worker",
        "authority_after_worker",
        "timeout_after_worker",
        "memory",
        "invalid_tokens",
        "invalid_vector",
    ],
)
def test_unverified_or_cancelled_batch_never_commits(batch_fixture, when):
    value, texts, checkpoint, worker = batch_fixture
    state = {"cancelled": when == "before", "validations": 0}

    def validate():
        state["validations"] += 1
        if when == "authority_after_worker" and state["validations"] == 2:
            raise KnowledgeError("Permission withdrawn")

    def result(batch, inputs, deadline):
        answer, usage = worker(batch, inputs, deadline)
        if when == "after_worker":
            state["cancelled"] = True
        if when == "timeout_after_worker":
            checkpoint.deadline = time.time() - 1
        if when == "memory":
            usage["peak_tree_bytes"] = value["limits"]["maximum_process_memory_bytes"] + 1
        if when == "invalid_tokens":
            answer["tokens"] = [999] * len(batch)
        if when == "invalid_vector":
            answer["vectors"][0] = [0] * 384
        return answer, usage

    with pytest.raises(KnowledgeError):
        execution.run_batches(
            value,
            texts,
            checkpoint,
            validate_current=validate,
            worker=result,
            cancelled=lambda: state["cancelled"],
        )
    assert checkpoint.db.execute("select count(*) from vectors").fetchone()[0] == 0


@pytest.mark.parametrize("change", ["input", "blob", "checksum", "identity", "foreign_child"])
def test_corrupt_or_foreign_checkpoint_cannot_resume(batch_fixture, change):
    value, texts, checkpoint, worker = batch_fixture
    execution.run_batches(value, texts, checkpoint, validate_current=lambda: None, worker=worker)
    field = {
        "input": "input_sha",
        "blob": "data",
        "checksum": "sha",
        "identity": "identity",
        "foreign_child": "child",
    }[change]
    altered = b"corrupt" if change == "blob" else "f" * 64
    checkpoint.db.execute(
        f"update vectors set {field}=? where child=?", (altered, value["children"][0]["chunk_id"])
    )
    checkpoint.db.commit()
    with pytest.raises((KnowledgeError, ValueError)):
        checkpoint.existing(value["children"], value)


def test_deadline_is_not_reset_by_resume(batch_fixture):
    value, _, checkpoint, _ = batch_fixture
    original = checkpoint.deadline
    reopened = execution.Checkpoint(
        checkpoint.path, checkpoint.checksum, value["limits"], started=time.time() + 3600
    )
    try:
        assert reopened.deadline == original
    finally:
        reopened.close()


@pytest.mark.parametrize("limit", ["token", "vector", "working_storage", "deadline"])
def test_caps_stop_execution(batch_fixture, limit):
    value, texts, checkpoint, worker = batch_fixture
    if limit == "token":
        value["limits"]["maximum_embedding_tokens"] = 1
    if limit == "vector":
        value["limits"]["maximum_new_vector_bytes"] = 1
    if limit == "working_storage":
        value["limits"]["maximum_working_storage_bytes"] = 1
    if limit == "deadline":
        checkpoint.deadline = time.time() - 1
    with pytest.raises(KnowledgeError):
        execution.run_batches(
            value, texts, checkpoint, validate_current=lambda: None, worker=worker
        )
    assert checkpoint.db.execute("select count(*) from vectors").fetchone()[0] == 0


def test_checkpoint_rejects_different_executable(batch_fixture):
    value, _, checkpoint, _ = batch_fixture
    with pytest.raises(KnowledgeError):
        execution.Checkpoint(checkpoint.path, "f" * 64, value["limits"])


def test_rerun_cannot_replace_existing_valid_vector(batch_fixture):
    value, texts, checkpoint, worker = batch_fixture
    execution.run_batches(value, texts, checkpoint, validate_current=lambda: None, worker=worker)
    with pytest.raises(KnowledgeError):
        checkpoint.commit_batch(value["children"][:1], [[1.0] + [0.0] * 383], value)


@pytest.mark.parametrize("path", ["dense", "lexical", "hybrid"])
def test_topic_aspect_and_eligible_ids_are_bound_before_ranking(indexed_fixture, path):
    result = run_indexed(
        indexed_fixture, OfflineRequest(topic="fever", path=path, aspects=("precautions",))
    )
    assert result["outcome"] == "candidate_evidence"
    for request in indexed_fixture[-1]:
        assert request["focus"] == "fever"
        assert request["aspects"] == ("precautions",)
        assert request["associations"] == [indexed_fixture[2].id]


def test_backend_cannot_return_unrequested_association(indexed_fixture):
    indexed_fixture[3]["association_ids"] = ["0" * 64]
    result = run_indexed(
        indexed_fixture, OfflineRequest(topic="fever", path="hybrid", aspects=("precautions",))
    )
    assert result["results"] == {} and not result["source_context"]


def test_rejected_only_pool_makes_no_ranking_calls(indexed_fixture):
    from ezcare_core.knowledge.structured.store import Store

    root, _, association, _, _, calls = indexed_fixture
    with Store(root, writable=True) as store:
        revision = store.evidence(association.evidence)[2]
        store.review(association.id, "reject", "wrong_topic", revision, confirmed=True)
    run_indexed(
        indexed_fixture, OfflineRequest(topic="fever", path="dense", aspects=("precautions",))
    )
    assert not calls


def test_all_critical_execution_dependencies_are_pinned():
    pins = manifests.implementation_pins()
    required = [
        "src/ezcare_core/knowledge/selection/execution.py",
        "src/ezcare_core/knowledge/selection/retrieval.py",
        "src/ezcare_core/knowledge/structured/authority.py",
        "src/ezcare_core/knowledge/pilot_db.py",
        "src/ezcare_core/knowledge/benchmark_dense.py",
        "scripts/run_selective_execution.py",
        "tools/embedding-benchmark/uv.lock",
        "supabase/images.lock.json",
        "data/registry/embedding-models.json",
        "supabase/experiments/e31_execution.sql",
    ]
    assert all(path in pins for path in required)


def test_installed_runtime_file_drift_changes_identity(tmp_path, monkeypatch):
    root = tmp_path / "core"
    base = tmp_path / "base"
    binary = root / "tools/embedding-benchmark/.venv/Scripts/python.exe"
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b"python")
    library = root / ".venv/Lib/site-packages/fake.py"
    library.parent.mkdir(parents=True)
    library.write_bytes(b"first")
    (base / "Lib").mkdir(parents=True)
    (base / "DLLs").mkdir()
    monkeypatch.setattr(manifests, "PROJECT_ROOT", root)
    monkeypatch.setattr(manifests, "python", lambda: binary)
    monkeypatch.setattr(
        manifests.subprocess,
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            stdout=canonical({"base": str(base), "python": "fixture", "packages": {}})
        ),
    )
    first = manifests.runtime_identity()
    library.write_bytes(b"changed")
    second = manifests.runtime_identity()
    assert first["installed_tree_sha256"] != second["installed_tree_sha256"]


def test_expired_database_deadline_never_calls_transport(monkeypatch):
    monkeypatch.setattr(
        execution_db,
        "sql",
        lambda *_args, **_kwargs: pytest.fail("Expired DB call reached transport"),
    )
    with pytest.raises(KnowledgeError):
        execution_db.call("stage", [{}], deadline=time.time() - 1)


def test_worker_rejects_unapproved_medical_kind_before_model_import(tmp_path):
    with pytest.raises(KnowledgeError):
        fixture_worker(
            {"kind": "medical_batch", "data_root": str(tmp_path), "manifest_sha256": "a" * 64}
        )


def test_nonclinical_model_probe_cannot_accept_arbitrary_content():
    with pytest.raises(ValueError):
        fixture_worker(
            {
                "kind": "fixture_model",
                "texts": ["unapproved medical-content canary"],
                "data_root": "unused",
            }
        )


@pytest.mark.skipif(os.name != "nt", reason="Reviewed Windows Job Object boundary")
@pytest.mark.parametrize("reason", ["deadline", "parent_memory", "cancelled", "hard_job_memory"])
def test_real_subprocess_resource_boundary(tmp_path, reason):
    limit = 2 * 1024**3
    deadline = time.time() + 0.2
    command = [sys.executable, "-B", "-c", "import time;time.sleep(3)"]

    def cancelled():
        return False

    if reason == "parent_memory":
        limit = 1
    if reason == "cancelled":

        def cancelled():
            return True

    if reason == "hard_job_memory":
        limit = resources.memory_bytes() + 64 * 1024**2
        deadline = time.time() + 10
        command = [
            sys.executable,
            "-B",
            "-c",
            "import time;time.sleep(0.1);data=bytearray(256*1024*1024)",
        ]
    with pytest.raises(KnowledgeError):
        resources.run_worker(
            command,
            {},
            deadline=deadline,
            memory_limit=limit,
            storage_path=tmp_path,
            storage_limit=512 * 1024**2,
            cancelled=cancelled,
        )


def test_worker_bootstrap_blocks_network_before_outbound_attempt():
    import importlib.util

    from ezcare_core.knowledge.registry import PROJECT_ROOT

    spec = importlib.util.spec_from_file_location(
        "selective_worker_bootstrap", PROJECT_ROOT / "scripts/run_selective_execution.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for event in ("socket.connect", "socket.getaddrinfo", "socket.sendto", "socket.bind"):
        with pytest.raises(PermissionError):
            module.deny_network(event, ())


@pytest.mark.parametrize("mutation", ["runtime", "after_check", "checksum", "fixture"])
def test_medical_batch_requires_exact_pre_and_post_runtime_receipt(batch_fixture, mutation):
    value, texts, checkpoint, worker = batch_fixture
    value["dataset"] = "medical_candidate"

    def bad_receipt(batch, inputs, deadline):
        result, usage = worker(batch, inputs, deadline)
        result.update(
            runtime_identity=value["runtime"],
            runtime_verified_before_after=True,
            manifest_sha256=checkpoint.checksum,
            fixture=False,
        )
        if mutation == "runtime":
            result["runtime_identity"] = {}
        if mutation == "after_check":
            result["runtime_verified_before_after"] = False
        if mutation == "checksum":
            result["manifest_sha256"] = "0" * 64
        if mutation == "fixture":
            result["fixture"] = True
        return result, usage

    with pytest.raises(KnowledgeError, match="runtime"):
        execution.run_batches(
            value, texts, checkpoint, validate_current=lambda: None, worker=bad_receipt
        )
    assert checkpoint.db.execute("select count(*) from vectors").fetchone()[0] == 0


def source_validation_fixture(indexed_fixture, monkeypatch, *, final_failure=False):
    from test_structured_knowledge import fake_authority

    from ezcare_core.knowledge.structured.store import Store

    root, values, association, _, _, _ = indexed_fixture
    record = values[0][0]
    text = values[0][4][2]
    child = {
        "chunk_id": "1" * 64,
        "document_id": record.source.document_id,
        "source_version": record.source.source_version,
        "section": 2,
        "start": 0,
        "end": len(text),
        "parent_start": 0,
        "parent_end": len(text),
        "text_sha256": record.span_hash,
        "required_context": [{"evidence": record.id, "sections": record.context.section_hashes}],
    }
    with Store(root) as store:
        queue = store.queue()
    value = {
        "review_generation": digest(canonical(queue)),
        "sources": [{"source": record.source.model_dump(), "quality_hash": record.quality_hash}],
        "children": [child, child | {"chunk_id": "2" * 64}],
    }
    base = fake_authority(values, final_fail=final_failure)

    class Access(base):
        inspections = 0

        def load(self, source, quality_hash):
            source = type(record.source).model_validate(source)
            return super().load(source, quality_hash)

        def inspect(self, *args, **kwargs):
            type(self).inspections += 1
            return super().inspect(*args, **kwargs)

    monkeypatch.setattr(manifests, "Authority", Access)
    monkeypatch.setattr(manifests, "validate_inputs", lambda *_: None)
    return root, value, Access, association


def test_source_deduplication_is_request_local_and_bindings_are_preserved(
    indexed_fixture, monkeypatch
):
    root, value, access, association = source_validation_fixture(indexed_fixture, monkeypatch)
    bindings, _ = manifests.source_inputs(root, value)
    assert len(bindings) == 2 and {b["association"] for b in bindings} == {association.id}
    assert access.inspections == 1
    repeated, _ = manifests.source_inputs(root, value)
    assert repeated == bindings and access.inspections == 2


def test_source_deduplication_does_not_skip_association_permission_checks(
    indexed_fixture, monkeypatch
):
    root, value, _, _ = source_validation_fixture(indexed_fixture, monkeypatch)
    count = 0
    original = manifests.permit

    def denied_second(*args, **kwargs):
        nonlocal count
        count += 1
        if count == 2:
            raise KnowledgeError("Association permission changed")
        return original(*args, **kwargs)

    monkeypatch.setattr(manifests, "permit", denied_second)
    with pytest.raises(KnowledgeError):
        manifests.source_inputs(root, value)


def test_source_deduplication_still_performs_fresh_final_authority_check(
    indexed_fixture, monkeypatch
):
    root, value, _, _ = source_validation_fixture(indexed_fixture, monkeypatch, final_failure=True)
    with pytest.raises(KnowledgeError):
        manifests.source_inputs(root, value)


def test_batch_dependency_checks_surround_worker_and_full_check_finishes_run(batch_fixture):
    value, texts, checkpoint, worker = batch_fixture
    events = []

    def checked_worker(*args):
        events.append("worker")
        return worker(*args)

    execution.run_batches(
        value,
        texts,
        checkpoint,
        validate_current=lambda: events.append("full"),
        validate_batch=lambda batch: events.append(tuple(c["chunk_id"] for c in batch)),
        worker=checked_worker,
    )
    assert events[-1] == "full"
    for i, event in enumerate(events):
        if event == "worker":
            assert isinstance(events[i - 1], tuple) and events[i - 1] == events[i + 1]


def test_batch_dependency_revocation_discards_worker_output(batch_fixture):
    value, texts, checkpoint, worker = batch_fixture
    checks = 0

    def check(batch):
        nonlocal checks
        checks += 1
        if checks == 2:
            raise KnowledgeError("Fresh source permission revoked")

    with pytest.raises(KnowledgeError):
        execution.run_batches(
            value,
            texts,
            checkpoint,
            validate_current=lambda: None,
            validate_batch=check,
            worker=worker,
        )
    assert checkpoint.db.execute("select count(*) from vectors").fetchone()[0] == 0


def test_source_local_order_retains_exact_children_and_input_texts(batch_fixture):
    value, texts, checkpoint, worker = batch_fixture
    for i, child in enumerate(value["children"]):
        child["document_id"] = "synthetic:doc-" + str(i % 2)
    seen = []

    def collect(batch, inputs, deadline):
        seen.extend(c["chunk_id"] for c in batch)
        assert inputs == [texts[c["chunk_id"]] for c in batch]
        return worker(batch, inputs, deadline)

    execution.run_batches(value, texts, checkpoint, validate_current=lambda: None, worker=collect)
    assert seen == [
        c["chunk_id"]
        for c in sorted(value["children"], key=lambda c: (c["document_id"], c["chunk_id"]))
    ]
    assert len(checkpoint.existing(value["children"], value)) == 5


@pytest.mark.parametrize("changed", [False, True])
def test_isolated_mock_worker_checks_runtime_after_encoding(
    batch_fixture, monkeypatch, tmp_path, changed
):
    from ezcare_core.knowledge import benchmark_dense

    value, texts, checkpoint, _ = batch_fixture
    for child in value["children"]:
        child["document_id"] = "synthetic:doc"
    home = manifests.home(tmp_path)
    home.mkdir(parents=True)
    (home / "executable-manifest.json").write_bytes(canonical(value))
    events = []
    monkeypatch.setattr(execution, "require_approval", lambda *args: events.append("approval"))

    def validate(*args, **kwargs):
        assert kwargs["check_runtime"] is True
        assert kwargs["documents"] == ("synthetic:doc",)
        events.append("validate")
        return value, texts

    class Encoder:
        def __init__(self, *args):
            events.append("load")

        def lengths(self, *args):
            return [8]

        def encode(self, *args):
            events.append("encode")
            return SimpleNamespace(tolist=lambda: [[1 / math.sqrt(384)] * 384])

        def release(self):
            events.append("release")

    monkeypatch.setattr(manifests, "validate", validate)
    monkeypatch.setattr(manifests, "runtime_identity", lambda: {} if changed else value["runtime"])
    monkeypatch.setattr(benchmark_dense, "DenseEncoder", Encoder)
    child = value["children"][0]
    payload = {
        "kind": "medical_batch",
        "data_root": str(tmp_path),
        "manifest_sha256": checkpoint.checksum,
        "children": [child["chunk_id"]],
        "texts": [texts[child["chunk_id"]]],
        "tokens": [8],
    }
    if changed:
        with pytest.raises(ValueError, match="runtime changed"):
            fixture_worker(payload)
    else:
        result = fixture_worker(payload)
        execution.check_runtime_receipt(value, result, checkpoint.checksum)
    assert events == ["approval", "validate", "load", "encode", "release"]
