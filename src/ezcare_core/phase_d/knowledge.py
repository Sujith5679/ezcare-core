"""Register real source retrieval in the existing finite knowledge graph, offline first."""

from ezcare_gateway import ProviderResult

from ..knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from ..knowledge.answers.authorization import ApplicationAuthorization
from .retrieval import StagedEvidence
from .synthesis import Explainer


class LocalSelection:
    name = "local_reference"

    def prepare(self, request, settings):
        async def invoke(seconds):
            return ProviderResult(
                {
                    "disposition": "answer" if request.context else "insufficient",
                    "evidence_ids": [c.id for c in request.context],
                }
            )

        return invoke


def knowledge(owner, permit, runtime=None):
    retriever = StagedEvidence(permit)
    settings = Settings(
        enabled=True,
        real_retrieval_authorized=True,
        allow_reference_context=True,
        provider="local_reference",
        model_id="deterministic-source-selector-v1",
        allowed_models={"deterministic-source-selector-v1"},
        max_input_tokens=16384,
        max_sources=3,
        context_characters=24000,
        seconds=45,
    )
    agent = MedicalKnowledgeAgent(
        authorization=ApplicationAuthorization(owner),
        retriever=retriever,
        topics=(
            Topic(
                id="permitted-pharmacology",
                name="Permitted nursing pharmacology education",
                aliases=(
                    "pharmacology",
                    "absorption",
                    "pharmacokinetics",
                    "metabolism",
                    "excretion",
                    "adverse effects",
                    "medication",
                    "medicine",
                    "drug",
                    "reference",
                    "report-terminology",
                    "distribution",
                ),
                sources=tuple(retriever.documents),
            ),
        ),
        settings=settings,
        mock_provider=LocalSelection(),
    )
    if runtime is not None and runtime.share_sources:
        agent.explainer = Explainer(runtime, retriever)
    agent.reference_warnings = (
        "Canadian nursing textbook reference, not India-specific guidance. Currency, clinical validity and applicability are unassessed; broad specialty coverage remains incomplete.",
    )
    return agent
