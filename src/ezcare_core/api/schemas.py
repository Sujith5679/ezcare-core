"""Public authentication, profile and consent contracts."""

import re
from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

Role = Literal["patient", "doctor", "admin", "caregiver"]
Assurance = Literal["aal1", "aal2"]
ConsentScope = Literal["synthetic_record_storage_and_access"]
ConsentAction = Literal["grant", "revoke"]
MAX_BIGINT = 2**63 - 1
SequenceNumber = Annotated[
    int, Field(ge=0, le=MAX_BIGINT), PlainSerializer(str, return_type=str, when_used="json")
]
EMAIL = re.compile(r"[a-z0-9][a-z0-9._+%-]{0,63}@[a-z0-9]+(?:[.-][a-z0-9]+)*\.test")
INDIA = timezone(timedelta(hours=5, minutes=30))


def is_synthetic_email(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) <= 254 and EMAIL.fullmatch(value.lower()) is not None
    )


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class OtpRequest(Input):
    email: str = Field(max_length=254)

    @field_validator("email")
    @classmethod
    def reserved_address(cls, value: str) -> str:
        value = value.strip().lower()
        if not is_synthetic_email(value):
            raise ValueError("Use a synthetic .test email address")
        return value


class OtpVerification(OtpRequest):
    code: str = Field(pattern=r"^[0-9]{6}$")


class Account(BaseModel):
    account_id: UUID
    role: Role
    status: Literal["active", "suspended"]
    assurance_level: Assurance


class BrowserSession(BaseModel):
    access_token: str
    expires_at: int
    account: Account


class ProfileInput(Input):
    display_name: str = Field(max_length=120)
    date_of_birth: date
    preferred_language: Literal["en"] = "en"

    @field_validator("display_name")
    @classmethod
    def valid_name(cls, value: str) -> str:
        value = value.strip()
        if not value or not value.isprintable():
            raise ValueError("Use a printable display name")
        return value

    @field_validator("date_of_birth", mode="before")
    @classmethod
    def date_string(cls, value: object) -> object:
        if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
            raise ValueError("Use a calendar date")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def past_or_today(cls, value: date) -> date:
        if value > datetime.now(INDIA).date():
            raise ValueError("Date of birth is in the future")
        return value


class PatientProfile(BaseModel):
    id: UUID
    display_name: str
    date_of_birth: date
    preferred_language: Literal["en"]


class ConsentEvent(BaseModel):
    id: SequenceNumber
    action: ConsentAction
    notice_version: str
    grant_event_id: SequenceNumber | None
    occurred_at: datetime


class ConsentState(BaseModel):
    scope: ConsentScope
    revision: SequenceNumber
    granted: bool
    current_notice_version: str
    latest_event: ConsentEvent | None


class ConsentHistory(BaseModel):
    state: ConsentState
    history: list[ConsentEvent]


class ConsentChange(Input):
    operation_id: UUID
    notice_version: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]{0,63}$")
    expected_revision: str = Field(pattern=r"^(0|[1-9][0-9]{0,18})$")

    @field_validator("expected_revision")
    @classmethod
    def revision_range(cls, value: str) -> str:
        if int(value) > MAX_BIGINT:
            raise ValueError("Revision exceeds the supported range")
        return value


class ConsentReceipt(BaseModel):
    scope: ConsentScope
    operation_id: UUID
    revision: SequenceNumber
    action: ConsentAction
    notice_version: str
    outcome: Literal["no_change", "transitioned"]
    consent_event_id: SequenceNumber | None
    occurred_at: datetime


class ConsentResult(BaseModel):
    receipt: ConsentReceipt
    state: ConsentState
