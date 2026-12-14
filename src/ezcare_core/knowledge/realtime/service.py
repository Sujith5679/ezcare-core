"""One private, offline worker per service; models persist, request data does not."""

import json
import os
import queue
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from uuid import uuid4

from ..registry import PROJECT_ROOT, KnowledgeError
from ..selection.execution_manifest import python
from ..selection.execution_resources import (
    MemoryJob,
    directory_bytes,
    memory_bytes,
    worker_environment,
)
from .contracts import Request, Response

MEMORY = 2 * 1024**3
STORAGE = 64 * 1024**2
FRAME = 2 * 1024**2


class Cancelled(Exception):
    pass


class Worker:
    """Reuse E3.1 hard memory containment with bounded line-oriented IPC."""

    def __init__(self, root, *, command=None):
        self.root = Path(root).resolve()
        storage = self.root / "corpus/runtime-e5"
        storage.mkdir(parents=True, exist_ok=True)
        self.temporary = tempfile.TemporaryDirectory(prefix="worker-", dir=storage)
        self.path = Path(self.temporary.name)
        self.messages = queue.Queue(maxsize=1)
        self.stopped = threading.Event()
        self.process = None
        self.job = None
        self.reader = None
        self.peak = 0
        try:
            parent = memory_bytes()
            if parent >= MEMORY:
                raise KnowledgeError("Retrieval memory budget exhausted.")
            self.process = subprocess.Popen(
                command
                or [
                    str(python()),
                    "-u",
                    "-I",
                    "-B",
                    str(PROJECT_ROOT / "scripts/run_retrieval_service.py"),
                ],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=worker_environment(self.path),
                bufsize=8192,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            self.job = MemoryJob(self.process, MEMORY - parent)
            self.reader = threading.Thread(target=self._read, daemon=True)
            self.reader.start()
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            while not self.stopped.is_set():
                line = self.process.stdout.readline(FRAME + 1)
                if not line or len(line) > FRAME:
                    self.messages.put_nowait(None)
                    return
                while not self.stopped.is_set():
                    try:
                        self.messages.put(line, timeout=0.05)
                        break
                    except queue.Full:
                        continue
        except (OSError, ValueError, queue.Full, AttributeError):
            try:
                self.messages.put_nowait(None)
            except queue.Full:
                pass

    def check(self, deadline, cancelled):
        if cancelled():
            raise Cancelled
        if time.monotonic() >= deadline:
            raise TimeoutError
        process, job = self.process, self.job
        if self.stopped.is_set() or process is None or job is None or process.poll() is not None:
            raise KnowledgeError("Local retrieval worker unavailable.")
        self.peak = max(self.peak, memory_bytes() + job.peak_memory())
        if self.peak > MEMORY or directory_bytes(self.path) > STORAGE:
            raise KnowledgeError("Retrieval resource budget exceeded.")

    def call(self, request, deadline, cancelled):
        self.check(deadline, cancelled)
        identity = uuid4().hex
        payload = (
            json.dumps(
                {
                    "id": identity,
                    "root": str(self.root),
                    "request": request.model_dump(),
                    "deadline_epoch": time.time() + max(0, deadline - time.monotonic()),
                    "purpose": "offline_nonclinical",
                },
                ensure_ascii=True,
            ).encode()
            + b"\n"
        )
        if len(payload) > 65536:
            raise KnowledgeError("Retrieval input exceeds its bound.")
        written = threading.Event()
        errors = []

        def write():
            try:
                offset = 0
                while offset < len(payload):
                    count = self.process.stdin.write(payload[offset:])
                    if not count:
                        raise BrokenPipeError
                    offset += count
                self.process.stdin.flush()
            except (OSError, ValueError, AttributeError) as error:
                errors.append(error)
            finally:
                written.set()

        writer = threading.Thread(target=write, daemon=True)
        writer.start()
        while not written.wait(0.05):
            self.check(deadline, cancelled)
        if errors:
            raise KnowledgeError("Local retrieval input unavailable.")
        while True:
            self.check(deadline, cancelled)
            try:
                data = self.messages.get(timeout=min(0.05, max(0.001, deadline - time.monotonic())))
            except queue.Empty:
                continue
            if data is None:
                raise KnowledgeError("Local retrieval protocol unavailable.")
            value = json.loads(data)
            if value.get("id") != identity:
                raise KnowledgeError("Retrieval response crossed requests.")
            result = Response.model_validate(value["response"])
            self.check(deadline, cancelled)
            return result

    def close(self):
        self.stopped.set()
        if self.job:
            self.job.close()
            self.job = None
        if self.process:
            if self.process.poll() is None:
                self.process.kill()
            self.process.wait(timeout=5)
            if self.reader:
                self.reader.join(timeout=1)
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
        self.temporary.cleanup()
        while not self.messages.empty():
            try:
                self.messages.get_nowait()
            except queue.Empty:
                break


class RetrievalService:
    """Host authorizer is mandatory and outside model prompts; deny by default.

    The callback receives the complete immutable request before dispatch and again
    before evidence release. It must enforce the host's approved source/actor scope.
    This private offline interface is not wired to any patient-facing endpoint.
    """

    def __init__(self, root, *, authorize=None, worker_factory=Worker):
        self.root = Path(root).resolve()
        self.authorize = authorize
        self.worker_factory = worker_factory
        self.worker = None
        self.lock = threading.Lock()

    def retrieve(self, request, *, cancelled=lambda: False):
        request = Request.model_validate(request)
        tick = time.monotonic()
        deadline = tick + request.seconds
        acquired = False
        try:
            if self.authorize is None or self.authorize(request) is not True:
                return Response(outcome="not_authorized")
            while not self.lock.acquire(timeout=0.05):
                if cancelled():
                    raise Cancelled
                if time.monotonic() >= deadline:
                    raise TimeoutError
            acquired = True
            if cancelled():
                raise Cancelled
            if time.monotonic() >= deadline:
                raise TimeoutError
            if self.authorize(request) is not True:
                self.close()
                return Response(outcome="not_authorized")
            if time.monotonic() >= deadline:
                raise TimeoutError
            worker = self.worker
            if worker is None:
                worker = self.worker_factory(self.root)
                self.worker = worker
            result = worker.call(request, deadline, cancelled)
            if (
                len(result.evidence) > request.limit
                or sum(len(c.text) for c in result.context) > request.context_characters
                or any(
                    e.citation.span.document not in request.allowed_sources for e in result.evidence
                )
            ):
                raise KnowledgeError("Worker response escaped the authorized request bounds.")
            if cancelled():
                raise Cancelled
            if time.monotonic() >= deadline:
                raise TimeoutError
            if self.authorize(request) is not True:
                self.close()
                return Response(outcome="not_authorized")
            if cancelled():
                raise Cancelled
            if time.monotonic() >= deadline:
                raise TimeoutError
            return result.model_copy(
                update={
                    "timings_ms": result.timings_ms
                    | {"service_total": (time.monotonic() - tick) * 1000}
                }
            )
        except (TimeoutError, Cancelled, KnowledgeError, OSError, ValueError) as error:
            # Drop the whole process tree on timeout/cancellation/protocol failure.
            # Authority failures never release stale cached evidence.
            if acquired:
                self.close()
            return Response(
                outcome="timeout"
                if isinstance(error, TimeoutError)
                else "cancelled"
                if isinstance(error, Cancelled)
                else "unavailable",
                timings_ms={"service_total": (time.monotonic() - tick) * 1000},
            )
        finally:
            if acquired:
                self.lock.release()

    def close(self):
        worker, self.worker = self.worker, None
        if worker:
            worker.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
