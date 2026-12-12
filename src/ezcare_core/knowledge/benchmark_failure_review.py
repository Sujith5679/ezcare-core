"""Source and rank receipts for independent review of the original holdout."""

from collections import Counter, defaultdict

from . import benchmark as b1
from . import benchmark_completion as completion
from . import benchmark_extended as ext
from .benchmark_targeted import words
from .documents import digest
from .registry import KnowledgeError, safe_path


def _key(row):
    return row["document_id"], row["source_version"], row["section"]


def _ranks(anchor, retrieved):
    matches = {"child": None, "parent": None, "same_section": None}
    for rank, item in enumerate(retrieved, 1):
        if _key(item) != _key(anchor):
            continue
        matches["same_section"] = matches["same_section"] or rank
        for name, prefix in (("child", ""), ("parent", "parent_")):
            if item[prefix + "start"] <= anchor["start"] < anchor["end"] <= item[prefix + "end"]:
                matches[name] = matches[name] or rank
    return matches


def _excerpt(parts, row, limit):
    part = parts.get(_key(row))
    if part is None or not 0 <= row["start"] < row["end"] <= len(part.text):
        raise KnowledgeError("A review locator does not point to verified eligible text.")
    value = part.text[row["start"] : row["end"]]
    if "text_sha256" in row and digest(value.encode()) != row["text_sha256"]:
        raise KnowledgeError("A saved ranked span does not match its eligible source.")
    result = {
        **row,
        "source_title": part.title,
        "heading": part.heading,
        "excerpt": value[:limit],
        "excerpt_truncated": len(value) > limit,
        "span_sha256": digest(value.encode()),
    }
    repo, identifier = part.document.split(":", 1)
    if repo == "pubmed_central" and identifier.startswith("pmc") and identifier[3:].isdigit():
        result["source_url"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{identifier.upper()}/"
    elif repo == "ncbi_bookshelf" and identifier.startswith("nbk") and identifier[3:].isdigit():
        result["source_url"] = f"https://www.ncbi.nlm.nih.gov/books/{identifier.upper()}/"
    return result


def review(root, home):
    _, passages, original = completion.sample(root, home)
    report = ext._load_json(safe_path(home, "results", completion.HOLDOUT + ".json"), 64 * 2**20)
    freeze = ext._load_json(safe_path(home, "freeze.json"))
    if report["split"] != "held_out" or report["configuration"] not in freeze["configurations"]:
        raise KnowledgeError("The failure audit requires a previously frozen holdout result.")
    parts = {(p.document, p.version, p.section): p for p in passages}
    by_method = {
        method: {r["id"]: r for r in outcome["rows"]}
        for method, outcome in report["retrieval"].items()
    }
    catalog = defaultdict(Counter)
    queue = []
    for case in (item for item in original if item["split"] == "held_out"):
        options = by_method["hybrid_384"][case["id"]]
        targets = []
        query_words = set(words(case["text"]).split()) - {
            "find",
            "search",
            "the",
            "for",
            "about",
            "a",
            "in",
            "is",
            "to",
            "source",
            "evidence",
            "locate",
            "information",
            "collection",
            "reference",
            "passage",
        }
        for row in case["judgments"]:
            excerpt = _excerpt(parts, row, 460)
            ranks = {
                method: _ranks(row, result[case["id"]]["retrieved"])
                for method, result in by_method.items()
            }
            match = ranks["hybrid_384"]
            catalog[case["category"]]["known_spans"] += 1
            catalog[case["category"]]["fused_top10"] += bool(
                match["child"] and match["child"] <= 10
            )
            catalog[case["category"]]["fused_top50"] += bool(match["child"])
            catalog[case["category"]]["parent_only_top10"] += bool(
                match["parent"]
                and match["parent"] <= 10
                and (not match["child"] or match["child"] > 10)
            )
            excerpt["ranks"] = ranks
            excerpt["query_overlap"] = sorted(query_words & set(words(excerpt["excerpt"]).split()))
            excerpt["review_rationale"] = (
                f"Source alignment selected the {row['aspect']} feature. Check its scope and whether the span directly supports the question."
            )
            targets.append(excerpt)
        positives = [_key(row) for row in case["judgments"]]
        top = [row for row in options["retrieved"][:10] if _key(row) not in positives][:3]
        queue.append(
            {
                "id": case["id"],
                "question": case["text"],
                "category": case["category"],
                "language": case["language"],
                "translation_group": case.get("translation_group"),
                "availability": report["availability"]["rows"][case["id"]],
                "outcome": options["failure_at_10"],
                "review_state": "pending_independent_adjudication",
                "labels": targets,
                "unjudged_high_rank": [_excerpt(parts, r, 280) for r in top],
                "hard_negatives": [
                    {
                        **_excerpt(parts, row, 280),
                        "ranks": {
                            method: _ranks(row, result[case["id"]]["retrieved"])
                            for method, result in by_method.items()
                        },
                    }
                    for row in case["hard_negatives"]
                ],
            }
        )
    independent = completion.source_suite(root, passages, original)
    b1._write_json(
        home,
        ("review", "b11-completion-queue.json"),
        {
            "original_frozen_run": completion.HOLDOUT,
            "human_reviewed": 0,
            "review_checks": [
                "direct_support",
                "population",
                "negation",
                "contradiction",
                "competing_evidence",
                "label_completeness",
                "translation",
            ],
            "categories": dict(catalog),
            "original": queue,
            "new_source_first": independent,
        },
    )
    return {
        "original_questions": len(queue),
        "new_questions": len(independent),
        "human_reviewed": 0,
        "categories": dict(catalog),
    }
