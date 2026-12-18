from typing import Literal
from uuid import UUID

from pydantic import Field

from ..appointments.contracts import Contract
from ..monitoring.contracts import CheckIn

Scope = Literal[
    "appointments.read", "followups.read", "checkins.write", "emergency.notify", "contacts.inbox"
]
LABEL = "SYNTHETIC FAMILY SANDBOX — NO REAL CARE OR EXTERNAL NOTIFICATION."


class Selection(Contract):
    profile_id: UUID
    expected_revision: int = Field(strict=True, ge=0)
    confirmed: Literal[True]


class Profile(Contract):
    operation_id: UUID
    label: str = Field(pattern=r"^SYNTHETIC [A-Za-z0-9 _.\-]{1,60}$")
    kind: Literal["self", "dependent"]
    synthetic: Literal[True]


class Consent(Contract):
    profile_id: UUID
    expected_revision: int = Field(strict=True, ge=0)
    operation_id: UUID
    granted: bool = Field(strict=True)
    confirmed: Literal[True]


class Grant(Contract):
    operation_id: UUID
    profile_id: UUID
    caregiver_id: UUID
    scopes: tuple[Scope, ...] = Field(min_length=1, max_length=5)
    confirmed: Literal[True]


class Revoke(Contract):
    grant_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    operation_id: UUID
    confirmed: Literal[True]


class GuardianRequest(Contract):
    operation_id: UUID
    profile_id: UUID
    scopes: tuple[Scope, ...] = Field(min_length=1, max_length=5)
    simulated_declaration: Literal[True]
    confirmed: Literal[True]


class GuardianDecision(Contract):
    request_id: UUID
    expected_revision: int = Field(strict=True, ge=1)
    verified: bool = Field(strict=True)
    simulated_only: Literal[True]
    confirmed: Literal[True]


class Contact(Contract):
    operation_id: UUID
    profile_id: UUID
    recipient_id: UUID
    label: str = Field(pattern=r"^SYNTHETIC [A-Za-z0-9 _.\-]{1,60}$")
    opted_in: bool = Field(strict=True)
    in_app: bool = Field(strict=True)
    confirmed: Literal[True]


class Record(Contract):
    operation_id: UUID
    profile_id: UUID
    wording: str = Field(pattern=r"^SYNTHETIC .{1,240}$")
    confirmed: Literal[True]


class Emergency(Contract):
    operation_id: UUID
    profile_id: UUID
    context: UUID
    message: str = Field(min_length=1, max_length=1000)


class CaregiverCheckin(CheckIn):
    profile_id: UUID
    plan_id: UUID
    confirmed: Literal[True]
