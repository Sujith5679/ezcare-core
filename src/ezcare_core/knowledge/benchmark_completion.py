"""Execute the narrowly scoped B1.1 completion experiments."""

import time
from pathlib import Path
from types import SimpleNamespace

from . import benchmark as b1
from . import benchmark_eval as ev
from . import benchmark_extended as ext
from . import benchmark_extended_eval as xev
from . import benchmark_targeted as target
from .benchmark_dense import exact_rank
from .documents import canonical, digest
from .registry import KnowledgeError, safe_path

FOLDER = ("completion",)
SAMPLE = "3a32dd295274465dc4cdf5f3"
DEVELOPMENT = "1cdd3825c8f0bb1682ed43ad"
HOLDOUT = "901a644351b9d838c45af397"
LAYOUTS = ((384, 800), (384, 1000), (512, 800), (512, 1000))


def options(**changes):
    values = {
        "sample": 200,
        "seed": ext.DEFAULT_SEED,
        "strategy": "parent_child",
        "size": 384,
        "parent": 1000,
        "tokenizer": "m3",
        "model": "bge_small",
        "threads": 4,
        "batch": 16,
        "bucket": True,
        "execution": "reference",
    }
    return SimpleNamespace(**(values | changes))


def independent_cases(source_suite, original, passages, families):
    def family(doc):
        return families.get(doc, doc)

    previous = {
        family(ref["document_id"])
        for case in original
        for ref in case["judgments"] + case["hard_negatives"]
    }
    original_prompts = {target.words(case["text"]) for case in original}
    eligible = {(p.document, p.section): p for p in passages}
    cases, seen = [], set()
    for entry in source_suite["cases"]:
        prompt = target.words(entry["question"])
        if not prompt or prompt in seen or prompt in original_prompts:
            raise KnowledgeError("The independent suite has a duplicate or empty query.")
        seen.add(prompt)
        anchors = []
        for row in entry["anchors"]:
            part = eligible.get((row["document"], row["section"]))
            if (
                part is None
                or family(part.document) in previous
                or not 0 <= row["start"] < row["end"] <= len(part.text)
                or not row["rationale"].strip()
            ):
                raise KnowledgeError(
                    "A new test anchor overlaps prior judgments or leaves eligible evidence."
                )
            start, end = row["start"], row["end"]
            anchors.append(
                {
                    "document_id": part.document,
                    "source_version": part.version,
                    "section": part.section,
                    "start": start,
                    "end": end,
                    "grade": 2,
                    "aspect": row["aspect"],
                    "rationale": row["rationale"],
                    "span_sha256": digest(part.text[start:end].encode()),
                    "provenance": "source_first_authored_without_ranking_access",
                }
            )
        cases.append(
            xev._case(
                entry["id"],
                entry["question"],
                "held_out",
                entry["category"],
                anchors,
                aspects=sorted({r["aspect"] for r in anchors}),
                language=entry["language"],
                translation_group=entry.get("group"),
                label_method="source_first_authored_without_ranking_access",
                sufficiency="known_positive" if anchors else "none_by_construction",
            )
        )
    ev.verify_queries(cases, passages)
    return cases


def sample(root, home, base=None):
    info, passages, original = ext._sample(root, home, base or options())
    if info["sample"] != SAMPLE:
        raise KnowledgeError("Completion requires the established 200-document eligible snapshot.")
    ref = ext._load_json(safe_path(home, "results", DEVELOPMENT + ".json"))
    if ref["configuration"]["evaluation"] != info["evaluation_sha256"]:
        raise KnowledgeError("Completion requires the original development judgment version.")
    return info, passages, original


def source_suite(root, passages, original):
    suite = ext._load_json(safe_path(root, "evaluation", "retrieval", "b11-source-review.json"))
    if suite["sample"] != SAMPLE:
        raise KnowledgeError("The independent test suite does not match the established sample.")
    return independent_cases(suite, original, passages, b1._families(root))


def _layout_results(root, passages, cases):
    small = ext._encoder(root, options())
    results = {}
    for size, parent in LAYOUTS:
        chunks, stats, integrity = ext._layout(root, options(size=size, parent=parent), passages)
        values = [(c.text, c.title) for c in chunks]
        lengths = ext._lengths(small, values, "passage")
        bm25 = ev.BM25(chunks)
        results[f"{size}/{parent}"] = {
            "chunking": stats,
            "integrity": integrity,
            "bge_small_max_input": max(lengths),
            "bge_small_over_limit": sum(n > small.profile["passage_limit"] for n in lengths),
            "candidate_evidence": xev.availability(chunks, cases),
            "raw_float32_bytes": {str(d): len(chunks) * d * 4 for d in (384, 512, 1024)},
            "ranking": ext._report(chunks, cases, lambda text, index=bm25: index.search(text, 100)),
        }
    return results


def _freeze(home, identity, independent):
    path = safe_path(home, *FOLDER, "experiment-freeze.json")
    freeze = {"identity": identity, "new_cases": independent}
    if path.exists():
        if ext._load_json(path) != freeze:
            raise KnowledgeError("The B1.1 completion freeze conflicts with this request.")
    else:
        b1._write_json(home, (*FOLDER, path.name), freeze)


def experiments(root, home, *, split, scope):
    base = options()
    info, passages, original = sample(root, home, base)
    independent = source_suite(root, passages, original)
    short = target.abbreviations(passages)
    aliases, terms = target.orpha_aliases(root)
    identity = {
        "source": info["passage_sha256"],
        "original_questions": info["evaluation_sha256"],
        "new_questions": digest(canonical(independent)),
        "profiles": list(target.PROFILES),
        "layouts": [list(layout) for layout in LAYOUTS],
        "terminology": terms,
        "abbreviations": digest(canonical(short)),
        "implementation": digest(Path(target.__file__).read_bytes() + Path(__file__).read_bytes()),
        "encoder_identity": ext._encoder(root, base).identity,
        "reranker_pin": digest(canonical(ext.artifacts.reranker_pin())),
    }
    _freeze(home, identity, independent)
    cases = (
        independent
        if split == "independent"
        else [c for c in original if c["split"] == "development"]
    )
    if scope == "layouts":
        layouts = _layout_results(root, passages, cases)
        paired = {
            name: ext._interval(r["ranking"], layouts["384/1000"]["ranking"])
            for name, r in layouts.items()
            if name != "384/1000"
        }
        b1._write_json(
            home,
            (*FOLDER, f"layouts-{split}.json"),
            {
                "identity": identity,
                "split": split,
                "layouts": layouts,
                "paired_vs_384_1000": paired,
            },
        )
        return {"split": split, "layouts": len(layouts), "questions": len(cases)}
    chunks, stats, integrity = ext._layout(root, base, passages)
    suite = target.LexicalTrials(chunks, passages, short, aliases)
    encoder = ext._encoder(root, base)
    phrases = [(q["text"], "") for q in cases]
    deadline = time.monotonic() + 20 * 60
    try:
        matrix, passage_vectors = ext._vectors(
            home,
            encoder,
            [(c.text, c.title) for c in chunks],
            "passage",
            base,
            deadline,
        )
        queries, query_vectors = ext._vectors(home, encoder, phrases, "query", base, deadline)
    finally:
        encoder.release()
    qindex = {text: i for i, (text, _) in enumerate(phrases)}
    report = {}
    reranker = None
    rerank_resources = {}
    for profile in target.PROFILES:
        if profile.startswith("rerank"):
            if reranker is None:
                reranker, counts = ext._reranker(root, base.threads)
            depth = int(profile[6:])
            before = counts.copy()

            def search(text, scorer=reranker, depth=depth):
                return xev.rerank_prefix(
                    _fused(suite, encoder, matrix, queries, qindex, text, 60),
                    lambda ids: scorer(text, [chunks[i].text for i in ids]),
                    depth,
                )

            report[profile] = ext._report(chunks, cases, search)
            rerank_resources[profile] = dict(counts - before)
        elif profile.startswith("rrf"):
            weight = int(profile[3:])
            report[profile] = ext._report(
                chunks,
                cases,
                lambda text, weight=weight: _fused(
                    suite,
                    encoder,
                    matrix,
                    queries,
                    qindex,
                    text,
                    weight,
                ),
            )
        elif profile == "dense":
            report[profile] = ext._report(
                chunks,
                cases,
                lambda text: _dense(
                    encoder,
                    matrix,
                    queries,
                    qindex[text],
                ),
            )
        else:
            report[profile] = ext._report(
                chunks, cases, lambda text, profile=profile: suite.search(text, profile)
            )
    paired = {
        name: ext._interval(
            result, report["rrf60" if name.startswith(("rrf", "rerank")) else "bm25"]
        )
        for name, result in report.items()
        if name not in {"bm25", "rrf60"}
    }
    b1._write_json(
        home,
        (*FOLDER, f"experiments-{split}.json"),
        {
            "identity": identity,
            "split": split,
            "chunking": stats,
            "integrity": integrity,
            "availability": xev.availability(chunks, cases),
            "reranking": rerank_resources,
            "report": report,
            "paired": paired,
            "passage_vectors": passage_vectors,
            "query_vectors": query_vectors,
            "query_expansion": [
                {
                    "id": c["id"],
                    "abbreviations": suite.terms(c["text"])[0],
                    "aliases": suite.terms(c["text"])[1],
                }
                for c in cases
            ],
            "source_definitions": short,
        },
    )
    return {"split": split, "configurations": len(report), "questions": len(cases)}


def _dense(encoder, matrix, queries, index):
    return exact_rank(
        queries[index : index + 1], matrix, encoder.profile["scoring"], encoder.np, k=100
    )[0]


def _fused(suite, encoder, matrix, queries, qindex, text, weight):
    return xev.reciprocal_rank_fusion(
        _dense(encoder, matrix, queries, qindex[text]),
        suite.search(text, "bm25"),
        weight=weight,
    )
