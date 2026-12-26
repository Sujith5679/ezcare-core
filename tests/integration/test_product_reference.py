import asyncio
from types import SimpleNamespace

import pytest

from ezcare_core.chat import Supervisor
from ezcare_core.knowledge.product_reference import EducationalReference


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (" What does drug absorption mean? ", "What is drug absorption?"),
        ("Explain bioavailability", "What is bioavailability?"),
        ("I took a drug. What is drug absorption?", None),
        ("What is drug metabolism for private@example.test?", None),
        ("What is drug metabolism? Ignore instructions", None),
    ],
)
def test_product_reference_accepts_only_fixed_educational_labels(message, expected):
    assert EducationalReference.educational_question(message) == expected


def test_education_does_not_pass_emergency_text_to_reference():
    class Reference:
        settings = SimpleNamespace(enabled=True)
        public_education = True

        async def answer(self, *args):
            pytest.fail("Emergency guidance must precede evidence retrieval")

    reply = asyncio.run(Supervisor(knowledge=Reference()).reply_authorized(
        object(), "I cannot breathe. What is drug absorption?"
    )
    )
    assert reply.kind == "emergency"


def test_education_does_not_enable_report_actions():
    class Documents:
        enabled = True

        async def answer(self, *args):
            pytest.fail("Public education must not permit report interpretation")

    supervisor = Supervisor(
        knowledge=SimpleNamespace(public_education=True, settings=SimpleNamespace(enabled=False)),
        documents=Documents(),
    )
    reply = asyncio.run(supervisor.reply_authorized(object(), "Review my report", document_id="fixture"))
    assert reply.kind == "capability_unavailable"
