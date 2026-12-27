"""Explicit patient-owned personal archive. Entries never become clinical facts."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from .dependencies import _read
from .schemas import Input
from .v1 import Patient, Service

router = APIRouter(prefix="/api/v1/guest-transfer", tags=["personal archive"])


class Entry(Input):
    id: UUID
    kind: Literal["measurement", "journal", "reminder", "conversation", "preference"]
    title: str = Field(min_length=1, max_length=400)
    value: str = Field(min_length=1, max_length=2800)
    at: str = Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}([Tt][0-9:.]+[Zz])?$")
    note: str = Field(max_length=900)


class Transfer(Input):
    confirmed: Literal[True]
    entries: list[Entry] = Field(min_length=1, max_length=12)


class Archive(BaseModel):
    entries: list[Entry]


class Result(BaseModel):
    imported: int
    existing: int


class Removed(BaseModel):
    removed: bool


@router.get("")
async def read(caller: Patient, service: Service):
    return await service.rpc("guest_import", caller, Archive, {"p_action": "read"})


@router.post("")
async def transfer(request: Request, caller: Patient, service: Service):
    body = await _read(request, Transfer)
    return await service.rpc(
        "guest_import",
        caller,
        Result,
        {
            "p_action": "write",
            "p_entries": [item.model_dump(mode="json") for item in body.entries],
            "p_confirmed": True,
        },
    )


@router.delete("/{entry_id}")
async def remove(entry_id: UUID, caller: Patient, service: Service):
    return await service.rpc(
        "guest_import", caller, Removed, {"p_action": "delete", "p_id": str(entry_id)}
    )
