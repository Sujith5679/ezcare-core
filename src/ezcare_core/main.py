"""FastAPI application factory."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from ezcare_gateway import Provider
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from httpx2 import AsyncBaseTransport
from starlette.exceptions import HTTPException

from ezcare_core.ai import AIService
from ezcare_core.api.admin import router as admin_router
from ezcare_core.api.appointments import router as appointments_router
from ezcare_core.api.care import router as care_router
from ezcare_core.api.care_sources import router as care_sources_router
from ezcare_core.api.chat import router as chat_router
from ezcare_core.api.clinical_memory import router as memory_router
from ezcare_core.api.conversations import router as conversations_router
from ezcare_core.api.documents import router as documents_router
from ezcare_core.api.drafts import router as drafts_router
from ezcare_core.api.errors import (
    ServiceError,
    http_error,
    log_request,
    service_error,
    validation_error,
)
from ezcare_core.api.family import profile_router
from ezcare_core.api.family import router as family_router
from ezcare_core.api.monitoring import router as monitoring_router
from ezcare_core.api.safety import router as safety_router
from ezcare_core.api.v1 import router
from ezcare_core.chat import ChatService, Supervisor
from ezcare_core.config import Settings
from ezcare_core.knowledge.answers import MedicalKnowledgeAgent
from ezcare_core.local_auth import router as local_auth_router
from ezcare_core.medications import MedicationAgent
from ezcare_core.supabase import Supabase, client_for_supabase


def create_app(
    settings: Settings | None = None,
    *,
    supabase_transport: AsyncBaseTransport | None = None,
    chat_provider: Provider | None = None,
    knowledge_factory: Callable[[Supabase], MedicalKnowledgeAgent] | None = None,
    supabase_service: Supabase | None = None,
    medication_factory: Callable[[Supabase], MedicationAgent] | None = None,
    document_factory: Callable | None = None,
    intake_factory: Callable | None = None,
    memory_factory: Callable | None = None,
    triage_factory: Callable | None = None,
    draft_factory: Callable | None = None,
    care_factory: Callable | None = None,
    discovery_factory: Callable | None = None,
    appointment_factory: Callable | None = None,
    monitoring_factory: Callable | None = None,
    family_factory: Callable | None = None,
    conversation_store=None,
    browser_auth: bool = False,
    clinical_fixtures: bool = True,
    product_presentation: bool = False,
) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        def connect(service):
            app.state.supabase = service
            knowledge = knowledge_factory(service) if knowledge_factory else None
            app.state.knowledge = knowledge
            medication = medication_factory(service) if medication_factory else None
            app.state.medication = medication
            documents = document_factory(service) if document_factory else None
            app.state.documents = documents
            memory = memory_factory(service) if memory_factory else None
            app.state.clinical_memory = memory
            app.state.chat = ChatService(
                Supervisor(
                    AIService(chat_provider) if chat_provider is not None else None,
                    knowledge=knowledge,
                    medication=medication,
                    documents=documents,
                    intake=intake_factory(service) if intake_factory else None,
                    triage=triage_factory(service) if triage_factory else None,
                    draft_agent=draft_factory(service) if draft_factory else None,
                    discovery=discovery_factory(service) if discovery_factory else None,
                    application_help=product_presentation or not clinical_fixtures,
                ),
                memory=memory,
            )
            if draft_factory and memory:
                from .drafts.service import ClinicalDrafts

                app.state.chat.drafts = ClinicalDrafts(app.state.chat, service)
            if memory:
                memory.on_invalidate = app.state.chat._discard
            if documents:
                documents.on_delete = app.state.chat.redact_document
                app.state.chat.on_forget = documents.forget_key
            app.state.care = care_factory(service, app.state.chat) if care_factory else None
            app.state.chat.care_enabled = app.state.care is not None
            app.state.appointments = (
                appointment_factory(service, app.state.chat) if appointment_factory else None
            )
            app.state.chat._supervisor.appointments = app.state.appointments
            app.state.monitoring = (
                monitoring_factory(app.state.care, app.state.appointments)
                if monitoring_factory and app.state.care
                else None
            )
            app.state.chat._supervisor.monitoring = app.state.monitoring
            app.state.family = (
                family_factory(service, app.state.chat, app.state.monitoring)
                if family_factory
                else None
            )
            if app.state.family:
                service.family = app.state.family
            if conversation_store:
                from .conversations import Conversations

                app.state.conversations = Conversations(
                    service, app.state.chat, conversation_store, app.state.family
                )
                app.state.chat.conversation_archive_enabled = True
            if app.state.monitoring:
                app.state.monitoring.worker.start()
            if app.state.care and documents:
                documents.on_invalidate_async = app.state.care.invalidate_document

        async def disconnect():
            if app.state.monitoring:
                await app.state.monitoring.close()
            if app.state.care:
                await app.state.care.close()
            if app.state.clinical_memory:
                app.state.clinical_memory.close()
            if app.state.documents:
                await app.state.documents.close()
            app.state.chat.close()
            knowledge = app.state.knowledge
            medication = app.state.medication
            resources = (
                getattr(knowledge, "retriever", None),
                getattr(medication, "reference", None),
                getattr(getattr(medication, "education", None), "retriever", None),
            )
            for resource in {id(r): r for r in resources if r is not None}.values():
                close = getattr(resource, "close", None)
                if close is not None:
                    close()
            app.state.supabase = None
            app.state.knowledge = None
            app.state.medication = None

        if supabase_service is not None:
            connect(supabase_service)
            try:
                yield
            finally:
                await disconnect()
            return
        origin, key = settings.supabase_url, settings.supabase_publishable_key
        if origin is None or key is None:
            yield
            return
        async with client_for_supabase(supabase_transport) as client:
            connect(Supabase(client, origin, key.get_secret_value()))
            try:
                yield
            finally:
                await disconnect()

    app = FastAPI(
        title="EzCare Core", version="0.1.0", debug=False, redirect_slashes=False, lifespan=lifespan
    )
    app.include_router(router)
    app.include_router(admin_router)
    app.include_router(chat_router)
    app.include_router(conversations_router)
    app.include_router(local_auth_router)
    app.include_router(profile_router)
    app.include_router(safety_router)
    if product_presentation:
        from .api.guest import GuestLimit
        from .api.guest import router as guest_router
        from .api.guest_import import router as guest_import_router

        app.state.guest_limit = GuestLimit()
        app.include_router(guest_router)
        app.include_router(guest_import_router)
    if clinical_fixtures:
        for fixture_router in (
            care_router,
            care_sources_router,
            appointments_router,
            monitoring_router,
            family_router,
            memory_router,
            documents_router,
            drafts_router,
        ):
            app.include_router(fixture_router)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(ServiceError, service_error)
    app.middleware("http")(log_request)
    app.add_middleware(
        CORSMiddleware,
        allow_credentials=browser_auth,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"]
        if settings.supabase_url or supabase_service
        else ["GET", "POST"],
        allow_headers=[
            "Authorization",
            "X-EzCare-Synthetic",
            "X-Document-ID",
            "X-EzCare-Profile-Context",
        ]
        if settings.supabase_url or supabase_service
        else [],
    )
    return app
