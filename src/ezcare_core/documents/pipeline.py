"""Bounded parser dispatch; no document text in exceptions/logs and no provider access."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path

from ..knowledge.selection.execution_resources import MemoryJob, worker_environment
from .contracts import Extraction


async def extract(path: Path, mime: str) -> Extraction:
    environment = worker_environment(path.parent)
    environment["OMP_NUM_THREADS"] = "2"
    process = subprocess.Popen(
        [sys.executable, "-m", "ezcare_core.documents.worker", str(path), mime],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=environment,
    )
    job = None
    try:
        if os.name == "nt":
            job = MemoryJob(process, 1024**3)
        else:
            # The current reviewed process-tree containment is Windows-specific.
            raise ValueError("Document process containment unavailable on this host")
        async with asyncio.timeout(30):
            output, _ = await asyncio.to_thread(process.communicate, b"run\n")
        if process.returncode or len(output) > 1_500_000:
            raise ValueError("Extraction failed, limits exceeded or dependency unavailable")
        return Extraction.model_validate_json(output)
    finally:
        if job:
            job.close()
        if process.poll() is None:
            process.kill()
        await asyncio.to_thread(process.wait)
