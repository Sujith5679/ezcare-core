"""Paired retrieval evaluations using frozen stable source spans."""

import json
import math
import statistics
import time
from collections import Counter, defaultdict
from types import SimpleNamespace

from .. import benchmark as prior_benchmark
from .. import benchmark_eval, pilot_db, pilot_plan
from ..benchmark_extended_eval import availability
from ..documents import canonical, digest
from ..registry import KnowledgeError, safe_path
from .contracts import Config, Request
from .query import expansion, preprocess
from .ranking import fuse
from .service import elapsed

FIXED = "f59e9b50384fb409b812e6d3cb5cceef33f691034042745c2b0d7955e853b9f8"
CUTOFFS = (5, 10, 20, 50, 100)
BENCH_QUERIES = (
    Request("pulmonary hypertension exercise trial"),
    Request("obstetric guidelines", ("indian_healthcare",)),
    Request("nursing enteral nutrition", ("medical_references",), {"source": "ncbi_bookshelf"}),
    Request("Show patient education explaining glaucoma in plain language."),
)


def _durations(samples):
    return {
        name: {
            "n": len(values),
            "p50": statistics.median(values),
            "p95": sorted(values)[math.ceil(len(values) * 0.95) - 1],
        }
        for name, values in samples.items()
        if values
    }


def _snapshot(service):
    authority = service.authority()
    base = {"config": pilot_plan.MODEL, "authority": authority}
    state = service.read(base | {"action": "state"})
    return base | {"snapshot": state["snapshot"]}, state


def _cases(root, split, stamp):
    home = safe_path(root, "evaluation", "retrieval")
    if split == "development":
        path = safe_path(home, "extended_benchmark", "judgments", pilot_plan.SAMPLE + ".json")
        data = json.loads(path.read_text(encoding="utf-8"))
        if digest(canonical(data["cases"])) != data["sha256"]:
            raise KnowledgeError("The archived development judgment digest no longer matches.")
        return [case for case in data["cases"] if case["split"] == "development"], data["sha256"]
    data = json.loads(safe_path(home, "c-fixed-judgments.json").read_text(encoding="utf-8"))
    receipt = data.pop("sha256")
    if receipt != FIXED or digest(canonical(data)) != FIXED or data["authority"] != stamp:
        raise KnowledgeError("The fixed C judgments or their source authority changed.")
    return data["cases"], receipt


def _spans(service, base, cases):
    authority, _, _, passages, _ = pilot_plan._collect(service.root, True)
    if authority != base["authority"]:
        raise KnowledgeError("The C evaluation source pool changed.")
    canonical_sources = {(p.document, p.version, p.section): p.text for p in passages}
    for case in cases:
        for label in (*case["judgments"], *case["hard_negatives"]):
            key = label["document_id"], label["source_version"], label["section"]
            body = canonical_sources.get(key, "")
            if not 0 <= label["start"] < label["end"] <= len(body):
                raise KnowledgeError(
                    "A frozen judgment is outside current eligible source content."
                )
            anchor = body[label["start"] : label["end"]]
            if "span_sha256" in label and digest(anchor.encode()) != label["span_sha256"]:
                raise KnowledgeError("A frozen C span hash no longer matches the source.")
    ranges = service.read(base | {"action": "ranges"})["result"]
    chunks = {}
    for doc, version, section, start, end, parent_start, parent_end, key, sha in ranges:
        source = canonical_sources.get((doc, version, section), "")
        if not 0 <= parent_start <= start < end <= parent_end <= len(source) or (
            digest(source[start:end].encode()) != sha
        ):
            raise KnowledgeError("C integrity verification found an ineligible or changed span.")
        chunks[key] = SimpleNamespace(
            document=doc,
            version=version,
            section=section,
            start=start,
            end=end,
            parent_start=parent_start,
            parent_end=parent_end,
        )
    return chunks


def _profiles(service, base, case, collections):
    query = preprocess(case["text"])
    common = base | {"query": query.normalized, "k": 100}
    vector = service.embedding(query.normalized, base["config"])
    selected = case.get("collection") or next(iter(query.collection_hints), None)
    with_collection = [selected] if selected else []
    has_collection = not selected or selected in collections
    plain = {"action": "lexical", "codes": []}
    payloads = [
        {"action": "exact", "vector": vector},
        {"action": "ann", "vector": vector},
        plain | {"lexical": "plain"},
        plain | {"lexical": "weighted"},
        plain | {"lexical": "phrase"},
        {"action": "terms", "lookups": query.lookups},
    ]
    if has_collection and selected:
        payloads += [
            {"action": "ann", "vector": vector, "collections": with_collection},
            plain | {"lexical": "weighted", "collections": with_collection},
        ]
    reads = pilot_db.call("hybrid", [common | payload for payload in payloads])
    exact, ann, literal, lexical, phrase, term_rows = (result["result"] for result in reads[:6])
    if not has_collection:
        scoped_dense, scoped_lexical = [], []
    elif selected:
        scoped_dense, scoped_lexical = (result["result"] for result in reads[6:])
        scoped_exact = service.read(
            common
            | {
                "action": "exact",
                "vector": vector,
                "collections": with_collection,
            }
        )["result"]
    else:
        scoped_dense, scoped_lexical, scoped_exact = ann, lexical, exact
    expanded, ambiguous = expansion(term_rows, enabled=True)
    expanded_codes = sorted(set(query.identifiers) | set(expanded))[:8]
    expanded_lexical = (
        lexical
        if not expanded_codes
        else service.read(common | plain | {"lexical": "weighted", "codes": expanded_codes})[
            "result"
        ]
    )
    scopes = {}
    if has_collection:
        attempted = {row["id"] for row in scoped_dense}
        reference = {row["id"] for row in scoped_exact}
        scopes = {
            "exact_candidates": len(reference),
            "ann_candidates": len(attempted),
            "recall_at_100": len(reference & attempted) / len(reference) if reference else None,
            "fallback": len(attempted) < 100,
        }
        if len(attempted) < 100:
            scoped_dense = scoped_exact
    dense = ann if len(ann) >= 100 else exact
    paths = {"dense": dense, "lexical": lexical}
    default = fuse(paths)
    variants = {
        "exact_dense": [row["id"] for row in exact],
        "hnsw_dense": [row["id"] for row in ann],
        "fts_simple_and": [row["id"] for row in literal],
        "fts_weighted": [row["id"] for row in lexical],
        "fts_phrase": [row["id"] for row in phrase],
        "rrf_60_100": [item.id for item in default[:100]],
        "rrf_60_100_lexical_quarter_weight": [
            item.id for item in fuse(paths, weights={"lexical": 0.25})[:100]
        ],
        "terminology_hybrid": [
            item.id for item in fuse({"dense": dense, "lexical": expanded_lexical})[:100]
        ],
        "collection_hybrid": [
            item.id for item in fuse({"dense": scoped_dense, "lexical": scoped_lexical})[:100]
        ],
        "parent_span_ceiling": [item.id for item in default[:100]],
    }
    terms = {
        "linked_expansions": len(expanded),
        "dictionary_terms": len(term_rows["matches"]),
        "ambiguous_terms": len(ambiguous),
        "scope": scopes,
    }
    return variants, default, paths, terms


def _reranking_variants(scorer, text, default):
    sample = default[:100]
    tick = time.perf_counter()
    try:
        values = scorer(text, [item.body for item in sample], 45.0) if sample else []
        if len(values) != len(sample) or any(
            v is not None and not math.isfinite(v) for v in values
        ):
            raise KnowledgeError("Invalid reranking scores.")
        status = "scored"
    except (TimeoutError, KnowledgeError, OSError, RuntimeError):
        values = [None] * len(sample)
        status = "timeout_or_unavailable"
    result = {}
    for depth in (20, 50, 100):
        reordered = iter(
            sorted(
                ((index, value) for index, value in enumerate(values[:depth]) if value is not None),
                key=lambda entry: (-entry[1], entry[0]),
            )
        )
        result[f"minilm_{depth}"] = [
            sample[next(reordered)[0]].id if value is not None and index < depth else item.id
            for index, (item, value) in enumerate(zip(sample, values, strict=True))
        ]
    return result, {
        "status": status,
        "scored_pairs": sum(v is not None for v in values),
        "unchanged_pairs": sum(v is None for v in values),
        "depth_100_ms": elapsed(tick),
    }


def _summary(rows):
    def aggregate(group):
        keys = sorted({name for row in group for name in row["metrics"]})
        return {
            key: statistics.mean(row["metrics"][key] for row in group if key in row["metrics"])
            for key in keys
        }

    grouped = defaultdict(list)
    for row in rows:
        grouped[row["category"]].append(row)
        if row["category"] == "multilingual":
            grouped[row["language"]].append(row)
    return {
        "overall": aggregate(rows),
        "slices": {
            group: {"queries": len(items), **aggregate(items)} for group, items in grouped.items()
        },
    }


def run(service, split, *, with_reranking):
    base, state = _snapshot(service)
    cases, receipt = _cases(service.root, split, base["authority"])
    chunks = _spans(service, base, cases)
    collections = {row["id"] for row in state["result"]["collections"] if row["documents"]}
    pool = availability(list(chunks.values()), cases)
    rows = defaultdict(list)
    audit = {}
    for case in cases:
        variants, fused, paths, terms = _profiles(service, base, case, collections)
        audit[case["id"]] = terms
        if split == "development":
            for weight, depth in ((20, 100), (100, 100), (60, 50), (60, 20)):
                ranking = fuse(
                    {name: hits[:depth] for name, hits in paths.items()}, rank_constant=weight
                )
                variants[f"rrf_{weight}_{depth}"] = [item.id for item in ranking[:100]]
        if with_reranking:
            reordered, info = _reranking_variants(
                service.scorer, preprocess(case["text"]).normalized, fused
            )
            audit[case["id"]]["reranking"] = info
            variants.update(reordered)
        for name, ids in variants.items():
            hits = [chunks[key] for key in ids]
            if name == "parent_span_ceiling":
                unique = {}
                for hit in hits:
                    identity = (
                        hit.document,
                        hit.version,
                        hit.section,
                        hit.parent_start,
                        hit.parent_end,
                    )
                    unique.setdefault(
                        identity,
                        SimpleNamespace(
                            **(
                                vars(hit)
                                | {
                                    "start": hit.parent_start,
                                    "end": hit.parent_end,
                                }
                            )
                        ),
                    )
                hits = list(unique.values())
            rows[name].append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "language": case["language"],
                    "metrics": benchmark_eval.metrics(case, hits, cutoffs=CUTOFFS),
                }
            )
    if service.authority() != base["authority"]:
        raise KnowledgeError("The source authority changed during C evaluation.")
    service.read(base | {"action": "assert"})
    report = {
        "split": split,
        "judgments_digest": receipt,
        "queries": len(cases),
        "manifest": state["manifest"],
        "availability": pool,
        "verified_chunks": len(chunks),
        "held_content_leakage": 0,
        "profiles": {name: _summary(values) for name, values in rows.items()},
        "rows": dict(rows),
        "audit": audit,
        "resources": prior_benchmark._resource(),
        "reranker_peak_process_rss_bytes": service.scorer.peak_bytes,
    }
    prior_benchmark._write_json(pilot_plan.home(service.root), (f"c-{split}.json",), report)
    return {name: value for name, value in report.items() if name not in {"rows", "audit"}}


def benchmark(service, rounds):
    profiles = {
        "sequential": Config(expand_terms=True),
        "concurrent": Config(expand_terms=True, concurrent=True),
        "rerank20": Config(expand_terms=True, rerank_depth=20, rerank_seconds=45),
        "rerank50": Config(expand_terms=True, rerank_depth=50, rerank_seconds=45),
        "rerank100": Config(expand_terms=True, rerank_depth=100, rerank_seconds=45),
        "timeout": Config(expand_terms=True, rerank_depth=20, rerank_seconds=0.05),
    }
    service.embedding("pilot warmup", pilot_plan.MODEL)
    report = {}
    signatures = {}
    for name, cfg in profiles.items():
        times = defaultdict(list)
        diagnostics = Counter()
        requests = BENCH_QUERIES if name in {"sequential", "concurrent"} else BENCH_QUERIES[:1]
        for _ in range(rounds):
            for request in requests:
                result = service.run(request, cfg)
                for part, ms in result.timings_ms.items():
                    times[part].append(ms)
                diagnostics.update(item.code for item in result.diagnostics)
                fingerprint = tuple(p.child_id for p in result.passages)
                if name == "sequential":
                    signatures[request.query] = fingerprint
                elif name == "concurrent" and fingerprint != signatures[request.query]:
                    raise KnowledgeError("Concurrent retrieval changed a reference ranking.")
                elif name == "timeout" and (
                    fingerprint != signatures[request.query]
                    or not any(item.code == "reranking_timeout" for item in result.diagnostics)
                ):
                    raise KnowledgeError("The MiniLM timeout did not preserve the fused ranking.")
        report[name] = {"timings_ms": _durations(times), "diagnostics": dict(diagnostics)}
    report["resources"] = prior_benchmark._resource()
    report["reranker_peak_process_rss_bytes"] = service.scorer.peak_bytes
    prior_benchmark._write_json(pilot_plan.home(service.root), ("c-performance.json",), report)
    return report
