"""Replay the complete reference vector pools on the new source-first test."""

import time

from . import benchmark as b1
from . import benchmark_completion as completion
from . import benchmark_eval as ev
from . import benchmark_extended as ext
from . import benchmark_extended_eval as xev
from .benchmark_dense import reduce_qwen
from .documents import canonical, digest
from .registry import KnowledgeError, safe_path

MODELS = (
    ("bge_small", 16, (384,)),
    ("bge_m3", 12, (1024,)),
    ("qwen3_embedding", 12, (384, 512, 1024)),
)


def review(root, home):
    info, passages, original = completion.sample(root, home)
    cases = completion.source_suite(root, passages, original)
    freeze = ext._load_json(safe_path(home, *completion.FOLDER, "experiment-freeze.json"))
    identity = freeze["identity"]
    if (
        cases != freeze["new_cases"]
        or identity["source"] != info["passage_sha256"]
        or identity["new_questions"] != digest(canonical(cases))
    ):
        raise KnowledgeError("The independent replay requires the fixed source-only questions.")
    base = completion.options()
    chunks, stats, integrity = ext._layout(root, base, passages)
    layout = digest(canonical([chunk.locator() for chunk in chunks]))
    reports = ext._reports(home)
    bm25 = ev.BM25(chunks)
    result = {"bm25": ext._report(chunks, cases, lambda text: bm25.search(text, 100))}
    lexical = {c["text"]: bm25.search(c["text"], 100) for c in cases}
    phrase = [(c["text"], "") for c in cases]
    qindex = {text: i for i, (text, _) in enumerate(phrase)}
    values = [(c.text, c.title) for c in chunks]
    reference_runs = {}
    resources = {}
    for model, batch, widths in MODELS:
        opt = completion.options(model=model, batch=batch)
        encoder = ext._encoder(root, opt)
        ref = next(
            (
                r
                for r in reports
                if r["split"] == "development"
                and r["configuration"]["model"] == model
                and r["configuration"]["layout"] == layout
                and r["configuration"]["sample"] == info["sample"]
                and r["resource"]["encoder_identity"] == encoder.identity
            ),
            None,
        )
        if ref is None:
            raise KnowledgeError(
                "Complete all three reference development runs before independent replay."
            )
        reference_runs[model] = ref["run_id"]
        deadline = time.monotonic() + 15 * 60
        try:
            vectors, committed = ext._vectors(home, encoder, values, "passage", opt, deadline)
            queries, query_stats = ext._vectors(home, encoder, phrase, "query", opt, deadline)
        finally:
            encoder.release()
        if committed["computed"]:
            raise KnowledgeError(
                "The independent replay requires the original full development cache."
            )
        resources[model] = {"passage": committed, "query": query_stats, "runtime": encoder.identity}
        for width in widths:
            passage_vectors = (
                reduce_qwen(vectors, width, encoder.np) if width < vectors.shape[1] else vectors
            )
            query_vectors = (
                reduce_qwen(queries, width, encoder.np) if width < queries.shape[1] else queries
            )

            def dense(text, encoder=encoder, p=passage_vectors, q=query_vectors):
                return completion._dense(encoder, p, q, qindex[text])

            result[f"{model}_dense_{width}"] = ext._report(chunks, cases, dense)
            result[f"{model}_rrf_{width}"] = ext._report(
                chunks,
                cases,
                lambda text, dense=dense: xev.reciprocal_rank_fusion(dense(text), lexical[text]),
            )
    b1._write_json(
        home,
        (*completion.FOLDER, "reference-independent.json"),
        {
            "identity": identity,
            "reference_runs": reference_runs,
            "integrity": integrity,
            "chunking": stats,
            "availability": xev.availability(chunks, cases),
            "report": result,
            "resources": resources,
            "paired_vs_bge_small_rrf": {
                name: ext._interval(report, result["bge_small_rrf_384"])
                for name, report in result.items()
                if name.endswith(("rrf_384", "rrf_512", "rrf_1024"))
            },
        },
    )
    return {"questions": len(cases), "methods": len(result), "reference_runs": reference_runs}
