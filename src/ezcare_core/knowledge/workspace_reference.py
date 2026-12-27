"""Authorized offline routing across the existing educational collections."""

import json
import re
import time

from filelock import FileLock

from .answers import MedicalKnowledgeAgent, Settings, Topic
from .answers.grounding import question_block
from .answers.retrieval import E5Adapter
from .product_index import DATA, readonly, write_atomic
from .realtime.contracts import Response
from .realtime.service import Worker
from .registry import PROJECT_ROOT
from .selection.execution_manifest import python
from .workspace_index import HOME, PIN, active, policy, verify_registry

ALIASES = {
    "anaemia": ("anemia",),
    "diarrhoea": ("diarrhoea",),
    "hypertension": ("hypertension",),
    "urinary-tract-infections": ("uti", "urinary tract infections"),
    "allergies": ("allergy",),
    "skin-infections": ("skin infection",),
}


class WorkspaceEvidence:
    synthetic = False

    def __init__(self):
        path, info = active()
        self.generation = info["generation"]
        self.scope = policy()["reference"]
        verify_registry(self.scope)
        self.path = HOME / "expanded-usage.json"
        self.lock = FileLock(HOME / "expanded-usage.lock", timeout=1)
        with readonly(path) as db:
            self.topics = tuple(
                Topic(
                    id=key,
                    name=name,
                    aliases=tuple(dict.fromkeys((name.lower(), *ALIASES.get(key, ())))),
                    sources=tuple(
                        doc
                        for (doc,) in db.execute(
                            "SELECT DISTINCT e.document FROM evidence e JOIN associations a ON e.id=a.id WHERE a.topic=? ORDER BY 1",
                            (key,),
                        )
                    ),
                )
                for key, name in db.execute(
                    "SELECT DISTINCT t.id,t.label FROM topics t JOIN associations a ON a.topic=t.id ORDER BY t.id"
                )
            )
        self.worker = E5Adapter(
            DATA,
            worker_factory=lambda root: Worker(
                root,
                command=[
                    str(python()),
                    "-u",
                    "-I",
                    "-B",
                    str(PROJECT_ROOT / "scripts/product_retrieval_worker.py"),
                    "--expanded",
                ],
            ),
        )

    def reserve(self):
        with self.lock:
            _, info = active()
            if info["generation"] != self.generation:
                raise PermissionError("The active index changed. Restart to select it.")
            value = (
                json.loads(self.path.read_bytes())
                if self.path.is_file()
                else {"authorization": PIN, "searches": 0, "dense": 0}
            )
            if (
                value["authorization"] != PIN
                or value["searches"] >= self.scope["max_local_searches"]
            ):
                raise PermissionError("The bounded local search budget was spent.")
            value["searches"] += 1
            dense = value["dense"] < self.scope["max_query_embeddings"]
            value["dense"] += int(dense)
            write_atomic(self.path, value)
            return dense

    async def retrieve(self, request, check, deadline, stop):
        if stop.is_set() or time.monotonic() >= deadline:
            return Response(outcome="cancelled" if stop.is_set() else "timeout")
        await check()
        bounded = request.model_copy(
            update={
                "method": "corrective" if self.reserve() else "lexical",
                "seconds": min(25, request.seconds),
            }
        )
        result = await self.worker.retrieve(bounded, check, deadline, stop)
        await check()
        if result.outcome == "candidate_evidence" and result.generation != self.generation:
            return Response(outcome="unavailable")
        return result

    def validate_answer(self, answer):
        verify_registry(self.scope)
        path, info = active()
        if info["generation"] != self.generation:
            raise PermissionError("The active reference generation changed.")
        with readonly(path) as db:
            for item in answer.citations:
                cite = item.citation
                span = cite.span
                rows = (
                    json.loads(raw)
                    for (raw,) in db.execute(
                        "SELECT packet FROM evidence WHERE document=?", (span.document,)
                    )
                )
                if not any(
                    (
                        r["source"]["source_version"],
                        r["section"],
                        r["start"],
                        r["end"],
                        r["span_hash"],
                        r["source_url"],
                    )
                    == (span.version, span.section, span.start, span.end, span.sha256, cite.url)
                    for r in rows
                ):
                    raise PermissionError(
                        "The citation is outside the approved expanded reference."
                    )

    def close(self):
        self.worker.close()


def education_question(text, topics):
    clean = " ".join(text.lower().split()).rstrip("?.!")
    if question_block(clean):
        return None
    matched = [topic for topic in topics if any(re.search(
        rf"(?<!\w){re.escape(alias.casefold())}(?!\w)", clean
    ) for alias in topic.aliases)]
    if len(matched) != 1:
        return None
    topic = matched[0]
    if any(clean == alias.casefold() for alias in topic.aliases):
        return f"What is {topic.name}?"
    aspect = next((label for cue, label in (
        (r"\b(?:symptoms?|signs)\b", "symptoms"), (r"\b(?:causes?|risk factors?)\b", "causes"),
        (r"\bprevent\w*\b", "prevention"), (r"\b(?:test|tests|testing)\b", "tests"),
    ) if re.search(cue, clean)), None)
    if aspect and (re.search(r"\b(?:what|which|explain|about|list|describe|common)\b", clean)
                   or clean.endswith(aspect)):
        return f"What are the {aspect} of {topic.name}?"
    if re.search(r"\b(?:what is|what are|explain|tell me about|define|meaning of|understand|learn about)\b", clean):
        return f"What is {topic.name}?"
    return None


class CombinedReference:
    public_education = True
    synthetic = False

    def __init__(self, base, expanded):
        self.base, self.expanded = base, expanded
        self.topics = (*(base.topics if base else ()), *expanded.topics)
        self.settings = expanded.settings
        self.retriever = self

    def educational_question(self, message):
        return (
            self.base.educational_question(message) if self.base else None
        ) or education_question(message, self.expanded.topics)

    async def answer(self, caller, question):
        reference = (
            self.base
            if self.base and self.base.educational_question(question["text"])
            else self.expanded
        )
        return await reference.answer(caller, question)

    def validate_answer(self, answer):
        if self.base and all(
            item.citation.span.document in self.base.retriever.documents
            for item in answer.citations
        ):
            return self.base.retriever.validate_answer(answer)
        return self.expanded.retriever.validate_answer(answer)

    def close(self):
        self.expanded.retriever.close()
        if self.base:
            self.base.retriever.close()


def expand_factory(base):
    if not (HOME / "reference-active.json").is_file():
        return base
    expanded = WorkspaceEvidence()
    from ..phase_d.knowledge import LocalSelection
    from .product_reference import EducationAuthorization

    def factory(owner):
        agent = MedicalKnowledgeAgent(
            authorization=EducationAuthorization(owner, synthetic_only=False),
            retriever=expanded,
            topics=expanded.topics,
            settings=Settings(
                enabled=True,
                real_retrieval_authorized=True,
                allow_reference_context=True,
                provider="local_reference",
                model_id="deterministic-source-selector-v1",
                allowed_models={"deterministic-source-selector-v1"},
                max_input_tokens=16384,
                max_sources=3,
                context_characters=24000,
                seconds=38,
            ),
            mock_provider=LocalSelection(),
        )
        agent.reference_warnings = (
            "Educational source excerpts. Individual and India-specific clinical applicability are unassessed.",
        )
        agent.answer_limitations = ("General health education. Source context and independent clinical review matter.",)
        return CombinedReference(base(owner) if base else None, agent)

    return factory
