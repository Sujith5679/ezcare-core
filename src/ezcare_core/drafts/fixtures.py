"""CC0 fictional clinical proposals; display markers are not human illnesses or care."""

from ..knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from ..knowledge.answers.authorization import ApplicationAuthorization
from ..knowledge.documents import canonical, digest
from ..knowledge.evaluation.contracts import Span
from ..knowledge.realtime.contracts import Citation, Context, Evidence, Response

TOPIC = "fictional-marker-v1"
VERSION = "fictional-draft-evidence-v1"
CATALOG = {
    "pattern_alpha": (
        "differential",
        "fictional-marker-v1 SYNTHETIC differential consideration: fictional display Pattern Alpha. A reported SYNTHETIC blue marker and user-confirmed DemoMarkerA transcription are fixture matches only; they do not establish a human diagnosis or distinguish Alpha from Beta.",
    ),
    "pattern_beta": (
        "differential",
        "fictional-marker-v1 SYNTHETIC differential consideration: fictional display Pattern Beta. The same fixture markers also permit Beta; no cause, probability, ranking or confirmed diagnosis is established.",
    ),
    "mock_panel": (
        "mock_investigation",
        "fictional-marker-v1 MOCK investigation proposal: fictional display-marker reconciliation panel for future clinician review. This imaginary panel is not a real test or an order; no procedure is executable.",
    ),
    "mock_care": (
        "mock_treatment",
        "fictional-marker-v1 MOCK treatment proposal: imaginary display-care placeholder for future clinician review only. This is a nonmedical software scenario without any real-world action.",
    ),
}


def catalog_sha():
    return digest(canonical({"version": VERSION, "catalog": CATALOG}))


class DraftReference:
    synthetic = True

    async def retrieve(self, request, check, deadline, stop):
        await check()
        if (
            stop.is_set()
            or request.topic != TOPIC
            or request.allowed_sources != ("synthetic:draft-reference",)
        ):
            return Response(outcome="not_authorized")
        evidence, contexts = [], []
        for section, (key, (_, text)) in enumerate(CATALOG.items(), 1):
            span = Span(
                document="synthetic:draft-reference",
                version=VERSION,
                section=section,
                start=0,
                end=len(text),
                sha256=digest(text.encode()),
            )
            context = Context(id=digest(canonical(span.model_dump())), span=span, text=text)
            citation = Citation(
                span=span,
                url="https://example.test/fictional-draft-reference",
                publisher="EzCare fictional draft fixture",
                license="cc0_1_0",
                license_url="https://creativecommons.org/publicdomain/zero/1.0/",
                attribution="Invented software-only differential and proposal fixture; no clinical evidence",
                jurisdiction="fictional",
            )
            evidence.append(
                Evidence(
                    id=key, citation=citation, matched_spans=(span,), context_ids=(context.id,)
                )
            )
            contexts.append(context)
        return Response(
            outcome="candidate_evidence",
            evidence=tuple(evidence),
            context=tuple(contexts),
            generation=VERSION,
        )


class OfflineEvidenceProvider:
    name = "groq"

    def prepare(self, request, settings):
        from ezcare_gateway import ProviderResult

        async def invoke(_remaining):
            return ProviderResult(
                {"disposition": "answer", "evidence_ids": [c.id for c in request.context]}
            )

        return invoke


def demo_draft_agent(service):
    from .agent import ClinicalDraftAgent, OfflineDraftProvider

    evidence = MedicalKnowledgeAgent(
        authorization=ApplicationAuthorization(service),
        retriever=DraftReference(),
        topics=(
            Topic(
                id=TOPIC,
                name="Fictional clinical draft reference",
                aliases=(TOPIC,),
                sources=("synthetic:draft-reference",),
            ),
        ),
        settings=Settings(
            enabled=True, seconds=4, max_sources=4, max_input_tokens=16384, max_output_tokens=512
        ),
        mock_provider=OfflineEvidenceProvider(),
    )
    return ClinicalDraftAgent(evidence=evidence, provider=OfflineDraftProvider())
