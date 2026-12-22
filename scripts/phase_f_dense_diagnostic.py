"""Finite-class/stack diagnostics for a fresh authorized local retrieval probe."""

import json
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from phase_f_retrieval_worker import factory  # noqa: E402
from run_retrieval_service import main  # noqa: E402


def record(error):
    value = {
        "exception": type(error).__name__,
        "stack": [
            {"file": Path(frame.filename).name, "line": frame.lineno, "function": frame.name}
            for frame in traceback.extract_tb(error.__traceback__)
        ],
    }
    (ROOT / "local-data/phase-f/dense-diagnostic.json").write_text(
        json.dumps(value), encoding="utf-8"
    )


def diagnostic(root):
    try:
        backend = factory(root)
    except Exception as error:
        record(error)
        raise
    original = backend.retrieve

    def retrieve(request, deadline):
        try:
            return original(request, deadline)
        except Exception as error:
            record(error)
            raise

    backend.retrieve = retrieve
    return backend


if __name__ == "__main__":
    main(diagnostic)
