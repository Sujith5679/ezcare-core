from ..clinical_memory.postgres import PostgresMemoryStore


class PostgresAppointmentStore(PostgresMemoryStore):
    runtime_role = "ezcare_appointment_runtime"
    context_setting = "ezcare.appointment_context"
    dispatcher = "appointment_private.dispatch"

    async def resume(self, identity, profile, action, body=None):
        store = PostgresAppointmentResumeStore()
        return await store.call(identity, profile, action, body)


class PostgresAppointmentResumeStore(PostgresAppointmentStore):
    dispatcher = "appointment_private.resume"
