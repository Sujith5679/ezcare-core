"""Reciprocal rank fusion and optional reranking of a bounded prefix."""

import math
from collections.abc import Callable, Sequence

from .contracts import Candidate, Contribution


def fuse(paths, *, rank_constant=60, weights=None):
    weights = weights or {}
    candidates = {}
    for path, rows in paths.items():
        unique = {}
        for row in rows:
            unique.setdefault(row["id"], row)
        for rank, row in enumerate(unique.values(), 1):
            item = candidates.setdefault(row["id"], Candidate(row["id"], row["body"]))
            value = weights.get(path, 1.0) / (rank_constant + rank)
            item.contributions.append(Contribution(path, rank, float(row["score"]), value))
            item.fusion_score += value
    ordered = sorted(candidates.values(), key=lambda item: (-item.fusion_score, item.id))
    for rank, candidate in enumerate(ordered, 1):
        candidate.fused_rank = rank
    return ordered


def rerank(
    ranking: list[Candidate],
    query: str,
    score: Callable[[str, Sequence[str], float], Sequence[float | None]],
    depth: int,
    seconds: float,
):
    window = ranking[:depth]
    values = score(query, [candidate.body for candidate in window], seconds)
    if len(values) != len(window) or any(
        value is not None and not math.isfinite(value) for value in values
    ):
        raise ValueError("Invalid reranker scores.")
    for item, value in zip(window, values, strict=True):
        item.reranker_score = value
    remaining = iter(
        sorted(
            (item for item in window if item.reranker_score is not None),
            key=lambda item: (-item.reranker_score, item.fused_rank),
        )
    )
    # An overlength pair retains its original fused slot.
    return [item if item.reranker_score is None else next(remaining) for item in window] + ranking[
        depth:
    ]
