"""Bound process cleanup and sanitized artifact validation receipts."""

import json
import os
import subprocess
import sys
import time
from dataclasses import asdict

from ..registry import KnowledgeError


class Interrupted(Exception):
    pass


def run_worker(root, item, *, mode="check", seconds, cancelled=lambda: False):
    if cancelled():
        raise Interrupted
    config = json.dumps({"root": str(root), "item": asdict(item), "mode": mode}).encode()
    start = time.perf_counter()
    env = {
        key: os.environ[key]
        for key in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP")
        if key in os.environ
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    with subprocess.Popen(
        (sys.executable, "-m", "ezcare_core.knowledge.controlled.worker"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    ) as child:
        sent = False
        try:
            while True:
                if cancelled():
                    raise Interrupted
                remaining = seconds - (time.perf_counter() - start)
                if remaining <= 0:
                    raise TimeoutError
                try:
                    output, _ = child.communicate(
                        None if sent else config, timeout=min(0.1, remaining)
                    )
                    break
                except subprocess.TimeoutExpired:
                    sent = True
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=0.75)
        if child.returncode or len(output) > 128 * 1024:
            raise KnowledgeError("The retained artifact failed isolated validation.")
    try:
        return json.loads(output)
    except (TypeError, ValueError):
        raise KnowledgeError("The isolated validation receipt was invalid.") from None
