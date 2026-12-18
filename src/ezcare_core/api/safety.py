"""Public deterministic emergency screening. No identity, history, tools or persistence."""

from fastapi import APIRouter, Request
from pydantic import Field

from ..api.schemas import Input
from ..emergency import GUIDANCE, contextual_screen
from .dependencies import _read

router = APIRouter(prefix="/api/v1/safety", tags=["deterministic safety"])


class SafetyText(Input):
    message: str = Field(min_length=1, max_length=1000)
    current_symptoms: str = Field(default="", max_length=1000)
    current_location: str = Field(default="", max_length=1000)


@router.post("/emergency")
async def emergency(request: Request):
    body = await _read(request, SafetyText)
    signals = contextual_screen(body.message, body.current_symptoms, body.current_location)
    return {
        "urgent": bool(signals),
        "message": GUIDANCE if signals else None,
        "signals": signals,
        "clinical_use_enabled": False,
    }
