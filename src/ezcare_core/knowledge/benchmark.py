"""Local B1 sampling, experiments and result publication."""

import csv
import io
import json
import os
import platform
import time
from collections import Counter, defaultdict, deque

from filelock import FileLock

from . import benchmark_artifacts as artifacts
from . import benchmark_corpus as corpus
from . import benchmark_eval as evaluation
from .benchmark_chunks import STRATEGIES, make_chunks, proxy_tokens
from .documents import canonical, digest
from .pipeline import _bounded, _write
from .registry import KnowledgeError, safe_path

FOLDER = ("evaluation", "retrieval", "embedding_benchmark")
PRESET = (
    ("fixed", 256, 10, 1000),
    ("recursive", 256, 10, 1000),
    ("semantic", 256, 10, 1000),
    ("structure", 256, 10, 1000),
    ("parent_child", 256, 10, 1000),
    ("adaptive", 256, 10, 1000),
    ("parent_child", 128, 10, 1000),
    ("parent_child", 384, 10, 1000),
    ("parent_child", 256, 0, 1000),
    ("parent_child", 256, 20, 1000),
    ("parent_child", 256, 10, 800),
    ("parent_child", 256, 10, 1200),
)


def _folder(root):
    return safe_path(root, *FOLDER)


def _write_json(home, parts, value):
    _write(safe_path(home, *parts), canonical(value) + b"\n")


def _families(root):
    report = safe_path(root, "corpus", "duplicate_reports", "candidates.json")
    if not report.is_file():
        return {}
    parent = {}

    def base(value):
        while value in parent:
            value = parent[value]
        return value

    for row in json.loads(_bounded(report, 16 * 2**20))["pairs"]:
        left, right = sorted((base(row["left"]), base(row["right"])))
        if left != right:
            parent[right] = left
    return {key: base(key) for key in parent}


def _prepare(root, home, count, seed):
    start = time.perf_counter()
    manifest, passages = corpus.sample(root, count, seed)
    q = evaluation.query_set(passages, seed, _families(root))
    try:
        partition = evaluation.verify_queries(q, passages)
    except ValueError:
        raise KnowledgeError(
            "The benchmark judgments failed their source or split checks."
        ) from None
    sample_id = digest(canonical(manifest))[:24]
    # Versions reference canonical inputs and retain no body text.
    _write_json(home, ("corpus_samples", f"{sample_id}.json"), manifest)
    _write_json(
        home,
        ("relevance_judgments", f"{sample_id}.json"),
        [{k: v for k, v in row.items() if k != "text"} for row in q],
    )
    for split in ("development", "held_out"):
        _write_json(
            home,
            ("queries", split, f"{sample_id}.json"),
            [
                {k: row[k] for k in ("id", "text", "topic", "category")}
                for row in q
                if row["split"] == split
            ],
        )
    info = {
        "sample_id": sample_id,
        "sample_documents": len(manifest["documents"]),
        "sample_sections": len(passages),
        "sample_seconds": time.perf_counter() - start,
        "queries": len(q),
        "judged_document_split": partition,
        "coverage": manifest["coverage"],
        "eligible_pool_by_type": manifest["eligible_pool_by_type"],
        "judgment_summary": dict(Counter(f"{r['split']}:{r['sufficiency']}" for r in q)),
        "passages_sha256": corpus.passage_signature(passages),
    }
    _write_json(home, ("manifests", f"{sample_id}.json"), info)
    return manifest, passages, q, info


def _select_queries(queries, split, maximum):
    groups = defaultdict(deque)
    for q in queries:
        if q["split"] == split:
            groups[q["category"]].append(q)
    result = []
    while groups and (not maximum or len(result) < maximum):
        for key in list(groups):
            result.append(groups[key].popleft())
            if not groups[key]:
                groups.pop(key)
            if maximum and len(result) == maximum:
                break
    return result


def _limit_chunks(chunks, maximum):
    if not maximum or len(chunks) <= maximum:
        return chunks
    groups = defaultdict(deque)
    for chunk in chunks:
        groups[chunk.document].append(chunk)
    result = []
    while groups and len(result) < maximum:
        for key in list(groups):
            result.append(groups[key].popleft())
            if not groups[key]:
                groups.pop(key)
            if len(result) == maximum:
                break
    return result


def check_spans(chunks, passages):
    eligible = {(p.document, p.version, p.section): p for p in passages}
    for chunk in chunks:
        p = eligible.get((chunk.document, chunk.version, chunk.section))
        if (
            not p
            or not 0
            <= chunk.parent_start
            <= chunk.start
            < chunk.end
            <= chunk.parent_end
            <= len(p.text)
            or chunk.text != p.text[chunk.start : chunk.end]
            or chunk.title != p.title
            or (p.scope == "restricted_sections" and chunk.title)
        ):
            raise KnowledgeError(
                "The benchmark rejected a held or inconsistent chunk or parent span."
            )
    return {
        "checked_chunks": len(chunks),
        "held_content_leakage": 0,
        "restricted_section_leakage": 0,
    }


def _resource():
    output = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "cpu": platform.processor(),
        "logical_processors": os.cpu_count(),
    }
    if os.name == "nt":
        import ctypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
                (key, ctypes.c_size_t)
                for key in ("peak", "rss", "a", "b", "c", "d", "pagefile", "peakpagefile")
            ]

        values = Counters()
        values.cb = ctypes.sizeof(values)
        ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        handle = ctypes.windll.kernel32.GetCurrentProcess()
        if ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(handle), ctypes.byref(values), values.cb
        ):
            output["peak_process_rss_bytes"] = values.peak
    return output


def _view(result):
    return {k: v for k, v in result.items() if k not in {"rows", "category_metrics"}}


def _run_id(conf):
    return digest(canonical(conf))[:24]


def _publish(home, kind, conf, chunks, result):
    identity = _run_id(conf)
    result = {"run_id": identity, "configuration": conf, **result}
    _write_json(home, ("configurations", f"{identity}.json"), conf)
    _write_json(home, ("chunks", f"{identity}.json"), [c.locator() for c in chunks])
    _write_json(home, ("results", kind, f"{identity}.json"), result)
    return _view(result)


def _freeze_allowed(home, conf):
    if conf["split"] == "development":
        return
    try:
        allowed = json.loads(_bounded(safe_path(home, "manifests", "frozen.json"), 64_000))[
            "configurations"
        ]
    except KnowledgeError:
        raise KnowledgeError(
            "Freeze the development configurations before held-out evaluation."
        ) from None
    compared = {**conf, "split": "development"}
    if compared not in allowed:
        raise KnowledgeError("The requested held-out configuration was not frozen on development.")


def _lexical(home, args, passages, queries, info, configs):
    output = []
    for strategy, size, overlap, parent in configs:
        start = time.perf_counter()
        conf = {
            "kind": "bm25",
            "sample_id": info["sample_id"],
            "split": args.split,
            "seed": args.seed,
            "strategy": strategy,
            "size": size,
            "overlap": overlap,
            "parent": parent,
            "max_chunks": args.max_chunks,
            "max_queries": args.max_queries,
            "token_budget": "unicode_proxy_for_lexical_only",
        }
        _freeze_allowed(home, conf)
        chunks, stats = make_chunks(
            passages, strategy=strategy, size=size, overlap=overlap, parent=parent
        )
        chunks = _limit_chunks(chunks, args.max_chunks)
        integrity = check_spans(chunks, passages)
        prepared = time.perf_counter()
        index = evaluation.BM25(chunks)
        indexed = time.perf_counter()
        result = evaluation.evaluate(chunks, queries, index.search)
        result.update(
            chunking=stats,
            integrity=integrity,
            ranked_chunk_count=len(chunks),
            chunking_seconds=prepared - start,
            indexing_seconds=indexed - prepared,
            total_seconds=time.perf_counter() - start,
            resource=_resource(),
        )
        output.append(_publish(home, "chunking_comparison", conf, chunks, result))
    return output


def _token_filter(chunks, queries, encoders):
    safe = [True] * len(chunks)
    good_queries = [True] * len(queries)
    observed = {}
    for encoder in encoders:
        max_document = 0
        for offset in range(0, len(chunks), 256):
            pairs = [(c.text, c.title) for c in chunks[offset : offset + 256]]
            for i, n in enumerate(encoder.lengths(pairs, "passage"), offset):
                safe[i] &= n <= encoder.profile["passage_limit"]
                max_document = max(max_document, n)
        for offset in range(0, len(queries), 64):
            pairs = [(q["text"], "") for q in queries[offset : offset + 64]]
            for i, n in enumerate(encoder.lengths(pairs, "query"), offset):
                good_queries[i] &= n <= encoder.profile["query_limit"]
        observed[encoder.name] = max_document
    return (
        [c for c, ok in zip(chunks, safe, strict=True) if ok],
        [q for q, ok in zip(queries, good_queries, strict=True) if ok],
        observed,
    )


def _dense(home, root, args, passages, queries, info):
    from . import benchmark_dense as dense

    model, profile = args.model, dense.PROFILES[args.model]
    query_started = time.perf_counter()
    encoder = dense.DenseEncoder(root, model, args.threads)
    all_models = list(dense.PROFILES) if args.shared else [model]
    tokenizers = [
        encoder if name == model else dense.DenseEncoder(root, name, args.threads)
        for name in all_models
    ]
    count = (
        proxy_tokens
        if args.shared
        else lambda text, title="": encoder.lengths([(text, title)], "passage")[0]
    )
    conf = {
        "kind": "dense",
        "model": model,
        "identity": encoder.identity,
        "sample_id": info["sample_id"],
        "split": args.split,
        "seed": args.seed,
        "strategy": args.strategy,
        "size": args.size,
        "overlap": args.overlap,
        "parent": args.parent,
        "max_chunks": args.max_chunks,
        "max_queries": args.max_queries,
        "shared": args.shared,
        "scoring": args.scoring or profile["scoring"],
    }
    configurations = args.dimensions or [profile["dimension"]]
    for dimension in configurations:
        _freeze_allowed(home, {**conf, "active_dimension": dimension})
    cpu_start = time.process_time()
    chunks, stats = make_chunks(
        passages,
        strategy=args.strategy,
        size=args.size,
        overlap=args.overlap,
        parent=args.parent,
        count=count,
    )
    chunks = _limit_chunks(chunks, args.max_chunks)
    before_filter = (len(chunks), len(queries))
    chunks, queries, observed = _token_filter(chunks, queries, tokenizers)
    if not chunks or not queries:
        raise KnowledgeError("No inference input fit the selected tokenizer contracts.")
    integrity = check_spans(chunks, passages)
    chunk_seconds = time.perf_counter() - query_started
    deadline = time.monotonic() + args.minutes * 60
    try:
        p, pstats = dense.vectorize(
            home,
            encoder,
            [(c.text, c.title) for c in chunks],
            "passage",
            batch=args.batch,
            deadline=deadline,
            max_cache_mib=args.cache_mib,
        )
        q, qstats = dense.vectorize(
            home,
            encoder,
            [(r["text"], "") for r in queries],
            "query",
            batch=args.batch,
            deadline=deadline,
            max_cache_mib=args.cache_mib,
        )
        result = []
        np = encoder.np
        encoder.encode([(queries[0]["text"], "")], "query")
        query_latency = []
        for row in queries[:8]:
            tick = time.perf_counter()
            encoder.encode([(row["text"], "")], "query")
            query_latency.append((time.perf_counter() - tick) * 1000)
        query_latency.sort()
        for dimension in configurations:
            passages_matrix = (
                dense.reduce_qwen(p, dimension, np) if model == "qwen3_embedding" else p
            )
            queries_matrix = (
                dense.reduce_qwen(q, dimension, np) if model == "qwen3_embedding" else q
            )
            rank_scoring = conf["scoring"]
            if rank_scoring == "cosine":
                passages_matrix = dense.normalize(passages_matrix, np)
                queries_matrix = dense.normalize(queries_matrix, np)
                rank_scoring = "inner"
            row_by_text = {row["text"]: i for i, row in enumerate(queries)}

            def search(
                value,
                queries_matrix=queries_matrix,
                row_by_text=row_by_text,
                passages_matrix=passages_matrix,
                rank_scoring=rank_scoring,
            ):
                return dense.exact_rank(
                    queries_matrix[[row_by_text[value]], :], passages_matrix, rank_scoring, np
                )[0]

            report = evaluation.evaluate(chunks, queries, search)
            report.update(
                chunking=stats,
                integrity=integrity,
                dense_dimension=dimension,
                ranked_chunk_count=len(chunks),
                query_and_passage_sha256=digest(
                    canonical([[c.locator() for c in chunks], [r["id"] for r in queries]])
                ),
                theoretical_vector_bytes=int(passages_matrix.nbytes),
                actual_cache_bytes=pstats["cache_bytes"],
                passage_inference=pstats,
                query_inference=qstats,
                tokenizer_maximum_seen=observed,
                rejected_over_limit_chunks=before_filter[0] - len(chunks),
                rejected_over_limit_queries=before_filter[1] - len(queries),
                cold_load_seconds=encoder.model_load_times,
                runtime_versions=encoder.runtime_versions,
                expected_profiles=profile,
                threads=args.threads,
                batch_size=args.batch,
                cpu_seconds=time.process_time() - cpu_start,
                chunking_seconds=chunk_seconds,
                wall_seconds=time.perf_counter() - query_started,
                resource=_resource(),
                warm_query_embedding_ms={
                    "samples": len(query_latency),
                    "p50": query_latency[(len(query_latency) - 1) // 2],
                    "p95": query_latency[-1],
                },
            )
            kind = (
                "dimension_comparison"
                if len(configurations) > 1
                else "model_comparison"
                if conf["scoring"] == profile["scoring"]
                else "scoring_comparison"
            )
            result.append(
                _publish(home, kind, {**conf, "active_dimension": dimension}, chunks, report)
            )
        return result
    finally:
        encoder.release()


def _read_results(home):
    folder = safe_path(home, "results")
    for path in sorted(folder.glob("*/*.json")):
        guarded = safe_path(home, *path.relative_to(home).parts)
        yield json.loads(_bounded(guarded, 64 * 2**20))


def _compare(home):
    rows = []
    for result in _read_results(home):
        c = result["configuration"]
        m = result["metrics"]
        rows.append(
            {
                "run_id": result["run_id"],
                "split": c["split"],
                "sample_id": c["sample_id"],
                "method": c.get("model", c["kind"]),
                "strategy": c["strategy"],
                "size": c["size"],
                "overlap": c["overlap"],
                "parent": c["parent"],
                "dimension": c.get("active_dimension"),
                "chunks": result["ranked_chunk_count"],
                "queries": result["queries"],
                "judged": result["judged_queries"],
                "mrr": m.get("mrr"),
                "ndcg@10": m.get("ndcg@10"),
                "passage_recall@10": m.get("passage_recall@10"),
                "parent_aspects@10": m.get("parent_aspect_coverage@10"),
                "p50_ms": result["latency_p50_ms"],
                "p95_ms": result["latency_p95_ms"],
                "scoring": c.get("scoring", "BM25"),
                "held_leakage": result["integrity"]["held_content_leakage"],
            }
        )
    if rows:
        out = io.StringIO()
        writer = csv.DictWriter(out, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        _write(safe_path(home, "reports", "comparison.csv"), out.getvalue().encode())
    return {"runs": len(rows), "results": rows}


def add_command(subcommands):
    command = subcommands.add_parser("benchmark", help="Offline B1 retrieval experiments.")
    actions = command.add_subparsers(dest="action", required=True)
    for name in ("prepare", "lexical", "dense", "smoke", "download", "compare", "freeze"):
        p = actions.add_parser(name)
        if name == "download":
            p.add_argument("--model", choices=tuple(artifacts.CANDIDATES) + ("all",), default="all")
            p.add_argument("--max-transfer-mib", type=int, default=5120)
            p.add_argument("--approve-download", action="store_true")
        if name in {"smoke", "dense"}:
            p.add_argument("--model", choices=artifacts.CANDIDATES, required=True)
            p.add_argument("--threads", type=int, choices=range(1, 9), default=4, metavar="1..8")
        if name in {"prepare", "lexical", "dense"}:
            p.add_argument("--sample", type=int, default=100)
            p.add_argument("--seed", type=int, default=20261211)
        if name in {"lexical", "dense"}:
            p.add_argument("--strategy", choices=sorted(STRATEGIES), default="structure")
            p.add_argument("--size", type=int, choices=(128, 256, 384, 512, 768, 1024), default=128)
            p.add_argument("--overlap", type=int, choices=(0, 10, 20), default=10)
            p.add_argument("--parent", type=int, choices=(800, 1000, 1200), default=1000)
            p.add_argument("--split", choices=("development", "held_out"), default="development")
            p.add_argument("--max-queries", type=int, default=0)
            p.add_argument("--max-chunks", type=int, default=0 if name == "lexical" else 384)
        if name == "lexical":
            p.add_argument("--matrix", action="store_true")
        if name == "dense":
            p.add_argument("--shared", action="store_true")
            p.add_argument("--scoring", choices=("cosine", "inner", "euclidean"))
            p.add_argument("--dimensions", type=int, nargs="+")
            p.add_argument("--batch", type=int, choices=range(1, 33), default=4, metavar="1..32")
            p.add_argument(
                "--minutes", type=int, choices=range(1, 181), default=20, metavar="1..180"
            )
            p.add_argument(
                "--cache-mib", type=int, choices=range(8, 513), default=128, metavar="8..512"
            )
        if name == "freeze":
            p.add_argument("run_ids", nargs="+")


def run(args):
    root = args.data_root.resolve()
    if args.action == "download":
        if not args.approve_download:
            raise KnowledgeError(
                "A separately approved B1 artifact download requires --approve-download."
            )
        models = list(artifacts.CANDIDATES) if args.model == "all" else [args.model]
        result = artifacts.acquire(root, models, args.max_transfer_mib)
        return {
            "state": "complete" if result["complete"] else "publisher_or_integrity_error",
            **result,
        }
    home = _folder(root)
    home.mkdir(parents=True, exist_ok=True)
    with FileLock(safe_path(home, "benchmark.lock"), timeout=0):
        if args.action == "smoke":
            from .benchmark_dense import smoke

            result = smoke(root, args.model, args.threads)
            _write_json(home, ("reports", f"smoke-{args.model}.json"), result)
            return result
        if args.action == "compare":
            return _compare(home)
        if args.action == "freeze":
            wanted = set(args.run_ids)
            if not 1 <= len(wanted) <= 8:
                raise KnowledgeError("Freeze one to eight development results.")
            configurations = []
            for row in _read_results(home):
                if row["run_id"] in wanted and row["configuration"]["split"] == "development":
                    configurations.append(row["configuration"])
            if len(configurations) != len(wanted):
                raise KnowledgeError("One or more development results were unavailable.")
            _write_json(
                home,
                ("manifests", "frozen.json"),
                {"configurations": configurations, "run_ids": sorted(wanted)},
            )
            return {"frozen": sorted(wanted)}
        if (
            getattr(args, "max_chunks", 0) < 0
            or getattr(args, "max_chunks", 0) > 100_000
            or not 0 <= getattr(args, "max_queries", 0) <= 300
        ):
            raise KnowledgeError("A benchmark selection is outside its resource limits.")
        if args.action == "dense" and not 1 <= args.max_chunks <= 20_000:
            raise KnowledgeError("Dense B1 requires an explicit positive chunk cap up to 20,000.")
        if (
            args.action == "dense"
            and args.dimensions
            and (
                args.model != "qwen3_embedding"
                or not set(args.dimensions) <= {256, 384, 512, 768, 1024}
            )
        ):
            raise KnowledgeError("Only the registered Qwen dimensions are supported.")
        if args.action == "dense" and args.shared and args.size > 384:
            raise KnowledgeError(
                "Shared dense experiments use size 128, 256 or 384 followed by exact tokenizer checks."
            )
        _, passages, queries, info = _prepare(root, home, args.sample, args.seed)
        if args.action == "prepare":
            return info
        queries = _select_queries(queries, args.split, args.max_queries)
        if args.action == "lexical":
            configs = (
                PRESET if args.matrix else ((args.strategy, args.size, args.overlap, args.parent),)
            )
            results = _lexical(home, args, passages, queries, info, configs)
        else:
            results = _dense(home, root, args, passages, queries, info)
        return {"dataset": info, "runs": results}
