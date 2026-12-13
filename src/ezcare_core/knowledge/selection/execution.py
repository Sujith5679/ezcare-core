"""Approval-bound, interruption-safe local embedding executor. No implicit authorization."""

import json
import math
import sqlite3
import struct
import time

from filelock import FileLock

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from . import execution_manifest as manifests
from .execution_resources import directory_bytes, run_worker


def approval_path(root, checksum):
    if len(checksum) != 64 or any(c not in "abcdef0123456789" for c in checksum):
        raise KnowledgeError("Invalid approval checksum.")
    return manifests.home(root) / ("approval-" + checksum + ".json")


def authorize(root, checksum, scopes, *, owner_confirmed=False):
    """Owner-operated only. Never called by prepare, fixtures, validation or resume."""
    if not owner_confirmed or not scopes or set(scopes) - set(manifests.SCOPES):
        raise KnowledgeError(
            "Separate explicit owner approval of checksum and execution scope is required."
        )
    manifests.validate(root, checksum)
    receipt = {
        "manifest_sha256": checksum,
        "scopes": sorted(set(scopes)),
        "actor": "local_owner",
        "owner_confirmed": True,
        "authorized_at_epoch": time.time(),
    }
    path = approval_path(root, checksum)
    if path.exists():
        old = json.loads(path.read_bytes())
        if set(old["scopes"]) != set(receipt["scopes"]):
            raise KnowledgeError(
                "Existing approval scope differs; never silently expand authorization."
            )
        return old
    _write(path, canonical(receipt))
    return receipt


def require_approval(root, checksum, scope):
    try:
        receipt = json.loads(approval_path(root, checksum).read_bytes())
    except (OSError, ValueError):
        raise KnowledgeError(
            "No explicit owner approval exists for this executable checksum and scope."
        ) from None
    if (
        receipt.get("manifest_sha256") != checksum
        or receipt.get("owner_confirmed") is not True
        or receipt.get("actor") != "local_owner"
        or scope not in receipt.get("scopes", [])
    ):
        raise KnowledgeError(
            "Owner approval does not authorize this exact checksum and execution scope."
        )
    return receipt


def checked_vector(values):
    if len(values) != 384 or any(
        isinstance(v, bool)
        or not isinstance(v, (int, float))
        or abs(v) > 1.001
        or not math.isfinite(v)
        for v in values
    ):
        raise KnowledgeError("Embedding dimensions or finite-value checks failed.")
    try:
        data = struct.pack(">384f", *values)
    except (OverflowError, struct.error):
        raise KnowledgeError("Embedding float32 validation failed.") from None
    floats = struct.unpack(">384f", data)
    norm = math.sqrt(sum(v * v for v in floats))
    if any(not math.isfinite(v) for v in floats) or abs(norm - 1) > 0.001:
        raise KnowledgeError("Embedding normalization check failed.")
    return data, digest(data)


def input_identity(value, child):
    return digest(
        canonical(
            [
                value["model"],
                value["tokenizer"],
                value["runtime"],
                child["chunk_id"],
                child["text_sha256"],
            ]
        )
    )


def check_runtime_receipt(value, result, checksum):
    if (
        result.get("manifest_sha256") != checksum
        or result.get("runtime_identity") != value["runtime"]
        or result.get("runtime_verified_before_after") is not True
        or result.get("fixture") is not False
    ):
        raise KnowledgeError(
            "Worker did not verify the approved runtime before and after the batch."
        )


class Checkpoint:
    def __init__(self, path, checksum, limits, *, started=None, existing_only=False):
        self.path, self.checksum, self.limits = path, checksum, limits
        if existing_only and not path.is_file():
            raise KnowledgeError(
                "An existing embedding checkpoint is required; no new deadline may be created."
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = (
            sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)
            if existing_only
            else sqlite3.connect(path)
        )
        self.db.execute("pragma synchronous=full")
        self.db.execute("pragma max_page_count=131072")
        self.db.executescript(
            "create table if not exists meta(checksum text primary key,deadline real not null);"
            "create table if not exists vectors(child text primary key,input_sha text not null,data blob not null,sha text not null,identity text not null);"
        )
        row = self.db.execute("select checksum,deadline from meta").fetchone()
        if row and row[0] != checksum:
            self.db.close()
            raise KnowledgeError("Checkpoint belongs to a different executable manifest.")
        if not row:
            if existing_only:
                self.db.close()
                raise KnowledgeError("The existing execution deadline is missing; reset denied.")
            self.db.execute(
                "insert into meta values(?,?)",
                (
                    checksum,
                    (time.time() if started is None else started)
                    + limits["wall_time_minutes"] * 60,
                ),
            )
            self.db.commit()
        self.deadline = self.db.execute("select deadline from meta").fetchone()[0]

    def close(self):
        self.db.close()

    def check_deadline(self):
        if not math.isfinite(self.deadline) or time.time() >= self.deadline:
            raise KnowledgeError("Cumulative execution deadline exhausted; reset denied.")

    def existing(self, children, value):
        expected = {c["chunk_id"]: c for c in children}
        cached = {}
        for child, input_sha, data, sha, identity in self.db.execute("select * from vectors"):
            if (
                child not in expected
                or input_sha != input_identity(value, expected[child])
                or len(data) != 1536
                or digest(data) != sha
            ):
                raise KnowledgeError("Checkpoint contains foreign, stale or corrupt vectors.")
            checked_vector(struct.unpack(">384f", data))
            if identity != digest(
                (self.checksum + "|" + child + "|" + input_sha + "|" + sha).encode()
            ):
                raise KnowledgeError("Checkpoint vector identity mismatch.")
            cached[child] = {
                "input_sha": input_sha,
                "data": data,
                "binary_sha": sha,
                "identity": identity,
            }
        if len(cached) * 1544 > self.limits["maximum_new_vector_bytes"]:
            raise KnowledgeError("Checkpoint vector payload exceeds authorization.")
        return cached

    def commit_batch(self, children, vectors, value):
        self.check_deadline()
        if len(vectors) != len(children):
            raise KnowledgeError("Worker output count mismatch.")
        rows = []
        for child, vector in zip(children, vectors, strict=True):
            data, sha = checked_vector(vector)
            input_sha = input_identity(value, child)
            identity = digest(
                (self.checksum + "|" + child["chunk_id"] + "|" + input_sha + "|" + sha).encode()
            )
            rows.append((child["chunk_id"], input_sha, data, sha, identity))
        with self.db:
            self.check_deadline()
            for row in rows:
                previous = self.db.execute(
                    "select input_sha,data,sha,identity from vectors where child=?", (row[0],)
                ).fetchone()
                if previous and tuple(previous) != row[1:]:
                    raise KnowledgeError("Non-idempotent vector replay denied.")
                self.db.execute("insert or ignore into vectors values(?,?,?,?,?)", row)
            count = self.db.execute("select count(*) from vectors").fetchone()[0]
            if (
                count > self.limits["maximum_children"]
                or count * 1544 > self.limits["maximum_new_vector_bytes"]
            ):
                raise KnowledgeError("Authorized vector count/storage limit exceeded.")
            self.check_deadline()


def run_batches(
    value,
    texts,
    checkpoint,
    *,
    validate_current,
    worker,
    cancelled=lambda: False,
    validate_batch=None,
):
    children = value["children"]
    limits = value["limits"]
    if (
        len(children) > limits["maximum_children"]
        or len(children) * 1544 > limits["maximum_new_vector_bytes"]
    ):
        raise KnowledgeError("Proposed vector computation exceeds authorized payload/count caps.")
    existing = checkpoint.existing(children, value)
    # Keep each bounded batch's complete document/context closure small without
    # changing the approved children, input identities or per-association checks.
    pending = sorted(
        (c for c in children if c["chunk_id"] not in existing),
        key=lambda c: (c.get("document_id", ""), c["chunk_id"]),
    )
    peak = 0
    seconds = 0
    created = 0
    if directory_bytes(checkpoint.path.parent) > limits["maximum_working_storage_bytes"]:
        raise KnowledgeError("Working storage exceeds authorized cap.")
    for start in range(0, len(pending), limits["batch_size"]):
        if cancelled() or time.time() >= checkpoint.deadline:
            raise KnowledgeError("Execution cancelled or cumulative wall-clock deadline exhausted.")
        batch = pending[start : start + limits["batch_size"]]
        check = (lambda batch=batch: validate_batch(batch)) if validate_batch else validate_current
        check()
        checkpoint.check_deadline()
        if sum(c["tokens"] for c in children) > limits["maximum_embedding_tokens"]:
            raise KnowledgeError("Embedding token budget exceeded.")
        result, usage = worker(batch, [texts[c["chunk_id"]] for c in batch], checkpoint.deadline)
        if value.get("dataset") == "medical_candidate":
            check_runtime_receipt(value, result, checkpoint.checksum)
        if result.get("tokens") != [c["tokens"] for c in batch]:
            raise KnowledgeError("Worker token receipts differ from approved inputs.")
        if cancelled() or time.time() >= checkpoint.deadline:
            raise KnowledgeError("Completed batch discarded after cancellation/deadline.")
        if usage["peak_tree_bytes"] > limits["maximum_process_memory_bytes"]:
            raise KnowledgeError("Worker memory cap exceeded.")
        check()
        checkpoint.check_deadline()
        checkpoint.commit_batch(batch, result["vectors"], value)
        if directory_bytes(checkpoint.path.parent) > limits["maximum_working_storage_bytes"]:
            raise KnowledgeError(
                "Working-storage cap reached after checkpoint commit; no staging permitted."
            )
        peak = max(peak, usage["peak_tree_bytes"])
        seconds += usage["seconds"]
        created += len(batch)
    validate_current()
    if cancelled():
        raise KnowledgeError("Execution cancelled during final validation.")
    checkpoint.check_deadline()
    return {
        "created": created,
        "reused": len(existing),
        "total": len(children),
        "vector_payload_bytes": len(children) * 1544,
        "worker_seconds": seconds,
        "peak_tree_bytes": peak,
        "deadline_epoch": checkpoint.deadline,
        "clinical_approvals": 0,
    }


def execute(root, checksum, *, cancelled=lambda: False):
    started = time.time()
    require_approval(root, checksum, "embeddings")
    value, texts = manifests.validate(root, checksum, with_text=True)
    target = manifests.home(root) / ("run-" + checksum)
    target.mkdir(parents=True, exist_ok=True)
    with FileLock(target / "executor.lock", timeout=0):
        checkpoint = Checkpoint(
            target / "vectors.sqlite3", checksum, value["limits"], started=started
        )
        try:

            def current():
                require_approval(root, checksum, "embeddings")
                # The isolated worker checks every runtime byte before AND after inference.
                # Parent independently retains all code/model/source/review checks per batch.
                manifests.validate(root, checksum, check_runtime=False)

            def current_batch(batch):
                require_approval(root, checksum, "embeddings")
                manifests.validate(
                    root,
                    checksum,
                    check_runtime=False,
                    documents=tuple({c["document_id"] for c in batch}),
                )

            def worker(batch, inputs, deadline):
                payload = {
                    "kind": "medical_batch",
                    "manifest_sha256": checksum,
                    "data_root": str(root),
                    "children": [c["chunk_id"] for c in batch],
                    "texts": inputs,
                    "tokens": [c["tokens"] for c in batch],
                }
                return run_worker(
                    [
                        str(manifests.python()),
                        "-B",
                        str(PROJECT_ROOT / "scripts/run_selective_execution.py"),
                    ],
                    payload,
                    deadline=deadline,
                    memory_limit=value["limits"]["maximum_process_memory_bytes"],
                    storage_path=target,
                    storage_limit=value["limits"]["maximum_working_storage_bytes"],
                    cancelled=cancelled,
                )

            result = run_batches(
                value,
                texts,
                checkpoint,
                validate_current=current,
                validate_batch=current_batch,
                worker=worker,
                cancelled=cancelled,
            )
            manifests.validate(root, checksum, check_runtime=True)
            if time.time() >= checkpoint.deadline:
                raise KnowledgeError(
                    "Final validation exceeded the cumulative execution deadline; no activation permitted."
                )
            result.update(
                manifest_sha256=checksum,
                wall_seconds=time.time() - started,
                status="embeddings_complete_not_activated",
            )
            _write(target / "embedding-results.json", canonical(result))
            return result
        finally:
            checkpoint.close()
