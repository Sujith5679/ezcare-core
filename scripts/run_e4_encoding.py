"""E4 worker in the existing pinned environment; network denied before imports."""

import json
import os
import sys
from pathlib import Path


def deny_network(event, _args):
    if event.startswith("socket."):
        raise PermissionError("E4 query encoding is offline.")


def main():
    sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    sys.addaudithook(deny_network)
    root = Path(__file__).resolve().parents[1]
    sys.path.extend((str(root / "src"), str(root / ".venv/Lib/site-packages")))
    native = root / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    try:
        from ezcare_core.knowledge.evaluation.authorization import home
        from ezcare_core.knowledge.evaluation.encoding import encode_batch
        from ezcare_core.knowledge.evaluation.profiling import Profile

        payload = json.load(sys.stdin)
        data_root = Path(payload["data_root"])
        manifest = json.loads((home(data_root) / "proposal.json").read_bytes())
        profile = Profile()
        result = encode_batch(
            data_root,
            manifest,
            payload["manifest_sha256"],
            payload["phase"],
            payload["inputs"],
            profile=profile,
        )
        result["timings"] = profile.report()
        print(json.dumps(result, allow_nan=False))
    finally:
        if handle:
            handle.close()


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        print('{"error":"offline_e4_query_worker_unavailable"}')
        raise SystemExit(1) from None
