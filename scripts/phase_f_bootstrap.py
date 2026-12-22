"""Load the existing editable Gateway dependency in the isolated E5 interpreter.

The interpreter's isolated mode does not process the appended Core site's .pth
file. This explicitly checks the existing Gateway source before adding its path;
it does not install packages or alter the historical/current retrieval references.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "local-data/phase-f-evaluation-001/dependency-reference.json"


def worker(root):
    from ezcare_core.knowledge.realtime.service import Worker
    from ezcare_core.knowledge.selection.execution_manifest import python

    return Worker(root, command=[str(python()), "-u", "-I", "-B", str(Path(__file__).resolve())])


def load_gateway(path):
    reference = json.loads(path.read_text(encoding="utf-8"))
    gateway = ROOT.parent / "ezcare gateway"
    files = {
        p.relative_to(gateway).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (gateway / "src").rglob("*.py")
    }
    if files != reference["gateway_files"]:
        raise PermissionError("Gateway dependency changed")
    sys.path.extend((str(gateway / "src"), str(ROOT / "scripts")))


def main():
    load_gateway(REFERENCE)
    from phase_f_retrieval_worker import factory
    from run_retrieval_service import main as existing_main

    existing_main(factory)


if __name__ == "__main__":
    main()
