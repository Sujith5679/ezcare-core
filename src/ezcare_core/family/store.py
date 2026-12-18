from ..clinical_memory.postgres import PostgresMemoryStore


class PostgresFamilyStore(PostgresMemoryStore):
    runtime_role = "ezcare_family_runtime"
    context_setting = "ezcare.family_context"
    dispatcher = "family_private.dispatch"
