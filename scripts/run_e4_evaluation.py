"""Read-only medical evaluation worker. Requires separate E4 owner approval."""

import json
import sys
from pathlib import Path


def deny_network(event, _args):
    if event.startswith("socket."):
        raise PermissionError("E4 evaluation has no network authorization.")


if __name__ == "__main__":
    sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    sys.addaudithook(deny_network)
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "src"))
    try:
        from ezcare_core.knowledge.evaluation.execution import evaluate_phase

        payload = json.load(sys.stdin)
        print(
            json.dumps(
                evaluate_phase(
                    Path(payload["data_root"]),
                    payload["manifest_sha256"],
                    payload["phase"],
                    payload["adjudication"],
                )
            )
        )
    except BaseException:
        print('{"error":"offline_e4_evaluation_unavailable"}')
        raise SystemExit(1) from None
