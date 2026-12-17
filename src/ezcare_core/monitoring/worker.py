"""Lightweight local worker. Durable IDs/leases in PostgreSQL; no persisted credentials."""

import asyncio
from uuid import uuid4

from ..api.errors import ServiceError


class LocalWorker:
    interval_seconds = 5

    def __init__(self, monitoring):
        self.monitoring = monitoring
        self.task = None
        self.lock = asyncio.Lock()

    async def tick(self):
        if self.lock.locked():
            return
        async with self.lock:
            m = self.monitoring
            try:
                async with asyncio.timeout(40):
                    ids = (await m.worker_store.operation("scan"))["ids"]
                    for plan_id in ids:
                        try:
                            _, doctor, _ = await m.validate(plan_id)
                            lease = str(uuid4())
                            claim = await m.store.dispatch(
                                doctor, "claim", {"plan_id": plan_id, "lease_id": lease}
                            )
                            job = claim.get("job")
                            if job:
                                # A source/consent/profile change after claiming cannot deliver.
                                await m.validate(plan_id)
                                await m.store.dispatch(
                                    doctor,
                                    "deliver",
                                    {"plan_id": plan_id, "job_id": job["id"], "lease_id": lease},
                                )
                        except ServiceError:
                            await m.pause(plan_id)
            except (ServiceError, TimeoutError):
                return  # Bounded lease recovery; no unbounded immediate retries or logging data.

    async def run(self):
        while True:
            await self.tick()
            await self.monitoring.recovery.tick()
            await asyncio.sleep(self.interval_seconds)

    def start(self):
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self.run())

    async def stop(self):
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None
