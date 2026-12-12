"""Verified input and local encoding for the approved B2 cohort."""

import json
import time
from collections import Counter, defaultdict
from functools import lru_cache
from types import SimpleNamespace

from . import benchmark, benchmark_artifacts, benchmark_corpus, benchmark_extended, quality
from .benchmark_chunks import make_chunks
from .benchmark_dense import CANDIDATES, PROFILES, DenseEncoder
from .documents import canonical, digest
from .pipeline import _bounded
from .registry import PROJECT_ROOT, KnowledgeError, safe_path

SAMPLE = "3a32dd295274465dc4cdf5f3"
MODEL = "bge-small-en-v1.5-b2"
LAYOUT = {"child": 384, "parent": 800, "overlap": 10, "strategy": "parent_child"}
RUNTIME = {"profile": "reference", "threads": 4, "batch": 16, "bucket": True}
KINDS = {
    "patient_education": "patient_education",
    "guidelines": "clinical_guidelines",
    "clinical_practice_guideline": "clinical_guidelines",
    "nursing_textbook": "medical_references",
    "textbook": "medical_references",
    "systematic_reviews": "biomedical_research",
    "meta_analyses": "biomedical_research",
    "review_articles": "biomedical_research",
}


def identity(*parts):
    return digest(canonical(parts))


def cohort():
    pin = json.loads(_bounded(PROJECT_ROOT / "data/registry/knowledge-pilot.json", 24_000))
    ids = pin["documents"]
    if (
        pin["sample"] != SAMPLE
        or len(ids) != 200
        or ids != sorted(set(ids))
        or digest(canonical(ids))
        != "ed6a530da5ced18789ac4c6b6e7b77d3e84b81557c029e76786899b0d00f7c2a"
    ):
        raise KnowledgeError("The owner-approved B2 pilot cohort is invalid.")
    return ids


def home(root):
    path = safe_path(root, "evaluation", "retrieval", "knowledge_pilot")
    path.mkdir(parents=True, exist_ok=True)
    return path


def configs():
    pins = benchmark_artifacts.pins()
    out = []
    for name, keys in CANDIDATES.items():
        p = PROFILES[name]
        for width in (384, 512, 1024) if name == "qwen3_embedding" else (p["dimension"],):
            out.append(
                {
                    "id": MODEL if name == "bge_small" else f"{name}-{width}-reference",
                    "dimension": width,
                    "metric": p["scoring"],
                    "contract": {
                        **p,
                        "artifacts": [pins[key] for key in keys],
                        "precision": "float32",
                        "query_format": "prefix_plus_query",
                        "passage_format": "title_text_pair" if name == "medcpt" else "body",
                        "reduction": "prefix_then_l2_normalize"
                        if width < p["dimension"]
                        else "none",
                        "execution": RUNTIME,
                        "tokenizer": "pinned_fast_with_special_tokens_no_truncation",
                    },
                }
            )
    return out


def _collect(root, include_body, excluded=()):
    observations, passages, documents = [], [], {}
    skipped = Counter()
    with benchmark_corpus.audited_snapshot(root) as (manifest, db, current):
        for doc in cohort():
            ref = current.get(doc)
            row = db.execute(
                """SELECT f.* FROM active JOIN findings f
                USING(document_id,source_version,pipeline) WHERE f.document_id=?""",
                (doc,),
            ).fetchone()
            finding = quality._payload(row) if row is not None else None
            current_finding = bool(
                finding
                and ref
                and finding["reference"] == ref
                and row["pipeline"] == quality.VERSION
            )
            allowed = benchmark_corpus.allowed_sections(finding) if current_finding else None
            gate = {
                "doc": doc,
                "version": ref["source_version"] if ref else None,
                "finding": row["payload_hash"] if current_finding else None,
                "state": finding["eligibility"] if current_finding else "missing_or_stale",
                "accepted": bool(allowed),
                "reasons": finding["eligibility_reasons"]
                if current_finding
                else ["missing_or_stale"],
            }
            observations.append(gate)
            if doc in excluded:
                skipped["operator_denied"] += 1
                continue
            if not allowed:
                skipped[gate["state"]] += 1
                continue
            if not include_body:
                continue
            parts = list(benchmark_corpus._passages(root, ref, finding, allowed, skipped))
            skipped["excluded_sections"] += len(finding["normalized_structure"]) - len(parts)
            if not parts:
                skipped["no_usable_document"] += 1
                continue
            strata = benchmark_corpus._stratum(finding, allowed)
            ev = finding["evidence"]
            collection = KINDS.get(strata["type"])
            if collection is None or collection == "patient_education":
                skipped["unavailable_collection"] += 1
                continue
            memberships = [collection]
            if strata["india"]:
                memberships.append("indian_healthcare")
            documents[doc] = {
                **gate,
                "id": identity(doc, gate["version"], gate["finding"]),
                "source": ref["source"],
                "license": ev["license"],
                "clinical_review": "pending",
                "specialty": strata["domain"],
                "evidence": strata["type"],
                "jurisdiction": "IN" if strata["india"] else (ev.get("jurisdiction") or "global"),
                "title": parts[0].title,
                "reference": ref,
                "cleaned_sha": finding["cleaned_content_sha256"],
                "collections": memberships,
            }
            passages.extend(parts)
    stamp = identity(manifest["artifact_checksum"], observations)
    return stamp, observations, documents, passages, skipped


def authority(root):
    return _collect(root, False)[0]


def prepare(root, *, minutes=None, excluded=(), layout_options=None):
    start = time.perf_counter()
    stamp, observations, documents, passages, skipped = _collect(root, True, excluded)
    encoder = DenseEncoder(root, "bge_small", RUNTIME["threads"])
    tokenizer = encoder._tokenizer("passage").backend_tokenizer
    tokenizer.no_padding()
    tokenizer.no_truncation()

    @lru_cache(maxsize=2048)
    def count(text, title=""):
        # BGE-small's pinned passage input is body only. The query prefix is applied by encode().
        return len(tokenizer.encode(text).ids)

    model_runtime = encoder.identity
    options = LAYOUT if layout_options is None else layout_options
    layout = identity("b2-layout-v1", options, encoder.pins["bge_small"], model_runtime)
    encoder.identity = identity("b2-embedding-v1", encoder.identity, layout, RUNTIME)
    chunks, sizes = make_chunks(
        passages,
        strategy=options["strategy"],
        size=options["child"],
        parent=options["parent"],
        overlap=options["overlap"],
        count=count,
    )
    if not chunks or len(chunks) > 20_000:
        raise KnowledgeError("The B2 pilot produced an invalid number of child chunks.")
    integrity = benchmark.check_spans(chunks, passages)
    groups = defaultdict(list)
    for chunk in chunks:
        groups[chunk.document, chunk.section].append(chunk)
    children = []
    payload = defaultdict(list)
    parents = set()
    for p in passages:
        v = documents[p.document]["id"]
        section = identity(v, p.section, digest(p.text.encode()))
        rows = []
        for chunk in groups[p.document, p.section]:
            a, b = chunk.parent_start, chunk.parent_end
            parent = identity(section, layout, a, b)
            child = identity(section, layout, chunk.start, chunk.end)
            parents.add(parent)
            rows.append(
                {
                    "id": child,
                    "parent": parent,
                    "pstart": a,
                    "pend": b,
                    "parent_tokens": count(p.text[a:b]),
                    "start": chunk.start,
                    "end": chunk.end,
                    "tokens": chunk.tokens,
                    "sha": digest(chunk.text.encode()),
                    "body": chunk.text,
                    "offset": len(children),
                }
            )
            children.append(chunk)
        payload[p.document].append(
            {
                "id": section,
                "ordinal": p.section,
                "role": p.role,
                "heading": p.heading,
                "body": p.text,
                "sha": digest(p.text.encode()),
                "children": rows,
            }
        )
    for doc, sections in payload.items():
        documents[doc]["sections"] = sections
    stats = {
        **sizes,
        **dict(skipped),
        **integrity,
        "pilot_documents": len(documents),
        "sections": len(passages),
        "represented_sections": sum(bool(rows) for rows in groups.values()),
        "parents": len(parents),
        "chunk_seconds": time.perf_counter() - start,
        "authority": stamp,
        "layout": layout,
        "layout_contract": options,
        "encoder": encoder.identity,
        "model_runtime": model_runtime,
        "benchmark_vectors_reused": 0,
    }
    manifest = identity(
        stamp, layout, encoder.identity, sorted(documents), [c.locator() for c in children]
    )
    matrix = None
    if minutes is not None:
        opts = SimpleNamespace(**RUNTIME, execution="reference")
        inputs = [(c.text, c.title) for c in children]
        try:
            matrix, counters = benchmark_extended._vectors(
                home(root),
                encoder,
                inputs,
                "passage",
                opts,
                time.monotonic() + minutes * 60,
            )
        finally:
            encoder.release()
        stats["vectors"] = counters
    stats.update(benchmark._resource(), index=manifest)
    return stats, observations, documents, matrix
