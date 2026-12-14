"""Natural-language query support in the accepted local DenseEncoder runtime."""

import json
import math
import sqlite3
import time

from filelock import FileLock

from ..benchmark_dense import DenseEncoder
from ..documents import canonical, digest
from ..registry import KnowledgeError
from .authorization import home, require_receipt, validate


def checked(values, dimension):
    if len(values) != dimension or any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in values
    ):
        raise KnowledgeError("Invalid natural-query embedding dimensions or values.")
    if abs(math.sqrt(sum(v * v for v in values)) - 1) > 0.001:
        raise KnowledgeError("Natural-query embedding is not normalized.")
    return values


def claim_inputs(root, checksum, phase_id, receipt, inputs):
    """Claim each reserved query once, before any model is opened."""
    path = home(root) / ("queries-" + checksum + "-" + phase_id) / "queries.sqlite3"
    if not path.is_file():
        raise KnowledgeError("Query inputs have no bounded parent reservation.")
    with sqlite3.connect(path) as db:
        db.execute("begin immediate")
        if db.execute("select payload from meta").fetchall() != [(canonical(receipt).decode(),)]:
            raise KnowledgeError("Query reservation approval/deadline changed.")
        for row in inputs:
            changed = db.execute(
                "update queries set state='encoding' where id=? and state='reserved'", (row["id"],)
            ).rowcount
            if changed != 1:
                raise KnowledgeError("Query input was already consumed or never reserved.")


def encode_batch(
    root,
    manifest,
    checksum,
    phase_id,
    inputs,
    *,
    encoder_factory=DenseEncoder,
    verify=validate,
    profile=None,
):
    """Worker-side only. The bounded parent launch supplies process containment.

    Inputs must equal a contiguous slice of the separately approved query plan;
    query text is never fetched from a stored passage vector or passage cache.
    """
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
    if not inputs or len(inputs) > phase["batch_size"]:
        raise KnowledgeError("Query batch exceeds the approved size.")
    planned = phase["query_inputs"]
    allowed = {row["id"]: row for row in planned}
    if len({row["id"] for row in inputs}) != len(inputs) or any(
        allowed.get(row["id"]) != row for row in inputs
    ):
        raise KnowledgeError(
            "Query text or identity is outside the approved natural-language plan."
        )
    claim_inputs(root, checksum, phase_id, receipt, inputs)
    verify(root, checksum, profile=profile)
    name = phase["model"]
    model = manifest["models"][name]
    encoder = encoder_factory(root, name, phase["cpu_threads"], execution="reference")
    try:
        pairs = [(row["query"], "") for row in inputs]
        lengths = encoder.lengths(pairs, "query")
        if (
            max(lengths) > model["profile"]["query_limit"]
            or sum(lengths) > phase["maximum_query_tokens"]
        ):
            raise KnowledgeError("Query token budget exceeded; no truncation permitted.")
        vectors = encoder.encode(pairs, "query").tolist()
        if len(vectors) != len(inputs):
            raise KnowledgeError("Query encoder returned an incomplete batch.")
        for vector in vectors:
            checked(vector, model["profile"]["dimension"])
        verify(root, checksum, profile=profile)
        require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
        if time.time() >= receipt["deadline_epoch"]:
            raise KnowledgeError("Query encoding completed after the fixed E4 deadline.")
        return {
            "kind": "natural_query",
            "model": name,
            "vectors": vectors,
            "ids": [row["id"] for row in inputs],
            "tokens": lengths,
            "manifest_sha256": checksum,
            "runtime_verified_before_after": True,
            "runtime": manifest["runtime"],
            "profile": model["profile"],
        }
    finally:
        encoder.release()


def generate_queries(root, checksum, phase_id, *, profile=None):
    """Explicitly approval-bound entry point; never invoked during preparation.

    Reservations commit before inference. Interrupted or failed reservations
    remain consumed, so a resume cannot silently exceed the approved count.
    """
    from ..registry import PROJECT_ROOT
    from ..selection.execution_manifest import python
    from ..selection.execution_resources import directory_bytes, run_worker

    manifest = validate(root, checksum, profile=profile)
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
    target = home(root) / ("queries-" + checksum + "-" + phase_id)
    target.mkdir(parents=True, exist_ok=True)
    with FileLock(target / "run.lock", timeout=0):
        with sqlite3.connect(target / "queries.sqlite3") as checkpoint:
            checkpoint.execute("create table if not exists meta(payload text not null)")
            checkpoint.execute(
                "create table if not exists queries(id text primary key, state text, payload text)"
            )
            meta = canonical(receipt).decode()
            saved = checkpoint.execute("select payload from meta").fetchall()
            if saved and saved != [(meta,)]:
                raise KnowledgeError(
                    "Cannot reset E4 authorization or its stored absolute deadline."
                )
            if not saved:
                checkpoint.execute("insert into meta values(?)", (meta,))
                checkpoint.commit()
            for offset in range(0, len(phase["query_inputs"]), phase["batch_size"]):
                batch = phase["query_inputs"][offset : offset + phase["batch_size"]]
                states = dict(checkpoint.execute("select id,state from queries"))
                todo = [row for row in batch if row["id"] not in states]
                if any(row["id"] in states and states[row["id"]] != "complete" for row in batch):
                    raise KnowledgeError(
                        "Interrupted query reservations require new explicit approval; no repeat encoding."
                    )
                if not todo:
                    continue
                require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
                checkpoint.executemany(
                    "insert into queries values(?,'reserved',null)", [(row["id"],) for row in todo]
                )
                checkpoint.commit()
                result, _ = run_worker(
                    [str(python()), "-I", "-B", str(PROJECT_ROOT / "scripts/run_e4_encoding.py")],
                    {
                        "data_root": str(root),
                        "manifest_sha256": checksum,
                        "phase": phase_id,
                        "inputs": todo,
                    },
                    deadline=receipt["deadline_epoch"],
                    memory_limit=phase["memory_bytes"],
                    storage_path=target,
                    storage_limit=phase["storage_bytes"],
                )
                if (
                    result.get("kind") != "natural_query"
                    or result.get("ids") != [row["id"] for row in todo]
                    or result.get("manifest_sha256") != checksum
                    or result.get("runtime") != manifest["runtime"]
                    or result.get("runtime_verified_before_after") is not True
                    or len(result.get("vectors", [])) != len(todo)
                ):
                    raise KnowledgeError("Natural-query worker receipt mismatch.")
                validate(root, checksum, profile=profile)
                require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
                for row, vector in zip(todo, result["vectors"], strict=True):
                    checked(vector, manifest["models"][phase["model"]]["profile"]["dimension"])
                    checkpoint.execute(
                        "update queries set state='complete',payload=? where id=?",
                        (
                            json.dumps(
                                {
                                    "vector": vector,
                                    "identity": digest(canonical(row)),
                                    "model": phase["model"],
                                    "kind": "natural_query",
                                    "vector_sha256": digest(canonical(vector)),
                                    "manifest_sha256": checksum,
                                    "runtime_sha256": digest(canonical(manifest["runtime"])),
                                }
                            ),
                            row["id"],
                        ),
                    )
                if (
                    time.time() >= receipt["deadline_epoch"]
                    or directory_bytes(target) > phase["storage_bytes"]
                ):
                    checkpoint.rollback()
                    raise KnowledgeError("E4 budget exhausted before query-vector commit.")
                checkpoint.commit()
    return {"query_vectors": len(phase["query_inputs"]), "passage_vectors": 0, "phase": phase_id}
