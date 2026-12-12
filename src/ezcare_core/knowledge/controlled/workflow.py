"""Bounded LangGraph stages for offline discovery and candidate review preparation."""

import time

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from ..registry import KnowledgeError
from .contracts import VERSION, State
from .fixtures import details
from .local import catalogue
from .policy import capability, eligible_license
from .worker_client import Interrupted, run_worker


class BudgetExhausted(Exception):
    pass


class Execution:
    def __init__(
        self,
        root,
        store,
        limits,
        *,
        exact=None,
        fixture_names=(),
        resume=False,
        worker=run_worker,
        cancelled=lambda: False,
    ):
        self.root, self.store, self.limits = root, store, limits
        self.exact, self.fixture_names, self.resume = exact, fixture_names, resume
        self.worker, self.cancelled = worker, cancelled
        self.start = time.perf_counter()
        self.deadline = self.start + limits.deadline_seconds
        self.used = {
            "requests": 0,
            "sources": 0,
            "candidates": 0,
            "artifact_bytes": 0,
            "transitions": 0,
            "live_requests": 0,
            "downloaded_bytes": 0,
        }
        self.parse_elapsed = 0.0
        self.did_register = False

    def check(self):
        if self.cancelled():
            raise Interrupted
        seconds = self.deadline - time.perf_counter()
        if seconds <= 0:
            raise TimeoutError
        return seconds

    def take(self, field, value=1):
        self.check()
        if self.used[field] + value > getattr(self.limits, field):
            raise BudgetExhausted
        self.used[field] += value

    def validate_artifact(self, candidate):
        processing_left = self.limits.processing_seconds - self.parse_elapsed
        if processing_left <= 0:
            raise BudgetExhausted
        self.take("artifact_bytes", candidate.bytes_to_verify)
        tick = time.perf_counter()
        try:
            return self.worker(
                self.root,
                candidate,
                seconds=min(self.check(), self.limits.parse_seconds, processing_left),
                cancelled=self.cancelled,
            )
        finally:
            self.parse_elapsed += time.perf_counter() - tick


def validate(state, runtime):
    run, gap = runtime.context, state["gap"]
    if bool(run.fixture_names) != run.store.fixture or (run.exact and run.fixture_names):
        raise KnowledgeError(
            "Exact retained artifacts and synthetic fixtures require separate ledgers."
        )
    duplicate = run.store.ensure_gap(gap, resume=run.resume)
    run.did_register = True
    if duplicate and not run.resume:
        return {"outcome": "duplicate_gap"}
    return {}


def inspect_coverage(state, runtime):
    run, gap = runtime.context, state["gap"]
    if gap.outcome in {"clarification_required", "execution_failure"} or (
        gap.outcome == "unsupported_scope" and gap.signal != "language_support_unverified"
    ):
        return {"coverage": "unsupported_or_ambiguous", "outcome": "clarification_needed"}
    if gap.collection == "medication_knowledge":
        return {"coverage": "reserved_collection", "outcome": "deferred_medication_scope"}
    if run.fixture_names:
        items = [details(name)[0] for name in run.fixture_names]
        coverage = "synthetic_fixture"
    else:
        run.take("requests")
        items = catalogue(run.root, gap.topic, run.exact)
        matches = [
            item
            for item in items
            if item.language == gap.language
            and (gap.jurisdiction == "international" or item.jurisdiction == gap.jurisdiction)
        ]
        adequate = [
            item
            for item in matches
            if item.bytes_to_verify
            and (gap.collection != "patient_education" or item.kind == "patient_education")
        ]
        if run.exact:
            coverage = "exact_retained_audit"
        elif gap.language != "en":
            coverage = "requested_language_unavailable_in_reviewed_catalogue"
        elif gap.category == "currency":
            coverage = "current_publisher_revision_unverified"
        elif gap.outcome in {"retrieved_unassessed", "review_required"}:
            coverage = "available_but_insufficiently_assessed"
        elif adequate and (gap.category, gap.collection) in {
            ("topic", "medical_references"),
            ("collection", "medical_references"),
            ("patient_education", "patient_education"),
        }:
            coverage = (
                "present_but_not_retrieved" if gap.signal != "manual" else "existing_coverage"
            )
        elif adequate:
            coverage = "available_but_insufficiently_assessed"
        elif matches:
            coverage = "excluded_by_rights_or_quality"
        elif gap.jurisdiction != "international":
            coverage = "jurisdiction_unavailable_in_reviewed_catalogue"
        else:
            coverage = "no_exact_match_in_reviewed_catalogue"
        items = matches
    run.check()
    run.store.status(gap.id, coverage=coverage)
    return {"coverage": coverage, "selected": items}


def decide(state, _runtime):
    cases = {
        "existing_coverage": "existing_coverage_no_acquisition",
        "present_but_not_retrieved": "ranking_or_scope_review_required",
        "available_but_insufficiently_assessed": "independent_evidence_assessment_required",
        "current_publisher_revision_unverified": "publisher_revision_review_required",
        "requested_language_unavailable_in_reviewed_catalogue": "language_gap_requires_source_review",
        "jurisdiction_unavailable_in_reviewed_catalogue": "jurisdiction_gap_requires_source_review",
        "no_exact_match_in_reviewed_catalogue": "unconfirmed_gap_requires_catalogue_review",
    }
    return {"outcome": cases[state["coverage"]]} if state["coverage"] in cases else {}


def select_sources(state, runtime):
    run, gap = runtime.context, state["gap"]
    rows = capability(gap.topic, gap.language, gap.jurisdiction)
    if run.fixture_names:
        rows = [{"source": "fixture", "disposition": "synthetic", "live_requests_authorized": 0}]
    elif run.exact and state["selected"]:
        names = {item.source for item in state["selected"]}
        rows = [row for row in rows if row["source"] in names]
    names = {item.source for item in state["selected"]}
    rows = sorted(rows, key=lambda row: (row["source"] not in names, row["source"]))
    rows = rows[: run.limits.sources]
    run.take("sources", len(rows))
    return {"sources": rows}


def discover(state, runtime):
    run, gap = runtime.context, state["gap"]
    sources = {row["source"] for row in state["sources"]}
    items = []
    for item in state["selected"]:
        if item.source in sources and len(items) < run.limits.candidates:
            run.take("candidates")
            run.store.register(gap.id, item)
            items.append(item)
    run.store.status(gap.id, discovery="exact_local_match" if items else "no_reviewed_item")
    if len(items) < len(state["selected"]):
        return {"selected": items, "outcome": "discovery_budget_exhausted"}
    return {"selected": items}


def permissions(state, runtime):
    run = runtime.context
    for item in state["selected"]:
        run.check()
        row = run.store.candidate(item.id)
        if row["state"] != "discovered":
            continue
        if item.status in {"withdrawn", "withdrawn_or_superseded"}:
            run.store.advance(
                item.id, "withdrawn", "publisher_status", {"clinical_review": "pending"}
            )
        elif not eligible_license(item.license):
            run.store.advance(
                item.id,
                "rights_review_required",
                "retained_scope_restricted",
                {"gates": ["license_restricted"], "clinical_review": "pending"},
            )
        elif not item.bytes_to_verify:
            state_code = (
                "privacy_review_required"
                if item.status == "privacy_review_required"
                else ("quality_review_required")
            )
            run.store.advance(
                item.id,
                state_code,
                "existing_a4_hold",
                {"gates": [item.status], "clinical_review": "pending"},
            )
        else:
            run.store.advance(item.id, "approved_for_acquisition", "exact_offline_artifact_scope")
    return {}


def acquire_and_normalize(state, runtime):
    run = runtime.context
    for item in state["selected"]:
        row = run.store.candidate(item.id)
        if row["state"] not in {"approved_for_acquisition", "acquired"}:
            continue
        try:
            finding = run.validate_artifact(item)
        except KnowledgeError:
            run.store.advance(
                item.id, "quarantined", "integrity_or_parser_gate", {"clinical_review": "pending"}
            )
            continue
        run.check()
        if row["state"] == "approved_for_acquisition":
            run.store.advance(item.id, "acquired", "local_checksum_verified")
        run.store.advance(item.id, "normalized", "a4_replayed", finding)
    return {}


def _classify(run, row):
    finding = row["finding"]
    gates = set(finding["gates"])
    if "privacy_review_required" in gates:
        return "privacy_review_required", finding
    if "untrusted_content_review" in gates:
        return "quarantined", finding
    if "withdrawn_or_superseded" in gates:
        return "withdrawn", finding
    if not finding["a4_eligible"]:
        return "quality_review_required", finding
    if finding["retained_corpus_duplicate"]:
        return "duplicate_candidate", finding | {"duplicate_type": "canonical_version"}
    for prior in run.store.list_candidates():
        if (
            prior["id"] == row["id"]
            or prior["state"]
            not in {"eligible_for_offline_review", "approved_for_bounded_offline_indexing"}
            or not prior["finding"].get("a4_eligible")
        ):
            continue
        old = prior["finding"]
        if old.get("normalized_sha256") == finding["normalized_sha256"]:
            return "duplicate_candidate", finding | {
                "duplicate_type": "exact_content",
                "candidate": prior["id"],
            }
        if prior["item"]["document"] == row["item"]["document"]:
            finding = finding | {"previous_candidate_version": prior["id"]}
            continue
        if len(set(old.get("signature_bands", [])) & set(finding["signature_bands"])) >= 2:
            return "duplicate_candidate", finding | {
                "duplicate_type": "near_duplicate_review",
                "candidate": prior["id"],
            }
    return "eligible_for_offline_review", finding


def stage(state, runtime):
    run = runtime.context
    for item in state["selected"]:
        run.check()
        row = run.store.candidate(item.id)
        if row["state"] != "normalized":
            continue
        status, finding = _classify(run, row)
        run.store.advance(item.id, status, "a4_and_duplicate_review", finding)
    return {}


def finalize(state, runtime):
    run = runtime.context
    rows = [run.store.candidate(item.id) for item in state["selected"]]
    status = (
        "candidate_staged_for_owner_review"
        if any(row["state"] == "eligible_for_offline_review" for row in rows)
        else "closed_offline_inspection"
    )
    return {"inventory": rows, "outcome": status}


def _node(fn):
    def run_node(state: State, runtime: Runtime[Execution]):
        run = runtime.context
        try:
            run.take("transitions")
            fields = fn(state, runtime)
            run.check()
        except TimeoutError:
            fields = {"outcome": "deadline_exceeded_resumable"}
        except Interrupted:
            fields = {"outcome": "cancelled_resumable"}
        except BudgetExhausted:
            fields = {"outcome": "budget_exhausted_resumable"}
        except KnowledgeError:
            fields = {"outcome": "validation_or_integrity_failed"}
        return fields | {"trace": [*state.get("trace", []), fn.__name__]}

    return run_node


def _next(name):
    def route(state):
        return END if state.get("outcome") else name

    return route


def _compile():
    graph = StateGraph(State, context_schema=Execution)
    nodes = (
        validate,
        inspect_coverage,
        select_sources,
        decide,
        discover,
        permissions,
        acquire_and_normalize,
        stage,
        finalize,
    )
    for node in nodes:
        graph.add_node(node.__name__, _node(node))
    graph.add_edge(START, nodes[0].__name__)
    for node, after in zip(nodes, nodes[1:], strict=False):
        graph.add_conditional_edges(node.__name__, _next(after.__name__), [after.__name__, END])
    graph.add_edge("finalize", END)
    return graph.compile()


GRAPH = _compile()


def execute(gap, runtime):
    try:
        with tracing_context(enabled=False, parent=False, client=None):
            result = GRAPH.invoke(
                {"gap": gap},
                context=runtime,
                config={
                    "recursion_limit": 35,
                    "callbacks": [],
                },
            )
    except GraphRecursionError:
        result = {"outcome": "graph_backstop_resumable"}
    outcome = result.get("outcome", "validation_or_integrity_failed")
    inventory = result.get("inventory")
    if inventory is None:
        inventory = []
        for item in result.get("selected", []):
            row = runtime.store.db.execute(
                "select candidate_id from gap_items where candidate_id=? and gap_id=?",
                (item.id, gap.id),
            ).fetchone()
            if row:
                inventory.append(runtime.store.candidate(item.id))
    if runtime.did_register and outcome != "duplicate_gap":
        runtime.store.status(
            gap.id,
            coverage=result.get("coverage"),
            acquisition=outcome,
            resolution="awaiting_owner_review" if inventory else "open",
        )
    return {
        "version": VERSION,
        "gap_id": gap.id,
        "coverage": result.get("coverage"),
        "outcome": outcome,
        "sources": result.get("sources", []),
        "candidates": inventory,
        "trace": result.get("trace", []),
        "budget": runtime.used
        | {
            "unique_local_artifact_bytes": runtime.used["artifact_bytes"],
            "processing_ms": round(runtime.parse_elapsed * 1000, 2),
            "elapsed_ms": round((time.perf_counter() - runtime.start) * 1000, 2),
            "deadline_overrun_ms": round(max(0, time.perf_counter() - runtime.deadline) * 1000, 2),
            "ledger_bytes": runtime.store.path.stat().st_size,
        },
        "clinical_review": "pending",
        "activation": "isolated_review_only",
    }
