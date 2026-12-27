"""Run the acquired evidence index through the existing offline E5 protocol."""

import json
import re
import time

from .answers import MedicalKnowledgeAgent, Settings, Topic
from .answers.grounding import question_block
from .answers.retrieval import E5Adapter
from .documents import canonical, digest
from .evaluation.contracts import Span
from .integrated_index import active, paragraphs
from .integrated_policy import authorized_local, policy
from .product_index import DATA, readonly
from .realtime.contracts import Citation, Context, Evidence, Request, Response
from .realtime.service import Worker
from .registry import PROJECT_ROOT
from .retrieval.ranking import fuse
from .selection.execution_manifest import file_hash, python

STOP = frozenset(
    "about an and are as at can causes common could define describe does explain features for from how in information is it of on or plain please prevention signs symptoms the this to understand what where which with would you".split()
)
QUESTION = re.compile(
    r"\b(?:what|which|explain|describe|define|information|tell me about|understand|meaning|definition|symptoms|causes|prevention)\b",
    re.I,
)


def words(query):
    return tuple(
        dict.fromkeys(
            word for word in re.findall(r"[a-z][a-z0-9-]{2,}", query.casefold()) if word not in STOP
        )
    )[:12]


def candidates(db, query):
    terms = words(query)
    if not terms:
        return []
    expression = " OR ".join(f'"{term}"' for term in terms)
    return db.execute(
        """
        SELECT p.id,p.document,p.record,p.vector,bm25(fts,0,3,1) FROM fts
        JOIN passages p ON p.id=fts.id WHERE fts MATCH ?
        ORDER BY bm25(fts,0,3,1), p.id LIMIT 36
        """,
        (expression,),
    ).fetchall()


def source_section(item):
    """Map a projected excerpt to its exact retained section and paragraph."""
    original = (DATA / item["path"]).resolve()
    if not original.is_relative_to(DATA.resolve()) or file_hash(original) != item["file_sha256"]:
        return None
    record = json.loads(original.read_bytes())
    if "locator" in item:
        section, ordinal, layout = item["locator"]
        if not (
            type(section) is int
            and 0 <= section < len(record["sections"])
            and type(ordinal) is int
            and 0 <= ordinal < 9999
            and layout in {"paragraphs", "jats-abstract-lines"}
        ):
            return None
        parts = paragraphs(record, section, layout)
        if ordinal >= len(parts):
            return None
        projected = " ".join(parts[ordinal].split())
        if projected == item["text"] and digest(projected.encode()) == item["span_sha256"]:
            return (section + 1) * 10000 + ordinal + 1
        return None
    heading, _, saved = item["section"].rpartition(" · passage ")
    if not saved.isdecimal() or not 1 <= int(saved) < 10000:
        return None
    ordinal = int(saved)
    for index, part in enumerate(record["sections"], start=1):
        if part["heading"] != heading:
            continue
        legacy_paragraphs = re.split(r"\n\s*\n", part["text"])
        if ordinal <= len(legacy_paragraphs):
            projected = " ".join(legacy_paragraphs[ordinal - 1].split())
            if projected == item["text"] and digest(projected.encode()) == item["span_sha256"]:
                return index * 10000 + ordinal
    return None


class ArchiveIndex:
    def __init__(self, root):
        self.path, self.info = active()
        self.root = root
        self.encoder = None

    def close(self):
        if self.encoder is not None:
            self.encoder.release()

    def retrieve(self, request, deadline):
        if not authorized_local() or request.topic != "acquired-education":
            return Response(outcome="not_authorized")
        with readonly(self.path) as db:
            matched = [
                row for row in candidates(db, request.query) if row[1] in request.allowed_sources
            ]
        if not matched:
            return Response(outcome="missing_evidence")
        dense, lexical = [], []
        for key, _, raw, _, score in matched:
            item = json.loads(raw)
            lexical.append({"id": key, "body": item["text"], "score": score})
        if request.method == "corrective":
            if self.encoder is None:
                from .benchmark_dense import DenseEncoder

                self.encoder = DenseEncoder(self.root, policy()["knowledge"]["model"], 4)
            query = self.encoder.encode([(request.query, "")], "query")[0]
            np = self.encoder.np
            matrix = np.frombuffer(b"".join(row[3] for row in matched), dtype="<f4").reshape(
                (-1, 384)
            )
            scores = matrix @ query
            dense = [
                {"id": matched[i][0], "body": lexical[i]["body"], "score": float(scores[i])}
                for i in np.argsort(-scores, kind="stable")[:20]
            ]
        indexed = {row[0]: json.loads(row[2]) for row in matched}
        evidence, contexts, documents = [], [], set()
        total = 0
        for ranked in fuse({"lexical": lexical, "dense": dense}):
            if time.time() >= deadline:
                return Response(outcome="timeout")
            item = indexed[ranked.id]
            if (
                item["document_id"] in documents
                or total + len(item["text"]) > request.context_characters
            ):
                continue
            section = source_section(item)
            if section is None:
                continue
            span = Span(
                document=item["document_id"],
                version=item["version"],
                section=section,
                start=0,
                end=len(item["text"]),
                sha256=item["span_sha256"],
            )
            context = Context(id=digest(canonical(span.model_dump())), span=span, text=item["text"])
            cite = Citation(
                span=span,
                url=item["source_url"],
                publisher=item["publisher"],
                license=item["license_id"],
                license_url=item["license_url"],
                attribution=item["attribution"],
                jurisdiction=item["jurisdiction"],
                published_on=item["published_on"],
                revised_on=item["revised_on"],
            )
            evidence.append(
                Evidence(
                    id=item["id"], citation=cite, matched_spans=(span,), context_ids=(context.id,)
                )
            )
            contexts.append(context)
            total += len(item["text"])
            documents.add(item["document_id"])
            if len(evidence) >= request.limit:
                break
        return Response(
            outcome="candidate_evidence" if evidence else "missing_evidence",
            evidence=tuple(evidence),
            context=tuple(contexts),
            generation=self.info["generation"],
            index="acquired-education",
            warnings=(
                "Acquired reference extracts. Clinical review and applicability are pending.",
            ),
        )


class ArchiveEvidence:
    synthetic = False
    local_generation_only = True

    def __init__(self):
        self.path, self.info = active()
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
                    "--integrated",
                ],
            ),
        )

    def plan(self, question, _topics, settings, seconds):
        if not authorized_local():
            return None
        with readonly(self.path) as db:
            matched = candidates(db, question.text)
        sources = tuple(dict.fromkeys(row[1] for row in matched))
        if not sources:
            return None
        terms = words(question.text)
        phrase = " ".join(terms)
        title_match = any(
            re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", json.loads(row[2])["title"], re.I)
            for row in matched[:8]
        )
        topic = Topic(
            id="acquired-education",
            name="Acquired educational references",
            aliases=terms,
            sources=sources,
        )
        return topic, Request(
            query=question.text,
            topic=topic.id,
            allowed_sources=sources,
            method="lexical" if title_match else "corrective",
            limit=settings.max_sources,
            context_characters=settings.context_characters,
            seconds=max(0.05, min(30, seconds)),
        )

    async def retrieve(self, request, check, deadline, stop):
        result = await self.worker.retrieve(request, check, deadline, stop)
        if result.outcome == "candidate_evidence" and result.generation != self.info["generation"]:
            return Response(outcome="unavailable")
        return result

    def validate_answer(self, result):
        path, info = active()
        if info["generation"] != self.info["generation"]:
            raise PermissionError("Active knowledge generation changed.")
        with readonly(path) as db:
            for ref in result.citations:
                span = ref.citation.span
                match = [
                    json.loads(value)
                    for (value,) in db.execute(
                        "SELECT record FROM passages WHERE document=?", (span.document,)
                    )
                ]
                packet = next(
                    (
                        record
                        for record in match
                        if (
                            record["version"],
                            source_section(record),
                            record["span_sha256"],
                            record["source_url"],
                            len(record["text"]),
                        )
                        == (span.version, span.section, span.sha256, ref.citation.url, span.end)
                        and span.start == 0
                    ),
                    None,
                )
                if packet is None or file_hash(DATA / packet["path"]) != packet["file_sha256"]:
                    raise PermissionError("Evidence citation escaped its versioned source.")

    def close(self):
        self.worker.close()


class IntegratedReference:
    public_education = True
    synthetic = False

    def __init__(self, baseline, archive):
        self.baseline, self.archive = baseline, archive
        self.settings = archive.settings
        self.topics = baseline.topics if baseline else ()
        self.retriever = self

    def educational_question(self, message):
        trusted = self.baseline.educational_question(message) if self.baseline else None
        if trusted:
            return trusted
        if (
            QUESTION.search(message)
            and 5 <= len(message) <= 400
            and not question_block(message)
            and words(message)
        ):
            return message
        return None

    async def answer(self, caller, question):
        if self.baseline and self.baseline.educational_question(question["text"]):
            result = await self.baseline.answer(caller, question)
            if result.answer or result.status not in {"unavailable", "abstained"}:
                return result
        return await self.archive.answer(caller, question)

    def validate_answer(self, result):
        try:
            return self.archive.retriever.validate_answer(result)
        except PermissionError:
            if not self.baseline:
                raise
            return self.baseline.retriever.validate_answer(result)

    def close(self):
        self.archive.retriever.close()
        if self.baseline:
            self.baseline.retriever.close()


def expand_integrated(factory, runtime=None):
    if not authorized_local():
        return factory

    from ..phase_d.knowledge import LocalSelection
    from ..phase_d.synthesis import Explainer
    from .product_reference import EducationAuthorization

    archive = ArchiveEvidence()
    local_generation = getattr(runtime, "ordinary", False) and runtime.name == "ollama"

    def make(owner):
        agent = MedicalKnowledgeAgent(
            authorization=EducationAuthorization(owner, synthetic_only=False),
            retriever=archive,
            planner=archive.plan,
            settings=Settings(
                enabled=True,
                real_retrieval_authorized=True,
                allow_reference_context=True,
                provider="local_reference",
                model_id="deterministic-source-selector-v1",
                allowed_models={"deterministic-source-selector-v1"},
                max_input_tokens=12000,
                max_sources=3,
                seconds=58 if local_generation else 45,
            ),
            mock_provider=LocalSelection(),
        )
        agent.answer_limitations = (
            "General education from acquired reference excerpts. Independent clinical review is pending.",
        )
        if local_generation:
            agent.explainer = Explainer(runtime, archive)
        return IntegratedReference(factory(owner) if factory else None, agent)

    return make
