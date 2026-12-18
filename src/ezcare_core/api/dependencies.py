"""Shared bounded JSON reader; authorization remains in domain dependencies."""

import asyncio

from fastapi import Request
from pydantic import BaseModel, ValidationError
from starlette.requests import ClientDisconnect

from .errors import Failure, ServiceError

MAX_BODY_BYTES = 16_384


async def _read[Body: BaseModel](request: Request, model: type[Body]) -> Body:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type != "application/json":
        raise ServiceError(Failure.INVALID)
    total = bytearray()
    try:
        async with asyncio.timeout(5):
            async for chunk in request.stream():
                if len(total) + len(chunk) > MAX_BODY_BYTES:
                    raise ServiceError(Failure.BODY_TOO_LARGE)
                total.extend(chunk)
        return model.model_validate_json(total)
    except (ValidationError, ValueError, RecursionError):
        raise ServiceError(Failure.INVALID) from None
    except (ClientDisconnect, TimeoutError):
        raise ServiceError(Failure.CHAT_CANCELLED) from None


def _body_schema(model: type[BaseModel]) -> dict:
    return {
        "requestBody": {
            "required": True,
            "content": {"application/json": {"schema": model.model_json_schema()}},
        }
    }
