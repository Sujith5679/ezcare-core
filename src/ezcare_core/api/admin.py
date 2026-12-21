"""Operational metadata only; no clinical records or chat history."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field, field_validator

from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input
from .v1 import Service, Verified

router = APIRouter(prefix="/api/v1/admin", tags=["administration"])


async def guard(service, caller):
    account = await service.account(caller)
    if account.role != "admin" or account.assurance_level != "aal2":
        raise ServiceError(Failure.DENIED)


@router.get("/operations")
async def operations(request: Request, service: Service, caller: Verified):
    await guard(service, caller)
    audit = await service.rpc("list_security_audit", caller, dict, {"p_limit": 15})
    await guard(service, caller)
    return {
        "synthetic_only": True,
        "clinical_use_enabled": False,
        "postgresql": "authorized_rpc_available",
        "inference": "live_groq" if request.app.state.chat._supervisor.live else "offline",
        "audit": audit,
    }


@router.get("/accounts/{identity}")
async def account(identity: UUID, service: Service, caller: Verified):
    await guard(service, caller)
    result = await service.rpc("get_operational_account", caller, dict, {"p_target": str(identity)})
    await guard(service, caller)
    return result


class Status(Input):
    action: Literal["suspend", "reinstate"]
    confirmed: bool = Field(strict=True)

    @field_validator("confirmed")
    @classmethod
    def explicit(cls, value):
        if value is not True:
            raise ValueError("Explicit confirmation required")
        return value


@router.post("/accounts/{identity}/status")
async def status(identity: UUID, request: Request, service: Service, caller: Verified):
    await guard(service, caller)
    body = await _read(request, Status)
    return await service.rpc(
        "suspend_account" if body.action == "suspend" else "reinstate_account",
        caller,
        dict,
        {"p_target": str(identity)},
    )
