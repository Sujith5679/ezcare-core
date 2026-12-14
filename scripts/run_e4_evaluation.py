"""Read-only medical evaluation worker. Requires separate E4 owner approval."""

import json
import os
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
    sys.path.extend((str(root / "src"), str(root / ".venv/Lib/site-packages")))
    native = root / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    if handle:
        os.environ["EZCARE_B1_DLL_DIRECTORY"] = str(native)
    try:
        from ezcare_core.knowledge.evaluation.encoding import generate_queries
        from ezcare_core.knowledge.evaluation.execution import evaluate_phase

        payload = json.load(sys.stdin)
        print(
            json.dumps(
                generate_queries(
                    Path(payload["data_root"]), payload["manifest_sha256"], payload["phase"]
                )
                if payload.get("operation") == "query_embeddings"
                else evaluate_phase(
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
    finally:
        if handle:
            handle.close()
