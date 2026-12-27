from ..clinical_memory.postgres import PostgresMemoryStore


class PostgresCareStore(PostgresMemoryStore):
    runtime_role = "ezcare_care_runtime"
    context_setting = "ezcare.care_context"
    dispatcher = "care_private.dispatch"

    async def dispatch(self, identity, action, body=None):
        return await super().call(identity, identity.profile, action, body)


class PostgresReviewStore(PostgresCareStore):
    dispatcher = "care_private.review_dispatch"


class PostgresCaseNotes(PostgresCareStore):
    dispatcher = "care_private.case_note"


class PostgresCaseConsent(PostgresCareStore):
    dispatcher = "care_private.reconfirm_case"


class PostgresCaseMessageDelivery(PostgresCareStore):
    dispatcher = "care_private.case_message_delivery"


class PostgresDeliveryStore(PostgresCareStore):
    dispatcher = "care_private.delivery_dispatch"
