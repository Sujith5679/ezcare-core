"""Versioned public listings and non-executing appointment handoff."""

import ipaddress
from typing import Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Kind = Literal["hospital", "clinic", "doctor"]
SPECIALTIES = (
    "general_medicine",
    "cardiology",
    "dermatology",
    "paediatrics",
    "orthopaedics",
    "ophthalmology",
    "dentistry",
)
LANGUAGES = ("en", "hi", "ta", "te", "bn", "mr", "kn", "ml", "gu", "pa")
# Public-area search centres, not a geocoder or a user's actual location.
PLACES = {
    "connaught_place": ("Connaught Place, New Delhi", 28.6315, 77.2167),
    "delhi": ("New Delhi public centre", 28.6139, 77.2090),
    "mumbai": ("Mumbai public centre", 19.0760, 72.8777),
    "bengaluru": ("Bengaluru public centre", 12.9716, 77.5946),
    "chennai": ("Chennai public centre", 13.0827, 80.2707),
    "vellore": ("Vellore public centre", 12.9165, 79.1325),
    "kolkata": ("Kolkata public centre", 22.5726, 88.3639),
    "hyderabad": ("Hyderabad public centre", 17.3850, 78.4867),
    "pune": ("Pune public centre", 18.5204, 73.8567),
}


def public_url(value):
    try:
        u = urlsplit(value)
        if (
            u.scheme not in ("http", "https")
            or not u.hostname
            or u.username
            or u.password
            or u.port not in (None, 80, 443)
        ):
            return None
        if (
            u.hostname in ("localhost",)
            or "." not in u.hostname
            or u.hostname.endswith((".local", ".internal"))
        ):
            return None
        try:
            if not ipaddress.ip_address(u.hostname).is_global:
                return None
        except ValueError:
            pass
        return value if len(value) <= 500 and not any(ord(c) < 32 for c in value) else None
    except (ValueError, TypeError):
        return None


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Preferences(Contract):
    place: str | None = Field(default=None, max_length=40)
    latitude: float | None = Field(default=None, ge=6, le=38, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=68, le=98, allow_inf_nan=False)
    radius_km: float | None = Field(default=None, ge=0.5, le=20, allow_inf_nan=False)
    kinds: tuple[Kind, ...] = Field(default=(), max_length=3)
    specialty: str | None = Field(default=None, max_length=40)
    language: str | None = Field(default=None, max_length=3)
    budget_inr: int | None = Field(default=None, strict=True, ge=0, le=100000)
    wheelchair: bool | None = Field(default=None, strict=True)
    preferred_id: str | None = Field(default=None, max_length=100, pattern=r"^[a-zA-Z0-9:_-]+$")
    directory_query: str | None = Field(default=None, max_length=80, pattern=r"^[A-Za-z0-9 .,&-]+$")
    live: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def allowed(self):
        if self.place is not None and self.place not in PLACES:
            raise ValueError("Choose a public-area preset or coordinates.")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Coordinates require both latitude and longitude.")
        if self.specialty is not None and self.specialty not in SPECIALTIES:
            raise ValueError("Unsupported explicit specialty.")
        if self.language is not None and self.language not in LANGUAGES:
            raise ValueError("Unsupported explicit language.")
        return self

    def coordinates(self):
        if self.latitude is not None:
            return self.latitude, self.longitude
        return PLACES[self.place][1:] if self.place else None


class Command(Contract):
    action: Literal["search", "select"] = "search"
    preferences: Preferences | None = None
    search_id: UUID | None = None
    listing_id: str | None = Field(default=None, max_length=100)
    result_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    confirmed: bool = Field(default=False, strict=True)


class Source(Contract):
    id: str
    url: str
    retrieved_at: int
    attribution: str
    license: str
    license_url: str
    origin: Literal["openstreetmap", "official", "synthetic"]
    source_updated_at: str | None = None

    @model_validator(mode="after")
    def links(self):
        if not public_url(self.url) or not public_url(self.license_url):
            raise ValueError("Unsafe source link.")
        return self


class Listing(Contract):
    id: str
    aliases: tuple[str, ...] = ()
    kind: Kind
    name: str = Field(min_length=1, max_length=300)
    address: str | None = Field(default=None, max_length=700)
    latitude: float | None = Field(default=None, ge=-90, le=90, allow_inf_nan=False)
    longitude: float | None = Field(default=None, ge=-180, le=180, allow_inf_nan=False)
    phone: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=500)
    specialties: tuple[str, ...] = ()
    languages: tuple[str, ...] = ()
    consultation_fee_inr: int | None = Field(default=None, ge=0, le=100000)
    wheelchair: Literal["yes", "no", "limited"] | None = None
    sources: tuple[Source, ...] = Field(min_length=1, max_length=4)
    field_sources: dict[str, tuple[str, ...]]
    conflicts: tuple[str, ...] = ()
    uncertainty: tuple[str, ...] = ()
    credentials: None = None
    ratings: None = None
    appointment_availability: None = None

    @model_validator(mode="after")
    def sourced(self):
        refs = {s.id for s in self.sources}
        for key in (
            "name",
            "address",
            "latitude",
            "longitude",
            "phone",
            "website",
            "specialties",
            "languages",
            "consultation_fee_inr",
            "wheelchair",
        ):
            if getattr(self, key) not in (None, ()) and (
                not self.field_sources.get(key) or not set(self.field_sources[key]) <= refs
            ):
                raise ValueError("Every reported field needs source provenance.")
        if self.website and not public_url(self.website):
            raise ValueError("Unsafe website link.")
        return self


class RankedListing(Contract):
    listing: Listing
    distance_km: float | None
    reasons: tuple[str, ...]
    unknown: tuple[str, ...]
    preferred: bool = False
    directions_url: str | None = None


class AppointmentTarget(Contract):
    contract: Literal["ezcare.discovery-handoff.0.5.1.1"] = "ezcare.discovery-handoff.0.5.1.1"
    search_id: UUID
    listing_id: str
    result_sha256: str
    source_urls: tuple[str, ...]
    expires_at: int
    synthetic: bool
    booking_enabled: Literal[False] = False
    patient_identifiers_included: Literal[False] = False
    clinical_context_included: Literal[False] = False


class Result(Contract):
    contract: Literal["ezcare.discovery.0.5.1.1"] = "ezcare.discovery.0.5.1.1"
    status: Literal["clarification", "completed", "unavailable", "gated", "selected"]
    mode: Literal["offline_synthetic", "live_read_only"]
    message: str
    search_id: UUID
    preferences: Preferences
    cards: tuple[RankedListing, ...] = Field(default=(), max_length=8)
    missing: tuple[str, ...] = ()
    notices: tuple[str, ...] = ()
    excluded_count: int = 0
    expires_at: int
    result_sha256: str = ""
    handoff: AppointmentTarget | None = None
    manual_sources: tuple[str, ...] = (
        "https://hem.nha.gov.in/search",
        "https://hfr.abdm.gov.in/",
        "https://hpr.abdm.gov.in/",
        "https://dgehs.delhi.gov.in/dghs/important-links",
    )
    booking_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False
