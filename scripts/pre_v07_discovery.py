"""One operator-run Delhi search under the approved OSM usage limits."""

import asyncio
import json
import math
import time
from urllib.parse import urlencode
from urllib.robotparser import RobotFileParser

import httpx2

from ezcare_core.knowledge.documents import canonical
from ezcare_core.pre_v07.permit import PIN, Permit

ROOT = "https://nominatim.openstreetmap.org"
ROBOTS = ROOT + "/robots.txt"
SEARCH = (
    ROOT
    + "/search?"
    + urlencode(
        {
            "amenity": "hospital",
            "format": "jsonv2",
            "addressdetails": 1,
            "limit": 12,
            "countrycodes": "in",
            "bounded": 1,
            "viewbox": "77.1859,28.6585,77.2475,28.6045",
        }
    )
)
USER_AGENT = "EzCare-Core/0.5.1 (private owner-operated read-only research)"
POLICY = "https://operations.osmfoundation.org/policies/nominatim/"


async def public_get(permit, url, client):
    if url not in {ROBOTS, SEARCH}:
        raise PermissionError("Endpoint outside fixed discovery scope")
    permit.request("discovery", url)
    state, status, size = "unavailable", None, 0
    try:
        async with asyncio.timeout(15), client.stream("GET", url) as response:
            status = response.status_code
            if status == 404 and url == ROBOTS:
                state = "no_robots_file"
                return b""
            if status != 200:
                state = "source_held"
                raise ValueError("Public source rejected the request")
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise ValueError("Encoded response outside this request scope")
            data = bytearray()
            async for block in response.aiter_raw(chunk_size=16384):
                size += len(block)
                permit.charge("discovery", len(block))
                if size > 1024**2:
                    raise ValueError("Discovery response exceeds its page cap")
                data.extend(block)
            state = "received"
            return bytes(data)
    finally:
        permit.outcome(url, state, http_status=status, bytes=size)


def listings(raw, stamp):
    payload = json.loads(raw)
    if not isinstance(payload, list) or len(payload) > 12:
        raise ValueError("Unexpected map result envelope")
    rows = {}
    for item in payload:
        if item.get("type") not in {"hospital", "clinic"} or item.get("osm_type") not in {
            "node",
            "way",
            "relation",
        }:
            continue
        if type(item.get("osm_id")) is not int or item["osm_id"] <= 0:
            continue
        lat, lng = float(item["lat"]), float(item["lon"])
        distance = 111.2 * math.hypot(
            lat - 28.6315, (lng - 77.2167) * math.cos(math.radians(28.6315))
        )
        if not math.isfinite(distance) or distance > 3:
            continue
        source = f"https://www.openstreetmap.org/{item['osm_type']}/{item['osm_id']}"
        name = item.get("name") or ""
        address = item.get("display_name") or ""
        if not isinstance(name, str) or not isinstance(address, str) or not name.strip():
            continue
        rows[source] = {
            "name": name.strip()[:180],
            "address": address.strip()[:350],
            "coordinates": [lat, lng],
            "distance_km": round(distance, 2),
            "source_url": source,
            "retrieved_epoch": stamp,
            "attribution": "OpenStreetMap contributors, ODbL",
            "contact": None,
            "fees": None,
            "availability": None,
            "credentials": None,
        }
    return sorted(rows.values(), key=lambda row: (row["distance_km"], row["source_url"]))


async def main():
    permit = Permit(PIN)
    permit.start("discovery")
    result = {"status": "unavailable", "listings": [], "usage_policy": POLICY}
    try:
        async with httpx2.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            timeout=12,
            headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
        ) as client:
            rules = await public_get(permit, ROBOTS, client)
            if rules:
                text = rules.decode("utf-8-sig")
                robots = RobotFileParser(ROBOTS)
                robots.parse(text.splitlines())
                if "user-agent:" not in text.casefold() or not robots.can_fetch(USER_AGENT, SEARCH):
                    raise PermissionError("Source robots rules hold the search")
            await asyncio.sleep(1)
            raw = await public_get(permit, SEARCH, client)
            result["listings"] = listings(raw, int(time.time()))
            result["status"] = "source_backed" if result["listings"] else "no_usable_listings"
    except Exception as error:
        result["error_class"] = type(error).__name__
    finally:
        (permit.home / "discovery-results.json").write_bytes(canonical(result))
        permit.close("discovery")
        print(json.dumps({"status": result["status"], "listings": len(result["listings"])}))


if __name__ == "__main__":
    asyncio.run(main())
