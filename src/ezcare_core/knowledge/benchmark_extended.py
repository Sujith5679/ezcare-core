"""Offline B1.1 full-section experiments, isolated from the B1 evidence and results."""

import csv
import io
import json
import math
import random
import sqlite3
import statistics
import time
from collections import Counter
from contextlib import closing
from functools import lru_cache
from types import SimpleNamespace

from filelock import FileLock

from . import benchmark as b1
from . import benchmark_artifacts as artifacts
from . import benchmark_corpus as corpus
from . import benchmark_eval as ev
from . import benchmark_extended_eval as xev
from .benchmark_chunks import make_chunks
from .benchmark_dense import (
    OPENVINO_EXECUTIONS,
    DenseEncoder,
    _offline,
    exact_rank,
    reduce_qwen,
    vectorize,
)
from .documents import canonical, digest
from .pipeline import _bounded, _write
from .registry import KnowledgeError, safe_path

FOLDER = ("evaluation", "retrieval", "extended_benchmark")
MODELS = ("bge_small", "bge_m3", "qwen3_embedding", "medcpt")
DEFAULT_SEED = 20261212
STRATEGIES = ("recursive", "structure", "parent_child", "adaptive")
POLICY = {
    "version": "b1.1-v1",
    "required_integrity": "zero_held_leakage",
    "primary": [
        "attainable_warning_and_contraindication_coverage",
        "passage_recall@10",
        "ndcg@10",
        "population_negation_conflict_and_language_slices",
    ],
    "cost_tiebreaker": "prefer_lower_cost_when_paired_advantage_is_inconclusive",
    "approval_ceiling": "provisional_source_alignment_no_full_index",
    "optimization_guard": "prefer_reference_when_semantic_or_safety_agreement_is_uncertain",
}


def _load_json(path, limit=32 * 2**20):
    return json.loads(_bounded(path, limit))


def _sample(root, home, args):
    start = time.perf_counter()
    manifest, passages = corpus.sample(root, args.sample, args.seed)
    cases = xev.queries(passages, args.seed, b1._families(root))
    sample_id = digest(canonical(manifest))[:24]
    qhash = digest(canonical(cases))
    provenance = {
        "independent_human_reviewed": 0,
        "clinically_reviewed": 0,
        "translation_status": "authored_equivalence_awaiting_independent_review",
        "known_positive_status": "source_aligned_provisional",
    }
    b1._write_json(home, ("samples", f"{sample_id}.json"), manifest)
    b1._write_json(
        home,
        ("judgments", f"{sample_id}.json"),
        {"sha256": qhash, "cases": cases, "provenance": provenance},
    )
    queue = {
        "provenance": provenance,
        "sample": sample_id,
        "review_fields": [
            "span_support",
            "requested_aspect",
            "distractor_relevance",
            "population_and_warning_applicability",
            "translation_equivalence",
        ],
        "items": [
            {
                "id": c["id"],
                "state": "pending",
                "judgments": c["judgments"],
                "hard_negatives": c["hard_negatives"],
                "language": c["language"],
                "translation_group": c.get("translation_group"),
            }
            for c in cases
            if c["sufficiency"] == "known_positive"
        ],
    }
    b1._write_json(home, ("review", f"{sample_id}.json"), queue)
    info = {
        "sample": sample_id,
        "documents": len(manifest["documents"]),
        "eligible_sections": len(passages),
        "evaluation_sha256": qhash,
        "passage_sha256": corpus.passage_signature(passages),
        "coverage": manifest["coverage"],
        "sample_seconds": time.perf_counter() - start,
        "queries": len(cases),
        "categories": dict(Counter(c["category"] for c in cases)),
        "query_split": dict(Counter(c["split"] for c in cases)),
        "review": provenance,
    }
    return info, passages, cases


def _chunker(root, args):
    tokenizer_model = "bge_m3" if args.tokenizer == "m3" else "bge_small"
    encoder = DenseEncoder(root, tokenizer_model, 1)
    backend = encoder._tokenizer("passage").backend_tokenizer
    backend.no_padding()
    backend.no_truncation()
    return lru_cache(maxsize=2048)(lambda text, title="": len(backend.encode(text).ids))


def _layout(root, args, passages):
    start = time.perf_counter()
    count = _chunker(root, args)
    chunks, stats = make_chunks(
        passages,
        strategy=args.strategy,
        size=args.size,
        parent=args.parent,
        overlap=10,
        count=count,
    )
    if not chunks or len(chunks) > 20_000:
        raise KnowledgeError("The full-section experiment exceeded its 20,000-chunk bound.")
    integrity = b1.check_spans(chunks, passages)
    stats["parents"] = len(
        {(c.document, c.version, c.section, c.parent_start, c.parent_end) for c in chunks}
    )
    stats["indexed_documents"] = len({c.document for c in chunks})
    stats["indexed_sections"] = len({(c.document, c.version, c.section) for c in chunks})
    stats["seconds"] = time.perf_counter() - start
    return chunks, stats, integrity


def _lengths(encoder, values, role):
    return [
        n
        for offset in range(0, len(values), 256)
        for n in encoder.lengths(values[offset : offset + 256], role)
    ]


def _padded_tokens(lengths, order, batch, execution):
    total = 0
    for offset in range(0, len(order), batch):
        group = order[offset : offset + batch]
        longest = max(lengths[i] for i in group)
        if execution == "openvino_gpu":
            longest = ((longest + 31) // 32) * 32
        total += longest * len(group)
    return total


def _vectors(home, encoder, values, role, args, deadline):
    lengths = _lengths(encoder, values, role)
    if any(n > encoder.profile[f"{role}_limit"] for n in lengths):
        raise KnowledgeError(
            "The shared full-section layout exceeds a model budget. No inputs were truncated."
        )
    order = xev.order_for_inference(lengths, args.batch, args.bucket)
    matrix, details = vectorize(
        home,
        encoder,
        [values[i] for i in order],
        role,
        batch=args.batch,
        deadline=deadline,
        max_cache_mib=192,
    )
    padding = _padded_tokens(lengths, order, args.batch, args.execution)
    details.update(
        actual_tokens=sum(lengths),
        padded_tokens=padding,
        max_tokens=max(lengths),
        mean_tokens=sum(lengths) / len(lengths),
    )
    return matrix[encoder.np.argsort(order)], details


def _encoder(root, args):
    encoder = DenseEncoder(root, args.model, args.threads, execution=args.execution)
    encoder.identity = digest(
        canonical((encoder.identity, args.batch, args.bucket, POLICY["version"]))
    )
    return encoder


def _scoreable_pairs(tokenizer, question, passages):
    pairs = tokenizer([question] * len(passages), passages, truncation=False, verbose=False)
    return [i for i, tokens in enumerate(pairs["input_ids"]) if len(tokens) <= 512]


def _reranker(root, threads):
    _offline()
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    path = artifacts.verify_model(root, "minilm_reranker", artifacts.reranker_pin())
    torch.set_num_threads(threads)
    tokenizer = AutoTokenizer.from_pretrained(
        str(path), local_files_only=True, trust_remote_code=False
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        str(path),
        local_files_only=True,
        trust_remote_code=False,
        use_safetensors=True,
        dtype=torch.float32,
    ).eval()
    counters = Counter()

    def score(question, passages):
        result = [None] * len(passages)
        accepted = _scoreable_pairs(tokenizer, question, passages)
        counters["overlength_pairs"] += len(passages) - len(accepted)
        counters["scored_pairs"] += len(accepted)
        for o in range(0, len(accepted), 8):
            group = accepted[o : o + 8]
            inputs = tokenizer(
                [question] * len(group),
                [passages[i] for i in group],
                padding=True,
                truncation=False,
                return_tensors="pt",
            )
            with torch.inference_mode():
                scores = model(**inputs).logits.reshape(-1).tolist()
            if len(scores) != len(group) or any(not math.isfinite(s) for s in scores):
                raise KnowledgeError("The local reranker returned invalid scores.")
            for idx, score in zip(group, scores, strict=True):
                result[idx] = score
        return result

    return score, counters


def _report(chunks, cases, search):
    item = ev.evaluate(chunks, cases, search, extended=True)
    by_id = {case["id"]: case for case in cases}
    for row in item["rows"]:
        case = by_id[row["id"]]
        retrieved = row["retrieved"]
        row["language"] = case["language"]
        row["fixture_class"] = case.get("fixture_class")
        known = len(case["judgments"])
        primary = row["metrics"]
        row["failure_at_10"] = (
            "insufficient_or_unjudged"
            if not known
            else "ranked_in_top_10"
            if primary["passage_recall@10"]
            else "retrieved_below_top_10"
            if primary["passage_recall@50"]
            else "not_retrieved_at_50"
        )
        row["returned_at_50"] = len(retrieved)
    groups = {}
    for lang in ("en", "hi", "ta", "mixed"):
        rows = [
            r["metrics"]
            for r in item["rows"]
            if r["language"] == lang
            and by_id[r["id"]]["category"] == "multilingual"
            and "ndcg@10" in r["metrics"]
        ]
        if rows:
            groups[lang] = {
                "n": len(rows),
                **{
                    key: round(sum(r[key] for r in rows) / len(rows), 6)
                    for key in ("passage_recall@10", "ndcg@10")
                },
            }
    item["multilingual"] = groups
    return item


def _conf(args, info, layout_sha):
    return {
        "policy": POLICY["version"],
        "model": args.model,
        "sample": info["sample"],
        "layout": layout_sha,
        "evaluation": info["evaluation_sha256"],
        "strategy": args.strategy,
        "size": args.size,
        "parent": args.parent,
        "overlap": 10,
        "tokenizer": args.tokenizer,
        "threads": args.threads,
        "batch": args.batch,
        "bucket": args.bucket,
        "execution": args.execution,
        "rerank": args.rerank,
        "pinned_artifacts": digest(canonical(artifacts.pins())),
        "reranker_pin": digest(canonical(artifacts.reranker_pin())) if args.rerank else None,
    }


def _run(root, home, args, info, passages, cases):
    chunks, stats, integrity = _layout(root, args, passages)
    locators = [c.locator() for c in chunks]
    layout_sha = digest(canonical(locators))
    conf = _conf(args, info, layout_sha)
    if args.split == "held_out":
        frozen = _load_json(safe_path(home, "freeze.json"))
        if frozen["policy"] != POLICY or conf not in frozen["configurations"]:
            raise KnowledgeError(
                "Freeze this exact development configuration before opening the holdout."
            )
        if args.model != "lexical":
            identity = _encoder(root, args).identity
            if frozen["encoder_identities"].get(digest(canonical(conf))) != identity:
                raise KnowledgeError(
                    "The held-out encoder runtime no longer matches the frozen development run."
                )
    selected = [c for c in cases if c["split"] == args.split]
    availability = xev.availability(chunks, selected)
    marker = digest(canonical((conf, args.split)))[:24]
    start, cpu = time.perf_counter(), time.process_time()
    bm25 = ev.BM25(chunks)
    lexical = {q["text"]: bm25.search(q["text"], 100) for q in selected}
    results = {"bm25": _report(chunks, selected, lambda q: bm25.search(q, 100))}
    resources = {}
    if args.model != "lexical":
        encoder = _encoder(root, args)
        deadline = time.monotonic() + args.minutes * 60
        try:
            values = [(c.text, c.title) for c in chunks]
            queries = [(q["text"], "") for q in selected]
            passages_matrix, passage_stats = _vectors(
                home, encoder, values, "passage", args, deadline
            )
            query_matrix, query_stats = _vectors(home, encoder, queries, "query", args, deadline)
            encoder.encode([queries[0]], "query")
            elapsed = []
            for query in queries[:8]:
                tick = time.perf_counter()
                encoder.encode([query], "query")
                elapsed.append((time.perf_counter() - tick) * 1000)
            elapsed.sort()
            resources.update(
                passage=passage_stats,
                query=query_stats,
                cold_model_seconds=encoder.model_load_times,
                warm_query_p50_ms=elapsed[(len(elapsed) - 1) // 2],
                warm_query_p95_ms=elapsed[-1],
                vector_bytes=passages_matrix.nbytes,
                encoder_identity=encoder.identity,
            )
        finally:
            encoder.release()
        if args.rerank:
            score_pairs, rerank_counts = _reranker(root, args.threads)
        qindex = {value: i for i, (value, _) in enumerate(queries)}
        if args.model == "qwen3_embedding":
            widths = (1024, 384, 512)
        else:
            widths = (encoder.profile["dimension"],)
        for width in widths:
            p = (
                reduce_qwen(passages_matrix, width, encoder.np)
                if width < passages_matrix.shape[1]
                else passages_matrix
            )
            q = (
                reduce_qwen(query_matrix, width, encoder.np)
                if width < query_matrix.shape[1]
                else query_matrix
            )

            def dense(text, query_vectors=q, passage_vectors=p):
                index = qindex[text]
                return exact_rank(
                    query_vectors[index : index + 1],
                    passage_vectors,
                    encoder.profile["scoring"],
                    encoder.np,
                    k=100,
                )[0]

            def hybrid(text):
                return xev.reciprocal_rank_fusion(dense(text), lexical[text])

            results[f"dense_{width}"] = _report(chunks, selected, dense)
            results[f"hybrid_{width}"] = _report(chunks, selected, hybrid)
            if args.rerank:

                def reranked(text):
                    return xev.rerank_prefix(
                        hybrid(text),
                        lambda ids: score_pairs(text, [chunks[i].text for i in ids]),
                        args.rerank,
                    )

                results[f"reranked_{width}"] = _report(chunks, selected, reranked)
        if args.rerank:
            resources["reranker"] = dict(rerank_counts)
    resources.update(
        elapsed_seconds=time.perf_counter() - start,
        cpu_seconds=time.process_time() - cpu,
        **b1._resource(),
    )
    for result in results.values():
        for row in result["rows"]:
            candidate = availability["rows"][row["id"]]
            row["candidate_availability"] = candidate["state"]
            if candidate["known"] and not candidate["indexed"]:
                row["failure_at_10"] = "eligible_span_unindexed"
    output = {
        "run_id": marker,
        "configuration": conf,
        "split": args.split,
        "sample": info,
        "chunking": stats,
        "integrity": integrity,
        "availability": availability,
        "retrieval": results,
        "resource": resources,
    }
    b1._write_json(home, ("layouts", f"{layout_sha}.json"), locators)
    b1._write_json(home, ("results", f"{marker}.json"), output)
    return {
        "run_id": marker,
        "configuration": conf,
        "split": args.split,
        "sample": info,
        "chunking": stats,
        "integrity": integrity,
        "availability": {k: v for k, v in availability.items() if k != "rows"},
        "retrieval": {name: r["metrics"] for name, r in results.items()},
        "resource": resources,
    }


def _reports(home):
    reports = []
    for path in sorted(safe_path(home, "results").glob("*.json")):
        item = _load_json(path, 64 * 2**20)
        sample_id = item["configuration"]["sample"]
        judgments = _load_json(safe_path(home, "judgments", f"{sample_id}.json"))
        if item["configuration"]["evaluation"] == judgments["sha256"]:
            reports.append(item)
    return reports


def _compare(home):
    sources = _reports(home)
    rows = []
    comparable = {}
    lexical_layouts = set()
    for run in sources:
        c = run["configuration"]
        for kind, report in run["retrieval"].items():
            m = report["metrics"]
            rows.append(
                {
                    "run_id": run["run_id"],
                    "split": run["split"],
                    "model": c["model"],
                    "method": kind,
                    "documents": run["sample"]["documents"],
                    "chunks": run["chunking"]["chunks"],
                    "strategy": c["strategy"],
                    "child": c["size"],
                    "parent": c["parent"],
                    "execution": c["execution"],
                    **{
                        key: m.get(key)
                        for key in (
                            "passage_recall@10",
                            "passage_recall@50",
                            "ndcg@10",
                            "hard_negative_hit@10",
                            "aspect_coverage@10",
                        )
                    },
                }
            )
            if kind != "bm25":
                group = (c["sample"], c["layout"], run["split"])
                comparable.setdefault(group, []).append((run["run_id"], kind, report))
            else:
                key = (c["sample"], c["layout"], run["split"])
                if key not in lexical_layouts:
                    lexical_layouts.add(key)
                    group = (c["sample"], "lexical_layouts", run["split"])
                    comparable.setdefault(group, []).append((run["run_id"], kind, report))
    if rows:
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        _write(safe_path(home, "comparison.csv"), stream.getvalue().encode())
    pairs = []
    for group, reports in comparable.items():
        for i, (left_id, left_kind, left) in enumerate(reports):
            for right_id, right_kind, right in reports[i + 1 :]:
                interval = _interval(left, right)
                if interval:
                    pairs.append(
                        {
                            "sample": group[0],
                            "layout": group[1],
                            "split": group[2],
                            "left": [left_id, left_kind],
                            "right": [right_id, right_kind],
                            **interval,
                        }
                    )
    b1._write_json(home, ("paired.json",), pairs)
    return {"runs": len(sources), "paired_comparisons": len(pairs), "rows": rows}


def _interval(left, right):
    def scores(run):
        return {
            row["id"]: row["metrics"]["ndcg@10"]
            for row in run["rows"]
            if "ndcg@10" in row["metrics"]
        }

    a, b = scores(left), scores(right)
    if len(a) < 2 or set(a) != set(b):
        return None
    groups = {}
    for key in sorted(a):
        # Equivalent language prompts share a relevance set and are resampled together.
        group = key.rsplit(":", 1)[0] if ":equivalence:" in key else key
        groups.setdefault(group, []).append(a[key] - b[key])
    clusters = list(groups.values())
    if len(clusters) < 2:
        return None
    differences = [value for cluster in clusters for value in cluster]
    rng = random.Random(DEFAULT_SEED)
    estimates = sorted(
        statistics.mean(
            value for cluster in rng.choices(clusters, k=len(clusters)) for value in cluster
        )
        for _ in range(1000)
    )
    return {
        "metric": "paired_ndcg@10",
        "queries": len(a),
        "clusters": len(clusters),
        "difference": statistics.mean(differences),
        "low_95": estimates[24],
        "high_95": estimates[974],
        "bootstrap_unit": "query_or_translation_group",
    }


def _audit(root, home):
    counts, gates, raw = Counter(), Counter(), Counter()
    with corpus.audited_snapshot(root) as (_, db, current):
        query = "SELECT f.* FROM active JOIN findings f USING(document_id,source_version,pipeline)"
        for row in db.execute(query):
            item = corpus.quality._payload(row)
            evidence = item.get("evidence") or {}
            if (
                not isinstance(evidence, dict)
                or evidence.get("publication_type") != "patient_education"
            ):
                continue
            source = row["source"]
            license_id = evidence.get("license") or "missing"
            state = item["eligibility"]
            raw[source, license_id, state] += 1
            counts["patient_education_records"] += 1
            for reason in set(item.get("eligibility_reasons") or []):
                gates[reason] += 1
            if not corpus.EXPORTABLE.fullmatch(license_id):
                counts["outside_global_reuse_license"] += 1
            allowed = corpus.allowed_sections(item)
            if allowed and current.get(row["document_id"]) == item.get("reference"):
                counts["eligible_metadata"] += 1
                screened = Counter()
                if list(
                    corpus._passages(root, current[row["document_id"]], item, allowed, screened)
                ):
                    counts["eligible_with_usable_sections"] += 1
                counts.update(screened)
    item = {
        "count": dict(counts),
        "a4_reasons": dict(gates),
        "source_license_primary": [
            {"source": source, "license": rights, "state": status, "count": count}
            for (source, rights, status), count in sorted(raw.items())
        ],
        "held_bodies_opened": 0,
    }
    b1._write_json(home, ("patient-education-audit.json",), item)
    return item


def _plan(root, home, args):
    start = time.perf_counter()
    count = _chunker(root, args)
    fingerprint = digest(
        canonical(
            (
                POLICY,
                args.strategy,
                args.size,
                args.parent,
                args.tokenizer,
                artifacts.pins()["bge_m3" if args.tokenizer == "m3" else "bge_small"],
                _load_json(safe_path(root, "corpus", "manifests", "active.json")),
            )
        )
    )
    report = safe_path(home, f"count-{fingerprint[:24]}.sqlite3")
    with closing(sqlite3.connect(report)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS counts (id TEXT PRIMARY KEY, sections INTEGER, "
            "children INTEGER, parents INTEGER, tokens INTEGER, tables_held INTEGER, units_held INTEGER)"
        )
        done = {row[0] for row in db.execute("SELECT id FROM counts")}
        deadline = time.monotonic() + args.minutes * 60

        def visit(row, passages):
            if time.monotonic() >= deadline:
                return False
            chunks, stats = make_chunks(
                passages,
                strategy=args.strategy,
                size=args.size,
                parent=args.parent,
                overlap=10,
                count=count,
            )
            b1.check_spans(chunks, passages)
            parents = {(c.section, c.parent_start, c.parent_end) for c in chunks}
            with db:
                db.execute(
                    "INSERT INTO counts VALUES (?,?,?,?,?,?,?)",
                    (
                        row["document"],
                        len(passages),
                        len(chunks),
                        len(parents),
                        stats["tokens"],
                        stats.get("held_oversize_table", 0),
                        stats.get("held_oversize_atomic_unit", 0),
                    ),
                )
            return True

        state = corpus.sample(
            root, 1, args.seed, visit=visit, committed=lambda row: row["document"] in done
        )
        totals = db.execute(
            "SELECT count(*),coalesce(sum(sections>0),0),coalesce(sum(sections),0),"
            "coalesce(sum(children),0),coalesce(sum(parents),0),coalesce(sum(tokens),0),"
            "coalesce(sum(tables_held),0),coalesce(sum(units_held),0) FROM counts"
        ).fetchone()
    keys = (
        "scanned_documents",
        "eligible_documents",
        "eligible_sections",
        "children",
        "parents",
        "tokens",
        "held_oversize_table",
        "held_oversize_atomic_unit",
    )
    summary = {
        "count_profile": fingerprint,
        **state,
        **dict(zip(keys, totals, strict=True)),
        "elapsed_seconds_this_run": time.perf_counter() - start,
        "complete": totals[0] == state["metadata_eligible"],
        "embedding_generation": 0,
    }
    b1._write_json(home, ("plans", f"{fingerprint[:24]}.json"), summary)
    return summary


def _optimize(root, home, args, info, passages, cases):
    if args.model == "lexical":
        raise KnowledgeError("Select a registered dense inference model.")
    chunks, _, _ = _layout(root, args, passages)
    rng = random.Random(args.seed)
    selected = rng.sample(chunks, min(64, len(chunks)))
    questions = b1._select_queries(cases, "development", 24)
    values = [(c.text, c.title) for c in selected]
    qs = [(q["text"], "") for q in questions]

    def variant(options):
        encoder = _encoder(root, options)
        start, cpu = time.perf_counter(), time.process_time()
        deadline = time.monotonic() + args.minutes * 60
        try:
            # Timed replays deliberately bypass the cache while using the exact production-of-vectors path.
            def embed(pairs, role):
                lengths = _lengths(encoder, pairs, role)
                order = xev.order_for_inference(lengths, options.batch, options.bucket)
                n = _padded_tokens(lengths, order, options.batch, options.execution)
                tick = time.perf_counter()
                batches = []
                for offset in range(0, len(order), options.batch):
                    if time.monotonic() >= deadline:
                        raise KnowledgeError(
                            "The timed optimization pilot did not finish within its budget."
                        )
                    batches.append(
                        encoder.encode(
                            [pairs[i] for i in order[offset : offset + options.batch]], role
                        )
                    )
                out = encoder.np.concatenate(batches, axis=0)
                return out[encoder.np.argsort(order)], time.perf_counter() - tick, n, sum(lengths)

            p, elapsed, padded, tokens = embed(values, "passage")
            q, qt, _, _ = embed(qs, "query")
            warm = []
            for pair in qs[:8]:
                tick = time.perf_counter()
                encoder.encode([pair], "query")
                warm.append((time.perf_counter() - tick) * 1000)
            warm.sort()
            ranks = exact_rank(q, p, encoder.profile["scoring"], encoder.np, k=50)
            by_text = {text: i for i, (text, _) in enumerate(qs)}
            metrics = _report(selected, questions, lambda text: ranks[by_text[text]])
            return (
                p,
                q,
                ranks,
                {
                    "embeddings_per_second": len(p) / elapsed,
                    "passage_seconds": elapsed,
                    "query_seconds": qt,
                    "padded_passage_tokens": padded,
                    "actual_passage_tokens": tokens,
                    "warm_query_p50_ms": warm[(len(warm) - 1) // 2],
                    "warm_query_p95_ms": warm[-1],
                    "cold_model_seconds": encoder.model_load_times,
                    "elapsed_seconds": time.perf_counter() - start,
                    "cpu_seconds": time.process_time() - cpu,
                    "memory": b1._resource(),
                    "identity": encoder.identity,
                    "metrics": metrics["metrics"],
                    "slices": metrics["category_metrics"],
                },
            )
        finally:
            encoder.release()

    reference_options = SimpleNamespace(
        model=args.model, threads=4, batch=8, bucket=False, execution="reference"
    )
    reference_p, reference_q, reference_rank, reference = variant(reference_options)
    candidate_p, candidate_q, candidate_rank, candidate = variant(args)
    disagreement = []
    for left, right in zip(reference_rank, candidate_rank, strict=True):
        a, b = {i for i, _ in left[:10]}, {i for i, _ in right[:10]}
        disagreement.append(len(a & b) / max(1, len(a)))
    output = {
        "model": args.model,
        "sample": info,
        "passages": len(values),
        "queries": len(qs),
        "execution": args.execution,
        "threads": args.threads,
        "batch": args.batch,
        "bucket": args.bucket,
        "reference": reference,
        "candidate": candidate,
        "rank_top10_set_agreement": sum(disagreement) / len(disagreement),
        "passage_max_abs_delta": float(abs(reference_p - candidate_p).max()),
        "query_max_abs_delta": float(abs(reference_q - candidate_q).max()),
        "memory_scope": "process high-water, successive variants in the same process",
        "scope": "bounded development probe, incomplete model-independent judgments",
    }
    marker = digest(
        canonical({k: output[k] for k in ("model", "threads", "batch", "bucket", "execution")})
    )[:24]
    b1._write_json(home, ("optimization", f"{marker}.json"), output)
    return output


def add_command(commands):
    group = commands.add_parser(
        "benchmark-extended", help="Isolated B1.1 full-section retrieval experiments."
    )
    actions = group.add_subparsers(dest="action", required=True)
    for name in (
        "prepare",
        "run",
        "freeze",
        "compare",
        "download-reranker",
        "devices",
        "optimize",
        "plan",
        "audit",
        "complete",
    ):
        command = actions.add_parser(name)
        if name == "download-reranker":
            command.add_argument("--approve-download", action="store_true")
        if name == "devices":
            command.add_argument("--probe", choices=("openvino_cpu", "openvino_gpu"))
        if name == "complete":
            command.add_argument(
                "scope", choices=("review", "layouts", "ranking", "reference", "terminology")
            )
            command.add_argument(
                "--split", choices=("development", "independent"), default="development"
            )
        if name == "freeze":
            command.add_argument("run_ids", nargs="+")
        if name in {"run", "prepare", "optimize", "plan"}:
            command.add_argument("--sample", type=int, default=200)
            command.add_argument("--seed", type=int, default=DEFAULT_SEED)
            command.add_argument("--strategy", choices=STRATEGIES, default="parent_child")
            command.add_argument("--size", type=int, choices=(256, 384, 512), default=384)
            command.add_argument("--parent", type=int, choices=(800, 1000), default=1000)
            command.add_argument("--tokenizer", choices=("m3", "small"), default="m3")
        if name in {"run", "optimize"}:
            command.add_argument("--model", choices=(*MODELS, "lexical"), default="bge_small")
            command.add_argument("--batch", type=int, choices=range(1, 25), default=8)
            command.add_argument("--threads", type=int, choices=range(1, 9), default=4)
            command.add_argument("--minutes", type=int, choices=range(1, 361), default=120)
            command.add_argument(
                "--execution",
                choices=("reference", "ort_extended", "torch_int8", *sorted(OPENVINO_EXECUTIONS)),
                default="reference",
            )
            command.add_argument("--bucket", action="store_true")
        if name == "run":
            command.add_argument(
                "--split", choices=("development", "held_out"), default="development"
            )
            command.add_argument("--rerank", type=int, choices=(0, 5, 10, 20), default=0)
        if name == "plan":
            command.add_argument("--full", action="store_true")
            command.add_argument("--minutes", type=int, choices=range(1, 361), default=60)


def run(args):
    root = args.data_root.resolve()
    home = safe_path(root, *FOLDER)
    home.mkdir(parents=True, exist_ok=True)
    lock = {"audit": "audit.lock", "plan": "count.lock", "devices": "devices.lock"}.get(
        args.action, "extended.lock"
    )
    if args.action == "complete":
        lock = "completion-terminology.lock" if args.scope == "terminology" else "completion.lock"
    if args.action == "run" and args.model == "lexical":
        lock = "lexical.lock"
    with FileLock(safe_path(home, lock), timeout=0):
        if args.action == "download-reranker":
            if not args.approve_download:
                raise KnowledgeError("The separate reranker download requires explicit approval.")
            result = artifacts.acquire_reranker(root)
            return {
                "state": "complete" if result["complete"] else "publisher_or_integrity_error",
                **result,
            }
        if args.action == "compare":
            return _compare(home)
        if args.action == "audit":
            return _audit(root, home)
        if args.action == "complete":
            from . import benchmark_completion as completion

            if args.scope == "review":
                from . import benchmark_failure_review

                return benchmark_failure_review.review(root, home)
            if args.scope == "reference":
                from . import benchmark_reference_review

                if args.split != "independent":
                    raise KnowledgeError(
                        "Reference replay uses the separately fixed independent suite."
                    )
                return benchmark_reference_review.review(root, home)
            if args.scope == "terminology":
                from . import benchmark_term_review

                return benchmark_term_review.run(root, home, args.split)
            return completion.experiments(root, home, split=args.split, scope=args.scope)
        if args.action == "devices":
            import os

            import onnxruntime

            item = {"onnxruntime_providers": onnxruntime.get_available_providers()}
            if os.environ.get("EZCARE_B11_OPENVINO") == "1":
                import openvino

                core = openvino.Core()
                item["openvino_version"] = openvino.__version__
                item["openvino_devices"] = {
                    name: core.get_property(name, "FULL_DEVICE_NAME")
                    for name in core.available_devices
                }
            if args.probe:
                encoder = DenseEncoder(root, "bge_m3", 4, execution=args.probe)
                try:
                    pairs = [
                        ("A fictional tile moved to a shelf.", ""),
                        ("A second synthetic example contains more words.", ""),
                    ]
                    start = time.perf_counter()
                    first = encoder.encode(pairs, "passage")
                    again = encoder.encode(pairs, "passage")
                    item["smoke"] = {
                        "runtime": args.probe,
                        "shape": list(first.shape),
                        "repeat_max_abs_error": float(abs(first - again).max()),
                        "seconds": time.perf_counter() - start,
                        "load_seconds": encoder.model_load_times,
                        **b1._resource(),
                    }
                finally:
                    encoder.release()
                b1._write_json(home, (f"smoke-{args.probe}.json",), item)
                return item
            b1._write_json(home, ("devices.json",), item)
            return item
        if args.action == "freeze":
            ids = set(args.run_ids)
            if (home / "freeze.json").exists() or not 1 <= len(ids) <= 12:
                raise KnowledgeError("Freeze once using one to twelve exact development run IDs.")
            picked = [
                r for r in _reports(home) if r["run_id"] in ids and r["split"] == "development"
            ]
            if len(picked) != len(ids):
                raise KnowledgeError(
                    "Each frozen configuration must have a published development result."
                )
            manifest = {
                "policy": POLICY,
                "run_ids": sorted(ids),
                "configurations": [r["configuration"] for r in picked],
                "encoder_identities": {
                    digest(canonical(r["configuration"])): r["resource"].get("encoder_identity")
                    for r in picked
                },
            }
            b1._write_json(home, ("freeze.json",), manifest)
            return manifest
        if not 1 <= args.sample <= 220:
            raise KnowledgeError("The extended benchmark is bounded to 220 sampled documents.")
        if args.action == "plan" and args.full:
            return _plan(root, home, args)
        info, passages, cases = _sample(root, home, args)
        if args.action == "optimize":
            return _optimize(root, home, args, info, passages, cases)
        if args.action in {"plan", "prepare"}:
            chunks, stats, integrity = _layout(root, args, passages)
            return {
                "sample": info,
                "chunking": stats,
                "integrity": integrity,
                "availability": xev.availability(chunks, cases),
            }
        if args.rerank and args.model != "bge_small":
            raise KnowledgeError(
                "The bounded local reranking experiment is registered for BGE-small."
            )
        return _run(root, home, args, info, passages, cases)
