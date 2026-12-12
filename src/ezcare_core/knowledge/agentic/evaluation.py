"""Offline paired source-span scoring and timing on the existing B2 index."""

import json
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from .. import benchmark as prior_benchmark
from .. import benchmark_corpus, benchmark_eval, pilot_db, pilot_plan
from ..benchmark_extended_eval import availability
from ..documents import canonical, digest
from ..registry import KnowledgeError, safe_path
from ..retrieval.contracts import Config, Request
from ..retrieval.evaluation import _cases as c_cases
from ..retrieval.evaluation import _durations, _snapshot, _spans, _summary
from ..retrieval.query import preprocess
from ..retrieval.service import elapsed
from .contracts import Limits
from .planning import lexical_form
from .workflow import run_workflow

FIXED = "0be708749532ab958835883984e672937e83f47031636a12c9a675fb650d994a"
CUTS = (5, 10, 50)
BENCH = (
    Request("Pulmonary arterial hypertension exercise outcomes"),
    Request(
        "Find study eligibility in the Takayasu review; also locate the randomized design in the adult sotatercept review."
    ),
    Request("Find the warning about optic-disc proximity.", ("clinical_guidelines",)),
    Request("Find a drug monograph in medication knowledge."),
)


def _fixed(service, authority):
    data = json.loads(
        safe_path(service.root, "evaluation", "retrieval", "d-fixed-judgments.json").read_text(
            encoding="utf-8"
        )
    )
    receipt = data.pop("sha256")
    if receipt != FIXED or digest(canonical(data)) != FIXED or data["authority"] != authority:
        raise KnowledgeError("The frozen D evaluation no longer matches its source receipt.")
    return data["cases"], receipt


def _record(case, value, chunks):
    hits = []
    for evidence in value.evidence:
        indexed = chunks.get(evidence.child_id)
        if not indexed or (
            indexed.document,
            indexed.version,
            indexed.section,
            indexed.start,
            indexed.end,
        ) != (
            evidence.document_id,
            evidence.source_version,
            evidence.section_ordinal,
            *evidence.child_offsets,
        ):
            raise KnowledgeError(
                "The workflow returned evidence outside the verified source ranges."
            )
        hits.append(indexed)
    accepted = {(p.document, p.version, p.parent_start, p.parent_end) for p in hits}
    if any(
        (parent.document_id, parent.source_version, *parent.offsets) not in accepted
        for parent in value.parents
    ):
        raise KnowledgeError("The workflow returned a parent beyond current eligible spans.")
    return {
        "id": case["id"],
        "category": case["category"],
        "language": case["language"],
        "metrics": benchmark_eval.metrics(case, hits, cutoffs=CUTS),
        "outcome": value.outcome,
        "stop": value.stop_reason,
        "latency_ms": value.timings_ms["end_to_end"],
        "budgets": value.budget,
        "gaps": [gap.code for gap in value.gaps],
        "empty_additional_rounds": sum(not attempt.new_child_ids for attempt in value.attempts[1:]),
        "actions": value.corrective_actions,
    }


def evaluate(service, split, profiles):
    base, state = _snapshot(service)
    cases, receipt = (
        _fixed(service, base["authority"])
        if split == "fixed"
        else c_cases(service.root, "development", base["authority"])
    )
    chunks = _spans(service, base, cases)
    pool = availability(list(chunks.values()), cases)
    service.embedding("offline pilot warmup", pilot_plan.MODEL)
    profiles = tuple(dict.fromkeys(("single", *profiles)))
    if "selective" in profiles:
        service.scorer("fictional warmup", ["synthetic artifact"], 12.0)
    reports, baseline = {}, {}
    for profile in profiles:
        limits = Limits(top_k=50, rerank_passes=int(profile == "selective"), rerank_candidates=20)
        rows = []
        for case in cases:
            collection = case.get("collection")
            request = Request(case["text"], (collection,) if collection else ())
            result = run_workflow(service, request, limits, profile=profile)
            if result.manifest and result.manifest != state["manifest"]:
                raise KnowledgeError("The pilot manifest changed during the paired evaluation.")
            rows.append(_record(case, result, chunks))
        if profile == "single":
            baseline = {row["id"]: row["metrics"].get("passage_recall@10", 0) for row in rows}
        corrected = [row for row in rows if row["budgets"]["rounds"] > 1]
        differences = [
            row["metrics"].get("passage_recall@10", 0) - baseline[row["id"]]
            for row in corrected
            if "passage_recall@10" in row["metrics"]
        ]
        reports[profile] = _summary(rows) | {
            "rows": rows,
            "outcomes": dict(Counter(row["outcome"] for row in rows)),
            "stops": dict(Counter(row["stop"] for row in rows)),
            "gaps": dict(Counter(gap for row in rows for gap in row["gaps"])),
            "actions": dict(Counter(action for row in rows for action in row["actions"])),
            "latency_ms": _durations({"end_to_end": [row["latency_ms"] for row in rows]})[
                "end_to_end"
            ],
            "invocations": _durations({"count": [row["budgets"]["invocations"] for row in rows]})[
                "count"
            ],
            "corrected_requests": len(corrected),
            "corrected_improvement_at_10": sum(delta > 0 for delta in differences),
            "corrected_decline_at_10": sum(delta < 0 for delta in differences),
            "additional_rounds_without_new_children": sum(
                row["empty_additional_rounds"] for row in rows
            ),
            "max_rounds": max(row["budgets"]["rounds"] for row in rows),
            "max_invocations": max(row["budgets"]["invocations"] for row in rows),
            "max_formulations": max(row["budgets"]["formulations"] for row in rows),
            "deadline_overrun_ms": max(row["budgets"]["deadline_overrun_ms"] for row in rows),
        }
    if service.authority() != base["authority"]:
        raise KnowledgeError("The A4 source authority changed during D evaluation.")
    service.read(base | {"action": "assert"})
    report = {
        "split": split,
        "queries": len(cases),
        "judgments_digest": receipt,
        "manifest": state["manifest"],
        "availability": pool,
        "verified_children": len(chunks),
        "held_content_leakage": 0,
        "profiles": reports,
        "resources": prior_benchmark._resource(),
        "reranker_peak_process_rss_bytes": service.scorer.peak_bytes,
    }
    prior_benchmark._write_json(pilot_plan.home(service.root), (f"d-{split}.json",), report)
    return report | {
        "profiles": {
            name: {key: value for key, value in row.items() if key != "rows"}
            for name, row in reports.items()
        }
    }


def lexical(service):
    base, state = _snapshot(service)
    cases, receipt = c_cases(service.root, "development", base["authority"])
    chunks = _spans(service, base, cases)
    rows = defaultdict(list)
    for case in cases:
        text = preprocess(case["text"]).normalized
        payload = base | {"action": "lexical", "k": 100, "codes": []}
        variants = (
            ("literal_and", "plain", text),
            ("plain_phrase", "phrase", text),
            ("original_weighted", "weighted", text),
            ("focused_and", "plain", lexical_form(text, "focused")),
            ("focused_weighted", "weighted", lexical_form(text, "focused")),
        )
        results = pilot_db.call(
            "hybrid", [payload | {"query": text, "lexical": mode} for _, mode, text in variants]
        )
        for (name, _, _), result in zip(variants, results, strict=True):
            rows[name].append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "language": case["language"],
                    "metrics": benchmark_eval.metrics(
                        case,
                        [chunks[hit["id"]] for hit in result["result"]],
                        cutoffs=(5, 10, 50, 100),
                    ),
                    "candidates": len(result["result"]),
                    "server_ms": result["server_ms"],
                }
            )
    if service.authority() != base["authority"]:
        raise KnowledgeError("The lexical study's A4 authority changed.")
    service.read(base | {"action": "assert"})
    report = {
        "manifest": state["manifest"],
        "judgments_digest": receipt,
        "queries": len(cases),
        "verified_children": len(chunks),
        "held_content_leakage": 0,
        "variants": {
            name: _summary(group)
            | {
                "empty": sum(not row["candidates"] for row in group),
                "server_ms": _durations({"query": [row["server_ms"] for row in group]})["query"],
            }
            for name, group in rows.items()
        },
    }
    prior_benchmark._write_json(pilot_plan.home(service.root), ("d-lexical.json",), report)
    return report


def benchmark(service, rounds):
    service.embedding("offline pilot warmup", pilot_plan.MODEL)
    timings, counters = defaultdict(lambda: defaultdict(list)), defaultdict(Counter)
    limits = Limits()
    for _ in range(rounds):
        for request in BENCH:
            for profile in ("single", "full"):
                result = run_workflow(service, request, limits, profile=profile)
                for component, duration in result.timings_ms.items():
                    timings[profile][component].append(duration)
                counters[profile].update((result.stop_reason,))
                timings[profile]["invocations"].append(result.budget["invocations"])
                timings[profile]["rounds"].append(result.budget["rounds"])
        query = BENCH[1]
        for name in ("c_two_calls", "d_shared_request"):
            tick = time.perf_counter()
            if name == "c_two_calls":
                service.run(query, Config(dense="exact", lexical="off"))
                service.run(
                    Request("randomized trial design in the adult sotatercept review"),
                    Config(dense="exact", lexical="off"),
                )
            else:
                result = run_workflow(service, query, profile="full")
                counters[name].update((f"rounds_{result.budget['rounds']}",))
            timings[name]["end_to_end"].append(elapsed(tick))
    base, _ = _snapshot(service)
    cohort = pilot_plan.cohort()
    finding_sql = (
        "SELECT f.document_id, f.payload_hash FROM active JOIN findings f "
        "USING(document_id,source_version,pipeline) WHERE f.document_id "
    )
    with benchmark_corpus.audited_snapshot(service.root) as (_, source, _):
        for _ in range(rounds * 3):
            tick = time.perf_counter()
            previous = {
                tuple(row) for doc in cohort for row in source.execute(finding_sql + "= ?", (doc,))
            }
            timings["a4_per_document_sql"]["rows_only"].append(elapsed(tick))
            tick = time.perf_counter()
            markers = ",".join("?" for _ in cohort)
            batched = {
                tuple(row) for row in source.execute(finding_sql + f"IN ({markers})", cohort)
            }
            timings["a4_batched_sql"]["rows_only"].append(elapsed(tick))
            if previous != batched or len(previous) != len(cohort):
                raise KnowledgeError("The batched A4 probe returned different current findings.")
    text = BENCH[0].query
    vector = service.embedding(text, pilot_plan.MODEL)
    payloads = [
        base | {"action": "exact", "k": 50, "vector": vector},
        base | {"action": "lexical", "k": 50, "query": text, "lexical": "weighted", "codes": []},
    ]
    expected = None
    for _ in range(rounds):
        for name in ("serial_reads", "batched_reads", "concurrent_reads"):
            tick = time.perf_counter()
            if name == "serial_reads":
                raw = [service.read(payload) for payload in payloads]
            elif name == "batched_reads":
                raw = pilot_db.call("hybrid", payloads)
            else:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    raw = list(pool.map(service.read, payloads))
            timings[name]["end_to_end"].append(elapsed(tick))
            ranks = [[item["id"] for item in row["result"]] for row in raw]
            if expected is not None and ranks != expected:
                raise KnowledgeError("The offline transport experiment changed ranked results.")
            expected = ranks
    timeout = run_workflow(service, BENCH[0], replace(limits, seconds=0.05))
    rerank_deadline = {}
    if service.scorer is not None:
        scorer = service.scorer

        def short_score(query, bodies, seconds):
            return scorer(query, bodies, min(seconds, 0.05))

        try:
            service.scorer = short_score
            comparison = run_workflow(service, BENCH[2], limits, profile="selective")
            limited = run_workflow(
                service,
                BENCH[2],
                replace(limits, rerank_passes=1, rerank_candidates=20),
                profile="selective",
            )
            same_order = [hit.child_id for hit in comparison.evidence] == [
                hit.child_id for hit in limited.evidence
            ]
            rerank_deadline = {
                "same_fused_order": same_order and bool(comparison.evidence),
                "actions": limited.corrective_actions,
                "worker_phase_ms": limited.timings_ms.get("reranking", 0),
                "outcome": limited.outcome,
            }
        finally:
            service.scorer = scorer
    report = {
        "timings_ms": {name: _durations(samples) for name, samples in timings.items()},
        "counts": {name: dict(counts) for name, counts in counters.items()},
        "deadline_smoke": {
            "outcome": timeout.outcome,
            "stop": timeout.stop_reason,
            "exposed_passages": len(timeout.evidence),
            "budget": timeout.budget,
        },
        "rerank_deadline_smoke": rerank_deadline,
        "resources": prior_benchmark._resource(),
    }
    prior_benchmark._write_json(pilot_plan.home(service.root), ("d-performance.json",), report)
    return report
