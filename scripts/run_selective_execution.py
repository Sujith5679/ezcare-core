"""Offline E3.1 worker bootstrap in the existing pinned inference environment."""

import json
import os
import sys
from pathlib import Path


def deny_network(event, _args):
    if event in {
        "socket.connect",
        "socket.getaddrinfo",
        "socket.gethostbyname",
        "socket.sendto",
        "socket.bind",
    }:
        raise PermissionError("Selective execution has no network authorization.")


def main():
    sys.addaudithook(deny_network)
    root = Path(__file__).resolve().parents[1]
    sys.path.extend((str(root / "src"), str(root / ".venv/Lib/site-packages")))
    native = root / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    try:
        from ezcare_core.knowledge.selection.execution_worker import run

        result = run(json.load(sys.stdin))
        print(json.dumps(result, allow_nan=False))
    finally:
        if handle:
            handle.close()


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        print('{"error":"offline_worker_unavailable"}')
        raise SystemExit(1) from None
