"""Original CC0 fictional source for the Phase C provider demonstration, not clinical evidence."""

from ..knowledge.documents import canonical, digest
from ..knowledge.evaluation.contracts import Span
from ..knowledge.realtime.contracts import Citation, Context, Evidence, Response

TEXT = "FICTIONAL Phase C learning card. In the synthetic adult vignette, a blue marker is reported after missed rest. This invented association is uncertain and has no human medical meaning. In this fictional fixture, asthma is a catalogue term only. Missing information cannot establish recovery or a diagnosis."


class OriginalEvidence:
    synthetic = True

    async def retrieve(self, request, check, deadline, stop):
        await check()
        if stop.is_set() or request.allowed_sources != ("synthetic:asthma",):
            return Response(outcome="not_authorized")
        if "missing evidence" in request.query.casefold():
            return Response(outcome="missing_evidence")
        span = Span(
            document="synthetic:asthma",
            version="phase-c-original-cc0-v1",
            section=1,
            start=0,
            end=len(TEXT),
            sha256=digest(TEXT.encode()),
        )
        context = Context(id=digest(canonical(span.model_dump())), span=span, text=TEXT)
        citation = Citation(
            span=span,
            url="https://example.test/phase-c-original-learning-card",
            publisher="EzCare original fictional learning card",
            license="cc0_1_0",
            license_url="https://creativecommons.org/publicdomain/zero/1.0/",
            attribution="Original EzCare Phase C synthetic fixture, CC0; no clinical validity",
            jurisdiction="fictional",
        )
        return Response(
            outcome="candidate_evidence",
            evidence=(
                Evidence(
                    id="phase-c-card",
                    citation=citation,
                    matched_spans=(span,),
                    context_ids=(context.id,),
                ),
            ),
            context=(context,),
            generation="phase-c-original-cc0-v1",
        )
