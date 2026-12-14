"""Prepare E4 only. No evaluation, inference, authorization or database writes."""

import argparse
import json
from pathlib import Path

from ezcare_core.knowledge.evaluation.preflight import running_database
from ezcare_core.knowledge.evaluation.preparation import prepare

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--reuse-token-counts", action="store_true")
    args = parser.parse_args()
    with running_database():
        result = prepare(Path("data").resolve(), tokenize=not args.reuse_token_counts)
    print(json.dumps(result, indent=2))
