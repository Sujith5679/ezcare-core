"""Owner-only entry: separate receipts are required; this never authorizes a run."""

import argparse
import json
from pathlib import Path

from ezcare_core.knowledge.evaluation.execution import run_evaluation, run_query_generation

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("queries", "experiment"))
    parser.add_argument("--manifest-sha", required=True)
    args = parser.parse_args()
    function = run_query_generation if args.operation == "queries" else run_evaluation
    print(json.dumps(function(Path("data").resolve(), args.manifest_sha, "engineering6"), indent=2))
