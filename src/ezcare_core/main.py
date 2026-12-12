"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from ezcare_gateway import Provider
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from httpx2 import AsyncBaseTransport
from starlette.exceptions import HTTPException

from ezcare_core.ai import AIService
from ezcare_core.api.chat import router as chat_router
from ezcare_core.api.errors import (
    ServiceError,
    http_error,
    log_request,
    service_error,
    validation_error,
)
from ezcare_core.api.v1 import router
from ezcare_core.chat import ChatService, Supervisor
from ezcare_core.config import Settings
from ezcare_core.supabase import Supabase, client_for_supabase


def create_app(
    settings: Settings | None = None,
    *,
    supabase_transport: AsyncBaseTransport | None = None,
    chat_provider: Provider | None = None,
) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        origin, key = settings.supabase_url, settings.supabase_publishable_key
        if origin is None or key is None:
            yield
            return
        async with client_for_supabase(supabase_transport) as client:
            app.state.supabase = Supabase(client, origin, key.get_secret_value())
            app.state.chat = ChatService(
                Supervisor(AIService(chat_provider) if chat_provider is not None else None)
            )
            try:
                yield
            finally:
                app.state.chat.close()
                app.state.supabase = None

    app = FastAPI(
        title="EzCare Core", version="0.1.0", debug=False, redirect_slashes=False, lifespan=lifespan
    )
    app.include_router(router)
    app.include_router(chat_router)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.add_exception_handler(ServiceError, service_error)
    app.middleware("http")(log_request)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"] if settings.supabase_url else ["GET"],
        allow_headers=["Authorization"] if settings.supabase_url else [],
    )
    return app
