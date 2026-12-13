"""Offline integrity/evaluation receipts. Proposed relevance labels are not ground truth."""

import json
import statistics
import time
import tracemalloc
from collections import Counter, defaultdict

from ..benchmark import _resource
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from .authority import Authority, Unavailable
from .cli import stats
from .contracts import Lookup
from .importer import validate_inputs
from .service import Service
from .store import Store


def save(root, name, result):
    path = safe_path(root, "corpus", "structured-e2", name)
    _write(path, canonical(result))


def evaluate(root):
    started = time.perf_counter()
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        records = [
            store.evidence(row[0])[0]
            for row in store.db.execute("select id from evidence order by id")
        ]
        context_counts, sizes = Counter(), []
        with Authority(root, meta["inputs"]["a4"]) as access:
            for record in records:
                try:
                    resolved = access.inspect(record, 100000)
                    context_counts[resolved["outcome"]] += 1
                    sizes.append(resolved["required_characters"])
                except Unavailable as error:
                    context_counts[error.code] += 1
        service = Service(root, store)
        focuses = [row[0] for row in store.db.execute("select id from focuses order by id")]
        rows = []
        for focus in focuses:
            result = service.lookup(Lookup(topic="focus:" + focus, limit=1))
            rows.append(
                {
                    "focus": focus,
                    "outcome": result["outcome"],
                    "returned_aspects": [
                        key for key, values in result["results"].items() if values
                    ],
                    "missing_aspects": result["missing_aspects"],
                    "context_characters": result["context_characters"],
                    "returned_associations": [
                        value["association"]
                        for values in result["results"].values()
                        for value in values
                    ],
                }
            )
        probes = {
            "unverified_ambiguous_abbreviation": Lookup(topic="MS"),
            "unpopulated_catalogue": Lookup(topic="topic-058"),
            "related_scope_not_equivalent": Lookup(topic="topic-075"),
            "missing_patient_education": Lookup(topic="fever", collections=("patient_education",)),
            "warning_context_budget": Lookup(
                topic="fever", aspects=("warning_signs",), context_characters=0
            ),
            "precaution_context_budget": Lookup(
                topic="diabetes", aspects=("precautions",), context_characters=1
            ),
            "indian_applicability_not_inferred": Lookup(topic="diabetes", jurisdiction="IN"),
            "population_restriction_unreviewed": Lookup(topic="diabetes", population="child"),
            "hindi_unavailable": Lookup(topic="fever", language="hi"),
            "tamil_unavailable": Lookup(topic="fever", language="ta"),
            "technical_acceptance_not_automatic": Lookup(topic="fever", accepted_only=True),
            "source_version_filter": Lookup(topic="fever", versions=("not-a-current-version",)),
        }
        probe_rows = {}
        for name, request in probes.items():
            value = service.lookup(request)
            probe_rows[name] = {
                "outcome": value["outcome"],
                "source_rows": sum(map(len, value["results"].values())),
                "missing_aspects": value["missing_aspects"],
            }
        proposed_path = PROJECT_ROOT / "data/evaluation/structured/e2-proposed-judgments.json"
        proposed_bytes = proposed_path.read_bytes()
        proposed = json.loads(proposed_bytes)
        validated_cases = []
        with Authority(root, meta["inputs"]["a4"]) as access:
            for case in proposed["cases"]:
                record, lifecycle, revision = store.evidence(case["evidence"])
                if (
                    lifecycle != "current"
                    or record.source.source_version != case["source_version"]
                    or revision != case["evidence_revision"]
                    or record.span_hash != case["span_hash"]
                ):
                    raise KnowledgeError("A source-linked proposed judgment is stale.")
                resolved = access.inspect(record, 100000)
                validated_cases.append(
                    {
                        "association": case["association"],
                        "focus": case["focus"],
                        "proposed_decision": case["proposed_technical_decision"],
                        "source_context": resolved["outcome"],
                        "owner_adjudication": "pending",
                        "clinical_review": "pending",
                    }
                )
        result = {
            "contract": meta["contract"],
            "registry": stats(store),
            "contexts": dict(context_counts),
            "context_characters": {
                "min": min(sizes),
                "max": max(sizes),
                "median": statistics.median(sizes),
            },
            "all_focused_topics": rows,
            "safety_probes": probe_rows,
            "source_linked_suite_sha256": digest(proposed_bytes),
            "source_linked_cases": validated_cases,
            "proposed_decisions": dict(
                Counter(case["proposed_decision"] for case in validated_cases)
            ),
            "judgment_status": "agent_proposals_require_owner_and_independent_clinical_review",
            "semantic_precision_recall": "not_computed_without_independent_adjudication",
            "conflicting_evidence": "independent_sources_preserved_clinical_conflicts_unassessed",
            "publisher_requests": 0,
            "model_calls": 0,
            "new_embeddings": 0,
            "new_index_rows": 0,
            "seconds": round(time.perf_counter() - started, 3),
        }
    save(root, "evaluation.json", result)
    return result


def quantiles(values):
    ordered = sorted(values)
    return {
        "n": len(values),
        "p50": statistics.median(values),
        "p95": ordered[min(len(ordered) - 1, int((len(ordered) - 1) * 0.95 + 0.999999))],
    }


def benchmark(root):
    with Store(root) as store:
        service = Service(root, store)
        focuses = [row[0] for row in store.db.execute("select id from focuses order by id")]
        times = defaultdict(list)
        outcomes = Counter()
        for _ in range(2):
            for focus in focuses:
                value = service.lookup(Lookup(topic="focus:" + focus, limit=1))
                outcomes[value["outcome"]] += 1
                for name, elapsed in value["timings_ms"].items():
                    times[name].append(elapsed)
        tracemalloc.start()
        service.lookup(Lookup(topic="focus:diabetes", limit=1))
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        home = safe_path(root, "corpus", "structured-e2")
        historical_path = safe_path(
            root, "evaluation", "retrieval", "knowledge_pilot", "c-performance.json"
        )
        historical = json.loads(historical_path.read_bytes())
        profile = historical["sequential"]["timings_ms"]
        structured_docs = {r[0] for r in store.db.execute("select distinct document from evidence")}
        from ..pilot_plan import cohort

        result = {
            "queries": 40,
            "topics": 20,
            "rounds": 2,
            "timings_ms": {k: quantiles(v) for k, v in times.items()},
            "outcomes": dict(outcomes),
            "peak_traced_python_bytes_separate_probe": peak,
            "resources": _resource(),
            "registry_bytes": store.path.stat().st_size,
            "generated_directory_bytes_before_benchmark_receipt": sum(
                p.stat().st_size for p in home.rglob("*") if p.is_file()
            ),
            "dense_comparison": {
                "mode": "existing_offline_receipt_no_new_embeddings",
                "receipt_sha256": digest(historical_path.read_bytes()),
                "historical_dense_stage_ms": profile["dense"],
                "historical_full_hybrid_ms": profile["end_to_end"],
                "b2_documents": 200,
                "structured_documents": len(structured_docs),
                "overlap_documents": len(structured_docs & set(cohort())),
                "paired_same_queries": False,
                "same_corpus": False,
                "limitation": "Component and historical observations only; no end-to-end speedup, relevance or clinical comparison is established.",
            },
            "e5_boundary": "Propose generation-bound revocable authority leases with before/after source checks; no cross-request cache implemented.",
            "new_embeddings": 0,
            "new_index_rows": 0,
            "publisher_requests": 0,
        }
    save(root, "benchmark.json", result)
    return result
