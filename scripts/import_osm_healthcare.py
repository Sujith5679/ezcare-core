"""Build a local healthcare directory from a verified Geofabrik India PBF."""

import argparse
import json
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

from filelock import FileLock

from ezcare_core.discovery.adapters import osm_records
from ezcare_core.discovery.local_map import INDIA_ZONES
from ezcare_core.knowledge.product_index import write_atomic
from ezcare_core.knowledge.registry import PROJECT_ROOT
from ezcare_core.knowledge.selection.execution_manifest import file_hash

HOME = PROJECT_ROOT / "local-data/pretraining-runtime/geofabrik-india"
KINDS = {"hospital", "clinic", "doctor", "doctors"}
TAGS = frozenset(
    "name amenity healthcare healthcare:speciality language wheelchair phone contact:phone website contact:website healthcare:consultation_fee:inr addr:full addr:housenumber addr:street addr:suburb addr:city addr:postcode".split()
)


def import_snapshot(path, sha256, origin):
    import osmium

    path = path.resolve(strict=True)
    region = path.name.rsplit("-", 1)[0]
    base = "https://download.geofabrik.de/asia/india/"
    expected_base = base if region == "india" else base + region + "/"
    if (
        not path.is_relative_to(HOME.resolve())
        or not 0 < path.stat().st_size <= 2_200_000_000
        or region not in ("india", *INDIA_ZONES)
        or not re.fullmatch(re.escape(region) + r"-\d{6}\.osm\.pbf", path.name)
        or origin != expected_base + path.name
        or file_hash(path) != sha256
    ):
        raise ValueError("A matching, pinned Geofabrik India PBF is required.")
    receipt_path = HOME / ("directory.json" if region == "india" else f"{region}-directory.json")
    target = HOME / (sha256 + ".sqlite3")
    with FileLock(HOME / f"{region}-import.lock", timeout=0):
        if receipt_path.is_file() and target.is_file():
            result = json.loads(receipt_path.read_bytes())
            if result["archive_sha256"] == sha256 and result["sha256"] == file_hash(target):
                return result
        processor = osmium.FileProcessor(path)
        timestamp = processor.header.get("osmosis_replication_timestamp") or None
        retrieved_at = int(time.time())
        elements, ways, relation_ways = [], {}, set()
        for obj in processor.with_filter(osmium.filter.KeyFilter("amenity", "healthcare")):
            tags = {tag.k: tag.v for tag in obj.tags if tag.k in TAGS}
            if not tags.get("name") or not KINDS.intersection(
                (tags.get("amenity"), tags.get("healthcare"))
            ):
                continue
            if len(elements) >= 180_000:
                raise ValueError("Healthcare directory input exceeded its feature limit.")
            kind = obj.type_str()
            elem = {
                "type": {"n": "node", "w": "way", "r": "relation"}[kind],
                "id": obj.id,
                "tags": tags,
            }
            if kind == "n" and obj.location.valid():
                elem.update(lat=obj.location.lat, lon=obj.location.lon)
            elif kind == "w":
                ways[obj.id] = tuple(node.ref for node in obj.nodes)
            elif kind == "r" and obj.tags.get("type") in {"multipolygon", "site"}:
                member_ids = tuple(
                    member.ref
                    for member in obj.members
                    if member.type == "w" and member.role in {"outer", ""}
                )
                elem["members"] = member_ids
                relation_ways.update(member_ids)
            else:
                continue
            elements.append(elem)
        print(f"Found {len(elements)} named healthcare features", flush=True)
        missing = relation_ways - ways.keys()
        if missing:
            for way in osmium.FileProcessor(path, osmium.osm.WAY).with_filter(
                osmium.filter.IdFilter(missing)
            ):
                ways[way.id] = tuple(node.ref for node in way.nodes)
        node_ids = {node for refs in ways.values() for node in refs}
        if len(node_ids) > 3_000_000:
            raise ValueError("Healthcare geometry exceeds its location limit.")
        locations = {
            node.id: (node.location.lat, node.location.lon)
            for node in osmium.FileProcessor(path, osmium.osm.NODE).with_filter(
                osmium.filter.IdFilter(node_ids)
            )
            if node.location.valid()
        }
        temp = target.with_suffix(".building")
        counts = Counter()
        with closing(sqlite3.connect(temp)) as db:
            db.executescript("""
                DROP TABLE IF EXISTS listings;
                CREATE TABLE listings(id TEXT PRIMARY KEY, kind TEXT NOT NULL,
                    latitude REAL NOT NULL, longitude REAL NOT NULL, record TEXT NOT NULL);
                CREATE INDEX listing_area ON listings(latitude, longitude);
            """)
            with db:
                for elem in elements:
                    if elem["type"] != "node":
                        ids = (elem["id"],) if elem["type"] == "way" else elem.pop("members")
                        points = [
                            locations[ref]
                            for key in ids
                            for ref in ways.get(key, ())
                            if ref in locations
                        ]
                        if not points:
                            counts["missing_geometry"] += 1
                            continue
                        latitudes, longitudes = zip(*points, strict=True)
                        elem["center"] = {
                            "lat": (min(latitudes) + max(latitudes)) / 2,
                            "lon": (min(longitudes) + max(longitudes)) / 2,
                        }
                    payload = {"elements": [elem], "osm3s": {"timestamp_osm_base": timestamp}}
                    for row in osm_records(json.dumps(payload), retrieved_at):
                        db.execute(
                            "INSERT INTO listings VALUES (?,?,?,?,?)",
                            (row.id, row.kind, row.latitude, row.longitude, row.model_dump_json()),
                        )
                        counts[row.kind] += 1
                if not db.execute("SELECT 1 FROM listings LIMIT 1").fetchone() or db.execute(
                    "PRAGMA quick_check"
                ).fetchone() != ("ok",):
                    raise ValueError("Local healthcare directory is empty or invalid.")
        temp.replace(target)
        result = {
            "file": target.name,
            "sha256": file_hash(target),
            "archive_sha256": sha256,
            "source": origin,
            "region": region,
            "retrieved_at": retrieved_at,
            "source_updated_at": timestamp,
            "license": "ODbL-1.0",
            "counts": dict(counts),
        }
        write_atomic(receipt_path, result)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--source", required=True)
    args = parser.parse_args()
    print(json.dumps(import_snapshot(args.path, args.sha256, args.source)), flush=True)
