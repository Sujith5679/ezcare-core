"""Request-local nested spans; inclusive and exclusive costs are never added twice."""

import time
from contextlib import contextmanager

STAGES = (
    "runtime_integrity",
    "manifest_validation",
    "global_authority",
    "review_generation",
    "query_encoding",
    "query_checkpoint_read",
    "database_communication",
    "dense_ranking",
    "lexical_ranking",
    "fusion",
    "reranking",
    "source_context",
    "final_validation",
    "metric_scoring",
)


class Profile:
    def __init__(self, clock=time.perf_counter):
        self.clock = clock
        self.rows, self.stack = [], []

    @contextmanager
    def span(self, name):
        if name not in STAGES:
            raise ValueError("Unknown retrieval profiling stage.")
        row = {"stage": name, "start": self.clock(), "children": 0.0, "success": False}
        self.stack.append(row)
        try:
            yield
            row["success"] = True
        finally:
            duration = max(0, self.clock() - row["start"])
            self.stack.pop()
            if self.stack:
                self.stack[-1]["children"] += duration
            self.rows.append(
                {
                    "stage": name,
                    "inclusive_ms": duration * 1000,
                    "exclusive_ms": max(0, duration - row["children"]) * 1000,
                    "success": row["success"],
                }
            )

    def call(self, name, function, *args, **kwargs):
        with self.span(name):
            return function(*args, **kwargs)

    def report(self):
        return {
            name: {
                "calls": len(rows),
                "inclusive_ms": sum(r["inclusive_ms"] for r in rows),
                "exclusive_ms": sum(r["exclusive_ms"] for r in rows),
                "failures": sum(not r["success"] for r in rows),
            }
            for name in STAGES
            if (rows := [r for r in self.rows if r["stage"] == name])
        }
