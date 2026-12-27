"""Check a few approved educational searches and the local Delhi handoff."""

import asyncio
import json
import time
from threading import Event

from ezcare_core.discovery.contracts import Command, Preferences
from ezcare_core.discovery.local_directory import lookup
from ezcare_core.discovery.service import DiscoveryAgent
from ezcare_core.knowledge.product_index import write_atomic
from ezcare_core.knowledge.realtime.contracts import Request
from ezcare_core.knowledge.workspace_index import HOME
from ezcare_core.knowledge.workspace_reference import WorkspaceEvidence


async def main():
    evidence = WorkspaceEvidence()
    topics = {topic.id: topic for topic in evidence.topics}
    rows = []

    async def check():
        return True  # Operator-run evidence probe. No application sessions or patient data.

    try:
        for key, aspects in (
            ("hypertension", ("definition",)),
            ("dengue", ("symptoms",)),
            ("anaemia", ("causes",)),
            ("asthma", ("symptoms",)),
            ("malaria", ("prevention",)),
        ):
            topic = topics[key]
            start = time.monotonic()
            result = await evidence.retrieve(
                Request(
                    query=f"{topic.name} {aspects[0]}",
                    topic=key,
                    allowed_sources=topic.sources,
                    aspects=aspects,
                    seconds=25,
                ),
                check,
                start + 28,
                Event(),
            )
            rows.append(
                {
                    "topic": key,
                    "outcome": result.outcome,
                    "citations": len(result.evidence),
                    "elapsed_ms": round((time.monotonic() - start) * 1000),
                }
            )
    finally:
        evidence.close()
    agent = DiscoveryAgent(directory=lookup, synthetic_allowed=False, adapters=())
    delhi = await agent.handle(
        "Search healthcare listings",
        Command(
            preferences=Preferences(place="delhi", kinds=("hospital",), radius_km=3, live=True)
        ),
    )
    pin = await agent.handle(
        "Search healthcare listings",
        Command(
            preferences=Preferences(
                place="delhi", kinds=("hospital",), radius_km=3, directory_query="110001", live=True
            )
        ),
    )
    result = {
        "retrieval": rows,
        "directory": {"delhi": len(delhi.cards), "pin_110001": len(pin.cards)},
    }
    write_atomic(HOME / "probe-results.json", result)
    print(json.dumps(result))


if __name__ == "__main__":
    asyncio.run(main())
