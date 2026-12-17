from ..care.store import PostgresCareStore
from ..clinical_memory.postgres import PostgresMemoryStore


class PostgresMonitoringStore(PostgresCareStore):
    dispatcher = "monitoring_private.dispatch"


class PostgresWorkerStore(PostgresMemoryStore):
    runtime_role = "ezcare_monitoring_worker"
    context_setting = "ezcare.monitoring_worker_context"
    dispatcher = "monitoring_private.worker"

    async def operation(self, action, body=None):
        from ..knowledge.answers.authorization import Snapshot

        # This role can enumerate opaque plan IDs and pause, never read/deliver records.
        return await self.call(Snapshot("", "", "worker", "", 0), None, action, body)


class PostgresRecoveryStore(PostgresCareStore):
    dispatcher = "monitoring_private.recovery_dispatch"


class PostgresRecoveryQueue(PostgresWorkerStore):
    dispatcher = "monitoring_private.recovery_queue"
