"""Read-only product discovery snapshot with durable, one-use acquisition bounds."""

import asyncio
import json
import time

from filelock import FileLock

from ..knowledge.documents import digest
from ..knowledge.product_index import HOME, PIN, policy, write_atomic
from ..knowledge.selection.execution_manifest import file_hash
from ..phase_d.permit import Permit
from ..phase_d.public import PublicSources
from .adapters import OverpassAdapter, PublicQuery
from .contracts import Listing
from .official_html import DIRECTORY, official_html_records

QUERY = PublicQuery(28.6315, 77.2167, 3, ("hospital",))
ROBOTS = "https://health.delhi.gov.in/robots.txt"
ENDPOINT = "https://overpass.private.coffee/api/interpreter"
STATUS = "https://overpass.private.coffee/api/status"
REPORT = HOME / "discovery" / "results.json"


def discovery_policy():
    current = policy()["discovery"]
    if current["requests"] != [ROBOTS, DIRECTORY, STATUS, ENDPOINT]:
        raise PermissionError("Discovery endpoints changed.")
    return {
        "duration_seconds": current["duration_seconds"],
        "public_network": {
            "max_bytes": current["max_bytes"],
            "timeout_seconds": 15,
            "requests": [
                {"url": ROBOTS, "method": "GET"},
                {"url": DIRECTORY, "method": "GET", "only_if_robots_permits": True},
                {"url": STATUS, "method": "GET"},
                {
                    "url": ENDPOINT,
                    "method": "POST",
                    "scope": {
                        "latitude": QUERY.latitude,
                        "longitude": QUERY.longitude,
                        "radius_km": QUERY.radius_km,
                        "kinds": list(QUERY.kinds),
                    },
                },
            ],
        },
    }


class ProductDiscoveryPermit(Permit):
    pin = PIN
    default_home = REPORT.parent
    load_policy = staticmethod(discovery_policy)


async def capture(authorization):
    permit = ProductDiscoveryPermit(authorization)
    with FileLock(permit.home / "capture.lock", timeout=0):
        permit.check()
        return await capture_scoped(permit)


async def capture_scoped(permit):
    sources = PublicSources(permit)
    findings = {}
    rows = []
    try:
        try:
            await sources.fetch(ROBOTS)
            raw = await sources.fetch(DIRECTORY, accept="text/html", limit=2 * 1024**2)
            findings["directory_sha256"] = digest(raw)
            # Confirm the source layout; retain only the manual link while reuse rights remain unreviewed.
            findings["directory_rows_recognized"] = len(
                official_html_records(raw, int(time.time()))
            )
        except (ValueError, OSError) as error:
            findings["directory_failure"] = type(error).__name__
        try:
            status = await sources.fetch(STATUS, limit=32768, accept="text/plain")
            findings["status_sha256"] = digest(status)
            rows = await OverpassAdapter(sources, endpoint=ENDPOINT).search(QUERY)
        except (ValueError, OSError) as error:
            findings["map_failure"] = type(error).__name__
        findings.update(
            authorization=PIN,
            sources=sources.diagnostics,
            saved_at=int(time.time()),
            listings=[row.model_dump(mode="json") for row in rows],
        )
        write_atomic(REPORT, findings)
        return {
            "public_listings": len(rows),
            "directory_rows": findings.get("directory_rows_recognized", 0),
        }
    finally:
        with permit.lock:
            receipt = permit.read()
            receipt.update(closed=True, closed_epoch=time.time())
            if REPORT.is_file():
                receipt["results_sha256"] = file_hash(REPORT)
            permit.save(receipt)


def saved_listings(query):
    if query != QUERY or not REPORT.is_file():
        return []
    try:
        data = REPORT.read_bytes()
        receipt = json.loads((REPORT.parent / "operations.json").read_bytes())
        if receipt.get("pin") != PIN or not receipt.get("closed") or receipt.get("results_sha256") != digest(data):
            return []
        value = json.loads(data)
        if value["authorization"] != PIN or not 0 <= time.time() - value["saved_at"] <= 7 * 86400:
            return []
        rows = [Listing.model_validate(row) for row in value["listings"][:64]]
        return [
            row for row in rows if all(source.origin == "openstreetmap" for source in row.sources)
        ]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def run(authorization):
    return asyncio.run(capture(authorization))
