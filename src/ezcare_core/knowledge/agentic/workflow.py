"""An explicit, bounded LangGraph for offline source retrieval."""

import time
from dataclasses import asdict
from uuid import uuid4

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime
from langsmith import tracing_context

from ..registry import KnowledgeError
from ..retrieval.query import expansion, preprocess
from ..retrieval.service import NULL_FINDING, POSITIVE_FINDING, UNAVAILABLE_HINTS, elapsed
from .access import BudgetExhausted, Cancelled, Execution, StaleEvidence
from .contracts import PROFILES, VERSION, Attempt, Gap, Limits, Outcome, State, Step
from .planning import CUE, RARE_WORDS, corrections, initial, requirements, scope, terms

RECURSION_BACKSTOP = 32


def _stop(outcome, reason):
    return {"terminal": outcome, "stop": reason, "passages": [], "parents": []}


def validate(state, _runtime):
    query = preprocess(state["request"].query)
    reason = scope(query.normalized)
    if reason:
        return {"query": query, **_stop("unsupported_scope", reason)}
    return {"query": query}


def analyze(state, _runtime):
    profile = state["profile"]
    query = state["query"]
    return {"requirements": requirements(query, decompose=profile in {"decompose", "full"})}


def select(state, runtime):
    run = runtime.context
    request, query = state["request"], state["query"]
    collections = request.collections or tuple(
        hint for hint in query.collection_hints if request.use_hints or hint in UNAVAILABLE_HINTS
    )
    exclusions = run.open(collections, request.filters)
    update = {
        "requested": collections,
        "available": run.inventory,
        "manifest": run.manifest,
        "eligibility": {
            "verified": False,
            "filters": request.filters,
            "collections": collections,
            **exclusions,
        },
        "remaining": run.budget(),
    }
    missing = [collection for collection in collections if collection not in run.inventory]
    if missing:
        return update | {
            "gaps": [
                Gap("unavailable_collection", collection=collection) for collection in missing
            ],
            **_stop("insufficient_evidence", "unavailable_required_collection"),
        }
    tick = time.perf_counter()
    lookup = query.lookups if state["profile"] != "single" else query.identifiers
    reply = (
        run.read("terms", lookups=lookup)["result"]
        if lookup
        else {
            "matches": [],
            "relationships": [],
        }
    )
    run.component_ms["terminology"] += elapsed(tick)
    verified, ambiguous = expansion(reply, enabled=True)
    update["terms"] = {
        "matches": reply["matches"],
        "relationships": reply["relationships"],
        "verified": verified,
        "ambiguous": ambiguous,
    }
    if ambiguous:
        return update | {
            "gaps": [Gap("ambiguous_terminology")],
            **_stop("clarification_required", "ambiguous_verified_terminology"),
        }
    linked = {row["code"] for row in reply["matches"] if row["associated"]}
    if set(query.identifiers) - linked:
        return update | {
            "gaps": [Gap("missing_identifier_source_association")],
            **_stop("insufficient_evidence", "unlinked_required_identifier"),
        }
    return update


def plan(state, runtime):
    step = initial(state["query"], state["profile"])
    if runtime.context.approximate and step.strategy == "exact":
        step = Step(step.text, step.relation, "ann", "explicit_hnsw_experiment")
    return {"plan": step}


def retrieve(state, runtime):
    run = runtime.context
    step, query = state["plan"], state["query"]
    tick = time.perf_counter()
    prior = {item.id for item in state.get("candidates", [])}
    codes = sorted(set(query.identifiers) | set(state["terms"]["verified"]))[:8]
    try:
        events = run.search(step, codes)
    except BudgetExhausted:
        return {
            "stop": "invocation_or_formulation_budget_exhausted",
            "choice": "merge",
            "remaining": run.budget(),
            "attempts": [
                *state.get("attempts", []),
                Attempt(
                    run.rounds,
                    run.signatures_for(step)[0],
                    step.relation,
                    step.strategy,
                    step.reason,
                    step.requirement,
                    0,
                    0,
                    elapsed(tick),
                    "budget_exhausted",
                ),
            ],
        }
    except (TimeoutError, Cancelled, StaleEvidence, KnowledgeError, ImportError) as error:
        reason = {
            TimeoutError: "deadline_exceeded",
            Cancelled: "cancelled",
            StaleEvidence: "stale_or_invalidated_manifest",
        }.get(type(error), "retrieval_integrity_or_transport_failure")
        if isinstance(error, ImportError):
            reason = "local_dense_runtime_unavailable"
        attempt = Attempt(
            run.rounds,
            run.signatures_for(step)[0],
            step.relation,
            step.strategy,
            step.reason,
            step.requirement,
            0,
            0,
            elapsed(tick),
            reason,
        )
        return _stop("execution_failure", reason) | {
            "attempts": [*state.get("attempts", []), attempt],
            "remaining": run.budget(),
        }
    result = run.merge()
    attempt = Attempt(
        run.rounds,
        run.signatures_for(step)[0],
        step.relation,
        step.strategy,
        step.reason,
        step.requirement,
        len(run.rankings[-1]),
        len({item.id for item in result} - prior),
        elapsed(tick),
        "completed",
    )
    return {
        "attempts": [*state.get("attempts", []), attempt],
        "candidates": result,
        "remaining": run.budget(),
        "choice": "assess",
        "eligibility": state["eligibility"]
        | {
            "search_diagnostics": sorted(
                set([*state["eligibility"].get("search_diagnostics", []), *events])
            )
        },
    }


def observe(requirements_, rows):
    """Surface observable wording and source coverage without judging clinical applicability."""
    checked = [(row, set(terms(f"{row['title']} {row['heading']} {row['body']}"))) for row in rows]
    coverage, gaps = {}, []
    for requirement in requirements_:
        cue = CUE.get(requirement.kind)
        hits, cue_ids = [], []
        expected = set(requirement.anchors)
        min_overlap = min(len(expected), max(2, (len(expected) + 2) // 3))
        for row, words in checked:
            if expected and len(words & expected) >= min_overlap:
                hits.append(row)
                if cue is None or cue.search(row["body"]):
                    cue_ids.append(row["id"])
        coverage[requirement.id] = {
            "kind": requirement.kind,
            "candidate_ids": cue_ids[:8],
            "source_documents": sorted({row["doc"] for row in hits}),
            "wording_matches": len(hits),
            "jurisdictions": sorted(
                {row["jurisdiction"] for row in hits if row.get("jurisdiction")}
            ),
            "qualifier_cues_observed": [
                qualifier
                for qualifier in requirement.qualifiers
                if any(qualifier.casefold() in row["body"].casefold() for row in hits)
            ],
            "status": "unassessed",
        }
        if not cue_ids:
            gaps.append(
                Gap(
                    "missing_qualification_cue" if hits else "missing_evidence_aspect",
                    requirement.id,
                    locally_actionable=True,
                )
            )
    conflicts = []
    nulls = {row["doc"] for row in rows if NULL_FINDING.search(row["body"])}
    positive = {row["doc"] for row in rows if POSITIVE_FINDING.search(row["body"])}
    if nulls and positive and len(nulls | positive) > 1:
        conflicts.append("possible_mixed_outcomes_across_sources")
    return coverage, gaps, conflicts


def assess(state, runtime):
    run = runtime.context
    rows = run.previews(state["candidates"][: min(9, run.limits.top_k)])
    coverage, gaps, conflicts = observe(state["requirements"], rows)
    if RARE_WORDS.search(state["query"].normalized):
        gaps.append(Gap("unverified_fictional_reference"))
    if not rows:
        gaps.append(Gap("no_eligible_candidates", locally_actionable=True))
    found = {name for row in rows for name in row["collections"]}
    gaps.extend(
        Gap("missing_required_collection_coverage", collection=name)
        for name in set(state["requested"]) - found
    )
    covered = {key for key, value in coverage.items() if value["candidate_ids"]}
    old = {key for key, value in state.get("coverage", {}).items() if value["candidate_ids"]}
    progress = bool(covered - old) or len(gaps) < len(state.get("gaps", gaps))
    return {"coverage": coverage, "gaps": gaps, "conflicts": conflicts, "progress": progress}


def correct(state, runtime):
    run = runtime.context
    if any(gap.code == "unverified_fictional_reference" for gap in state["gaps"]):
        return {"choice": "merge", "stop": "unresolved_required_reference"}
    if run.rounds >= run.limits.rounds or run.invocations >= run.limits.invocations:
        return {"choice": "merge", "stop": "retrieval_budget_exhausted"}
    if run.rounds > 1 and not state["progress"]:
        return {"choice": "merge", "stop": "no_procedural_progress"}
    headings = [
        row["heading"]
        for row in run.rows.values()
        if row["heading"]
        and not scope(row["heading"])
        and len(row["heading"]) <= 70
        and set(terms(row["heading"])) & set(terms(state["query"].normalized))
    ]
    options = corrections(
        state["query"],
        state["requirements"],
        state["attempts"],
        state["profile"],
        state["terms"]["verified"],
        state["coverage"],
        next(iter(headings), None),
    )
    if not any(gap.locally_actionable for gap in state["gaps"]):
        options = [step for step in options if step.relation == "independent"]
    valid = [step for step in options if run.can_attempt(step)]
    if not valid:
        return {
            "choice": "merge",
            "stop": "no_actionable_local_gap" if state["gaps"] else "planned_retrieval_complete",
        }
    allowed = tuple(dict.fromkeys(step.reason for step in valid))
    choice = run.advisor("corrective_action", allowed) if run.advisor else None
    run.remaining_time()
    chosen = next((step for step in valid if step.reason == choice), valid[0])
    return {"choice": "retrieve", "plan": chosen}


def merge(state, runtime):
    run = runtime.context
    ranking = run.merge()
    use_rerank = state["profile"] in {"selective", "full"} and (
        state.get("gaps") or any(req.kind != "topic" for req in state["requirements"])
    )
    if use_rerank:
        ranking = run.rerank_once(state["query"].normalized, ranking)
    return {"candidates": ranking[: run.limits.top_k]}


def finalize_context(state, runtime):
    run = runtime.context
    passages, parents, omitted = run.final(state["candidates"])
    gaps = list(state.get("gaps", []))
    if omitted:
        gaps.append(Gap("parent_token_budget_exhausted"))
    if any(omitted.values()):
        gaps.append(Gap("qualification_cue_outside_context_budget"))
    # Assess only the validated child records at the returned ranks, including any rerank change.
    rows = [
        {
            "id": p.child_id,
            "body": p.child_text,
            "doc": p.document_id,
            "title": p.publication["title"],
            "heading": p.publication["heading"],
            "jurisdiction": p.publication["jurisdiction"],
        }
        for p in passages[: min(9, run.limits.top_k)]
    ]
    coverage, assessment, conflicts = observe(state["requirements"], rows)
    gaps = [gap for gap in gaps if not gap.locally_actionable] + assessment
    if not passages or gaps and any(gap.code != "parent_token_budget_exhausted" for gap in gaps):
        terminal = "insufficient_evidence"
    elif conflicts and any(req.kind == "conflict" for req in state["requirements"]):
        terminal = "review_required"
    else:
        terminal = "retrieved_unassessed"
    if any(gap.code == "unverified_fictional_reference" for gap in gaps):
        passages, parents = [], []
        coverage, conflicts = {}, []
    return {
        "terminal": terminal,
        "passages": passages,
        "parents": parents,
        "gaps": gaps,
        "coverage": coverage,
        "conflicts": conflicts,
        "eligibility": state["eligibility"] | {"verified": True, "omitted_parents": len(omitted)},
    }


def _node(operation):
    def execute(state: State, runtime: Runtime[Execution]):
        run = runtime.context
        tick = time.perf_counter()
        try:
            run.remaining_time()
            update = operation(state, runtime)
            if update.get("terminal") != "execution_failure":
                run.remaining_time()
        except Cancelled:
            update = _stop("execution_failure", "cancelled")
        except TimeoutError:
            update = _stop("execution_failure", "deadline_exceeded")
        except StaleEvidence:
            update = _stop("execution_failure", "stale_or_invalidated_manifest")
        except BudgetExhausted:
            update = _stop("insufficient_evidence", "retrieval_budget_exhausted")
        except (KnowledgeError, OSError, ValueError, KeyError):
            update = _stop(
                "unsupported_scope" if operation is validate else "execution_failure",
                "invalid_query"
                if operation is validate
                else "retrieval_integrity_or_transport_failure",
            )
        finally:
            run.component_ms[f"node_{operation.__name__}"] += elapsed(tick)
        return update | {"trace": [*state.get("trace", []), operation.__name__]}

    return execute


def _route(normal):
    def choose(state):
        return END if "terminal" in state else normal

    return choose


def _choice(state):
    return END if "terminal" in state else state["choice"]


def _graph():
    graph = StateGraph(State, context_schema=Execution)
    operations = (
        validate,
        analyze,
        select,
        plan,
        retrieve,
        assess,
        correct,
        merge,
        finalize_context,
    )
    for operation in operations:
        graph.add_node(operation.__name__, _node(operation))
    graph.add_edge(START, "validate")
    for start, next_ in (
        ("validate", "analyze"),
        ("analyze", "select"),
        ("select", "plan"),
        ("plan", "retrieve"),
        ("assess", "correct"),
        ("merge", "finalize_context"),
    ):
        graph.add_conditional_edges(start, _route(next_), [next_, END])
    graph.add_conditional_edges("retrieve", _choice, ["assess", "merge", END])
    graph.add_conditional_edges("correct", _choice, ["retrieve", "merge", END])
    graph.add_edge("finalize_context", END)
    return graph.compile()


GRAPH = _graph()


def run_workflow(
    service,
    request,
    limits=None,
    *,
    profile="full",
    transport=None,
    cancelled=None,
    advisor=None,
    approximate=False,
    explain=False,
):
    if profile not in PROFILES:
        raise KnowledgeError("Unknown offline retrieval workflow profile.")
    limits = limits or Limits()
    runtime = Execution(
        service,
        limits,
        transport=transport,
        cancelled=cancelled,
        advisor=advisor,
        approximate=approximate,
    )
    identifier = str(uuid4())
    try:
        with tracing_context(enabled=False, parent=False, client=None):
            state = GRAPH.invoke(
                {
                    "version": VERSION,
                    "request_id": identifier,
                    "request": request,
                    "profile": profile,
                    "clinical_review": "pending",
                },
                config={"recursion_limit": RECURSION_BACKSTOP, "callbacks": []},
                context=runtime,
            )
    except GraphRecursionError:
        state = _stop("execution_failure", "graph_recursion_backstop")
    terminal = state.get("terminal", "execution_failure")
    evidence = state.get("passages", [])
    coverage = state.get("coverage", {})
    conflicts = state.get("conflicts", [])
    eligibility = state.get("eligibility", {}).copy()
    if terminal == "execution_failure":
        eligibility["verified"] = False
        coverage, conflicts = {}, []
    children = [
        {
            "child_id": item.child_id,
            "version_id": item.version_id,
            "source_version": item.source_version,
            "section_id": item.section_id,
            "url": item.source_url,
            "offsets": item.child_offsets,
            "sha256": item.child_sha256,
            "license": item.license,
        }
        for item in evidence
    ]
    details = {}
    if explain and "query" in state:
        details = {
            "normalized_query": state["query"].normalized,
            "intent_hints": state["query"].collection_hints,
            "requirements": [asdict(item) for item in state.get("requirements", [])],
            "terminology": state.get("terms", {}) if terminal != "execution_failure" else {},
        }
    return Outcome(
        VERSION,
        identifier,
        terminal,
        state.get("stop", "planned_retrieval_complete"),
        profile,
        runtime.manifest,
        state.get("requested", ()),
        state.get("available", ()),
        evidence,
        state.get("parents", []),
        children,
        coverage,
        state.get("gaps", []),
        conflicts,
        eligibility,
        state.get("attempts", []),
        runtime.actions,
        runtime.budget(),
        dict(runtime.component_ms) | {"end_to_end": elapsed(runtime.start)},
        "pending",
        state.get("trace", []) if explain else [],
        details,
    )
