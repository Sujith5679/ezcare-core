"""CC0, invented medication labels and nonmedical facts. No real drug database."""

from datetime import UTC, datetime

from ..knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from ..knowledge.answers.authorization import ApplicationAuthorization
from ..knowledge.documents import canonical, digest
from ..knowledge.evaluation.contracts import Span
from ..knowledge.realtime.contracts import Citation, Context, Evidence, Response
from .contracts import Medicine
from .service import MedicationAgent


def source(document, text, section=1):
    span = Span(
        document=document,
        version="fictional-medication-v1",
        section=section,
        start=0,
        end=len(text),
        sha256=digest(text.encode()),
    )
    context = Context(id=digest(canonical(span.model_dump())), span=span, text=text)
    citation = Citation(
        span=span,
        url="https://example.test/fictional-medication",
        publisher="EzCare fictional medication fixture",
        license="cc0_1_0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        attribution="Invented EzCare development fixture; no real medicine or clinical evidence",
        jurisdiction="fictional",
    )
    return citation, context


def medicines():
    values = []
    for identity, brand, generic, composition, strength, form in (
        ("demo-luma-ten", "DEMO-Luma", "fictionalin-a", ("fictionalin-a",), "10 mg", "tablet"),
        ("demo-luma-twenty", "DEMO-Luma", "fictionalin-a", ("fictionalin-a",), "20 mg", "capsule"),
        (
            "demo-luma-plus",
            "DEMO-Luma Plus",
            "fictionalin-a + fictionalin-b",
            ("fictionalin-a", "fictionalin-b"),
            "10 mg + 5 mg",
            "tablet",
        ),
    ):
        citation, context = source(
            f"synthetic:label:{identity}",
            f"FICTIONAL MEDICINE ONLY. Brand: {brand}; generic/composition: {generic}; strength: {strength}; form: {form}. This is not an actual medicine or prescription.",
        )
        values.append(
            Medicine(
                id=identity,
                brand=brand,
                generic=generic,
                composition=composition,
                strength=strength,
                form=form,
                fictional=True,
                valid_until=datetime(2028, 1, 1, tzinfo=UTC),
                citation=citation,
                context=context,
                education_sources=(f"synthetic:education:{identity}",),
            )
        )
    return tuple(values)


class FictionalReference:
    synthetic = True

    def __init__(self):
        self.records = medicines()

    async def lookup(self, text):
        return self.records

    async def retrieve(self, request, check, deadline, stop):
        await check()
        medicine = next((m for m in self.records if m.id == request.topic), None)
        if (
            medicine is None
            or request.allowed_sources != medicine.education_sources
            or stop.is_set()
        ):
            return Response(outcome="not_authorized")
        # These are invented display-marker properties, never pharmacological statements.
        text = (
            f"FICTIONAL FIXTURE {medicine.id}. Composition terminology: the label lists fictional components, not real active ingredients. "
            "Purpose: an imaginary blue display marker in a software demonstration. "
            "Side effects: a fictional dotted display marker may appear. "
            "Precautions and warnings: the fictional adult display group only; no applicability to people. "
            "Contraindication: the imaginary red display group is excluded in this fixture. "
            "Interaction: the invented amber-marker fixture changes the fictional display. "
            "No human safety, effectiveness or absence of other interactions is established."
        )
        citation, context = source(medicine.education_sources[0], text)
        unit = Evidence(
            id=f"education-{medicine.id}",
            citation=citation,
            matched_spans=(citation.span,),
            context_ids=(context.id,),
        )
        return Response(
            outcome="candidate_evidence",
            evidence=(unit,),
            context=(context,),
            generation="fictional-medication-only",
        )


def demo_medication_agent(service, mock_provider, *, authorization=None):
    reference = FictionalReference()
    authorization = authorization or ApplicationAuthorization(service)
    education = MedicalKnowledgeAgent(
        authorization=authorization,
        retriever=reference,
        topics=tuple(
            Topic(
                id=m.id, name=f"Fictional {m.brand}", aliases=(m.id,), sources=m.education_sources
            )
            for m in reference.records
        ),
        settings=Settings(enabled=True, seconds=10),
        mock_provider=mock_provider,
    )
    return MedicationAgent(
        authorization=authorization,
        reference=reference,
        education=education,
        enabled=True,
        aliases=tuple(
            {name for m in reference.records for name in (m.brand, m.generic, *m.composition)}
        ),
    )
