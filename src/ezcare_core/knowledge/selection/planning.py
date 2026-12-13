"""Measured dry-run layouts over canonical permitted sections; never encodes vectors."""

import json
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from dataclasses import replace
from functools import lru_cache

from ..benchmark_artifacts import pins, verify_model
from ..benchmark_chunks import make_chunks
from ..benchmark_corpus import Passage
from ..benchmark_dense import PROFILES
from ..documents import canonical, digest
from ..eligibility import POLICY, Eligibility, Scope, collections
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store

VERSION = "ezcare.selective-index.e3.1"
LAYOUT = {"strategy": "parent_child", "child": 384, "parent": 800, "overlap": 10}


def implementation_pins():
    files = [
        "src/ezcare_core/knowledge/eligibility.py",
        "src/ezcare_core/knowledge/benchmark_chunks.py",
        "src/ezcare_core/knowledge/retrieval/service.py",
        "supabase/experiments/e3_selection.sql",
    ]
    return {name: digest((PROJECT_ROOT / name).read_bytes()) for name in files}


def validate_manifest(value, expected):
    if (
        digest(canonical(value)) != expected
        or value.get("contract") != VERSION
        or value.get("layout") != LAYOUT
        or value.get("mode") != "offline_candidate"
        or value.get("state") != "prepared_awaiting_owner_authorization"
        or value.get("policy") != POLICY
        or value.get("implementation") != implementation_pins()
        or any(flag is not False for flag in value.get("permissions", {}).values())
        or set(value.get("permissions", {}))
        != {
            "real_embeddings",
            "medical_index_activation",
            "publisher_requests",
            "provider_calls",
            "clinical_use",
        }
    ):
        raise KnowledgeError("The E3 preparation manifest is corrupt, stale or exceeds its scope.")
    children = value["children"]
    model = value["model"]
    limits = value["limits"]
    documents = [row["source"]["document_id"] for row in value["sources"]]
    if (
        len(documents) > 124
        or len(documents) != len(set(documents))
        or len(children) != limits["maximum_children"]
        or len({child["chunk_id"] for child in children}) != len(children)
        or any(
            child["document_id"] not in documents
            or child["tokens"] > 384
            or child["tokens"] < 1
            or child["vector_sha256"] is not None
            or not child["required_context"]
            for child in children
        )
        or sum(c["tokens"] for c in children) != limits["maximum_embedding_tokens"]
        or len(children) * (384 * 4 + 8) != limits["maximum_new_vector_bytes"]
        or model["name"] != "bge_small"
        or model["dimension"] != 384
        or model["artifacts"] != [pins()["bge_small"]]
        or model["execution_authorized"] is not False
        or limits["maximum_model_download_bytes"] != 0
        or limits["maximum_database_bytes"] != 256 * 1024**2
        or limits.get("maximum_documents", 124) != 124
        or limits.get("cpu_threads", 4) != 4
        or limits.get("batch_size", 16) != 16
        or limits.get("wall_time_minutes", 30) != 30
        or limits.get("maximum_working_storage_bytes", 512 * 1024**2) != 512 * 1024**2
        or limits.get("maximum_process_memory_bytes", 2 * 1024**3) != 2 * 1024**3
    ):
        raise KnowledgeError("The E3 model, cohort or resource contract is invalid.")
    return {
        "manifest_sha256": expected,
        "sources": len(documents),
        "children": len(children),
        "real_execution_authorized": False,
    }


def validate_child(child, source, safe):
    text = safe.get(child["section"])
    if (
        child["document_id"] != source["document_id"]
        or child["source_version"] != source["source_version"]
        or text is None
        or not 0
        <= child["parent_start"]
        <= child["start"]
        < child["end"]
        <= child["parent_end"]
        <= len(text)
        or digest(text[child["start"] : child["end"]].encode()) != child["text_sha256"]
    ):
        raise KnowledgeError(
            "The prepared E3 child no longer matches permitted canonical source content."
        )


class TokenCounter:
    """Use only the existing pinned fast tokenizer in its locked isolated runtime."""

    def __init__(self, root):
        entry = pins()["bge_small"]
        path = verify_model(root, "bge_small", entry, weights=False) / "tokenizer.json"
        python = PROJECT_ROOT / "tools/embedding-benchmark/.venv/Scripts/python.exe"
        if not python.is_file():
            raise KnowledgeError("The existing locked B1 tokenizer runtime is unavailable.")
        code = (
            "import json,sys;from tokenizers import Tokenizer;"
            "t=Tokenizer.from_file(sys.argv[1]);t.no_padding();t.no_truncation();"
            "\nfor line in sys.stdin:\n"
            " print(len(t.encode(json.loads(line),add_special_tokens=True).ids),flush=True)\n"
        )
        self.process = subprocess.Popen(
            [str(python), "-u", "-c", code, str(path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        )
        self.identity = {
            "model": entry["repo"],
            "revision": entry["revision"],
            "tokenizer_sha256": digest(path.read_bytes()),
            "runtime_lock_sha256": digest(
                (PROJECT_ROOT / "tools/embedding-benchmark/uv.lock").read_bytes()
            ),
            "special_tokens": True,
            "truncation": False,
            "weights_loaded": False,
        }
        self.count = lru_cache(maxsize=16000)(self._count)

    def _count(self, text, title=""):
        self.process.stdin.write(json.dumps(text, ensure_ascii=True) + "\n")
        self.process.stdin.flush()
        value = self.process.stdout.readline(32).strip()
        if not value.isdigit():
            raise KnowledgeError("The pinned offline tokenizer failed.")
        return int(value)

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)
        self.process.stdout.close()


def distribution(values):
    values = sorted(values)
    return {
        "count": len(values),
        "min": min(values, default=0),
        "p50": statistics.median(values) if values else 0,
        "p95": values[max(0, (len(values) * 95 + 99) // 100 - 1)] if values else 0,
        "max": max(values, default=0),
        "sum": sum(values),
    }


def chunk_designs(passages, records, count):
    """Reuse B1/B2 protected units and offsets for every comparison."""
    full, stats = make_chunks(
        passages, strategy="parent_child", size=384, parent=800, overlap=10, count=count
    )
    by_section = {(p.document, p.section): p for p in passages}
    evidence_only = []
    for r in records:
        p = by_section[r.source.document_id, r.section]
        part, _ = make_chunks(
            [replace(p, text=p.text[r.start : r.end])],
            strategy="parent_child",
            size=384,
            parent=800,
            overlap=10,
            count=count,
        )
        evidence_only.extend(
            replace(
                c,
                start=c.start + r.start,
                end=c.end + r.start,
                parent_start=c.parent_start + r.start,
                parent_end=c.parent_end + r.start,
            )
            for c in part
        )
    focused = [
        c
        for c in full
        if any(
            c.document == r.source.document_id
            and c.section == r.section
            and c.start < r.end
            and c.end > r.start
            for r in records
        )
    ]
    designs = {"A": full, "B": evidence_only, "C": focused}
    output = {}
    for name, chunks in designs.items():
        unique = {(c.document, c.version, c.section, c.start, c.end): c for c in chunks}
        children = list(unique.values())
        parents = {(c.document, c.section, c.parent_start, c.parent_end) for c in children}
        required = {
            (r.source.document_id, i) for r in records for i in (r.section, *r.context.ancestors)
        }
        sections = (
            {(p.document, p.section) for p in passages}
            if name == "A"
            else {(c.document, c.section) for c in children} | (required if name == "C" else set())
        )
        section_bytes = sum(len(by_section[key].text.encode()) for key in sections)
        represented, complete, qualified = [], [], []
        for r in records:
            matches = [
                c
                for c in children
                if c.document == r.source.document_id
                and c.section == r.section
                and c.start < r.end
                and c.end > r.start
            ]
            if not matches:
                continue
            represented.append(r.id)
            text = by_section[r.source.document_id, r.section].text
            covered = [False] * (r.end - r.start)
            for c in matches:
                for position in range(max(c.start, r.start), min(c.end, r.end)):
                    covered[position - r.start] = True
            if all(hit or text[r.start + i].isspace() for i, hit in enumerate(covered)):
                complete.append(r.id)
            if name == "C" or (
                name == "A"
                and all((r.source.document_id, i) in sections for i in r.context.ancestors)
            ):
                qualified.append(r.id)
            elif any(
                c.start <= r.context.start and c.end >= r.context.end and not r.context.ancestors
                for c in matches
            ):
                qualified.append(r.id)
        characters = sum(len(c.text) for c in children)
        intervals = defaultdict(list)
        for c in children:
            intervals[c.document, c.section].append((c.start, c.end))
        union = 0
        for ranges in intervals.values():
            end = 0
            for a, b in sorted(ranges):
                union += max(0, b - max(a, end))
                end = max(end, b)
        vector_bytes = len(children) * (384 * 4 + 8)
        output[name] = {
            "documents": len({c.document for c in children}),
            "sections_stored": len(sections),
            "children": len(children),
            "parents": len(parents),
            "child_tokens": distribution([c.tokens for c in children]),
            "embedding_tokens": sum(c.tokens for c in children),
            "embedding_computations": len(children),
            "duplicate_locator_candidates_removed": len(chunks) - len(children),
            "duplicate_child_hashes": len(children)
            - len({digest(c.text.encode()) for c in children}),
            "overlap_characters": characters - union,
            "represented_records": sorted(represented),
            "complete_span_records": sorted(complete),
            "complete_context_linked_records": sorted(qualified),
            "vector_payload_bytes": vector_bytes,
            "section_text_utf8_bytes": section_bytes,
            "estimated_database_bytes": section_bytes
            + vector_bytes * 3
            + len(children) * 2200
            + len(parents) * 256,
            "database_estimate_basis": "section UTF8 + 3x vector payload (heap/index allowance) + 2200/child + 256/parent; excludes WAL/temp; not measured DB size",
            "protected_unit_holds": stats
            if name in {"A", "C"}
            else "same protected chunker applied per exact range",
        }
    return output, designs, by_section


def prepare(root):
    started = time.perf_counter()
    home = safe_path(root, "corpus", "selection-e3")
    home.mkdir(parents=True, exist_ok=True)
    counter = TokenCounter(root)
    try:
        with Store(root) as store:
            meta = store.metadata()
            validate_inputs(root, meta)
            queue = store.queue()
            records = [
                store.evidence(row[0])[0]
                for row in store.db.execute("select id from evidence order by id")
            ]
            if len(records) != 396 or len({r.source.document_id for r in records}) != 124:
                raise KnowledgeError("E3 is limited to the accepted recovery cohort.")
            review_stamp = digest(canonical(queue))
            permitted = []
            denied = {}
            contexts = []
            with Authority(root, meta["inputs"]["a4"]) as access:
                for record in records:
                    try:
                        rows = [row for row in queue if row["evidence"] == record.id]
                        candidates = [row for row in rows if row["decision"] != "reject"]
                        if not candidates:
                            raise KnowledgeError("all_associations_rejected")
                        context = Eligibility(access).check(
                            record,
                            candidates[0]["decision"],
                            candidates[0]["lifecycle"],
                            scope=Scope(operation="index_plan"),
                        )
                        contexts.append(context["required_characters"])
                        permitted.append(record)
                    except KnowledgeError as error:
                        denied[record.id] = str(error)
                passages = []
                source_rows = []
                for docid in sorted({r.source.document_id for r in permitted}):
                    r = next(r for r in permitted if r.source.document_id == docid)
                    doc, result, allowed, safe = access.load(r.source, r.quality_hash)
                    for i, text in sorted(safe.items()):
                        passages.append(
                            Passage(
                                docid,
                                r.source.source_version,
                                i,
                                text,
                                "body",
                                "",
                                doc["title"],
                                r.source_type,
                                "e3_offline_candidate",
                            )
                        )
                    source_rows.append(
                        {
                            "source": r.source.model_dump(mode="json"),
                            "quality_hash": r.quality_hash,
                            "cleaned_sha256": r.cleaned_content_hash,
                            "license": r.license,
                            "attribution": r.attribution,
                            "collections": sorted(collections(r)),
                            "sections": {
                                str(i): digest(text.encode()) for i, text in sorted(safe.items())
                            },
                        }
                    )
                comparisons, designs, by_section = chunk_designs(passages, permitted, counter.count)
            safety = {
                row["evidence"]
                for row in queue
                if row["aspect"] in {"warning_signs", "precautions"}
            }
            for metrics in comparisons.values():
                metrics["safety_spans_represented"] = len(
                    safety.intersection(metrics["represented_records"])
                )
                metrics["safety_spans_complete"] = len(
                    safety.intersection(metrics["complete_span_records"])
                )
                metrics["safety_spans_with_complete_context"] = len(
                    safety.intersection(metrics["complete_context_linked_records"])
                )
            configs = [
                {
                    "name": name,
                    **PROFILES[name],
                    "artifacts": [pins()[name]],
                    "status": "baseline_proposed"
                    if name == "bge_small"
                    else "experimental_E4_only",
                    "weights_download_authorized": False,
                    "execution_authorized": False,
                }
                for name in ("bge_small", "bge_m3", "qwen3_embedding")
            ]
            children = []
            for c in designs["C"]:
                linked = [
                    r
                    for r in permitted
                    if r.source.document_id == c.document
                    and r.section == c.section
                    and c.start < r.end
                    and c.end > r.start
                ]
                children.append(
                    c.locator()
                    | {
                        "chunk_id": digest(canonical([VERSION, LAYOUT, c.locator()])),
                        "vector_sha256": None,
                        "evidence": [r.id for r in linked],
                        "required_context": [
                            {"evidence": r.id, "sections": r.context.section_hashes} for r in linked
                        ],
                    }
                )
            manifest = {
                "contract": VERSION,
                "base_revision": "11b2135",
                "policy": POLICY,
                "implementation": implementation_pins(),
                "namespace": "ezcare_e3_experiment",
                "state": "prepared_awaiting_owner_authorization",
                "mode": "offline_candidate",
                "design": "C",
                "layout": LAYOUT,
                "inputs": meta["inputs"],
                "review_generation": review_stamp,
                "sources": source_rows,
                "children": sorted(children, key=lambda c: c["chunk_id"]),
                "model": configs[0],
                "tokenizer": counter.identity,
                "limits": {
                    "maximum_documents": 124,
                    "maximum_children": len(children),
                    "maximum_embedding_tokens": sum(c.tokens for c in designs["C"]),
                    "cpu_threads": 4,
                    "batch_size": 16,
                    "wall_time_minutes": 30,
                    "maximum_model_download_bytes": 0,
                    "maximum_new_vector_bytes": len(children) * (384 * 4 + 8),
                    "maximum_database_bytes": 256 * 1024**2,
                    "maximum_working_storage_bytes": 512 * 1024**2,
                    "maximum_process_memory_bytes": 2 * 1024**3,
                },
                "permissions": {
                    "real_embeddings": False,
                    "medical_index_activation": False,
                    "publisher_requests": False,
                    "provider_calls": False,
                    "clinical_use": False,
                },
                "required_owner_approval": "exact manifest SHA256, cohort, model, layout and all resource limits; separate future command required",
            }
            manifest_hash = digest(canonical(manifest))
            receipt = {
                "contract": VERSION,
                "manifest_sha256": manifest_hash,
                "designs": comparisons,
                "source_context_characters": distribution(contexts),
                "denied_records": denied,
                "candidate_associations": len(queue),
                "owner_decisions": dict(Counter(r["decision"] for r in queue)),
                "clinical_approvals": 0,
                "available_collections": dict(
                    Counter(name for row in source_rows for name in row["collections"])
                ),
                "experimental_models": configs,
                "seconds": time.perf_counter() - started,
                "tokenizer": counter.identity,
                "new_vectors": 0,
                "active_b2_changes": 0,
                "recommendation": "C retains source-linked child focus with complete current context; protected-unit omissions remain explicit; no quality promotion before adjudication/E4",
            }
            with Authority(root, meta["inputs"]["a4"]) as final:
                for r in permitted:
                    Eligibility(final).check(r, scope=Scope(operation="index_plan"))
            with Store(root) as fresh:
                if digest(canonical(fresh.queue())) != review_stamp:
                    raise KnowledgeError("Review/lifecycle changed during selection preparation.")
            _write(home / "manifest.json", canonical(manifest))
            _write(home / "results.json", canonical(receipt))
            return {k: v for k, v in receipt.items() if k != "designs"} | {
                "designs": {
                    name: {k: v for k, v in row.items() if not k.endswith("_records")}
                    for name, row in comparisons.items()
                }
            }
    finally:
        counter.close()
