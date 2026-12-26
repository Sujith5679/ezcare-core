"""Run the activated product index in the existing offline E5 worker protocol."""

import sys
from pathlib import Path

if __name__ == "__main__":
    scripts = Path(__file__).resolve().parent
    sys.path.extend(
        (str(scripts), str(scripts.parent / "src"), str(scripts.parent / ".venv/Lib/site-packages"))
    )
    from run_retrieval_service import main

    from ezcare_core.knowledge.product_index import DenseProductIndex

    main(DenseProductIndex)
