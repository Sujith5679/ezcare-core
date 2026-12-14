"""Small controlled E4 profiles using C ranking and D query planning."""

import math

from ..agentic.planning import lexical_form, requirements
from ..registry import KnowledgeError
from ..retrieval.contracts import Candidate, Config, Contribution
from ..retrieval.query import preprocess
from ..retrieval.ranking import fuse, rerank

BASELINES = ("structured", "dense_exact", "lexical", "weighted_hybrid", "rrf")
ABLATIONS = ("minilm", "multi_query", "corrective", "decomposition")


def weighted_hybrid(paths, *, rank_constant=60, weights=None):
    """Per-query min/max score fusion; absent-path candidates receive zero.

    Constant positive path scores receive 1, constant zero scores receive 0.
    This policy is frozen before execution and never learned from frozen labels.
    """
    weights = weights or {"exact": 0.75, "lexical": 0.25}
    candidates = {}
    for path, rows in paths.items():
        unique = {row["id"]: row for row in reversed(rows)}
        if not unique:
            continue
        scores = [float(row["score"]) for row in unique.values()]
        if any(not math.isfinite(score) for score in scores):
            raise KnowledgeError("Nonfinite candidate scores cannot be fused.")
        lo, hi = min(scores), max(scores)
        for rank, row in enumerate(rows, 1):
            if row["id"] not in unique:
                continue
            unique.pop(row["id"])
            normalized = (float(row["score"]) - lo) / (hi - lo) if hi > lo else float(hi > 0)
            item = candidates.setdefault(row["id"], Candidate(row["id"], row["body"]))
            value = weights.get(path, 1) * normalized
            item.fusion_score += value
            item.contributions.append(Contribution(path, rank, float(row["score"]), value))
    ranked = sorted(candidates.values(), key=lambda item: (-item.fusion_score, item.id))
    for i, item in enumerate(ranked, 1):
        item.fused_rank = i
    return ranked


def configuration(method, embedding_space):
    if method not in BASELINES + ABLATIONS:
        raise KnowledgeError("Unknown evaluation comparison.")
    return Config(
        embedding_space=embedding_space,
        dense="off" if method == "lexical" else "exact",
        lexical="weighted"
        if method in {"lexical", "rrf", "weighted_hybrid", *ABLATIONS}
        else "off",
        dense_depth=20,
        lexical_depth=20,
        top_k=20,
        parent_budget=32000,
        dense_weight=0.75 if method == "weighted_hybrid" else 1,
        lexical_weight=0.25 if method == "weighted_hybrid" else 1,
        rerank_depth=20 if method == "minilm" else 0,
        expand_terms=False,
        concurrent=False,
    )


def planned_queries(query, method):
    """D's deterministic wording operations; no generated medical facts or model calls."""
    if method == "decomposition":
        return list(
            dict.fromkeys(
                [query] + [r.wording for r in requirements(preprocess(query), decompose=True)]
            )
        )[:3]
    if method in {"multi_query", "corrective"}:
        return list(dict.fromkeys([query, lexical_form(query, "focused")]))[:2]
    return [query]


def compare_fixture(method, query, read, *, encode, scope, scorer=None, correction_needed=False):
    """Exercise the comparison orchestration with synthetic evidence only.

    The reader MUST apply the same immutable scope before ranking. This function
    additionally rejects any out-of-scope row, even outside the returned top 20.
    Production medical reads remain behind EvaluationAccess and separate approval.
    """
    if not scope or any(not doc.startswith("synthetic:") for doc in scope):
        raise KnowledgeError("Fixture comparisons accept synthetic source identities only.")
    config = configuration(method, "synthetic:e4")
    queries = planned_queries(query, method)
    if method == "corrective" and not correction_needed:
        queries = queries[:1]
    paths = {}
    calls = []
    for index, wording in enumerate(queries):
        modes = (
            ("structured",)
            if method == "structured"
            else tuple(
                path
                for path, enabled in (
                    ("exact", config.dense != "off"),
                    ("lexical", config.lexical != "off"),
                )
                if enabled
            )
        )
        for path in modes:
            vector = encode(wording, "query") if path == "exact" else None
            rows = read(path, wording, vector, tuple(sorted(scope)), 20)
            if len(rows) > 20 or any(row["doc"] not in scope for row in rows):
                raise KnowledgeError("Candidate scope or depth differs before ranking.")
            paths[f"{path}:{index}"] = rows
            calls.append((path, wording))
    if method == "weighted_hybrid":
        weights = {name: (0.75 if name.startswith("exact") else 0.25) for name in paths}
        ranking = weighted_hybrid(paths, weights=weights)
    else:
        ranking = fuse(paths)
    if method == "minilm" and scorer is not None:
        ranking = rerank(ranking, query, scorer, 20, 20)
    return {
        "ids": [item.id for item in ranking[:20]],
        "calls": calls,
        "candidate_scope": sorted(scope),
        "clinical_validity": None,
    }
