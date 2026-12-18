"""Wire live providers into the existing private app and existing source/authorization guards."""

from contextlib import asynccontextmanager

from ..knowledge.answers.contracts import Settings
from ..knowledge.answers.gateway import GatewayAnswers
from ..private_chat_demo import demo_agent, demo_app
from .conversation import LiveAI
from .fixtures import OriginalEvidence


def evidence(agent, runtime):
    settings = Settings.model_validate(
        agent.settings.model_dump()
        | dict(
            live_provider_authorized=True,
            model_id=runtime.model,
            allowed_models={runtime.model},
            seconds=30,
            provider_timeout_ms=10000,
            max_output_tokens=512,
        )
    )
    agent.settings = settings
    agent.gateway = GatewayAnswers(settings, provider_factory=runtime.factory)
    return agent


def application(runtime, service=None, *, overrides=None, **stores):
    # Keep the same app, fixture scanners, original CC0 evidence, roles and consent services.
    from ..documents.fixtures import demo_documents
    from ..drafts.fixtures import demo_draft_agent
    from ..medications.fixtures import demo_medication_agent
    from ..private_chat_demo import MockGroq

    def medicine(owner):
        value = demo_medication_agent(owner, MockGroq())
        evidence(value.education, runtime)
        return value

    def documents(owner):
        value = demo_documents(owner, MockGroq())
        evidence(value.education, runtime)
        evidence(value.medication.education, runtime)
        return value

    def drafts(owner):
        value = demo_draft_agent(owner)
        value.provider = runtime
        evidence(value.evidence, runtime)
        return value

    def knowledge(owner):
        value = demo_agent(owner)
        value.retriever = OriginalEvidence()
        return evidence(value, runtime)

    app = demo_app(
        service,
        **stores,
        intelligence=dict(
            chat_provider=runtime,
            knowledge_factory=knowledge,
            medication_factory=medicine,
            document_factory=documents,
            draft_factory=drafts,
        )
        | (overrides or {}),
    )
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        try:
            async with original(app):
                app.state.chat._supervisor._ai = LiveAI(runtime)
                app.state.chat._supervisor.live = True
                # Rebuild once with the explicit live task adapter, preserving every graph edge.
                from ..orchestration.graph import build_graph

                app.state.chat._supervisor._graph = build_graph(
                    app.state.chat._supervisor, app.state.chat._supervisor._ai
                )
                app.state.chat._supervisor.intake.provider = runtime
                yield
        finally:
            await runtime.close()

    app.router.lifespan_context = lifespan
    return app
