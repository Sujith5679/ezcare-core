"""Re-index the pinned audited evidence cohort without modifying the source registry."""

import json
import re
import shutil
import sqlite3
import time
from collections import Counter, defaultdict
from contextlib import closing

from filelock import FileLock

from .answers.grounding import TREATMENT
from .documents import canonical, digest
from .eligibility import Scope, permit
from .evaluation.contracts import Span
from .product_index import DATA, readonly, write_atomic
from .realtime.contracts import Citation, Context, Evidence, Response
from .registry import PROJECT_ROOT
from .retrieval.ranking import fuse
from .selection.execution_manifest import file_hash
from .structured.authority import Authority, Unavailable
from .structured.contracts import Evidence as Record
from .structured.store import Store

PIN = "0aa49b5e5f8b0421ac947ab355c1ee45e4712c1e63a82350b3c2a04df0bd68dc"
HOME = PROJECT_ROOT / "local-data/workspace-redesign"
ASPECTS = {"definition", "causes", "symptoms", "diagnostic_information", "prevention", "population"}
REVISION = "workspace-e2-01"


def policy():
    manifest = json.loads((PROJECT_ROOT / "docs/workspace-redesign-001.json").read_bytes())
    if digest(canonical(manifest)) != PIN:
        raise PermissionError("The approved workspace scope changed.")
    return manifest


def verify_registry(scope):
    if file_hash(Store(DATA).path) != scope["registry_sha256"]:
        raise PermissionError("The audited reference registry differs from its approved snapshot.")


def select(scope):
    verify_registry(scope)
    inventory = Counter()
    with Store(DATA) as store, Authority(DATA, store.metadata()["inputs"]["a4"]) as authority:
        associations = defaultdict(list)
        for row in store.db.execute(
            "SELECT evidence, focus, aspect, payload, decision FROM associations ORDER BY id"
        ):
            flags = json.loads(row["payload"])["triage_flags"]
            if (
                row["aspect"] in ASPECTS
                and row["decision"] != "reject"
                and "topic_anchor_missing_in_exact_span" not in flags
            ):
                associations[row["evidence"]].append((row["focus"], row["aspect"]))
        topics = {
            row["id"]: row["name"] for row in store.db.execute("SELECT id, name FROM focuses")
        }
        chosen, seen = {}, set()
        for row in store.db.execute("SELECT id, payload, lifecycle FROM evidence ORDER BY id"):
            inventory["examined"] += 1
            matches = associations.get(row["id"])
            if not matches:
                inventory["no_eligible_educational_association"] += 1
                continue
            record = Record.model_validate_json(row["payload"])
            try:
                permit(record, "pending", row["lifecycle"], Scope(operation="source_context"))
                source = authority.inspect(record, 12000, include_text=True)
            except Unavailable:
                inventory["rights_or_context_held"] += 1
                continue
            text = source.get("source_excerpt", "")
            if not text.strip() or not 35 <= len(text) <= 1800 or TREATMENT.search(text):
                inventory["treatment_or_span_held"] += 1
                continue
            identity = record.span_hash
            if identity in seen:
                inventory["duplicate_passage"] += 1
                continue
            seen.add(identity)
            chosen[record.id] = (record, text, sorted(set(matches)))
        if (
            len({r.source.document_id for r, _, _ in chosen.values()})
            > scope["max_source_documents"]
        ):
            raise PermissionError("The approved source count was exceeded.")
    return chosen, topics, inventory


def historical_vectors(scope, required):
    pin = scope["historical_e31_manifest"]
    home = DATA / "corpus/selection-e31"
    plan = home / "executable-manifest.json"
    found = {}
    if not plan.is_file() or file_hash(plan) != pin:
        return found
    manifest = json.loads(plan.read_bytes())
    if manifest["model"]["name"] != "bge_small" or manifest["model"]["dimension"] != 384:
        return found
    path = home / f"run-{pin}/vectors.sqlite3"
    if not path.is_file():
        return found
    with readonly(path) as db:
        for child in manifest["children"]:
            key = child["text_sha256"]
            if key not in required or key in found:
                continue
            row = db.execute(
                "SELECT input_sha, data, sha FROM vectors WHERE child = ?", (child["chunk_id"],)
            ).fetchone()
            if (
                row
                and row[0] == manifest["embedding_inputs"].get(child["chunk_id"])
                and len(row[1]) == 1536
                and digest(row[1]) == row[2]
            ):
                found[key] = row[1]
    return found


def prepare(authorization, *, activate=False):
    from .benchmark_dense import DenseEncoder

    if authorization != PIN:
        raise PermissionError("The exact workspace indexing authorization is required.")
    scope = policy()["reference"]
    HOME.mkdir(parents=True, exist_ok=True)
    with FileLock(HOME / "expanded-build.lock", timeout=0):
        if shutil.disk_usage(HOME).free < 2 * scope["max_disk_bytes"]:
            raise OSError("Insufficient space for the reference index and journal.")
        started = time.monotonic()
        chosen, topics, inventory = select(scope)
        if not 0 < len(chosen) <= scope["max_passage_embeddings"]:
            raise PermissionError(
                "The approved passage count was exceeded or no evidence was eligible."
            )
        encoder = DenseEncoder(DATA, "bge_small", scope["cpu_threads"])
        generation = digest(canonical([PIN, REVISION, encoder.identity, sorted(chosen)]))
        folder = HOME / "reference-indexes" / generation
        folder.mkdir(parents=True, exist_ok=True)
        path, ledger = folder / "reference.sqlite3", folder / "build-usage.json"
        usage = (
            json.loads(ledger.read_bytes())
            if ledger.is_file()
            else {
                "generation": generation,
                "reserved": 0,
                "deadline": time.time() + scope["max_seconds"],
            }
        )
        if usage["generation"] != generation:
            raise PermissionError("Invalid build checkpoint.")
        imported = historical_vectors(scope, {record.span_hash for record, _, _ in chosen.values()})
        encoded = 0
        try:
            with closing(sqlite3.connect(path)) as db:
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY, document TEXT NOT NULL, packet TEXT NOT NULL, vector BLOB NOT NULL CHECK(length(vector)=1536), provenance TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS topics(id TEXT PRIMARY KEY, label TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS associations(id TEXT NOT NULL, topic TEXT NOT NULL, aspect TEXT NOT NULL, PRIMARY KEY(topic,id,aspect));
                    CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(id UNINDEXED, content);
                """)
                with db:
                    db.executemany("INSERT OR IGNORE INTO topics VALUES (?,?)", topics.items())
                present = {row[0] for row in db.execute("SELECT id FROM evidence")}
                if not present <= chosen.keys():
                    raise PermissionError("The checkpoint escaped its immutable scope.")
                remaining = sorted(chosen.keys() - present)
                print(
                    f"Committed {len(present)}/{len(chosen)} approved evidence passages", flush=True
                )
                for offset in range(0, len(remaining), scope["batch_size"]):
                    batch = remaining[offset : offset + scope["batch_size"]]
                    compute = [
                        identity
                        for identity in batch
                        if chosen[identity][0].span_hash not in imported
                    ]
                    usage["reserved"] += len(compute)
                    if (
                        usage["reserved"] > scope["max_passage_embeddings"]
                        or time.time() >= usage["deadline"]
                    ):
                        raise TimeoutError(
                            "The scoped execution limit was reached. Committed passages were retained."
                        )
                    write_atomic(ledger, usage)
                    vectors = {}
                    if compute:
                        matrix = encoder.encode(
                            [(chosen[identity][1], "") for identity in compute], "passage"
                        )
                        if (
                            matrix.shape != (len(compute), 384)
                            or not encoder.np.isfinite(matrix).all()
                        ):
                            raise ValueError("The encoder returned an invalid batch.")
                        vectors = {
                            identity: vector.astype("<f4").tobytes()
                            for identity, vector in zip(compute, matrix, strict=True)
                        }
                    with db:
                        for identity in batch:
                            record, text, matches = chosen[identity]
                            vector = vectors.get(identity) or imported[record.span_hash]
                            db.execute(
                                "INSERT INTO evidence VALUES (?,?,?,?,?)",
                                (
                                    identity,
                                    record.source.document_id,
                                    record.model_dump_json(),
                                    vector,
                                    "encoded" if identity in vectors else "e31_exact_passage",
                                ),
                            )
                            db.execute("INSERT INTO passages VALUES (?,?)", (identity, text))
                            db.executemany(
                                "INSERT INTO associations VALUES (?,?,?)",
                                ((identity, topic, aspect) for topic, aspect in matches),
                            )
                    encoded += len(compute)
                    if path.stat().st_size > scope["max_disk_bytes"]:
                        raise OSError("The reference index exceeded its approved storage bound.")
                    print(
                        f"Committed {len(present) + offset + len(batch)}/{len(chosen)} approved evidence passages",
                        flush=True,
                    )
                counts = dict(
                    db.execute("SELECT provenance,count(*) FROM evidence GROUP BY provenance")
                )
                if (
                    db.execute("PRAGMA quick_check").fetchone() != ("ok",)
                    or sum(counts.values()) != len(chosen)
                    or db.execute("SELECT count(*) FROM passages").fetchone()[0] != len(chosen)
                ):
                    raise OSError("The indexed passage and vector inventory does not reconcile.")
        finally:
            encoder.release()
        summary = {
            "authorization": PIN,
            "generation": generation,
            "index_sha256": file_hash(path),
            "bytes": path.stat().st_size,
            "documents": len({record.source.document_id for record, _, _ in chosen.values()}),
            "passages": len(chosen),
            "vectors": counts,
            "topics": sorted({topic for _, _, matches in chosen.values() for topic, _ in matches}),
            "dispositions": dict(inventory),
            "encoder_identity": encoder.identity,
            "new_this_run": encoded,
            "seconds": round(time.monotonic() - started, 3),
        }
        existing = folder / "result.json"
        if (
            existing.is_file()
            and json.loads(existing.read_bytes())["index_sha256"] != summary["index_sha256"]
        ):
            raise PermissionError("A completed index generation changed.")
        if not existing.is_file():
            write_atomic(existing, summary)
        if activate:
            write_atomic(
                HOME / "reference-active.json", {"authorization": PIN, "generation": generation}
            )
        return summary


def active():
    pointer = json.loads((HOME / "reference-active.json").read_bytes())
    generation = pointer["generation"]
    if pointer["authorization"] != PIN or not re.fullmatch("[a-f0-9]{64}", generation):
        raise PermissionError("Invalid workspace reference pointer.")
    folder = HOME / "reference-indexes" / generation
    result = json.loads((folder / "result.json").read_bytes())
    db = folder / "reference.sqlite3"
    if (
        result["generation"] != generation
        or result["authorization"] != PIN
        or file_hash(db) != result["index_sha256"]
    ):
        raise PermissionError("Invalid workspace reference generation.")
    return db, result


class WorkspaceIndex:
    """E5 offline worker backend for the expanded educational corpus."""

    def __init__(self, root):
        from .benchmark_dense import DenseEncoder

        if root != DATA:
            raise PermissionError("Unexpected reference root.")
        self.path, self.receipt = active()
        self.scope = policy()["reference"]
        self.encoder = DenseEncoder(root, "bge_small", self.scope["cpu_threads"])
        if self.encoder.identity != self.receipt["encoder_identity"]:
            raise PermissionError("The approved encoder changed.")

    def retrieve(self, request, deadline):
        start = time.monotonic()
        verify_registry(self.scope)
        aspects = set(request.aspects) & ASPECTS
        if not aspects or request.method not in {"corrective", "lexical"}:
            return Response(outcome="unsupported_scope")
        with readonly(self.path) as db:
            rows = {
                key: (raw, vector)
                for key, document, raw, vector, aspect in db.execute(
                    "SELECT e.id,e.document,e.packet,e.vector,a.aspect FROM evidence e JOIN associations a ON a.id=e.id WHERE a.topic=? ORDER BY e.id",
                    (request.topic,),
                )
                if document in request.allowed_sources and aspect in aspects
            }
            words = list(dict.fromkeys(re.findall(r"[a-z][a-z-]+", request.query.casefold())))[-8:]
            match = " OR ".join(f'"{word}"' for word in words)
            if not rows or not match:
                return Response(outcome="missing_evidence")
            lexical = [
                {"id": key, "body": key, "score": score}
                for key, score in db.execute(
                    "SELECT id,bm25(passages) FROM passages WHERE passages MATCH ? ORDER BY bm25(passages)",
                    (match,),
                )
                if key in rows
            ]
        compiled = {"lexical": lexical[:20]}
        if request.method == "corrective":
            np = self.encoder.np
            query = self.encoder.encode([(request.query, "")], "query")[0]
            keys = list(rows)
            matrix = np.frombuffer(b"".join(rows[key][1] for key in keys), dtype="<f4").reshape(
                (-1, 384)
            )
            scores = matrix @ query
            compiled["dense"] = [
                {"id": keys[i], "body": keys[i], "score": float(scores[i])}
                for i in np.argsort(-scores, kind="stable")[:20]
            ]
        items, contexts = [], {}
        remaining = request.context_characters
        with Store(DATA) as store, Authority(DATA, store.metadata()["inputs"]["a4"]) as authority:
            for candidate in fuse(compiled)[:16]:
                if time.time() >= deadline:
                    return Response(outcome="timeout")
                record = Record.model_validate_json(rows[candidate.id][0])
                try:
                    result = authority.inspect(record, remaining, include_text=True)
                    if result["outcome"] != "source_context_verified":
                        continue
                    source = record.source
                    refs = []
                    for entry in result["context"]:
                        if not entry["text"]:
                            continue
                        full = Span(
                            document=source.document_id,
                            version=source.source_version,
                            section=entry["section"],
                            start=0,
                            end=entry["end"],
                            sha256=entry["sha256"],
                        )
                        identity = digest(canonical(full.model_dump()))
                        if identity not in contexts:
                            contexts[identity] = Context(id=identity, span=full, text=entry["text"])
                            remaining -= len(entry["text"])
                        refs.append(identity)
                    span = Span(
                        document=source.document_id,
                        version=source.source_version,
                        section=record.section,
                        start=record.start,
                        end=record.end,
                        sha256=record.span_hash,
                    )
                    citation = Citation(
                        span=span,
                        url=record.source_url,
                        publisher=record.publisher,
                        license=record.license,
                        attribution=record.attribution,
                        license_url=record.license_url,
                        jurisdiction=record.jurisdiction,
                        published_on=record.published_on,
                        revised_on=record.revised_on,
                    )
                    items.append(
                        Evidence(
                            id=candidate.id,
                            citation=citation,
                            matched_spans=(span,),
                            context_ids=tuple(refs),
                        )
                    )
                except (Unavailable, ValueError):
                    continue
                if len(items) == request.limit:
                    break
        used = {ref for item in items for ref in item.context_ids}
        return Response(
            outcome="candidate_evidence" if items else "missing_evidence",
            evidence=tuple(items),
            context=tuple(contexts[ref] for ref in sorted(used)),
            index="workspace-education",
            generation=self.receipt["generation"],
            attempts=1,
            timings_ms={"worker_ms": round((time.monotonic() - start) * 1000, 2)},
        )

    def close(self):
        self.encoder.release()
