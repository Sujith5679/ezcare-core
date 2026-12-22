"""Existing genuine-Auth chatbot with separately scoped existing E5 evidence."""

import json
import re

from ..knowledge.answers import MedicalKnowledgeAgent, Settings, Topic
from ..knowledge.answers.authorization import ApplicationAuthorization
from ..knowledge.answers.retrieval import E5Adapter
from ..knowledge.realtime.service import Worker
from ..knowledge.registry import PROJECT_ROOT
from ..knowledge.selection.execution_manifest import python
from ..local_auth import application as existing_application
from ..phase_d.knowledge import LocalSelection, knowledge


def worker(root):
    return Worker(
        root,
        command=[
            str(python()),
            "-u",
            "-I",
            "-B",
            str(PROJECT_ROOT / "scripts/phase_f_bootstrap.py"),
        ],
    )


class SourceRouter:
    synthetic = False

    def __init__(self, *sources, permit):
        self.sources = sources
        # ChatService caps source-bearing history to this exact execution lease.
        self.permit = permit

    def close(self):
        for source in self.sources:
            close = getattr(source, "close", None)
            if close:
                close()


def historical_topics(old):
    sources = tuple(s["source"]["document_id"] for s in old["sources"])
    return tuple(
        Topic(
            id=focus,
            name=focus.replace("_", " ").replace("-", " "),
            aliases=tuple(dict.fromkeys((focus, focus.replace("_", " ").replace("-", " ")))),
            sources=sources,
        )
        for focus in sorted({binding["focus"] for binding in old["bindings"]})
    )


def combined_knowledge(owner, permit, runtime=None, *, worker_factory=worker, lexical_only=False):
    primary = knowledge(owner, permit, runtime)
    old = json.loads(
        (permit.root / "corpus/selection-e31/executable-manifest.json").read_text(encoding="utf-8")
    )
    # A generic prefix must not introduce a second matching topic for a concrete
    # condition. All substantive pharmacology aliases remain available.
    primary.topics = tuple(
        topic.model_copy(update={"aliases": tuple(a for a in topic.aliases if a != "reference")})
        for topic in primary.topics
    )
    topics = historical_topics(old)
    adapter = E5Adapter(permit.root, worker_factory=worker_factory)
    secondary = MedicalKnowledgeAgent(
        authorization=ApplicationAuthorization(owner),
        retriever=adapter,
        topics=topics,
        settings=Settings(
            enabled=True,
            real_retrieval_authorized=True,
            allow_reference_context=True,
            provider="local_reference",
            model_id="deterministic-source-selector-v1",
            allowed_models={"deterministic-source-selector-v1"},
            max_input_tokens=16384,
            seconds=60,
            context_characters=24000,
            max_sources=3,
            retrieval_method="lexical" if lexical_only else "corrective",
        ),
        mock_provider=LocalSelection(),
    )
    secondary.reference_warnings = (
        "Historical candidate evidence; independent clinical judgment and India applicability remain unvalidated. No real clinical use.",
    )

    class Combined:
        settings = secondary.settings
        topics = (*primary.topics, *secondary.topics)
        retriever = SourceRouter(primary.retriever, adapter, permit=permit)

        async def answer(self, caller, question):
            permit.check()
            selected = (
                secondary
                if any(
                    re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", question["text"], re.I)
                    for t in secondary.topics
                    for alias in t.aliases
                )
                else primary
            )
            result = await selected.answer(caller, question)
            permit.check()
            return result

    return Combined()


def application(permit, runtime=None):
    permit.check()
    return existing_application(
        runtime,
        intelligence={
            "knowledge_factory": lambda owner: combined_knowledge(owner, permit, runtime)
        },
    )
