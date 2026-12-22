"""Exercise the extracted graph's clinician-only draft handoff without database/provider I/O."""

import asyncio
from types import SimpleNamespace

from ezcare_core.chat import ChatRun, Supervisor


def test_extracted_draft_node_preserves_abstention_and_no_patient_delivery():
    class OfflineDraft:
        async def generate(self, *args):
            return {"missing": ("SYNTHETIC evidence missing",), "uncertainty": ("Fixture only",)}

    supervisor = Supervisor(draft_agent=OfflineDraft())
    run = SimpleNamespace(intake=None, memory=None, reports=(), triage=None)

    async def check():
        return await supervisor._graph.ainvoke(
            {"urgent": False, "cues": (), "topic": None, "draft_requested": True},
            context=ChatRun(draft=run),
            config={"recursion_limit": 8, "callbacks": []},
        )

    result = asyncio.run(check())["reply"]
    assert result.kind == "clinical_draft" and result.draft.status == "abstained"
    assert result.draft.reference is None and result.draft.patient_delivery_enabled is False
