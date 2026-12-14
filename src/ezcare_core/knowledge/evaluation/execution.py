"""One bounded offline runner: functional observations and gated accuracy scoring."""

import json
import sqlite3
import time
from collections import OrderedDict
from contextlib import closing
from dataclasses import replace
from functools import partial

from filelock import FileLock

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from ..retrieval.ranking import fuse
from ..selection.execution_manifest import file_hash, python
from ..selection.retrieval import OfflineRequest, OfflineRetrieval
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store
from .adapter import EvaluationAccess, aspects
from .authorization import home, proposal, require_receipt, validate
from .comparisons import configuration, planned_queries, weighted_hybrid
from .contracts import Hit, Span
from .dataset import preflight_judgments
from .encoding import load_queries
from .metrics import score
from .preflight import running_database, verify_database
from .profiling import Profile

SUCCESS = {"candidate_evidence", "missing_evidence", "index_scope_empty", "context_limited"}
EMPTY_CODES = {"no_candidate_association", "source_version_collection_or_language_filter"}
EMPTY_DIAGNOSTICS = {
    "empty_retrieval",
    "insufficient_candidates",
    "eligibility_and_layout_exclusions",
    "missing_source_coverage",
    "unavailable_collections",
    "ambiguous_terminology",
    "context_budget_exhaustion",
    "mixed_outcome_wording",
    "empty_retrieval_path",
    "exact_fallback_same_filters",
}


def timed_authority(profile):
    class TimedAuthority(Authority):
        def __enter__(self):
            return profile.call("global_authority", super().__enter__)

        def inspect(self, *args, **kwargs):
            return profile.call("source_context", super().inspect, *args, **kwargs)

    return TimedAuthority


def context_spans(parts, document, version):
    return tuple(
        Span(
            document=document,
            version=version,
            section=p["section"],
            start=p["start"],
            end=p["end"],
            sha256=p["sha256"],
        )
        for p in parts
        if p["end"] > p["start"]
    )


def evidence_hits(result, store):
    hits = []
    if result.get("path") == "structured":
        for rows in result["results"].values():
            for row in rows:
                r = row["evidence"]
                doc, ver = r["source"]["document_id"], r["source"]["source_version"]
                parts = row["resolution"]["context"]
                hits.append(
                    Hit(
                        evidence=r["id"],
                        span=Span(
                            document=doc,
                            version=ver,
                            section=r["section"],
                            start=r["start"],
                            end=r["end"],
                            sha256=r["span_hash"],
                        ),
                        context_hashes=tuple(p["sha256"] for p in parts),
                        context_spans=context_spans(parts, doc, ver),
                    )
                )
    else:
        for row in result.get("results", {}).get("passages", []):
            for association in row["publication"]["associations"]:
                item = store.db.execute(
                    "select evidence from associations where id=?", (association,)
                ).fetchone()
                if item is None:
                    raise KnowledgeError("Returned association disappeared.")
                r, _, _ = store.evidence(item[0])
                parts = [
                    p
                    for p in result["source_context"]
                    if p["document"] == r.source.document_id
                    and p["version"] == r.source.source_version
                    and r.context.section_hashes.get(str(p["section"])) == p["sha256"]
                ]
                hits.append(
                    Hit(
                        evidence=r.id,
                        span=Span(
                            document=row["document_id"],
                            version=row["source_version"],
                            section=row["section_ordinal"],
                            start=row["child_offsets"][0],
                            end=row["child_offsets"][1],
                            sha256=row["child_sha256"],
                        ),
                        context_hashes=tuple(p["sha256"] for p in parts),
                        context_spans=context_spans(
                            parts, r.source.document_id, r.source.source_version
                        ),
                    )
                )
    return hits


def select_units(hits, limit, budget=32000, order=None):
    """Deduplicate units before cutoff, retain every admitted child's span, share whole context."""
    groups = OrderedDict()
    for hit in hits:
        groups.setdefault(hit.evidence, []).append(hit)
    selected, pool = [], set()
    used = 0
    for key in order or groups:
        group = groups[key]
        parts = {
            (s.document, s.version, s.section, s.start, s.end, s.sha256): s.end - s.start
            for hit in group
            for s in hit.context_spans
        }
        cost = sum(n for k, n in parts.items() if k not in pool)
        if len({h.evidence for h in selected}) >= limit:
            break
        if used + cost > budget:
            continue
        selected.extend(group)
        pool.update(parts)
        used += cost
    return selected


def retrieval_outcome(result):
    outcome = result["outcome"]
    diagnostics = (
        result.get("diagnostics", []) + result.get("results", {}).get("diagnostics", [])
        if isinstance(result.get("results", {}), dict)
        else result.get("diagnostics", [])
    )
    codes = {r.get("code") for r in diagnostics if "code" in r}
    if codes & {"reranking_timeout", "reranking_unavailable", "reranker_overlength"}:
        return "reranking_failure"
    if outcome not in {
        "candidate_evidence",
        "context_limited",
        "unavailable_or_insufficient_evidence",
    }:
        return "source_integrity_failure"
    reasons = {reason for row in diagnostics for reason in row.get("withheld_reasons", [])}
    for value in result.get("missing_aspects", {}).values():
        reasons.update([value] if isinstance(value, str) else value)
    budget_reasons = {"insufficient_context_budget"}
    if reasons - EMPTY_CODES - budget_reasons or codes - EMPTY_DIAGNOSTICS:
        return "source_integrity_failure"
    if outcome == "candidate_evidence":
        return outcome
    if (
        outcome == "context_limited"
        or reasons & budget_reasons
        or result.get("context_skipped_units")
    ):
        return "context_limited"
    return "missing_evidence"


def run_case(case, method, search, *, limit=5, budget=32000):
    """Shared functional/synthetic orchestration; variants are deterministic D plans."""
    if case.get("indexed_units") == 0:
        return {"hits": [], "outcome": "index_scope_empty", "attempts": [], "timings_ms": {}}
    queries = planned_queries(case["query"], method)
    attempts, hits, paths = [], [], {}
    for index, wording in enumerate(queries):
        if method == "corrective" and index and len({h.evidence for h in hits}) >= limit:
            break
        result, current = search(wording, method)
        outcome = retrieval_outcome(result)
        attempts.append(
            {
                "query_sha256": digest(wording.encode()),
                "outcome": outcome,
                "timings_ms": result.get("results", {}).get(
                    "timings_ms", result.get("timings_ms", {})
                ),
            }
        )
        if outcome not in SUCCESS:
            return {"hits": [], "outcome": outcome, "attempts": attempts}
        hits.extend(current)
        paths[str(index)] = [
            {"id": key, "body": "", "score": 1.0}
            for key in dict.fromkeys(h.evidence for h in current)
        ]
    order = [r.id for r in fuse(paths)] if len(paths) > 1 else None
    selected = select_units(hits, limit, budget, order=order)
    outcome = (
        "candidate_evidence"
        if selected
        else (
            "context_limited"
            if any(a["outcome"] == "context_limited" for a in attempts)
            else "missing_evidence"
        )
    )
    return {"hits": selected, "outcome": outcome, "attempts": attempts}


def evaluate_phase(root, checksum, phase_id, adjudication=None, *, scorer_factory=None):
    """Executed inside the existing hard-bounded subprocess, never by preparation."""
    profile = Profile()
    manifest = profile.call("manifest_validation", validate, root, checksum, profile=profile)
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, "evaluate")
    proof = profile.call("manifest_validation", verify_database, root, manifest)
    purpose = phase["purpose"]
    if purpose == "medical_accuracy":
        judgments = preflight_judgments(root, manifest, phase, adjudication, receipt)
    elif purpose == "engineering_functional" and adjudication is None:
        judgments = None
    else:
        raise KnowledgeError("Experiment purpose or adjudication is invalid.")
    queries = load_queries(root, manifest, checksum, phase, receipt=receipt)
    origin = manifest.get("continuation", {})
    query_checksum = origin.get("parent_sha256", checksum)
    query_path = home(root) / ("queries-" + query_checksum + "-" + phase_id) / "queries.sqlite3"
    query_sha = file_hash(query_path)
    inherited = {}
    if origin:
        from .continuation import inherited_results

        inherited = inherited_results(root, manifest)
    suite = json.loads((PROJECT_ROOT / manifest["suite_file"]).read_bytes())
    target = home(root) / ("results-" + checksum + "-" + phase_id)
    target.mkdir(parents=True, exist_ok=True)
    if scorer_factory is None:
        from ..retrieval.reranker import MiniLM

        scorer_factory = MiniLM
    scorer = scorer_factory(root, phase["cpu_threads"])
    counts = {"successful": 0, "failed": 0, "retrieval_calls": 0, "reranker_pairs": 0}

    def rerank(wording, texts, seconds):
        counts["reranker_pairs"] += len(texts)
        if counts["reranker_pairs"] > phase["maximum_reranker_pairs"]:
            raise KnowledgeError("Reranker pair budget exhausted.")
        return profile.call(
            "reranking",
            scorer,
            wording,
            texts,
            min(seconds, max(0.05, receipt["deadline_epoch"] - time.time())),
        )

    try:
        with (
            FileLock(target / "run.lock", timeout=0),
            closing(sqlite3.connect(target / "results.sqlite3")) as db,
            db,
        ):
            db.execute("create table if not exists meta(payload text)")
            db.execute(
                "create table if not exists results(id text primary key,state text,payload text,sha text)"
            )
            identity = canonical(receipt).decode()
            old = db.execute("select payload from meta").fetchall()
            if old and old != [(identity,)]:
                raise KnowledgeError("Cannot replace a run's approval/deadline.")
            if not old:
                db.execute("insert into meta values(?)", (identity,))
                if db.execute("select count(*) from results").fetchone()[0]:
                    raise KnowledgeError("Results exist without an immutable run receipt.")
                db.executemany("insert into results values(?,?,?,?)", inherited.values())
                db.commit()
            for key, source_row in inherited.items():
                saved_row = db.execute(
                    "select id,state,payload,sha from results where id=?", (key,)
                ).fetchone()
                if saved_row != source_row:
                    raise KnowledgeError(
                        "Inherited result changed or disappeared; replay is forbidden."
                    )
            expected = {
                q["id"] + ":" + m for q in phase["evaluation_questions"] for m in phase["methods"]
            }
            if any(key not in expected for (key,) in db.execute("select id from results")):
                raise KnowledgeError("Result checkpoint contains unexpected comparisons.")
            for case in phase["evaluation_questions"]:
                for method in phase["methods"]:
                    require_receipt(root, manifest, checksum, phase_id, "evaluate")
                    key = case["id"] + ":" + method
                    saved = db.execute(
                        "select state,payload,sha from results where id=?", (key,)
                    ).fetchone()
                    if saved:
                        state, body, sha = saved
                        if (
                            state not in {"complete", "failed"}
                            or not body
                            or digest(body.encode()) != sha
                        ):
                            raise KnowledgeError(
                                "Interrupted or corrupt result requires new explicit approval."
                            )
                        payload = json.loads(body)
                        if (
                            payload["question"] != case["id"]
                            or payload["method"] != method
                            or payload["manifest_sha256"]
                            != (query_checksum if key in inherited else checksum)
                            or payload["purpose"] != purpose
                            or (state == "complete") != (payload["outcome"] in SUCCESS)
                            or (
                                purpose == "engineering_functional"
                                and payload["metrics"]["semantic"] is not None
                            )
                        ):
                            raise KnowledgeError("Resumed result identity changed.")
                        for hit in payload["hits"]:
                            Hit.model_validate(hit)
                        if set(payload["work"]) != {"retrieval_calls", "reranker_pairs"} or any(
                            type(n) is not int or n < 0 for n in payload["work"].values()
                        ):
                            raise KnowledgeError("Resumed work accounting is invalid.")
                        for k, n in ({} if key in inherited else payload["work"]).items():
                            counts[k] += n
                            if counts[k] > phase["maximum_" + k]:
                                raise KnowledgeError("Resumed work exceeds its approved budget.")
                        counts["successful" if state == "complete" else "failed"] += 1
                        continue
                    db.execute("insert into results values(?,'reserved',null,null)", (key,))
                    db.commit()
                    tick = time.perf_counter()
                    prior = counts.copy()
                    with Store(root) as store:

                        def search(wording, selected_method, case=case, method=method, store=store):
                            counts["retrieval_calls"] += 1
                            if counts["retrieval_calls"] > phase["maximum_retrieval_calls"]:
                                raise KnowledgeError("Retrieval call budget exhausted.")
                            access = EvaluationAccess(
                                root,
                                checksum,
                                phase_id,
                                case["id"],
                                suite,
                                adjudication,
                                method=selected_method,
                                profile=profile,
                                validated_manifest=manifest,
                                queries=queries,
                            )
                            config = replace(
                                configuration(selected_method, access.embedding_space),
                                dense_depth=phase["candidate_depth"],
                                lexical_depth=phase["candidate_depth"],
                                top_k=phase["candidate_depth"],
                            )
                            reader = OfflineRetrieval(
                                root,
                                store,
                                authority=timed_authority(profile),
                                verify_inputs=validate_inputs,
                                evaluation_access=access,
                                retrieval_config=config,
                                embedding=partial(
                                    profile.call, "query_checkpoint_read", access.query_vector
                                ),
                                read=access.read,
                                scorer=rerank,
                                fusion=partial(
                                    profile.call,
                                    "fusion",
                                    weighted_hybrid if method == "weighted_hybrid" else fuse,
                                ),
                            )
                            path = (
                                "structured"
                                if selected_method == "structured"
                                else "lexical"
                                if selected_method == "lexical"
                                else "dense"
                                if selected_method == "dense_exact"
                                else "hybrid"
                            )
                            result = reader.run(
                                OfflineRequest(
                                    topic="focus:" + case["focus"],
                                    query=wording,
                                    path=path,
                                    aspects=tuple(case.get("aspects", aspects(case["kind"]))),
                                    allowed_sources=tuple(case["allowed_sources"]),
                                    collections=tuple(phase["collections"]),
                                    limit=phase["top_k"],
                                    context_characters=phase["context_characters"],
                                )
                            )
                            current = evidence_hits(result, store)
                            access.generation()
                            return result, current

                        result = run_case(
                            case,
                            method,
                            search,
                            limit=phase["top_k"],
                            budget=phase["context_characters"],
                        )
                    good = result["outcome"] in SUCCESS
                    if case.get("indexed_units") == 0 and result["outcome"] != "index_scope_empty":
                        good = False
                    metrics = profile.call(
                        "metric_scoring",
                        score,
                        judgments[case["id"]] if judgments else None,
                        result["hits"],
                        dataset_sha256=manifest["suite_payload_sha256"],
                        generation=manifest["review_generation"],
                        outcome=result["outcome"],
                    )
                    if purpose == "engineering_functional":
                        metrics["semantic"] = None
                        metrics["not_scored"] = "nonclinical_functional_experiment"
                    elif good and metrics["semantic"] is None:
                        good = False
                    body = canonical(
                        {
                            "manifest_sha256": checksum,
                            "question": case["id"],
                            "method": method,
                            "purpose": purpose,
                            "outcome": result["outcome"],
                            "metrics": metrics,
                            "hits": [h.model_dump() for h in result["hits"]],
                            "attempts": result["attempts"],
                            "end_to_end_ms": (time.perf_counter() - tick) * 1000,
                            "work": {
                                k: counts[k] - prior[k]
                                for k in ("retrieval_calls", "reranker_pairs")
                            },
                        }
                    ).decode()
                    require_receipt(root, manifest, checksum, phase_id, "evaluate")
                    db.execute(
                        "update results set state=?,payload=?,sha=? where id=?",
                        ("complete" if good else "failed", body, digest(body.encode()), key),
                    )
                    require_receipt(root, manifest, checksum, phase_id, "evaluate")
                    db.commit()
                    counts["successful" if good else "failed"] += 1
    finally:
        scorer.close()
    profile.call("final_validation", validate, root, checksum, profile=profile)
    profile.call("final_validation", verify_database, root, manifest)
    if file_hash(query_path) != query_sha:
        raise KnowledgeError("Query checkpoint changed during retrieval.")
    require_receipt(root, manifest, checksum, phase_id, "evaluate")
    report = {
        "phase": phase_id,
        "purpose": purpose,
        "status": "passed" if not counts["failed"] else "failed",
        "counts": counts,
        "profile": profile.report(),
        "database_preflight": proof,
        "whole_run_verified": True,
        "semantic_accuracy": None if judgments is None else "independently_adjudicated",
        "answers_generated": 0,
        "checkpoint_sha256": file_hash(target / "results.sqlite3"),
        "inherited_results": len(inherited),
    }
    _write(target / "completion.json", canonical(report))
    require_receipt(root, manifest, checksum, phase_id, "evaluate")
    return report


def launch(root, checksum, phase_id, operation, adjudication=None):
    """Only cheap identity/approval reads precede hard process containment."""
    from ..selection.execution_resources import run_worker

    manifest = proposal(root, checksum)
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, operation)
    target = home(root) / ("queries-" if operation == "query_embeddings" else "results-")
    target = target.with_name(target.name + checksum + "-" + phase_id)
    target.mkdir(parents=True, exist_ok=True)
    with running_database():
        result, resources = run_worker(
            [str(python()), "-I", "-B", str(PROJECT_ROOT / "scripts/run_e4_evaluation.py")],
            {
                "data_root": str(root),
                "manifest_sha256": checksum,
                "phase": phase_id,
                "operation": operation,
                "adjudication": adjudication,
            },
            deadline=receipt["deadline_epoch"],
            memory_limit=phase["memory_bytes"],
            storage_path=target,
            storage_limit=phase["storage_bytes"],
        )
    require_receipt(root, manifest, checksum, phase_id, operation)
    return {"result": result, "resources": resources}


def run_evaluation(root, checksum, phase_id, adjudication=None):
    return launch(root, checksum, phase_id, "evaluate", adjudication)


def run_query_generation(root, checksum, phase_id):
    return launch(root, checksum, phase_id, "query_embeddings")
