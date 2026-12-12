"""Request-scoped access to C's read paths and final evidence assembly."""

import time
from collections import defaultdict
from dataclasses import replace

from .. import pilot_db, pilot_plan
from ..documents import digest
from ..registry import KnowledgeError
from ..retrieval.contracts import Config, Contribution
from ..retrieval.query import preprocess
from ..retrieval.ranking import fuse, rerank
from ..retrieval.service import assemble, elapsed
from .planning import lexical_form


class BudgetExhausted(Exception):
    pass


class Cancelled(Exception):
    pass


class StaleEvidence(KnowledgeError):
    pass


def _transport(payloads, timeout):
    return pilot_db.call("hybrid", payloads, timeout=timeout)


class Execution:
    """Own one transient snapshot and charge every retrieval to a common budget."""

    def __init__(
        self, service, limits, *, transport=None, cancelled=None, advisor=None, approximate=False
    ):
        self.service = service
        self.limits = limits
        self.transport = transport or _transport
        self.cancelled = cancelled or (lambda: False)
        self.advisor = advisor
        self.approximate = approximate
        self.start = time.perf_counter()
        self.deadline = self.start + limits.seconds
        self.invocations = 0
        self.rounds = 0
        self.reranks = 0
        self.reranked_candidates = 0
        self.formulations = set()
        self.signatures = set()
        self.base = {}
        self.manifest = None
        self.inventory = ()
        self.metadata = {}
        self.rows = {}
        self.rankings = []
        self.actions = []
        self.component_ms = defaultdict(float)

    def remaining_time(self):
        if self.cancelled():
            raise Cancelled
        remaining = self.deadline - time.perf_counter()
        if remaining <= 0:
            raise TimeoutError
        return remaining

    def budget(self):
        return {
            "rounds": self.rounds,
            "formulations": len(self.formulations),
            "invocations": self.invocations,
            "rerank_passes": self.reranks,
            "reranked_candidates": self.reranked_candidates,
            "rounds_left": self.limits.rounds - self.rounds,
            "formulations_left": self.limits.formulations - len(self.formulations),
            "invocations_left": self.limits.invocations - self.invocations,
            "deadline_seconds": self.limits.seconds,
            "context_token_limit": self.limits.context_tokens,
            "deadline_overrun_ms": max(0.0, (time.perf_counter() - self.deadline) * 1000),
        }

    def open(self, collections, filters):
        tick = time.perf_counter()
        self.remaining_time()
        authority = self.service.authority()
        self.base = {
            "authority": authority,
            "config": pilot_plan.MODEL,
            **filters,
            "collections": collections,
        }
        state = self.batch((("state", {}),))[0]
        self.manifest = state["manifest"]
        self.base["snapshot"] = state["snapshot"]
        self.inventory = tuple(
            row["id"] for row in state["result"]["collections"] if row["documents"]
        )
        self.component_ms["initial_eligibility"] += elapsed(tick)
        return {
            key: state["result"][key]
            for key in ("denied_count", "eligible_sections_without_children")
        }

    def batch(self, operations):
        remaining = self.remaining_time()
        charged = sum(action in {"terms", "ann", "exact", "lexical"} for action, _ in operations)
        if self.invocations + charged > self.limits.invocations:
            raise BudgetExhausted
        self.invocations += charged
        payloads = [self.base | {"action": action} | fields for action, fields in operations]
        try:
            result = self.transport(payloads, remaining)
        except KnowledgeError as error:
            detail = str(error).lower()
            if (
                "p0001" in detail
                or "stale" in detail
                or "snapshot" in detail
                or "manifest" in detail
            ):
                raise StaleEvidence("The current pilot authority rejected the retrieval.") from None
            raise
        self.remaining_time()
        if len(result) != len(payloads):
            raise KnowledgeError("A bounded pilot response was incomplete.")
        if self.manifest and any(
            row["manifest"] != self.manifest or row["snapshot"] != self.base["snapshot"]
            for row in result
        ):
            raise StaleEvidence("The pilot snapshot changed during graph execution.")
        return result

    def read(self, action, **fields):
        return self.batch(((action, fields),))[0]

    def signatures_for(self, step):
        query = preprocess(step.text)
        form = digest(query.normalized.casefold().encode())
        text = (
            lexical_form(query.normalized, step.strategy)
            if step.strategy != "exact"
            else query.normalized
        )
        key = (step.strategy, text.casefold(), step.deeper)
        return form, key

    def can_attempt(self, step):
        form, key = self.signatures_for(step)
        return key not in self.signatures and (
            form in self.formulations or len(self.formulations) < self.limits.formulations
        )

    def search(self, step, codes):
        if self.rounds >= self.limits.rounds or not self.can_attempt(step):
            raise BudgetExhausted
        form, key = self.signatures_for(step)
        self.formulations.add(form)
        self.signatures.add(key)
        self.rounds += 1
        self.actions.append(step.reason)
        required_reads = 2 if step.strategy == "hybrid" else 1
        if self.invocations + required_reads > self.limits.invocations:
            raise BudgetExhausted
        tick = time.perf_counter()
        depth = min(self.limits.candidates, 100 if step.deeper else 50)
        dense = (
            step.strategy
            if step.strategy in {"exact", "ann"}
            else ("exact" if step.strategy == "hybrid" else "off")
        )
        lexical = {"phrase": "phrase", "focused": "weighted", "hybrid": "weighted"}.get(
            step.strategy, "off"
        )
        config = Config(
            dense=dense,
            lexical=lexical,
            dense_depth=depth,
            lexical_depth=depth,
            lexical_weight=0.25,
            exact_fallback=True,
        )
        query = preprocess(step.text)

        def read(action, **fields):
            if action == "lexical":
                fields["query"] = lexical_form(fields["query"], step.strategy)
            return self.read(action, **fields)

        try:
            paths, counts, timings, diagnostics = self.service.paths(read, query, config, codes)
        finally:
            self.component_ms["retrieval"] += elapsed(tick)
        self.component_ms["query_embedding"] += timings.get("embedding", 0.0)
        if "exact_fallback" in counts:
            self.actions.append("hnsw_exact_fallback_preserved_scope")
        self.rankings.append(fuse(paths, weights={"lexical": 0.25}))
        return [item.code for item in diagnostics]

    def merge(self):
        first_seen = {}
        votes = defaultdict(list)
        rank_totals = defaultdict(float)
        for index, ranking in enumerate(self.rankings, 1):
            for candidate in ranking:
                first_seen.setdefault(candidate.id, candidate)
                contribution = (1.0 if index == 1 else 0.45) / (60 + candidate.fused_rank)
                rank_totals[candidate.id] += contribution
                votes[candidate.id].append(
                    Contribution(
                        f"round_{index}", candidate.fused_rank, candidate.fusion_score, contribution
                    )
                )
        ordered = sorted(
            first_seen,
            key=lambda identity: (
                -rank_totals[identity],
                first_seen[identity].fused_rank,
                identity,
            ),
        )
        return [
            replace(
                first_seen[key],
                fused_rank=i,
                fusion_score=rank_totals[key],
                contributions=[*first_seen[key].contributions, *votes[key]],
            )
            for i, key in enumerate(ordered, 1)
        ]

    def previews(self, candidates):
        tick = time.perf_counter()
        missing = [item.id for item in candidates if item.id not in self.rows]
        if missing:
            rows = self.read("context", ids=missing)["result"]
            if [row["id"] for row in rows] != missing:
                raise StaleEvidence("An assessed evidence span is no longer eligible.")
            self.rows.update({row["id"]: row for row in rows})
        self.component_ms["assessment_context"] += elapsed(tick)
        return [self.rows[item.id] for item in candidates]

    def rerank_once(self, query, ranking):
        if (
            not self.limits.rerank_passes
            or self.reranks
            or not ranking
            or self.service.scorer is None
        ):
            return ranking
        tick = time.perf_counter()
        self.reranks += 1
        depth = min(len(ranking), self.limits.rerank_candidates)
        self.reranked_candidates += depth
        try:
            seconds = min(4.0, self.remaining_time() - 1.5)
            if seconds <= 0:
                raise TimeoutError
            ranking = rerank(ranking, query, self.service.scorer, depth, seconds)
            self.actions.append("optional_rerank")
        except TimeoutError:
            self.actions.append("rerank_timeout_preserved_order")
        except (KnowledgeError, OSError, ValueError, RuntimeError):
            self.actions.append("rerank_unavailable_preserved_order")
        finally:
            self.component_ms["reranking"] += elapsed(tick)
        self.remaining_time()
        return ranking

    def final(self, ranking):
        ids = [item.id for item in ranking]
        tick = time.perf_counter()
        rows = self.read("context", ids=ids)["result"] if ids else []
        if [row["id"] for row in rows] != ids:
            raise StaleEvidence("A final passage was withdrawn or superseded.")

        def metadata(row):
            if row["version_id"] not in self.metadata:
                self.metadata[row["version_id"]] = self.service.metadata(row)
            return self.metadata[row["version_id"]]

        output = assemble(rows, ranking, self.limits.context_tokens or None, metadata)
        self.component_ms["final_context"] += elapsed(tick)
        tick = time.perf_counter()
        self.remaining_time()
        if self.service.authority() != self.base["authority"]:
            raise StaleEvidence("A4 source authority changed during graph execution.")
        if self.read("assert")["result"] is not True:
            raise StaleEvidence("The active evidence snapshot could not be revalidated.")
        self.component_ms["final_eligibility"] += elapsed(tick)
        self.remaining_time()
        return output
