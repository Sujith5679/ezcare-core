"""Deterministic toy evidence only; no model, medical source or database queries."""

import json
from pathlib import Path

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.evaluation.authorization import home
from ezcare_core.knowledge.evaluation.comparisons import ABLATIONS, BASELINES, compare_fixture
from ezcare_core.knowledge.evaluation.contracts import Hit, Judgment, Judgments, Span
from ezcare_core.knowledge.evaluation.metrics import score
from ezcare_core.knowledge.pipeline import _write


def run():
    rows = {
        key: {"id": key, "doc": "synthetic:" + key, "body": text, "score": 1}
        for key, text in (
            ("A", "SYNTHETIC FIXTURE: blue marker on shelf"),
            ("B", "SYNTHETIC FIXTURE: green folder on desk"),
            ("D", "SYNTHETIC FIXTURE: unrelated red box"),
        )
    }
    spans = {
        key: Span(
            document=row["doc"],
            version="fixture-1",
            section=1,
            start=0,
            end=len(row["body"]),
            sha256=digest(row["body"].encode()),
        )
        for key, row in rows.items()
    }
    fixture_hash = digest(canonical(rows))
    labels = Judgments(
        question="synthetic:blue-and-green",
        dataset_sha256=fixture_hash,
        generation=fixture_hash,
        origin="synthetic",
        exhaustive_pool_reviewed=True,
        missing_evidence="present",
        items=tuple(
            Judgment(
                evidence=key,
                span=spans[key],
                grade=0 if key == "D" else 2,
                hard_negative=key == "D",
            )
            for key in rows
        ),
    )

    def read(path, query, _vector, scope, depth):
        order = ["A", "B", "D"] if path != "lexical" else ["B", "D", "A"]
        if "blue" not in query.casefold():
            order = ["B", "A", "D"]
        return [
            rows[key] | {"score": 1 - rank * 0.2}
            for rank, key in enumerate(order)
            if rows[key]["doc"] in scope
        ][:depth]

    results = []
    for method in BASELINES + ABLATIONS:
        result = compare_fixture(
            method,
            "Find blue marker; also locate green folder.",
            read,
            encode=lambda query, role: [1.0, 0.0],
            scope={row["doc"] for row in rows.values()},
            scorer=lambda query, texts, seconds: [0.0 if "red" in text else 1.0 for text in texts],
            correction_needed=method == "corrective",
        )
        result["metrics"] = score(
            labels,
            [Hit(evidence=key, span=spans[key]) for key in result["ids"]],
            dataset_sha256=fixture_hash,
            generation=fixture_hash,
            synthetic=True,
        )
        results.append({"method": method, **result})
    report = {
        "contract": "ezcare.synthetic-comparisons.e4.1",
        "fixture_sha256": fixture_hash,
        "methods": results,
        "medical_sources_read": 0,
        "actual_embeddings_generated": 0,
        "model_reranker_used": False,
        "clinical_validity": None,
    }
    _write(home(Path("data").resolve()) / "synthetic-comparisons.json", canonical(report))
    print(
        json.dumps({"methods_verified": len(results), "medical_queries": 0, "actual_embeddings": 0})
    )


if __name__ == "__main__":
    run()
