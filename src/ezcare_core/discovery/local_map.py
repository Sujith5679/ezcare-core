"""Read an operator-pinned, already acquired OpenStreetMap healthcare extract."""

import os
import re
import time
from pathlib import Path

from ..knowledge.documents import digest
from ..knowledge.registry import PROJECT_ROOT
from .adapters import osm_records
from .ranking import distance


class LocalMap:
    def __init__(self, path: Path, fingerprint: str, retrieved_at: int):
        home = (PROJECT_ROOT / "local-data").resolve()
        path = path.resolve(strict=True)
        if (
            not path.is_relative_to(home)
            or not re.fullmatch(r"[a-f0-9]{64}", fingerprint)
            or not 1 <= path.stat().st_size <= 8 * 1024**2
            or not 0 <= time.time() - retrieved_at <= 180 * 86400
        ):
            raise ValueError("Invalid or stale local map snapshot.")
        raw = path.read_bytes()
        if len(raw) > 8 * 1024**2 or digest(raw) != fingerprint:
            raise ValueError("Local map snapshot fingerprint changed.")
        # Reuse the OSM mapping and individual field attribution. No geocoder,
        # provider calls, personal addresses or uncontrolled runtime uploads.
        self.rows = tuple(osm_records(raw, retrieved_at, limit=25000))
        self.expires_at = retrieved_at + 180 * 86400

    @classmethod
    def from_env(cls):
        path = os.getenv("EZCARE_MAP_SNAPSHOT")
        if not path:
            return None
        return cls(
            Path(path),
            os.getenv("EZCARE_MAP_SNAPSHOT_SHA256", ""),
            int(os.getenv("EZCARE_MAP_RETRIEVED_AT", "0")),
        )

    def lookup(self, preferences):
        origin = preferences.coordinates()
        if not origin or preferences.radius_km is None or self.expires_at <= time.time():
            return []
        terms = (preferences.directory_query or "").casefold().split()
        matches = []
        for row in self.rows:
            if row.kind not in preferences.kinds or row.latitude is None or row.longitude is None:
                continue
            km = distance(origin, (row.latitude, row.longitude))
            if km <= preferences.radius_km and all(
                term in f"{row.name} {row.address or ''}".casefold() for term in terms
            ):
                matches.append((km, row.id, row))
        matches.sort(key=lambda item: item[:2])
        return [row for _, _, row in matches[:64]]
