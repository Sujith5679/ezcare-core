"""Focused new local probes after the isolated dependency-loader correction."""

import json
import time

from phase_f_bootstrap import worker

from ezcare_core.knowledge.realtime.contracts import Request
from ezcare_core.knowledge.realtime.service import RetrievalService
from ezcare_core.phase_f.permit import PIN, Permit


def main():
    permit = Permit(PIN)
    old = json.loads(
        (permit.root / "corpus/selection-e31/executable-manifest.json").read_text(encoding="utf-8")
    )
    sources = tuple(s["source"]["document_id"] for s in old["sources"])
    rows = []
    with RetrievalService(
        permit.root,
        authorize=lambda r: bool(permit.check()) and set(r.allowed_sources) <= set(sources),
        worker_factory=worker,
    ) as service:
        for topic, query in (
            ("fever", "fever assessment evidence"),
            ("asthma", "asthma symptoms evidence"),
        ):
            for method, rerank in (
                ("lexical", False),
                ("dense", False),
                ("hybrid", False),
                ("multi_query", True),
                ("corrective", False),
            ):
                permit.check()
                tick = time.perf_counter()
                result = service.retrieve(
                    Request(
                        query=query,
                        topic=topic,
                        allowed_sources=sources,
                        method=method,
                        rerank=rerank,
                        seconds=60,
                    )
                )
                row = {
                    "query": query,
                    "method": method,
                    "rerank": rerank,
                    "outcome": result.outcome,
                    "evidence": len(result.evidence),
                    "warnings": result.warnings,
                    "latency_ms": round((time.perf_counter() - tick) * 1000, 2),
                    "stages_ms": result.timings_ms,
                }
                rows.append(row)
                print(json.dumps(row), flush=True)
    (permit.home / "dense-remediation-results.json").write_text(
        json.dumps(rows, indent=2), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
