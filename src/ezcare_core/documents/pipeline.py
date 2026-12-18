"""Bounded parser dispatch; no document text in exceptions/logs and no provider access."""

import asyncio
import os
import signal
import subprocess
import sys
from pathlib import Path

from ..knowledge.selection.execution_resources import MemoryJob, worker_environment
from .contracts import Extraction

PROCESSING_SECONDS = 35


async def extract(path: Path, mime: str) -> Extraction:
    environment = worker_environment(path.parent)
    environment["OMP_NUM_THREADS"] = "2"
    process = subprocess.Popen(
        [sys.executable, "-m", "ezcare_core.documents.worker", str(path), mime],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
        start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    job = None
    try:
        if os.name == "nt":
            job = MemoryJob(process, 1024**3)
        # POSIX workers apply rlimits before parsing and inherit those limits in
        # OCR children. The new session allows cancellation to retire the group.
        async with asyncio.timeout(30):
            output, _ = await asyncio.to_thread(process.communicate, b"run\n")
        if process.returncode or len(output) > 1_500_000:
            raise ValueError("Extraction failed, limits exceeded or dependency unavailable")
        return Extraction.model_validate_json(output)
    finally:
        if job:
            job.close()
        if os.name != "nt":
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if process.poll() is None:
            process.kill()
        await asyncio.to_thread(process.wait)
