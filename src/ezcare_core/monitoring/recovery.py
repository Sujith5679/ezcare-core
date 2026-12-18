"""Case-scoped private synthetic assessments/alerts, separate from patient reporting."""

import asyncio
from typing import Literal
from uuid import UUID

from pydantic import Field

from ..api.errors import Failure, ServiceError
from ..appointments.contracts import Contract
from .contracts import LABEL
from .recovery_rules import ALGORITHM_REVISION, summarize
from .store import PostgresRecoveryQueue, PostgresRecoveryStore


class AlertDecision(Contract):
    operation_id: UUID
    alert_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    source_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    state: Literal["acknowledged", "under_review", "resolved"]
    confirmed: Literal[True]


class Recovery:
    def __init__(self, monitoring):
        self.monitoring = monitoring
        self.store = PostgresRecoveryStore()
        self.queue = PostgresRecoveryQueue()

    async def snapshot(self, identity, plan_id):
        source = await self.store.dispatch(identity, "source", {"plan_id": str(plan_id)})
        body = {"plan_id": str(plan_id), "source_sha256": source["source_sha256"]}
        if source["current"] != source["source_sha256"]:
            return await self.store.dispatch(
                identity, "sync", {**body, "content": summarize(source["input"])}
            )
        current = await self.store.dispatch(identity, "state", body)
        if (current.get("assessment") or {}).get("algorithm_revision") != ALGORITHM_REVISION:
            return await self.store.dispatch(
                identity, "sync", {**body, "content": summarize(source["input"])}
            )
        return current

    async def get(self, caller, plan_id):
        m = self.monitoring
        identity = await m.care.identity(caller, ("doctor",))
        await m.guard(caller, plan_id)
        value = await self.snapshot(identity, plan_id)
        await m.validate(plan_id)
        if await m.care.identity(caller, ("doctor",)) != identity:
            raise ServiceError(Failure.DENIED)
        # Refuse source/observation drift after asynchronous authorization rechecks.
        value = await self.store.dispatch(
            identity, "state", {"plan_id": str(plan_id), "source_sha256": value["source_sha256"]}
        )
        return {
            "contract": "ezcare.private-monitoring-review.0.6.2.1",
            "label": LABEL,
            "plan_id": str(plan_id),
            **value,
            "clinical_execution_enabled": False,
            "external_notifications_enabled": False,
        }

    async def decide(self, caller, plan_id, body):
        m = self.monitoring
        identity = await m.care.identity(caller, ("doctor",))
        await m.guard(caller, plan_id)
        await m.validate(plan_id)
        await self.store.dispatch(
            identity, "decision", {"plan_id": str(plan_id), **body.model_dump(mode="json")}
        )
        return await self.get(caller, plan_id)

    async def tick(self):
        m = self.monitoring
        try:
            async with asyncio.timeout(20):
                for plan_id in (await self.queue.operation("scan"))["ids"]:
                    cap = m.capabilities.get(plan_id)
                    if cap is None:
                        await m.pause(plan_id)
                        continue
                    try:
                        identity, _, raw = await m.guard(cap.doctor, plan_id)
                        if raw["plan"]["consented"]:
                            await self.snapshot(identity, plan_id)
                    except ServiceError:
                        await m.pause(plan_id)
        except (ServiceError, TimeoutError):
            return  # Read-time reconciliation can rebuild a current snapshot safely.
