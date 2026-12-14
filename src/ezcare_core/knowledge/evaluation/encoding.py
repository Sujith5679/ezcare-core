"""Natural-language query support in the accepted local DenseEncoder runtime."""

import json
import math
import sqlite3
import time
from contextlib import closing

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


def query_payload(payload, item, manifest, checksum, phase):
    try:
        value = json.loads(payload)
        if (
            value["kind"] != "natural_query"
            or value["identity"] != digest(canonical(item))
            or value["model"] != phase["model"]
            or value["manifest_sha256"] != checksum
            or value["runtime_sha256"] != digest(canonical(manifest["runtime"]))
            or value["vector_sha256"] != digest(canonical(value["vector"]))
        ):
            raise ValueError()
        if "tokens" in item and value.get("tokens") != item["tokens"]:
            raise ValueError()
        return checked(value["vector"], manifest["models"][phase["model"]]["profile"]["dimension"])
    except (ValueError, KeyError, TypeError):
        raise KnowledgeError(
            "Query checkpoint payload is corrupt or belongs to another input."
        ) from None


def load_queries(root, manifest, checksum, phase, *, receipt=None, provenance_only=False):
    if "continuation" in manifest:
        from .continuation import verify_origin

        parent, _ = verify_origin(root, manifest)
        return load_queries(
            root,
            parent,
            manifest["continuation"]["parent_sha256"],
            parent["phases"][0],
            provenance_only=True,
        )
    path = home(root) / ("queries-" + checksum + "-" + phase["id"]) / "queries.sqlite3"
    if not path.is_file():
        raise KnowledgeError("Complete approved query checkpoint is required.")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("pragma query_only=on")
        metas = db.execute("select payload from meta").fetchall()
        if len(metas) != 1:
            raise KnowledgeError("Query checkpoint authorization is invalid.")
        source = json.loads(metas[0][0])
        # Historical validation establishes origin, never current execution permission.
        current, _ = require_receipt(
            root,
            manifest,
            checksum,
            phase["id"],
            "query_embeddings",
            now=source.get("started_at_epoch") if provenance_only else None,
        )
        if source != current:
            raise KnowledgeError("Query checkpoint receipt changed.")
        if (
            source.get("manifest_sha256") != checksum
            or source.get("phase") != phase["id"]
            or source.get("operation") != "query_embeddings"
            or source.get("actor") != "local_owner"
            or source.get("owner_confirmed") is not True
        ):
            raise KnowledgeError("Query checkpoint has no matching owner authorization.")
        if receipt and any(
            source.get(k) != receipt.get(k) for k in ("started_at_epoch", "deadline_epoch")
        ):
            raise KnowledgeError(
                "Encoding and retrieval must share the same immutable run deadline."
            )
        rows = {
            key: (state, payload)
            for key, state, payload in db.execute("select id,state,payload from queries")
        }
        if set(rows) != {q["id"] for q in phase["query_inputs"]} or any(
            state != "complete" for state, _ in rows.values()
        ):
            raise KnowledgeError("Query checkpoint is incomplete or contains unexpected rows.")
        return {
            q["id"]: query_payload(rows[q["id"]][1], q, manifest, checksum, phase)
            for q in phase["query_inputs"]
        }


def claim_inputs(root, checksum, phase_id, receipt, inputs):
    """Claim each reserved query once, before any model is opened."""
    path = home(root) / ("queries-" + checksum + "-" + phase_id) / "queries.sqlite3"
    if not path.is_file():
        raise KnowledgeError("Query inputs have no bounded parent reservation.")
    with closing(sqlite3.connect(path)) as db, db:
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
        if len(lengths) != len(inputs) or any(
            "tokens" in row and row["tokens"] != n for row, n in zip(inputs, lengths, strict=True)
        ):
            raise KnowledgeError("Exact approved query token counts changed.")
        if (
            max(lengths) > model["profile"]["query_limit"]
            or sum(lengths) > phase["maximum_query_tokens"]
        ):
            raise KnowledgeError("Query token budget exceeded; no truncation permitted.")
        vectors = (
            profile.call("query_encoding", encoder.encode, pairs, "query")
            if profile
            else encoder.encode(pairs, "query")
        ).tolist()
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
        with closing(sqlite3.connect(target / "queries.sqlite3")) as checkpoint, checkpoint:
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
            planned_ids = {q["id"] for q in phase["query_inputs"]}
            if any(
                key not in planned_ids for (key,) in checkpoint.execute("select id from queries")
            ):
                raise KnowledgeError("Query checkpoint contains unexpected inputs.")
            for offset in range(0, len(phase["query_inputs"]), phase["batch_size"]):
                batch = phase["query_inputs"][offset : offset + phase["batch_size"]]
                states = dict(checkpoint.execute("select id,state from queries"))
                todo = [row for row in batch if row["id"] not in states]
                if any(row["id"] in states and states[row["id"]] != "complete" for row in batch):
                    raise KnowledgeError(
                        "Interrupted query reservations require new explicit approval; no repeat encoding."
                    )
                for row in batch:
                    if states.get(row["id"]) == "complete":
                        saved = checkpoint.execute(
                            "select payload from queries where id=?", (row["id"],)
                        ).fetchone()
                        query_payload(saved[0], row, manifest, checksum, phase)
                if not todo:
                    continue
                require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
                checkpoint.executemany(
                    "insert into queries values(?,'reserved',null)", [(row["id"],) for row in todo]
                )
                checkpoint.commit()
                result, resources = run_worker(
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
                    or result.get("model") != phase["model"]
                    or result.get("profile") != manifest["models"][phase["model"]]["profile"]
                    or len(result.get("tokens", [])) != len(todo)
                    or any(
                        "tokens" in q and q["tokens"] != n
                        for q, n in zip(todo, result.get("tokens", []), strict=True)
                    )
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
                                    "tokens": result["tokens"][todo.index(row)],
                                    "resources": resources,
                                    "timings": result.get("timings", {}),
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
                require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
    require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
    verified = load_queries(root, manifest, checksum, phase, receipt=receipt)
    require_receipt(root, manifest, checksum, phase_id, "query_embeddings")
    return {"query_vectors": len(verified), "passage_vectors": 0, "phase": phase_id}
