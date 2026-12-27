"""Run one operator-approved fictional education probe through Core and Gateway."""

import asyncio
import json
import os
import time
from types import SimpleNamespace

from ezcare_core.chat import Supervisor
from ezcare_core.knowledge.answers.authorization import Denied, Snapshot
from ezcare_core.knowledge.product_reference import configured
from ezcare_core.knowledge.workspace_index import HOME, PIN


class ProbeAuthorization:
    """Only the local operator's one fixed probe can enter this standalone run."""

    caller = SimpleNamespace(
        bearer="private-operator-probe-capability",
        claims=SimpleNamespace(sub="local-probe-actor", session_id="local-probe-session", email=""),
    )
    expires = int(time.time()) + 120

    async def snapshot(self, caller, profile, **_):
        if caller is not self.caller or profile is not None or time.time() >= self.expires:
            raise Denied
        return Snapshot("fictional-operator-probe", "local-probe", "patient", "aal1", self.expires)


async def main():
    if (
        os.environ.get("EZCARE_PRODUCT_LIVE_AUTHORIZATION") != PIN
        or os.environ.get("EZCARE_PRODUCT_FREE_ONLY") != "1"
    ):
        raise PermissionError(
            "The exact approved workspace permit and free-only confirmation are required."
        )
    factory, runtime = configured()
    if not factory or not runtime:
        raise RuntimeError(
            "The approved pharmacology reference and live provider must be configured."
        )
    agent = factory(None)
    auth = ProbeAuthorization()
    agent.authorization = auth
    try:
        start = time.monotonic()
        before = len(runtime.check()["calls"])
        reply = await Supervisor(knowledge=agent).reply_authorized(
            auth.caller, "What is drug metabolism?"
        )
        emergency = await Supervisor(knowledge=agent).reply_authorized(
            auth.caller, "I cannot breathe. What is drug metabolism?"
        )
        assert emergency.kind == "emergency"
        knowledge = reply.knowledge
        usage = runtime._read()["calls"][before:]
        result = {
            "kind": reply.kind,
            "elapsed_ms": round((time.monotonic() - start) * 1000),
            "status": knowledge.status if knowledge else None,
            "error": knowledge.error.code if knowledge and knowledge.error else None,
            "citations": len(knowledge.citations) if knowledge else 0,
            "answer_format": knowledge.answer.format if knowledge and knowledge.answer else None,
            "provider_calls": usage,
            "deterministic_emergency": True,
        }
        (HOME / "live-operator-probe.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result))
    finally:
        agent.retriever.close()
        await runtime.close()


if __name__ == "__main__":
    asyncio.run(main())
