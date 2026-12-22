"""Bind each async application authorization scope to E5 without mutating shared callbacks."""

import asyncio
import contextvars
import threading
import time

from ..realtime import RetrievalService


class E5Adapter:
    synthetic = False

    def __init__(self, root, *, worker_factory=None):
        self._permission = contextvars.ContextVar("f_e5_permission", default=None)

        def authorize(request):
            permission = self._permission.get()
            return permission is not None and permission(request)

        self.service = RetrievalService(
            root,
            authorize=authorize,
            **({"worker_factory": worker_factory} if worker_factory else {}),
        )

    async def retrieve(self, request, check, deadline, stop: threading.Event):
        loop = asyncio.get_running_loop()

        def permission(candidate):
            if candidate != request or stop.is_set() or time.monotonic() >= deadline:
                return False
            future = asyncio.run_coroutine_threadsafe(check(), loop)
            try:
                return future.result(timeout=max(0.001, deadline - time.monotonic())) is True
            except Exception:
                future.cancel()
                return False

        token = self._permission.set(permission)
        try:
            return await asyncio.to_thread(self.service.retrieve, request, cancelled=stop.is_set)
        finally:
            self._permission.reset(token)

    def close(self):
        self.service.close()
