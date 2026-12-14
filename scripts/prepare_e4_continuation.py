"""Prepare the additive E4 continuation only; no encoding or retrieval execution."""

import json
from pathlib import Path

from ezcare_core.knowledge.evaluation.continuation import prepare

if __name__ == "__main__":
    print(json.dumps(prepare(Path("data").resolve()), indent=2))
