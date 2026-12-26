"""Versioned local dense index over the approved Phase A educational subset."""

import json
import re
import shutil
import sqlite3
import time
from contextlib import closing

from filelock import FileLock

from . import phase_a_stage
from .documents import canonical, digest
from .registry import PROJECT_ROOT
from .selection.execution_manifest import file_hash

PIN = "8c1be3dd1f0c6ee01543e2e1a0a8bd8f4337ee74e5cf0607dd48f0f757e85d1b"
DATA = PROJECT_ROOT / "data"
HOME = PROJECT_ROOT / "local-data/product-integration-001"


def policy():
    value = json.loads((PROJECT_ROOT / "docs/product-integration-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("The approved product integration scope changed.")
    return value


def readonly(path):
    return closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True))


def write_atomic(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_bytes(canonical(value))
    temp.replace(path)


def scoped_chunks(root, scope):
    phase_a_stage.verify(root, scope["staging_generation"])
    path = phase_a_stage.home(root) / "indexes" / scope["staging_generation"] / "index.sqlite3"
    if file_hash(path) != scope["index_sha256"]:
        raise PermissionError("The staged lexical index changed.")
    with readonly(path) as db:
        rows = db.execute(
            "SELECT text, packet FROM chunks WHERE json_extract(packet, '$.book_id') = ? ORDER BY rowid",
            (scope["book"],),
        ).fetchall()
    unique = {}
    pins = {}
    for body, raw in rows:
        packet = json.loads(raw)
        if (
            packet["license"] != "cc_by_4_0"
            or packet["operations"]["rag"] != "permitted_with_attribution_and_item_exclusions"
            or packet["quality_state"]
            not in {"offline_synthetic_evaluation", "restricted_sections"}
            or digest(body.encode()) != packet["text_sha256"]
        ):
            raise PermissionError("An out-of-scope passage was found.")
        for kind in ("record", "raw"):
            path = (root / packet[kind + "_path"]).resolve()
            if not path.is_relative_to(root.resolve()):
                raise PermissionError("Source path escaped the corpus.")
            if path not in pins:
                pins[path] = file_hash(path)
            if pins[path] != packet[kind + "_sha256"]:
                raise PermissionError("Original source bytes changed.")
        unique.setdefault(packet["text_sha256"], (body, packet))
    if not 0 < len(unique) <= scope["max_passage_embeddings"]:
        raise PermissionError("Passage selection exceeds the approved scope.")
    return unique


def prepare(authorization, *, activate=False):
    from .benchmark_dense import DenseEncoder

    if authorization != PIN:
        raise PermissionError("Exact product integration approval is required.")
    scope = policy()["knowledge"]
    HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(HOME / "index-build.lock", timeout=0):
        if shutil.disk_usage(HOME).free < scope["max_output_bytes"] * 2:
            raise OSError("Insufficient free space for the local index and build journal.")
        started = time.monotonic()
        chunks = scoped_chunks(DATA, scope)
        encoder = DenseEncoder(DATA, scope["model"], scope["cpu_threads"])
        generation = digest(canonical([PIN, encoder.identity, sorted(chunks)]))
        home = HOME / "indexes" / generation
        home.mkdir(parents=True, exist_ok=True)
        database = home / "vectors.sqlite3"
        try:
            with closing(sqlite3.connect(database)) as db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, packet TEXT NOT NULL, vector BLOB NOT NULL CHECK(length(vector) = 1536)) WITHOUT ROWID"
                )
                db.commit()
                present = {row[0] for row in db.execute("SELECT id FROM vectors")}
                if present - chunks.keys():
                    raise PermissionError(
                        "Existing vector checkpoint does not match source selection."
                    )
                pending = sorted(chunks.keys() - present)
                already_saved = len(present)
                batch_size = scope["batch_size"]
                usage_path = home / "build-usage.json"
                usage = json.loads(usage_path.read_bytes()) if usage_path.is_file() else {
                    "authorization": PIN, "reserved_passages": already_saved,
                    "deadline": time.time() + scope["max_seconds"],
                }
                if usage["authorization"] != PIN or usage["reserved_passages"] < already_saved:
                    raise PermissionError("Invalid index execution checkpoint.")
                print(
                    f"Index generation {generation}: {already_saved}/{len(chunks)} vectors already committed",
                    flush=True,
                )
                for offset in range(0, len(pending), batch_size):
                    if time.time() >= usage["deadline"]:
                        raise TimeoutError(
                            "Index approval deadline reached. Committed batches were retained."
                        )
                    batch = pending[offset : offset + batch_size]
                    usage["reserved_passages"] += len(batch)
                    if usage["reserved_passages"] > scope["max_passage_embeddings"]:
                        raise PermissionError("The passage embedding budget is exhausted.")
                    write_atomic(usage_path, usage)
                    matrix = encoder.encode([(chunks[key][0], "") for key in batch], "passage")
                    if not encoder.np.isfinite(matrix).all() or matrix.shape != (len(batch), 384):
                        raise ValueError("Invalid embedding batch.")
                    with db:
                        db.executemany(
                            "INSERT INTO vectors VALUES (?, ?, ?)",
                            (
                                (
                                    key,
                                    canonical(chunks[key][1]).decode(),
                                    vector.astype("<f4").tobytes(),
                                )
                                for key, vector in zip(batch, matrix, strict=True)
                            ),
                        )
                    if database.stat().st_size > scope["max_output_bytes"]:
                        raise OSError("Index exceeds its approved storage budget.")
                    print(
                        f"Committed {already_saved + offset + len(batch)}/{len(chunks)} vectors",
                        flush=True,
                    )
                if db.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise OSError("Generated vector database is invalid.")
        finally:
            encoder.release()
        result = {
            "authorization": PIN,
            "generation": generation,
            "model": scope["model"],
            "encoder_identity": encoder.identity,
            "source_generation": scope["staging_generation"],
            "source_index_sha256": scope["index_sha256"],
            "vector_index_sha256": file_hash(database),
            "documents": len({packet["document_id"] for _, packet in chunks.values()}),
            "vectors": len(chunks),
            "new_vectors": len(pending),
            "bytes": database.stat().st_size,
            "elapsed_seconds": round(time.monotonic() - started, 3),
        }
        existing = home / "result.json"
        if not pending and existing.exists():
            previous = json.loads(existing.read_bytes())
            if previous.get("vector_index_sha256") != result["vector_index_sha256"]:
                raise PermissionError("Previously verified generation changed.")
        else:
            write_atomic(existing, result)
        if activate:
            write_atomic(HOME / "active.json", {"authorization": PIN, "generation": generation})
        return result


def active():
    pointer = json.loads((HOME / "active.json").read_bytes())
    generation = pointer["generation"]
    if pointer["authorization"] != PIN or re.fullmatch(r"[0-9a-f]{64}", generation) is None:
        raise PermissionError("Invalid active knowledge generation.")
    home = HOME / "indexes" / generation
    receipt = json.loads((home / "result.json").read_bytes())
    database = home / "vectors.sqlite3"
    scope = policy()["knowledge"]
    if (
        receipt["authorization"] != PIN
        or receipt["generation"] != generation
        or receipt["source_index_sha256"] != scope["index_sha256"]
        or receipt["source_generation"] != scope["staging_generation"]
        or database.stat().st_size > scope["max_output_bytes"]
        or file_hash(database) != receipt["vector_index_sha256"]
    ):
        raise PermissionError("The product index no longer matches its activation receipt.")
    return database, receipt


class DenseProductIndex:
    """E5 worker backend. Converts only original validated spans into candidates."""

    def __init__(self, root):
        from .benchmark_dense import DenseEncoder

        if root != DATA:
            raise PermissionError("Unexpected dataset root.")
        self.root = root
        self.database, self.receipt = active()
        scope = policy()["knowledge"]
        self.book = scope["book"]
        self.encoder = DenseEncoder(root, scope["model"], scope["cpu_threads"])
        if self.encoder.identity != self.receipt["encoder_identity"]:
            raise PermissionError("The approved embedding runtime changed.")

    def retrieve(self, request, deadline):
        from .evaluation.contracts import Span
        from .realtime.contracts import Citation, Context, Evidence, Response

        if request.method != "dense" or time.time() >= deadline:
            return Response(outcome="unsupported_scope")
        started = time.monotonic()
        query = self.encoder.encode([(request.query, "")], "query")[0]
        with readonly(self.database) as db:
            rows = db.execute("SELECT id, packet, vector FROM vectors ORDER BY id").fetchall()
        np = self.encoder.np
        matrix = np.frombuffer(b"".join(row[2] for row in rows), dtype="<f4").reshape((-1, 384))
        evidence, contexts = [], {}
        remaining = request.context_characters
        for i in np.argsort(-(matrix @ query), kind="stable")[:16]:
            if time.time() >= deadline:
                return Response(outcome="timeout")
            key, raw, _ = rows[i]
            record = json.loads(raw)
            if (
                record["document_id"] not in request.allowed_sources
                or record["book_id"] != self.book
            ):
                continue
            path = (self.root / record["record_path"]).resolve()
            if not path.is_relative_to(self.root):
                raise PermissionError("Invalid normalized source path.")
            body = path.read_bytes()
            if digest(body) != record["record_sha256"]:
                raise PermissionError("The normalized source changed.")
            text = json.loads(body)["sections"][record["section"] - 1]["text"]
            start, end = record["start"], record["end"]
            if digest(text[start:end].encode()) != key:
                raise PermissionError("The vector's source span changed.")
            whole = Span(
                document=record["document_id"],
                version=record["version"],
                section=record["section"],
                start=0,
                end=len(text),
                sha256=digest(text.encode()),
            )
            context_id = digest(canonical(whole.model_dump()))
            if context_id not in contexts:
                if len(text) > remaining:
                    continue
                contexts[context_id] = Context(id=context_id, span=whole, text=text)
                remaining -= len(text)
            span = whole.model_copy(update={"start": start, "end": end, "sha256": key})
            citation = Citation(
                span=span,
                jurisdiction="CA",
                **{
                    field: record[field]
                    for field in ("url", "publisher", "license", "license_url", "attribution")
                },
            )
            evidence.append(
                Evidence(
                    id=key, citation=citation, matched_spans=(span,), context_ids=(context_id,)
                )
            )
            if len(evidence) == request.limit:
                break
        return Response(
            outcome="candidate_evidence" if evidence else "missing_evidence",
            evidence=tuple(evidence),
            context=tuple(contexts.values()),
            index="product-bge-small",
            generation=self.receipt["generation"],
            attempts=1,
            timings_ms={"dense_query": round((time.monotonic() - started) * 1000, 2)},
        )

    def close(self):
        self.encoder.release()
