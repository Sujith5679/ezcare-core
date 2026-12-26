"""Administrator-assisted professional credential review on the clean application."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import Field, StringConstraints, field_validator

from .admin import guard
from .dependencies import _read
from .errors import Failure, ServiceError
from .schemas import Input
from .v1 import Service, Verified

router = APIRouter()
SOURCES = {
    "nmr": "https://nmr.nmc.org.in/search-doctor",
    "imr": "https://nmc.org.in/information-desk/indian-medical-register",
}
COUNCILS = (
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chandigarh",
    "Chhattisgarh",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttar Pradesh",
    "Uttarakhand",
    "West Bengal",
)
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=180)]
Number = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9 ./()-]{0,59}$")
]


class Application(Input):
    revision: int = Field(strict=True, ge=0)
    full_name: Short
    number: Number
    council: Short
    nmr_id: Number | None = None
    year: int = Field(strict=True, ge=1900)
    qualifications: Short
    specialization: Short
    experience_years: int = Field(strict=True, ge=0, le=80)
    affiliation: Short | None = None

    @field_validator("council")
    @classmethod
    def canonical_council(cls, value):
        if value not in COUNCILS:
            raise ValueError("Choose the issuing council.")
        return value

    @field_validator("year")
    @classmethod
    def registration_year(cls, value):
        if value > datetime.now(UTC).year:
            raise ValueError("Registration year cannot be in the future.")
        return value


class Review(Input):
    revision: int = Field(strict=True, ge=1)
    decision: Literal["under_review", "verified", "rejected", "suspended", "unable_to_verify"]
    source: Literal["nmr", "imr"] | None = None
    reference: Short | None = None
    registry_name: Short | None = None
    registry_number: Number | None = None
    registry_council: Short | None = None
    registry_qualifications: Short | None = None
    registry_state: Literal["active", "suspended", "unknown"] = "unknown"
    identity_method: Literal["in_person", "institution_confirmation"] | None = None
    identity_reference: Short | None = None
    reason: Short


@router.get("/api/v1/auth/local/doctor-application")
@router.put("/api/v1/auth/local/doctor-application")
async def own_application(request: Request):
    from ..local_auth import state

    auth = state(request)
    caller = await auth.caller(request, ready=False)
    if caller.claims.aal != "aal2":
        raise ServiceError(Failure.DENIED)
    if request.method == "PUT":
        raw = await auth.service._request("GET", "/auth/v1/user", caller=caller)
        if (
            raw.status_code != 200
            or (raw.json().get("user_metadata") or {}).get("ezcare_registration") != "doctor"
        ):
            raise ServiceError(Failure.DENIED)
    body = await _read(request, Application) if request.method == "PUT" else None
    data = await auth.service.rpc(
        "doctor_credential_self",
        caller,
        dict,
        {"p_input": body.model_dump(mode="json") if body else None},
    )
    return {**data, "councils": COUNCILS}


@router.get("/api/v1/admin/doctor-credentials")
async def queue(service: Service, caller: Verified, after: UUID | None = None):
    await guard(service, caller)
    data = await service.rpc(
        "doctor_credential_queue", caller, dict, {"p_after": str(after) if after else None}
    )
    return {**data, "sources": SOURCES, "councils": COUNCILS}


@router.post("/api/v1/admin/doctor-credentials/{identity}")
async def decision(identity: UUID, request: Request, service: Service, caller: Verified):
    await guard(service, caller)
    body = await _read(request, Review)
    return await service.rpc(
        "doctor_credential_review",
        caller,
        dict,
        {"p_target": str(identity), "p_input": body.model_dump(mode="json")},
    )


@router.get("/api/v1/admin/doctor-credentials/{identity}")
async def history(identity: UUID, service: Service, caller: Verified):
    await guard(service, caller)
    return await service.rpc("doctor_credential_history", caller, dict, {"p_target": str(identity)})


@router.get("/api/v1/doctor/credential")
async def own_verified_status(service: Service, caller: Verified):
    account = await service.account(caller)
    if account.role != "doctor":
        raise ServiceError(Failure.DENIED)
    return await service.rpc("doctor_credential_self", caller, dict, {"p_input": None})
