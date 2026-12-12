"""Local MiniLM adapter with an enforceable process deadline."""

import multiprocessing
import os
import sys
from pathlib import Path

from ..benchmark import _resource
from ..benchmark_extended import _reranker
from ..registry import KnowledgeError


def _deny_network(event, _arguments):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.gethostbyname", "socket.sendto"}:
        raise PermissionError("Offline reranking does not use sockets.")


def _worker(queue, pipe, root, threads):
    sys.addaudithook(_deny_network)
    try:
        native = os.environ.get("EZCARE_B1_DLL_DIRECTORY")
        if native and sys.platform == "win32":
            with os.add_dll_directory(str(Path(native).resolve(strict=True))):
                _serve(queue, pipe, root, threads)
        else:
            _serve(queue, pipe, root, threads)
    except (EOFError, BrokenPipeError):
        return
    except Exception:
        pipe.send((False, None))
    finally:
        pipe.close()


def _serve(queue, pipe, root, threads):
    score, _ = _reranker(root, threads)
    while True:
        work = queue.get()
        if work is None:
            return
        query, bodies = work
        if len(bodies) > 100:
            raise ValueError("Invalid local reranking depth.")
        values = score(query, bodies)
        pipe.send((True, (values, _resource().get("peak_process_rss_bytes"))))


class MiniLM:
    """Start one verified local worker on demand and terminate it on timeout."""

    def __init__(self, root, threads=4):
        self.root = root
        self.threads = threads
        self.process = None
        self.pipe = None
        self.queue = None
        self.peak_bytes = None

    def __call__(self, query, bodies, seconds):
        if not self.process:
            ctx = multiprocessing.get_context("spawn")
            self.pipe, child = ctx.Pipe(duplex=False)
            self.queue = ctx.Queue(maxsize=1)
            self.process = ctx.Process(
                target=_worker, args=(self.queue, child, self.root, self.threads)
            )
            try:
                self.process.start()
            except Exception:
                self.pipe.close()
                self.queue.close()
                self.process = self.pipe = None
                self.queue = None
                raise
            finally:
                child.close()
        try:
            self.queue.put_nowait((query, list(bodies)))
            if not self.pipe.poll(seconds):
                self.close()
                raise TimeoutError("The local reranker exceeded its deadline.")
            success, result = self.pipe.recv()
        except TimeoutError:
            raise
        except (EOFError, OSError):
            self.close()
            raise KnowledgeError("The local reranker did not return scores.") from None
        if not success:
            self.close()
            raise KnowledgeError("The local reranker was unavailable.")
        values, peak_bytes = result
        self.peak_bytes = max(self.peak_bytes or 0, peak_bytes or 0) or None
        return values

    def close(self):
        if self.queue:
            self.queue.cancel_join_thread()
            self.queue.close()
        if self.pipe:
            self.pipe.close()
        if self.process:
            self.process.join(timeout=0.1)
            if self.process.is_alive():
                self.process.terminate()
                self.process.join(timeout=0.25)
            if self.process.is_alive():
                self.process.kill()
                self.process.join(timeout=0.25)
            if not self.process.is_alive():
                self.process.close()
        self.process = self.pipe = None
        self.queue = None
