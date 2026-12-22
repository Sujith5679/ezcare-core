"""Read-only Phase F runtime/source preflight; no inference, queries or downloads."""

import json
from pathlib import Path

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.realtime.backend import load_reference
from ezcare_core.knowledge.selection.execution_manifest import implementation_pins, runtime_identity
from ezcare_core.phase_f.permit import HOME, PIN, manifest

ROOT = Path(__file__).resolve().parents[1]


def main():
    manifest()
    HOME.mkdir(exist_ok=True)
    if (HOME / "operations.json").exists():
        previous = json.loads((HOME / "operations.json").read_text(encoding="utf-8"))
        if previous.get("expires") is not None:
            raise ValueError("Execution already started; do not replace its reference")
    policy = manifest()
    old = ROOT / "data/corpus/selection-e31/executable-manifest.json"
    if (
        digest(old.read_bytes())
        != policy["local_retrieval"]["historical_selection_manifest_sha256"]
    ):
        raise ValueError("Historical selection source changed")
    files = [
        "scripts/phase_f_retrieval_worker.py",
        "scripts/phase_f_bootstrap.py",
        "scripts/run_retrieval_service.py",
        "src/ezcare_core/phase_f/permit.py",
    ]
    code_pins = implementation_pins()
    code_pins.update({name: digest((ROOT / name).read_bytes()) for name in files})
    gateway = ROOT.parent / "ezcare gateway"
    dependency = {
        "gateway_files": {
            path.relative_to(gateway).as_posix(): digest(path.read_bytes())
            for path in (gateway / "src").rglob("*.py")
        },
        "reason": "Explicit existing editable dependency, no package installation",
    }
    if not dependency["gateway_files"]:
        raise ValueError("Existing Gateway dependency unavailable")
    dependency_path = HOME / "dependency-reference.json"
    if (
        dependency_path.exists()
        and json.loads(dependency_path.read_text(encoding="utf-8")).get("gateway_files")
        != dependency["gateway_files"]
    ):
        raise ValueError("Existing dependency reference changed")
    if not dependency_path.exists():
        dependency_path.write_bytes(canonical(dependency))
    code_pins[dependency_path.relative_to(ROOT).as_posix()] = digest(dependency_path.read_bytes())
    value = {
        "permit_sha256": PIN,
        "historical_reference_sha256": digest(canonical(load_reference(ROOT / "data"))),
        "runtime": runtime_identity(),
        "code_pins": code_pins,
        "training_enabled": False,
        "historical_runtime_rewritten": False,
    }
    (HOME / "execution-reference.json").write_bytes(canonical(value))
    print(
        json.dumps(
            {
                "preflight": "prepared",
                "execution_started": False,
                "historical_reference_rewritten": False,
                "reference_sha256": digest(canonical(value)),
            }
        )
    )


if __name__ == "__main__":
    main()
