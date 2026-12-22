"""Contained E5 process using the new owner-approved local retrieval counters."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

if __name__ == "__main__":
    from phase_f_bootstrap import load_gateway

    load_gateway(ROOT / "local-data/pre-v07-execution-001/retrieval/dependency-reference.json")
    from phase_f_retrieval_worker import scoped_backend
    from run_retrieval_service import main

    def factory(root):
        from ezcare_core.pre_v07.retrieval import RetrievalPermit

        return scoped_backend(root, RetrievalPermit())

    main(factory)
