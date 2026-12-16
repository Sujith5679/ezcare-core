"""Private chatbot memory controls. All clinical values are buffered and reauthorized."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from ..api.errors import Failure, ServiceError
from ..clinical_memory.contracts import (
    ConsentChange,
    DeleteFact,
    FactWrite,
    Mutation,
    ProfileCreate,
    SaveIntake,
    SelectProfile,
)
from .chat import ChatCaller, _read

router = APIRouter(prefix="/api/v1/chat/memory", tags=["synthetic-clinical-memory"])


def memory(request: Request):
    value = getattr(request.app.state, "clinical_memory", None)
    if value is None or not value.enabled:
        raise ServiceError(Failure.DENIED)
    return value


Memory = Annotated[object, Depends(memory)]


@router.get("")
async def view(
    caller: ChatCaller, service: Memory, symptoms: str = Query(default="", max_length=1000)
):
    return await service.view(caller, symptoms)


@router.post("/profiles")
async def create(request: Request, caller: ChatCaller, service: Memory):
    result = await service.create(caller, await _read(request, ProfileCreate))
    return result


@router.post("/select")
async def select(request: Request, caller: ChatCaller, service: Memory):
    body = await _read(request, SelectProfile)
    await service.select(caller, body.profile_id)
    return await service.view(caller)


@router.post("/consent")
async def consent(request: Request, caller: ChatCaller, service: Memory):
    await service.mutate(caller, "consent", await _read(request, ConsentChange))
    return await service.view(caller)


@router.post("/facts")
async def write(request: Request, caller: ChatCaller, service: Memory):
    await service.mutate(caller, "write", await _read(request, FactWrite))
    return await service.view(caller)


@router.get("/facts/{fact_id}/history")
async def history(fact_id: UUID, caller: ChatCaller, service: Memory):
    return await service.history(caller, fact_id)


@router.post("/delete-fact")
async def delete_fact(request: Request, caller: ChatCaller, service: Memory):
    await service.mutate(caller, "delete_fact", await _read(request, DeleteFact))
    return await service.view(caller)


@router.post("/erase")
async def erase(request: Request, caller: ChatCaller, service: Memory):
    await service.mutate(caller, "erase", await _read(request, Mutation))
    return await service.view(caller)


@router.post("/save-intake")
async def save_intake(request: Request, caller: ChatCaller, service: Memory):
    body = await _read(request, SaveIntake)
    guard = await service.guard(caller)
    current = request.app.state.chat.history(
        caller, medical_allowed=True, clinician_allowed=request.state.clinician_allowed
    )
    payload = service.intake_payload(body, current)
    await service.mutate(caller, "write_intake", payload, expected_guard=guard)
    return await service.view(caller)
