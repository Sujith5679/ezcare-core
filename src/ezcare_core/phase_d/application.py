"""Phase D uses the same application, authorization, storage and supervisor graph."""

from ..discovery.adapters import OfficialDGHSAdapter, OverpassAdapter
from ..discovery.service import DiscoveryAgent
from ..hybrid_intake import HybridIntakeAgent
from ..private_chat_demo import MockGroq, SimulatedStaff, demo_app
from .knowledge import knowledge
from .medication import RxNormNames
from .public import PublicSources


def application(permit, runtime=None, service=None, **stores):
    from ..documents.fixtures import demo_documents
    from ..medications.fixtures import demo_medication_agent

    owner = service or SimulatedStaff()
    stores.pop("discovery", None)

    def medicine(service):
        value = demo_medication_agent(service, MockGroq())
        if runtime is not None:
            from ..phase_c.application import evidence

            evidence(value.education, runtime)
        value.name_reference = RxNormNames(permit)
        value.aliases += ("aspirin", "acetaminophen", "paracetamol")
        return value

    def documents(service):
        value = demo_documents(service, MockGroq())
        reference = knowledge(service, permit)

        class ReportEducation:
            async def answer(self, caller, question):
                # Only this fixed public topic, never the uploaded report, enters RAG.
                return await reference.answer(
                    caller, {"text": "Reference: explain laboratory monitoring in pharmacology"}
                )

        value.education = ReportEducation()
        return value

    def drafts(service):
        from ..drafts.fixtures import demo_draft_agent

        value = demo_draft_agent(service)
        value.reference_agent = knowledge(service, permit)
        if runtime is not None:
            from ..phase_c.application import evidence

            value.provider = runtime
            evidence(value.evidence, runtime)
        return value

    public = PublicSources(permit)
    discovery = DiscoveryAgent(adapters=(OverpassAdapter(public), OfficialDGHSAdapter(public)))
    discovery.transport = public
    overrides = dict(
        knowledge_factory=lambda service: knowledge(service, permit, runtime),
        medication_factory=medicine,
        document_factory=documents,
        draft_factory=drafts,
        intake_factory=lambda service: HybridIntakeAgent(),
    )
    if runtime is not None:
        from ..phase_c.application import application as live_application

        app = live_application(runtime, owner, overrides=overrides, discovery=discovery, **stores)
    else:
        app = demo_app(owner, intelligence=overrides, discovery=discovery, **stores)
    app.state.phase_d_permit = permit
    return app
