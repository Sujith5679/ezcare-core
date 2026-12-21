"""Patient-reported history, never restoration of action authority."""

from ..api.errors import Failure, ServiceError
from ..care.store import PostgresCareStore


class HistoryStore(PostgresCareStore):
    dispatcher = "monitoring_private.patient_history"


async def patient_history(monitoring, caller):
    identity = await monitoring.care.identity(caller, ("patient",))
    if not getattr(monitoring.care.service, "family", None):
        raise ServiceError(Failure.DENIED)
    store = HistoryStore()
    await store.dispatch(identity, "history")
    if await monitoring.care.identity(caller) != identity:
        raise ServiceError(Failure.DENIED)
    return await store.dispatch(identity, "history")
