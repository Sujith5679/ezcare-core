"""Clean account scheduling with explicit, local-only practice reservations."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, Field, model_validator

from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input
from .v1 import Service, Verified

router = APIRouter(prefix="/api/v1/schedule", tags=["local scheduling"])


class Change(Input):
    action: Literal["publish", "add_slot", "withdraw_slot", "book", "reschedule", "cancel"]
    operation: UUID
    confirmed: Literal[True]
    published: bool | None = None
    starts_at: AwareDatetime | None = None
    ends_at: AwareDatetime | None = None
    slot: UUID | None = None
    booking: UUID | None = None
    revision: int | None = Field(default=None, strict=True, ge=1)

    @model_validator(mode="after")
    def exact_payload(self):
        required = {
            "publish": {"published"},
            "add_slot": {"starts_at", "ends_at"},
            "withdraw_slot": {"slot"},
            "book": {"slot"},
            "reschedule": {"slot", "booking", "revision"},
            "cancel": {"booking", "revision"},
        }
        fields = set(self.model_dump(exclude_none=True)) - {"action", "operation", "confirmed"}
        if fields != required[self.action]:
            raise ValueError("Supply the exact details for the selected scheduling action.")
        return self


async def subject(request, caller, service):
    account = await service.account(caller)
    if service.profile != "clean" or account.role not in {"patient", "doctor"}:
        raise ServiceError(Failure.DENIED)
    if account.role == "patient":
        family = getattr(request.app.state, "family", None)
        if family is None:
            raise ServiceError(Failure.UNAVAILABLE)
        _, profile = await family.selection(caller)
        if not profile["owned"] or profile["kind"] != "self":
            raise ServiceError(Failure.DENIED)
    return account


@router.get("")
async def schedule(request: Request, caller: Verified, service: Service):
    account = await subject(request, caller, service)
    return await service.rpc(
        "appointment_schedule", caller, dict, {"p_role": account.role, "p_action": "read"}
    )


@router.post("")
async def change(request: Request, caller: Verified, service: Service):
    account = await subject(request, caller, service)
    body = await _read(request, Change)
    result = await service.rpc(
        "appointment_schedule",
        caller,
        dict,
        {
            "p_role": account.role,
            "p_action": body.action,
            "p_body": body.model_dump(mode="json", exclude_none=True, exclude={"action"}),
        },
    )
    if result != {"simulated": True, "confirmed": True}:
        raise ServiceError(Failure.UNAVAILABLE)
    return result
