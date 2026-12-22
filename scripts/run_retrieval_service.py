"""Private persistent E5 worker; invoked only behind the host authorization callback."""

import json
import math
import os
import sys
import time
from pathlib import Path


def deny_network(event, _args):
    if event.startswith("socket."):
        raise PermissionError("E5 retrieval is offline.")


def main(backend_factory=None):
    sys.addaudithook(deny_network)
    root = Path(__file__).resolve().parents[1]
    sys.path.extend((str(root / "src"), str(root / ".venv/Lib/site-packages")))
    native = root / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    if handle:
        os.environ["EZCARE_B1_DLL_DIRECTORY"] = str(native)
    backend = None
    data_root = None
    try:
        from ezcare_core.knowledge.realtime.backend import Backend
        from ezcare_core.knowledge.realtime.contracts import Request, Response

        while line := sys.stdin.buffer.readline(65537):
            if len(line) > 65536:
                return
            payload = json.loads(line)
            identity = payload["id"]
            try:
                request = Request.model_validate(payload["request"])
                deadline = payload["deadline_epoch"]
                if (
                    payload["purpose"] != "offline_nonclinical"
                    or type(deadline) not in (int, float)
                    or not math.isfinite(deadline)
                    or not time.time() < deadline <= time.time() + 60
                ):
                    raise ValueError("Invalid private retrieval request.")
                selected_root = Path(payload["root"]).resolve()
                if data_root is not None and selected_root != data_root:
                    raise ValueError("Worker scope changed.")
                if backend is None:
                    data_root = selected_root
                    backend = (backend_factory or Backend)(data_root)
                response = backend.retrieve(request, deadline)
            except TimeoutError:
                response = Response(outcome="timeout")
            except Exception:
                response = Response(
                    outcome="unavailable", warnings=("local_retrieval_unavailable",)
                )
            print(
                json.dumps({"id": identity, "response": response.model_dump()}, allow_nan=False),
                flush=True,
            )
            response = payload = request = line = None
    finally:
        if backend:
            backend.close()
        if handle:
            handle.close()


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        raise SystemExit(1) from None
