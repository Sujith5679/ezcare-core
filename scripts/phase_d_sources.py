"""Owner-authorized, one-shot Phase D source acquisition and real discovery probe."""

import argparse
import asyncio
import json
import sys

from ezcare_core.discovery.adapters import (
    OfficialDGHSAdapter,
    OverpassAdapter,
)
from ezcare_core.discovery.contracts import Command, Preferences
from ezcare_core.discovery.service import DiscoveryAgent
from ezcare_core.phase_d.permit import Permit
from ezcare_core.phase_d.public import PublicSources


async def execute(args):
    permit = Permit(args.authorization_sha256)
    public = PublicSources(permit)
    results = {}
    urls = [r["url"] for r in permit.policy["public_network"]["requests"]]
    for url in urls:
        if "rxnav" not in url and not url.endswith("/api/status"):
            continue
        name = (
            "overpass-status.txt"
            if url.endswith("/api/status")
            else "rxnorm-" + (url.split("name=", 1)[1] if "name=" in url else "version") + ".json"
        )
        try:
            body = await public.fetch(url, limit=1024**2)
            public.retain(name, body, url=url)
            results[name] = "retained"
        except (ValueError, OSError):
            results[name] = "unavailable; inspect finite diagnostics"
    agent = DiscoveryAgent(adapters=(OverpassAdapter(public), OfficialDGHSAdapter(public)))
    agent.transport = public
    discovery = await agent.handle(
        "Find hospitals near Connaught Place within 3 km",
        Command(
            preferences=Preferences(
                place="connaught_place", radius_km=3, kinds=("hospital",), live=True
            )
        ),
    )
    results["discovery_status"] = discovery.status
    results["real_listings"] = len(discovery.cards)
    # Public listings/provenance only. No actor, profile, chat or clinical records.
    (permit.home / "discovery-results.json").write_text(
        discovery.model_dump_json(indent=2), encoding="utf-8"
    )
    results["requests"] = len(permit.read()["public_requests"])
    results["bytes"] = permit.read()["public_bytes"]
    (permit.home / "source-results.json").write_text(
        json.dumps(results, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization-sha256", required=True)
    args = parser.parse_args()
    asyncio.run(execute(args))


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(json.dumps({"status": "incomplete", "error_type": type(error).__name__}))
        sys.exit(2)
