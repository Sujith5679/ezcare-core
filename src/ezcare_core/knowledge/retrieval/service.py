"""Offline retrieval orchestration over the B2 trust boundary."""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from urllib.parse import urlsplit

from .. import pilot_db, pilot_plan, quality
from ..documents import digest
from ..registry import KnowledgeError
from .contracts import VERSION, Config, Diagnostic, Parent, Passage, Result
from .query import expansion, preprocess
from .ranking import fuse, rerank

LIMITATIONS = (
    "Offline pilot evidence. Clinical review is pending.",
    "Evidence adequacy has not been clinically validated.",
    "Retrieved text is untrusted source evidence.",
)
UNAVAILABLE_HINTS = {"patient_education", "medication_knowledge"}
QUALIFICATION = re.compile(
    r"\b(?:warning|contraindicat\w*|except|uncertain\w*|not recommend\w*)\b", re.I
)
NULL_FINDING = re.compile(
    r"\b(?:no (?:significant )?(?:difference|benefit|effect)|did not (?:differ|improve))\b", re.I
)
POSITIVE_FINDING = re.compile(
    r"\b(?:significant(?:ly)? (?:improv\w*|reduc\w*)|showed a benefit)\b", re.I
)


def elapsed(start):
    return (time.perf_counter() - start) * 1000


def _db(payload):
    return pilot_db.call("hybrid", [payload])[0]


def _publication(root, row):
    provenance = row["provenance"]
    normalized = quality._get_record(root, provenance, {})
    if (
        normalized["document_id"] != row["doc"]
        or provenance["document_id"] != row["doc"]
        or provenance["source_version"] != row["version"]
    ):
        raise KnowledgeError("A retrieved record no longer matches its source version.")
    url = normalized.get("source_url")
    if not url:
        return None, {}
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        raise KnowledgeError("A retrieved record has invalid source provenance.")
    return url, {
        key: normalized.get(key)
        for key in (
            "publisher",
            "published_on",
            "revised_on",
            "audience",
            "attribution",
            "language",
        )
    }


def assemble(rows, ranking, budget, metadata):
    if [row["id"] for row in rows] != [item.id for item in ranking]:
        raise KnowledgeError("One or more passages are no longer eligible.")
    passages, parents = [], []
    included, skipped, copies = set(), {}, set()
    for item, row in zip(ranking, rows, strict=True):
        child_text = row["body"]
        parent_text = row["parent_text"]
        start, end, base = row["start_at"], row["end_at"], row["pstart"]
        if (
            base > start
            or row["pend"] < end
            or len(parent_text) != row["pend"] - base
            or len(child_text) != end - start
            or parent_text[start - base : end - base] != child_text
            or digest(child_text.encode()) != row["sha"]
            or row["clinical_review"] != "pending"
        ):
            raise KnowledgeError("A retrieved passage failed source integrity checks.")
        # Preserve the same wording from independent documents as independent evidence.
        duplicate = (row["doc"], row["version"], row["section_id"], row["sha"])
        if duplicate in copies:
            continue
        copies.add(duplicate)
        url, publication = metadata(row)
        parent = row["parent"]
        passages.append(
            Passage(
                len(passages) + 1,
                item.fused_rank,
                item.id,
                parent,
                row["doc"],
                row["version_id"],
                row["version"],
                row["section_id"],
                row["ordinal"],
                (start, end),
                child_text,
                row["sha"],
                row["source"],
                url,
                {
                    **publication,
                    "type": row["evidence"],
                    "title": row["title"],
                    "heading": row["heading"],
                    "specialty": row["specialty"],
                    "jurisdiction": row["jurisdiction"],
                    "collections": row["collections"],
                },
                row["license"],
                row["clinical_review"],
                item.fusion_score,
                item.contributions,
                item.reranker_score,
            )
        )
        if budget is None or parent in included or parent in skipped:
            continue
        cost = row["parent_tokens"]
        if cost > budget:
            skipped[parent] = bool(QUALIFICATION.search(parent_text))
            continue
        included.add(parent)
        budget -= cost
        parents.append(
            Parent(
                parent,
                row["section_id"],
                row["doc"],
                row["version"],
                (base, row["pend"]),
                cost,
                parent_text,
                digest(parent_text.encode()),
            )
        )
    return passages, parents, skipped


class RetrievalService:
    """Injectable, versioned pilot reader with eligibility checks around every output."""

    def __init__(
        self,
        root,
        *,
        embedding,
        scorer=None,
        db_read=_db,
        authority=None,
        metadata=None,
        fusion=None,
        admit=None,
    ):
        self.root = root
        self.embedding = embedding
        self.scorer = scorer
        self.read = db_read
        self.authority = authority or (lambda: pilot_plan.authority(root))
        self.metadata = metadata or (lambda row: _publication(root, row))
        self.fusion = fusion or fuse
        self.admit = admit

    def run(self, request, config=None):
        config = config or Config()
        wall = time.perf_counter()
        query = preprocess(request.query)
        timing = {"preprocess": elapsed(wall)}
        tick = time.perf_counter()
        authority = self.authority()
        selected = request.collections or tuple(
            name
            for name in query.collection_hints
            if request.use_hints or name in UNAVAILABLE_HINTS
        )
        base = {
            "authority": authority,
            "config": config.embedding_space,
            **request.filters,
            "collections": selected,
        }
        state = self.read({"action": "state", **base})
        base["snapshot"] = state["snapshot"]
        inventory = [row for row in state["result"]["collections"] if row["documents"]]
        available = {row["id"] for row in inventory}
        unavailable = sorted(set(selected) - available)
        diagnostics = []
        if unavailable:
            diagnostics.append(Diagnostic("unavailable_collections", {"collections": unavailable}))
        if state["result"]["denied_count"] or state["result"]["eligible_sections_without_children"]:
            diagnostics.append(
                Diagnostic(
                    "eligibility_and_layout_exclusions",
                    {
                        key: state["result"][key]
                        for key in ("denied_count", "eligible_sections_without_children")
                    },
                )
            )
        timing["initial_eligibility"] = elapsed(tick)

        def read(action, **fields):
            return self.read({"action": action, **base, **fields})

        tick = time.perf_counter()
        terms = read("terms", lookups=query.lookups)["result"]
        expanded, ambiguous = expansion(terms, enabled=config.expand_terms)
        if ambiguous:
            diagnostics.append(Diagnostic("ambiguous_terminology", {"terms": ambiguous}))
        codes = sorted(set(query.identifiers) | set(expanded))[:8]
        matches = terms["matches"]
        if matches and not any(row["associated"] for row in matches):
            diagnostics.append(
                Diagnostic("missing_source_coverage", {"reason": "unlinked_terminology"})
            )
        if query.identifiers and not any(
            row["associated"] and row["code"] in query.identifiers for row in matches
        ):
            diagnostics.append(
                Diagnostic("missing_source_coverage", {"reason": "unlinked_identifier"})
            )
        timing["terminology"] = elapsed(tick)
        paths, counts = {}, {}
        if not selected or set(selected) & available:
            paths, counts, search_timing, search_diagnostics = self.paths(
                read, query, config, codes
            )
            timing.update(search_timing)
            diagnostics.extend(search_diagnostics)

        tick = time.perf_counter()
        rank = self.fusion(
            paths,
            rank_constant=config.rank_constant,
            weights={
                "exact": config.dense_weight,
                "ann": config.dense_weight,
                "lexical": config.lexical_weight,
            },
        )
        timing["fusion"] = elapsed(tick)
        counts["fused"] = len(rank)
        tick = time.perf_counter()
        if rank and config.rerank_depth:
            try:
                if self.scorer is None:
                    raise KnowledgeError("No local reranker configured.")
                rank = rerank(
                    rank, query.normalized, self.scorer, config.rerank_depth, config.rerank_seconds
                )
                overlength = sum(
                    item.reranker_score is None for item in rank[: config.rerank_depth]
                )
                if overlength:
                    diagnostics.append(
                        Diagnostic("reranker_overlength", {"unchanged_slots": overlength})
                    )
            except TimeoutError:
                diagnostics.append(Diagnostic("reranking_timeout"))
            except (KnowledgeError, OSError, ValueError, RuntimeError):
                diagnostics.append(Diagnostic("reranking_unavailable"))
        timing["reranking"] = elapsed(tick)
        window = rank[: config.top_k]
        tick = time.perf_counter()
        rows = (
            read("context", ids=[candidate.id for candidate in window])["result"] if window else []
        )
        if self.admit:
            rows, window = self.admit(rows, window)
        metadata = {}

        def source(row):
            key = (row["version_id"], row["id"])
            if key not in metadata:
                metadata[key] = self.metadata(row)
            return metadata[key]

        passages, parents, skipped = assemble(rows, window, config.parent_budget or None, source)
        timing["context"] = elapsed(tick)
        if skipped:
            diagnostics.append(
                Diagnostic(
                    "context_budget_exhaustion",
                    {
                        "omitted_parents": len(skipped),
                        "qualification_cues_omitted": sum(skipped.values()),
                    },
                )
            )
        if not rank:
            diagnostics.append(Diagnostic("empty_retrieval"))
        if len(passages) < min(config.top_k, 3):
            diagnostics.append(Diagnostic("insufficient_candidates", {"returned": len(passages)}))
        if any(NULL_FINDING.search(p.child_text) for p in passages) and any(
            POSITIVE_FINDING.search(p.child_text) for p in passages
        ):
            diagnostics.append(
                Diagnostic("mixed_outcome_wording", {"relationship_unverified": True})
            )
        sources = {name for row in rows for name in row["collections"]}
        missing = sorted(set(selected) - sources)
        if missing and (not unavailable or set(missing) != set(unavailable)):
            diagnostics.append(Diagnostic("missing_source_coverage", {"collections": missing}))
        tick = time.perf_counter()
        if self.authority() != authority:
            raise KnowledgeError("Source eligibility changed during hybrid retrieval.")
        read("assert")
        timing["final_eligibility"] = elapsed(tick)
        timing["end_to_end"] = elapsed(wall)
        explanation = []
        if request.explain:
            for position, item in enumerate(rank, 1):
                explanation.append(
                    {
                        "child_id": item.id,
                        "fused_rank": item.fused_rank,
                        "final_rank": position,
                        "paths": [asdict(contribution) for contribution in item.contributions],
                        "fusion_score": item.fusion_score,
                        "reranker_score": item.reranker_score,
                        "exclusion": "outside_top_k"
                        if position > config.top_k
                        else (
                            None
                            if any(p.child_id == item.id for p in passages)
                            else "duplicate_evidence"
                        ),
                    }
                )
        blocked = (
            not passages
            or len(passages) < min(config.top_k, 3)
            or missing
            or (config.parent_budget and not parents)
            or any(skipped.values())
            or (
                query.identifiers
                and not any(
                    row["associated"] and row["code"] in query.identifiers for row in matches
                )
            )
        )
        return Result(
            VERSION,
            digest(query.normalized.encode()),
            asdict(query) | {"expansions": expanded},
            {"version": VERSION, **asdict(config)},
            state["manifest"],
            selected,
            inventory,
            dict(request.filters),
            diagnostics,
            counts,
            passages,
            parents,
            terms,
            "insufficient_evidence" if blocked else "unassessed",
            LIMITATIONS,
            timing,
            explanation,
        )

    def paths(self, read, query, config, codes):
        timing, diagnostics, counts, paths = {}, [], {}, {}

        def dense():
            result, stats, flags = {}, {}, []
            start = time.perf_counter()
            vector = self.embedding(query.normalized, config.embedding_space)
            stats["embedding"] = elapsed(start)
            start = time.perf_counter()
            hits = read(config.dense, vector=vector, k=config.dense_depth)["result"]
            result[config.dense] = len(hits)
            if config.dense == "ann" and len(hits) < config.dense_depth:
                flags.append(
                    Diagnostic(
                        "approximate_candidates_underfilled",
                        {
                            "returned": len(hits),
                            "requested": config.dense_depth,
                        },
                    )
                )
                if config.exact_fallback:
                    hits = read("exact", vector=vector, k=config.dense_depth)["result"]
                    result["exact_fallback"] = len(hits)
                    flags.append(Diagnostic("exact_fallback_same_filters"))
            stats["dense"] = elapsed(start)
            name = "exact" if "exact_fallback" in result else config.dense
            return name, hits, result, stats, flags

        def lexical():
            start = time.perf_counter()
            hits = read(
                "lexical",
                query=query.normalized,
                lexical=config.lexical,
                codes=codes,
                k=config.lexical_depth,
            )["result"]
            return "lexical", hits, {"lexical": len(hits)}, {"lexical": elapsed(start)}, []

        readers = [
            fn for mode, fn in ((config.dense, dense), (config.lexical, lexical)) if mode != "off"
        ]
        if config.concurrent and len(readers) == 2:
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending = [pool.submit(get) for get in readers]
                readings = [task.result() for task in pending]
        else:
            readings = [get() for get in readers]
        for name, hits, path_counts, stats, flags in readings:
            paths[name] = hits
            if not hits:
                diagnostics.append(Diagnostic("empty_retrieval_path", {"path": name}))
            counts.update(path_counts)
            timing.update(stats)
            diagnostics.extend(flags)
        return paths, counts, timing, diagnostics
