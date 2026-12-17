from ..clinical_memory.postgres import PostgresMemoryStore


class PostgresAppointmentStore(PostgresMemoryStore):
    runtime_role = "ezcare_appointment_runtime"
    context_setting = "ezcare.appointment_context"
    dispatcher = "appointment_private.dispatch"
