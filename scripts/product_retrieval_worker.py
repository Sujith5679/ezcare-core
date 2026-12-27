"""Run the activated product index in the existing offline E5 worker protocol."""

import site
import sys
from pathlib import Path

if __name__ == "__main__":
    scripts = Path(__file__).resolve().parent
    sys.path.extend((str(scripts), str(scripts.parent / "src")))
    site.addsitedir(str(scripts.parent / ".venv/Lib/site-packages"))
    from run_retrieval_service import main

    if "--integrated" in sys.argv[1:]:
        from ezcare_core.knowledge.integrated_reference import ArchiveIndex

        main(ArchiveIndex)
    elif "--expanded" in sys.argv[1:]:
        from ezcare_core.knowledge.workspace_index import WorkspaceIndex

        main(WorkspaceIndex)
    else:
        from ezcare_core.knowledge.product_index import DenseProductIndex

        main(DenseProductIndex)
