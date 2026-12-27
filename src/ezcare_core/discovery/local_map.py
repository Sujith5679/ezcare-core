"""Read an operator-pinned, already acquired OpenStreetMap healthcare extract."""

import json
import math
import os
import re
import time
from pathlib import Path

from ..knowledge.documents import digest
from ..knowledge.product_index import readonly
from ..knowledge.registry import PROJECT_ROOT
from ..knowledge.selection.execution_manifest import file_hash
from .adapters import osm_records
from .contracts import Listing
from .ranking import distance

INDIA_DIRECTORY = PROJECT_ROOT / "local-data/pretraining-runtime/geofabrik-india/directory.json"
INDIA_ZONES = (
    "central-zone",
    "eastern-zone",
    "north-eastern-zone",
    "northern-zone",
    "southern-zone",
    "western-zone",
)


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
        self.databases = ()
        self.expires_at = retrieved_at + 180 * 86400

    @classmethod
    def india_snapshot(cls, receipt):
        result = json.loads(receipt.read_bytes())
        name = result["file"]
        if (
            not re.fullmatch(r"[a-f0-9]{64}\.sqlite3", name)
            or name != result["archive_sha256"] + ".sqlite3"
            or result["license"] != "ODbL-1.0"
            or not 0 <= time.time() - result["retrieved_at"] <= 180 * 86400
        ):
            raise ValueError("Invalid local India directory receipt.")
        path = (receipt.parent / name).resolve(strict=True)
        if (
            not path.is_relative_to(receipt.parent.resolve())
            or not 1 <= path.stat().st_size <= 256 * 1024**2
            or file_hash(path) != result["sha256"]
        ):
            raise ValueError("Local India directory fingerprint changed.")
        return path, result["retrieved_at"] + 180 * 86400

    @classmethod
    def from_env(cls):
        path = os.getenv("EZCARE_MAP_SNAPSHOT")
        if not path:
            receipts = (
                [INDIA_DIRECTORY]
                if INDIA_DIRECTORY.is_file()
                else [INDIA_DIRECTORY.with_name(f"{zone}-directory.json") for zone in INDIA_ZONES]
            )
            snapshots = tuple(
                cls.india_snapshot(receipt) for receipt in receipts if receipt.is_file()
            )
            if not snapshots:
                return None
            directory = cls.__new__(cls)
            directory.databases = snapshots
            directory.rows = ()
            directory.expires_at = max(expiry for _, expiry in snapshots)
            return directory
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
        seen = set()
        for row in self.nearby(origin, preferences.radius_km):
            if (
                row.id in seen
                or row.kind not in preferences.kinds
                or row.latitude is None
                or row.longitude is None
            ):
                continue
            km = distance(origin, (row.latitude, row.longitude))
            if (
                km <= preferences.radius_km
                and all(term in f"{row.name} {row.address or ''}".casefold() for term in terms)
                and (
                    not preferences.specialty
                    or not row.specialties
                    or preferences.specialty in row.specialties
                )
            ):
                matches.append((km, row.id, row))
                seen.add(row.id)
        matches.sort(key=lambda item: item[:2])
        return [row for _, _, row in matches[:64]]

    def nearby(self, origin, radius_km):
        if not self.databases:
            yield from self.rows
            return
        latitude, longitude = origin
        lat_delta = radius_km / 110
        lon_delta = lat_delta / math.cos(math.radians(latitude + lat_delta))
        for path, expiry in self.databases:
            if expiry <= time.time():
                continue
            with readonly(path) as db:
                for (record,) in db.execute(
                    """SELECT record FROM listings WHERE latitude BETWEEN ? AND ?
                       AND longitude BETWEEN ? AND ?""",
                    (
                        latitude - lat_delta,
                        latitude + lat_delta,
                        longitude - lon_delta,
                        longitude + lon_delta,
                    ),
                ):
                    yield Listing.model_validate_json(record)
