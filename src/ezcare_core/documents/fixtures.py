"""Only known generated synthetic files; actual parser/OCR, mocked terminology provider."""

import json
from pathlib import Path

from ..knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from ..knowledge.answers.authorization import ApplicationAuthorization
from ..knowledge.realtime.contracts import Evidence, Response
from ..medications.fixtures import demo_medication_agent, source
from .service import DocumentService, SyntheticAllowlist


class TerminologyReference:
    synthetic = True

    async def retrieve(self, request, check, deadline, stop):
        await check()
        if stop.is_set() or request.allowed_sources != ("synthetic:report-terminology",):
            return Response(outcome="not_authorized")
        citation, context = source(
            "synthetic:report-terminology",
            "FICTIONAL report-terminology fixture. A report reference range is a source-provided comparison interval. Demo markers and units here describe fictional software values only. A value outside this fictional interval does not establish a diagnosis, cause or treatment. Missing or unreadable source fields remain unknown. No medical validity or human applicability is established.",
        )
        evidence = Evidence(
            id="report-terminology",
            citation=citation,
            matched_spans=(citation.span,),
            context_ids=(context.id,),
        )
        return Response(
            outcome="candidate_evidence",
            evidence=(evidence,),
            context=(context,),
            generation="synthetic-report-only",
        )


def demo_documents(service, provider):
    root = Path(__file__).resolve().parents[3] / "local-data"
    manifest_path = root / "document-fixtures/manifest.json"
    manifest = json.loads(manifest_path.read_bytes()) if manifest_path.is_file() else {"sha256": {}}
    authorization = ApplicationAuthorization(service)
    education = MedicalKnowledgeAgent(
        authorization=authorization,
        retriever=TerminologyReference(),
        topics=(
            Topic(
                id="report-terminology",
                name="Fictional report terminology",
                aliases=("report-terminology",),
                sources=("synthetic:report-terminology",),
            ),
        ),
        settings=Settings(enabled=True, seconds=10),
        mock_provider=provider,
    )
    return DocumentService(
        authorization=authorization,
        root=root,
        scanner=SyntheticAllowlist(manifest["sha256"].values()),
        education=education,
        medication=demo_medication_agent(service, provider),
        enabled=True,
    )
