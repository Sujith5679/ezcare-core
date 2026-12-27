"""Session-input-only discovery node, bounded public caching and explicit selection."""

import asyncio
import re
import time
from urllib.parse import urlencode
from uuid import uuid4

import httpx2 as httpx

from ..api.errors import Failure, ServiceError
from ..knowledge.documents import canonical, digest
from .adapters import OfficialDGHSAdapter, OverpassAdapter, PublicQuery, PublicTransport
from .contracts import PLACES, SPECIALTIES, AppointmentTarget, Listing, Preferences, Result, Source
from .ranking import rank

OFFICIAL_BY_CITY = {
    "mumbai": "https://mumbaicity.gov.in/en/public-utility-category/hospitals/",
    "pune": "https://pune.gov.in/en/public-utility-category/hospitals/",
    "bengaluru": "https://bengaluruurban.nic.in/en/public-utility-category/hospitals/",
    "chennai": "https://chennai.nic.in/public-utility-category/hospitals/",
}


def fixtures(query):
    source = Source(
        id="synthetic:discovery",
        url="https://example.test/discovery",
        retrieved_at=int(time.time()),
        origin="synthetic",
        attribution="EzCare fictional discovery fixtures; no real providers",
        license="CC0-1.0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
    )
    rows = []
    for ident, kind, name, offset, fee, langs, special in (
        ("hospital_a", "hospital", "SYNTHETIC Sky Hospital", 0.004, None, (), ()),
        ("hospital_b", "hospital", "SYNTHETIC River Hospital", 0.01, 500, ("hi",), ("cardiology",)),
        (
            "clinic",
            "clinic",
            "SYNTHETIC Garden Clinic",
            0.003,
            300,
            ("en", "hi"),
            ("general_medicine",),
        ),
        (
            "doctor_a",
            "doctor",
            "SYNTHETIC Doctor Alpha practice",
            0.006,
            400,
            ("hi", "en"),
            ("cardiology",),
        ),
        ("doctor_b", "doctor", "SYNTHETIC Doctor Beta practice", 0.009, None, (), ()),
    ):
        values = dict(
            name=name,
            address="SYNTHETIC public demo address, India",
            latitude=query.latitude + offset,
            longitude=query.longitude,
            phone=None,
            website="https://example.test/" + ident,
            consultation_fee_inr=fee,
            languages=langs,
            specialties=special,
            wheelchair="yes" if fee else None,
        )
        rows.append(
            Listing(
                id="fixture:" + ident,
                kind=kind,
                sources=(source,),
                field_sources={k: (source.id,) for k, v in values.items() if v not in (None, ())},
                uncertainty=("OFFLINE SYNTHETIC LISTING — not a real hospital or doctor.",),
                **values,
            )
        )
    return rows


def parsed_preferences(text, prior=None):
    normalized = text.casefold().replace("bangalore", "bengaluru").replace("new delhi", "delhi")
    values = prior.model_dump() if prior else {}
    changes = {}
    for key in PLACES:
        if key.replace("_", " ") in normalized:
            changes.update(place=key, latitude=None, longitude=None)
            if key == "connaught_place":
                break
    pair = re.search(
        r"(?:near|coordinates?|location)\s*:?\s*(\d{1,2}\.\d+)\s*,\s*(\d{2}\.\d+)", normalized
    )
    if pair:
        changes.update(latitude=float(pair[1]), longitude=float(pair[2]), place=None)
    kinds = tuple(
        k
        for k, rule in (
            ("hospital", r"\bhospitals?\b"),
            ("clinic", r"\bclinics?\b"),
            ("doctor", r"\bdoctors?\b"),
        )
        if re.search(rule, normalized)
    )
    if kinds:
        changes["kinds"] = kinds
    radius = re.search(
        r"(?:within|radius|distance|up to)\s*(\d+(?:\.\d+)?)\s*(?:km|kilometres?|kilometers?)\b",
        normalized,
    )
    if radius:
        changes["radius_km"] = float(radius[1])
    aliases = {
        "cardiologist": "cardiology",
        "dermatologist": "dermatology",
        "pediatrician": "paediatrics",
        "pediatrics": "paediatrics",
        "orthopedic": "orthopaedics",
        "eye specialist": "ophthalmology",
        "dentist": "dentistry",
        "general physician": "general_medicine",
    }
    for key in SPECIALTIES:
        if key.replace("_", " ") in normalized:
            changes["specialty"] = key
    for alias, key in aliases.items():
        if re.search(r"\b" + re.escape(alias) + r"\b", normalized):
            changes["specialty"] = key
            changes.setdefault("kinds", ("doctor",))
    for name, code in (
        ("english", "en"),
        ("hindi", "hi"),
        ("tamil", "ta"),
        ("telugu", "te"),
        ("bengali", "bn"),
        ("marathi", "mr"),
        ("kannada", "kn"),
        ("malayalam", "ml"),
        ("gujarati", "gu"),
        ("punjabi", "pa"),
    ):
        if re.search(r"\b" + name + r"\b", normalized):
            changes["language"] = code
    budget = re.search(
        r"(?:budget|(?:under|up to|max(?:imum)?)\s*(?:inr|rs\.?|₹))\s*(?:inr|rs\.?|₹)?\s*(\d+)",
        normalized,
    )
    if budget:
        changes["budget_inr"] = int(budget[1])
    if "wheelchair" in normalized:
        changes["wheelchair"] = not bool(re.search(r"(?:no|without) wheelchair", normalized))
    return Preferences.model_validate({**values, **changes}), bool(changes)


class DiscoveryAgent:
    enabled = True
    seconds = 27

    def __init__(
        self,
        *,
        permit=None,
        transport=None,
        adapters=None,
        synthetic_allowed=True,
        snapshots=None,
        directory=None,
        local_map=None,
    ):
        self.transport = PublicTransport(permit, transport=transport)
        self.synthetic_allowed = synthetic_allowed
        self.snapshots = snapshots
        self.directory = directory
        self.local_map = local_map
        self.adapters = (
            adapters
            if adapters is not None
            else (OverpassAdapter(self.transport), OfficialDGHSAdapter(self.transport))
        )
        self.cache = {}
        self.lock = asyncio.Lock()

    def routes(self, text, previous=None):
        if re.search(
            r"\b(?:hospitals?|clinics?|doctors?|cardiologists?|dermatologists?|dentists?|pediatricians?)\b",
            text,
            re.I,
        ):
            return True
        if previous:
            try:
                return parsed_preferences(text, previous.preferences)[1]
            except ValueError:
                return True
        return False

    async def handle(self, text, command=None, previous=None):
        now = int(time.time())
        if command and command.action == "select":
            if (
                not previous
                or previous.status not in ("completed", "selected")
                or not command.confirmed
                or command.search_id != previous.search_id
                or command.result_sha256 != previous.result_sha256
                or previous.expires_at <= now
            ):
                raise ServiceError(Failure.CONFLICT)
            card = next((c for c in previous.cards if c.listing.id == command.listing_id), None)
            if card is None:
                raise ServiceError(Failure.DENIED)
            target = AppointmentTarget(
                search_id=previous.search_id,
                listing_id=card.listing.id,
                result_sha256=previous.result_sha256,
                source_urls=tuple(s.url for s in card.listing.sources),
                expires_at=previous.expires_at,
                synthetic=previous.mode == "offline_synthetic",
            )
            return previous.model_copy(
                update={
                    "status": "selected",
                    "message": "Preferred option selected. No contact, booking, payment or clinical action was performed.",
                    "handoff": target,
                }
            )
        try:
            prefs = (
                command.preferences
                if command and command.preferences
                else parsed_preferences(text, previous.preferences if previous else None)[0]
            )
        except ValueError:
            return Result(
                status="clarification",
                mode="offline_synthetic" if self.synthetic_allowed else "live_read_only",
                search_id=uuid4(),
                expires_at=now + 300,
                preferences=Preferences(),
                missing=("valid public location/radius/preferences",),
                message="Choose a listed public area or valid India-region coordinates, a 0.5–20 km radius, and supported preferences. No external request was made.",
            )
        if not self.synthetic_allowed:
            prefs = prefs.model_copy(update={"live": True})
        missing = []
        if not prefs.coordinates():
            missing.append("public search location")
        if prefs.radius_km is None:
            missing.append("maximum distance in km (0.5–20)")
        if not prefs.kinds:
            missing.append("hospital, clinic or doctor/practice")
        base = dict(
            search_id=uuid4(),
            preferences=prefs,
            expires_at=now + 300,
            mode="live_read_only" if prefs.live else "offline_synthetic",
        )
        if prefs.live and prefs.place in OFFICIAL_BY_CITY:
            defaults = Result.model_fields["manual_sources"].default
            base["manual_sources"] = (OFFICIAL_BY_CITY[prefs.place], *defaults)
        if missing:
            return Result(
                status="clarification",
                message="Please specify "
                + ", ".join(missing)
                + ". Specialty, language, budget and accessibility are optional explicit preferences.",
                missing=tuple(missing),
                **base,
            )
        q = PublicQuery(*prefs.coordinates(), prefs.radius_km, tuple(sorted(set(prefs.kinds))))
        notices = []
        local = self.directory(prefs) if prefs.live and self.directory else None
        map_rows = self.local_map.lookup(prefs) if prefs.live and self.local_map else []
        saved = (
            self.snapshots(q)
            if not local
            and not map_rows
            and prefs.live
            and self.snapshots
            and not prefs.directory_query
            else []
        )
        if local or map_rows:
            rows = [*(map_rows or []), *(local or [])]
            if local:
                notices.append(
                    "Official local directory snapshot. Distance and current availability are unknown where the source supplies no coordinates or schedule."
                )
            if map_rows:
                notices.append(
                    "Local OpenStreetMap snapshot. Distances are straight-line estimates to mapped coordinates."
                )
        elif saved:
            rows = saved
            notices.append("Saved public map results. Check the source for current information.")
        elif prefs.live:
            permit = getattr(self.transport, "permit", None)
            permitted = (
                self.transport.execution_permitted(q)
                if hasattr(self.transport, "execution_permitted")
                else permit is not None and permit.query == q and permit.expires_at > time.time()
            )
            if not permitted or prefs.directory_query:
                return Result(
                    status="unavailable" if self.snapshots else "gated",
                    message="Provider listings are unavailable for this search. Use the official directories below."
                    if self.snapshots
                    else "Live discovery is closed for this search. Use offline synthetic fixtures or obtain a bounded operator authorization.",
                    **base,
                )
            async with self.lock:
                cached = self.cache.get(q)
                if cached and cached[0] > time.time():
                    rows = list(cached[1])
                    notices = list(cached[2]) + [
                        "Cached public source results; original retrieval timestamps are retained."
                    ]
                    base["expires_at"] = cached[0]
                else:
                    rows = []
                    try:
                        async with asyncio.timeout(25):
                            for adapter in self.adapters:
                                try:
                                    fetched = await adapter.search(q)
                                    if any(
                                        s.origin == "synthetic"
                                        for row in fetched
                                        for s in row.sources
                                    ):
                                        raise ValueError(
                                            "A live provider cannot substitute fixtures"
                                        )
                                    rows.extend(fetched)
                                except (ValueError, OSError, TimeoutError, httpx.HTTPError):
                                    notices.append(
                                        type(adapter).__name__
                                        + " unavailable, permission-limited or unsupported; no details were invented."
                                    )
                    except TimeoutError:
                        notices.append("Discovery deadline reached; partial results only.")
                    if rows:
                        expires = min(
                            now + 300, *(s.retrieved_at + 300 for r in rows for s in r.sources)
                        )
                        if len(self.cache) >= 32:
                            self.cache.pop(next(iter(self.cache)))
                        self.cache[q] = (expires, tuple(rows), tuple(notices))
                        base["expires_at"] = expires
        else:
            rows = fixtures(q)
            notices.append(
                "OFFLINE SYNTHETIC RESULTS — all displayed facilities, people and contacts are fictional fixtures."
            )
        cards, excluded = rank(rows, prefs)
        if local is not None:
            cards = tuple(
                card
                if card.directions_url
                else card.model_copy(
                    update={
                        "directions_url": "https://www.google.com/maps/search/?"
                        + urlencode(
                            {"api": 1, "query": f"{card.listing.name}, {card.listing.address}"}
                        ),
                    }
                )
                for card in cards
            )
        if prefs.live and getattr(self.transport, "diagnostics", None):
            notices.extend(
                f"Source diagnostic: {event.get('status', 'unknown')}; HTTP {event.get('http_status', 'unknown')}; {event.get('bytes', 0)} bytes; {event.get('latency_ms', 'unknown')} ms. {event.get('url', '')}"
                for event in self.transport.diagnostics
            )
        result = Result(
            status="completed" if cards else "unavailable",
            cards=cards,
            excluded_count=excluded,
            notices=tuple(notices),
            message="Options ranked using explicit preferences and reported facts only; not clinical suitability. Confirm current details with the source."
            if cards
            else "No confirmed matching listing was returned. Try changing preferences or use the official manual directories.",
            **base,
        )
        hashed = {
            k: result.model_dump(mode="json")[k]
            for k in ("search_id", "preferences", "cards", "expires_at", "mode")
        }
        return result.model_copy(update={"result_sha256": digest(canonical(hashed))})
