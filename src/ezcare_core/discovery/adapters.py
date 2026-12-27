"""Bounded public-data adapters. Only a numeric search DTO crosses the network boundary."""

import asyncio
import json
import math
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from http.cookiejar import CookieJar, DefaultCookiePolicy
from pathlib import Path
from urllib.robotparser import RobotFileParser

import httpx2 as httpx

from ..knowledge.documents import digest
from ..knowledge.selection.execution_resources import MemoryJob, worker_environment
from .contracts import Listing, Source, public_url

OVERPASS = "https://overpass-api.de/api/interpreter"
OVERPASS_ENDPOINTS = (OVERPASS, "https://overpass.private.coffee/api/interpreter")
OFFICIAL = "https://dgehs.delhi.gov.in/sites/default/files/DGHS/universal/ome_1.pdf"
ROBOTS = "https://dgehs.delhi.gov.in/robots.txt"
OFFICIAL_POLICY = "https://dgehs.delhi.gov.in/dghs/copyright-policy"
UA = "EzCare-Core/0.5.1 (bounded private read-only research)"


@dataclass(frozen=True)
class PublicQuery:
    latitude: float
    longitude: float
    radius_km: float
    kinds: tuple[str, ...]

    def __post_init__(self):
        if (
            not all(math.isfinite(v) for v in (self.latitude, self.longitude, self.radius_km))
            or not (
                6 <= self.latitude <= 38
                and 68 <= self.longitude <= 98
                and 0.5 <= self.radius_km <= 20
            )
            or not self.kinds
            or not set(self.kinds) <= {"hospital", "clinic", "doctor"}
        ):
            raise ValueError("Unsupported public query")


@dataclass
class LivePermit:
    query: PublicQuery
    expires_at: float
    requests_left: int = 3
    bytes_left: int = 3 * 1024**2

    def __post_init__(self):
        if (
            not 0 < self.requests_left <= 3
            or not 0 < self.bytes_left <= 3 * 1024**2
            or not 0 < self.expires_at - time.time() <= 900
        ):
            raise ValueError("Live budget exceeds the bounded smoke scope")

    def consume(self, query):
        if query != self.query or time.time() >= self.expires_at or self.requests_left <= 0:
            raise ValueError("Live discovery permission/budget unavailable")
        self.requests_left -= 1


class NoCookies(DefaultCookiePolicy):
    def set_ok(self, *_):
        return False


class PublicTransport:
    def __init__(self, permit=None, *, transport=None):
        self.permit = permit
        self.transport = transport
        self.lock = asyncio.Lock()

    async def fetch(self, url, query, *, form=None, limit=1024**2):
        if url not in (OVERPASS, OFFICIAL, ROBOTS) or self.permit is None:
            raise ValueError("Provider is gated")
        # One public request at a time; a small global process budget, no retries/fallback hosts.
        async with self.lock:
            self.permit.consume(query)
            async with httpx.AsyncClient(
                transport=self.transport,
                trust_env=False,
                follow_redirects=False,
                timeout=httpx.Timeout(10, connect=3),
                cookies=CookieJar(policy=NoCookies()),
                headers={
                    "User-Agent": UA,
                    "Accept": "application/json,application/pdf,text/plain",
                    "Accept-Encoding": "identity",
                },
            ) as client:
                async with client.stream("POST" if form else "GET", url, data=form) as response:
                    if url == ROBOTS and response.status_code == 404:
                        return b""
                    if response.status_code != 200:
                        raise ValueError("Public provider unavailable")
                    content = bytearray()
                    async for chunk in response.aiter_bytes():
                        self.permit.bytes_left -= len(chunk)
                        if self.permit.bytes_left < 0 or len(content) + len(chunk) > limit:
                            raise ValueError("Public response byte budget exceeded")
                        content.extend(chunk)
                    return bytes(content)


def clean(value, size=300):
    return " ".join(str(value).replace("\x00", "").split())[:size]


def osm_records(raw, retrieved_at, *, limit=64):
    body = json.loads(raw)
    if (
        not isinstance(body, dict)
        or body.get("remark")
        or not isinstance(body.get("elements"), list)
    ):
        raise ValueError("Incomplete Overpass response")
    rows = []
    for e in body["elements"][:limit]:
        if not isinstance(e, dict):
            continue
        t = e.get("tags", {})
        if not isinstance(t, dict):
            continue
        name = clean(t.get("name", ""))
        kind = {
            "hospital": "hospital",
            "clinic": "clinic",
            "doctors": "doctor",
            "doctor": "doctor",
        }.get(t.get("amenity")) or {
            "hospital": "hospital",
            "clinic": "clinic",
            "doctor": "doctor",
        }.get(t.get("healthcare"))
        if (
            not name
            or not kind
            or e.get("type") not in ("node", "way", "relation")
            or type(e.get("id")) is not int
            or e["id"] <= 0
        ):
            continue
        location = e if e["type"] == "node" else e.get("center", {})
        if not isinstance(location, dict):
            continue
        sid = f"osm:{e['type']}:{e['id']}"
        source = Source(
            id=sid,
            url=f"https://www.openstreetmap.org/{e['type']}/{e['id']}",
            retrieved_at=retrieved_at,
            origin="openstreetmap",
            attribution="© OpenStreetMap contributors",
            license="ODbL-1.0",
            license_url="https://www.openstreetmap.org/copyright",
            source_updated_at=body.get("osm3s", {}).get("timestamp_osm_base"),
        )
        address = (
            clean(
                t.get("addr:full")
                or ", ".join(
                    str(t[k])
                    for k in (
                        "addr:housenumber",
                        "addr:street",
                        "addr:suburb",
                        "addr:city",
                        "addr:postcode",
                    )
                    if t.get(k)
                ),
                700,
            )
            or None
        )
        specialty_aliases = {"pediatrics": "paediatrics", "orthopedics": "orthopaedics"}
        special = tuple(
            dict.fromkeys(
                specialty_aliases.get(s.strip().lower(), s.strip().lower())
                for s in str(t.get("healthcare:speciality", "")).split(";")
                if s.strip()
            )
        )[:12]
        langs = tuple(
            s.strip().lower() for s in str(t.get("language", "")).split(";") if s.strip()
        )[:12]
        # Generic fee/entry-charge tags do not establish consultation fees.
        fee = t.get("healthcare:consultation_fee:inr", "")
        fee = int(fee) if re.fullmatch(r"\d{1,5}", str(fee)) else None
        values = dict(
            name=name,
            address=address,
            latitude=location.get("lat"),
            longitude=location.get("lon"),
            phone=clean(t.get("contact:phone") or t.get("phone", ""), 120) or None,
            website=public_url(t.get("contact:website") or t.get("website")),
            specialties=special,
            languages=langs,
            consultation_fee_inr=fee,
            wheelchair=t.get("wheelchair")
            if t.get("wheelchair") in ("yes", "no", "limited")
            else None,
        )
        try:
            rows.append(
                Listing(
                    id=sid,
                    kind=kind,
                    sources=(source,),
                    field_sources={k: (sid,) for k, v in values.items() if v not in (None, ())},
                    uncertainty=(
                        "Community-mapped listing; identity, credentials, fees and current services are not independently verified.",
                        *(
                            (
                                "Doctor/practice listing; may describe a practice rather than an individual clinician.",
                            )
                            if kind == "doctor"
                            else ()
                        ),
                    ),
                    **values,
                )
            )
        except ValueError:
            continue
    return rows


class OverpassAdapter:
    def __init__(self, transport, *, endpoint=OVERPASS):
        if endpoint not in OVERPASS_ENDPOINTS:
            raise ValueError("Overpass endpoint is not an approved public instance")
        self.transport = transport
        self.endpoint = endpoint

    async def search(self, query):
        tags = {"hospital": "hospital", "clinic": "clinic", "doctor": "doctors"}
        kinds = "|".join(tags[k] for k in query.kinds)
        healthcare = "|".join("doctor" if k == "doctor" else k for k in query.kinds)
        area = f"(around:{query.radius_km * 1000:.0f},{query.latitude:.5f},{query.longitude:.5f})"
        # body includes node coordinates; tags verbosity omits them even with
        # center (which supplies centres for ways/relations, not node positions).
        q = f'[out:json][timeout:8][maxsize:16777216];(nwr{area}["amenity"~"^({kinds})$"];nwr{area}["healthcare"~"^({healthcare})$"];);out body center 64;'
        raw = await self.transport.fetch(self.endpoint, query, form={"data": q})
        return osm_records(raw, int(time.time()))


def official_records(pages, retrieved_at):
    """Literal layout columns only. Unsupported/ambiguous rows are skipped, never guessed."""
    records = []
    for number, text in enumerate(pages, 1):
        # Fixed-width layout output retains separate institution/accreditation/specialty cells.
        for line in text.splitlines():
            cells = re.split(r" {3,}", line.strip())
            if len(cells) < 4 or not re.fullmatch(r"\d+\.?", cells[0]):
                continue
            institution = cells[2] if re.fullmatch(r"\d+\.?", cells[1]) else cells[1]
            cut = re.search(r",\s*(?=\d|Plot\b|Block\b|Sector\b|[A-Z]-\d)", institution)
            if not cut or len(institution) > 700:
                continue
            name, address = institution[: cut.start()].strip(), institution[cut.end() :].strip()
            if not re.search(r"\bhospital\b", name, re.I):
                continue
            sid = "dghs:" + digest((name + address).encode())[:16]
            source = Source(
                id=sid,
                url=f"{OFFICIAL}#page={number}",
                retrieved_at=retrieved_at,
                origin="official",
                attribution="Directorate General of Health Services, Government of NCT of Delhi",
                license="DGHS attributed accurate reproduction; excludes third-party material",
                license_url=OFFICIAL_POLICY,
            )
            records.append(
                Listing(
                    id=sid,
                    kind="hospital",
                    name=name,
                    address=address,
                    sources=(source,),
                    field_sources={"name": (sid,), "address": (sid,)},
                    uncertainty=(
                        "Official administrative listing, not clinical/credential verification. Directory date and current status require confirmation.",
                        "Coordinates, distance, contact, fees, languages and availability are unknown; unsupported table continuations were not inferred.",
                    ),
                )
            )
    return records[:40]


async def pdf_layout(raw):
    process = subprocess.Popen(
        [sys.executable, "-m", "ezcare_core.discovery.official_worker"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=worker_environment(Path(__file__).resolve().parents[3] / "local-data"),
    )
    job = None
    try:
        if os.name == "nt":
            job = MemoryJob(process, 384 * 1024**2)
        else:
            raise ValueError("Public PDF process containment unavailable")
        async with asyncio.timeout(6):
            output, _ = await asyncio.to_thread(process.communicate, raw)
        if process.returncode or len(output) > 400000:
            raise ValueError("Official parser unavailable or exceeded bounds")
        return json.loads(output)
    finally:
        if job:
            job.close()
        if process.poll() is None:
            process.kill()
        await asyncio.to_thread(process.wait)


class OfficialDGHSAdapter:
    def __init__(self, transport):
        self.transport = transport

    async def search(self, query):
        if not (
            28.3 <= query.latitude <= 28.9
            and 76.8 <= query.longitude <= 77.5
            and "hospital" in query.kinds
        ):
            return []
        raw = await self.transport.fetch(ROBOTS, query, limit=65536)
        if raw and (b"<html" in raw.lower() or b"<script" in raw.lower()):
            raise ValueError("Unrecognized robots response")
        if (
            raw
            and not re.search(rb"(?im)^\s*(?:user-agent|sitemap)\s*:", raw)
            and any(
                line.strip() and not line.lstrip().startswith(b"#") for line in raw.splitlines()
            )
        ):
            raise ValueError("Unrecognized robots directives")
        robots = RobotFileParser(ROBOTS)
        robots.parse(raw.decode("utf-8").splitlines())
        if raw and not robots.can_fetch(UA, OFFICIAL):
            raise ValueError("Official automated access not permitted")
        document = await self.transport.fetch(OFFICIAL, query, limit=2 * 1024**2)
        if not document.startswith(b"%PDF-"):
            raise ValueError("Official document format changed")
        rows = official_records(await pdf_layout(document), int(time.time()))
        if not rows:
            raise ValueError("Official table layout unsupported; use manual directory")
        return rows
