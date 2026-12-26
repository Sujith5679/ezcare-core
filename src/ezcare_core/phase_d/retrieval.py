"""Existing Phase A/E5 evidence handoff with bounded query fusion and source checks."""

import asyncio
import json
import re
import sqlite3
import time

from ..knowledge import phase_a_stage
from ..knowledge.agentic.planning import terms
from ..knowledge.answers.grounding import TREATMENT
from ..knowledge.documents import canonical, digest
from ..knowledge.realtime.contracts import Evidence, Response
from ..knowledge.retrieval.ranking import fuse

ALIASES = {
    "painkiller": "analgesic",
    "painkillers": "analgesics",
    "side effects": "adverse effects",
    "how medicines move": "pharmacokinetics absorption distribution metabolism excretion",
    "how drugs move": "pharmacokinetics absorption distribution metabolism excretion",
    "drug breakdown": "metabolism",
    "drug removal": "excretion",
    "stomach uptake": "absorption",
    "paracetamol": "acetaminophen",
    "blood sugar": "glucose",
    "high blood pressure": "hypertension",
}
GENERIC = frozenset(
    "reference medical education educational medicine medicines medication medications drug drugs pharmacology explain meaning simply synthetic".split()
)


def rewrites(query):
    rewritten = query.casefold()
    for phrase, replacement in ALIASES.items():
        rewritten = re.sub(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", replacement, rewritten)
    compact = " ".join(w for w in terms(rewritten) if w not in GENERIC)[:350]
    return tuple(dict.fromkeys(q for q in (query[:400], rewritten[:400], compact) if q.strip()))[:3]


class StagedEvidence:
    synthetic = False

    async def supplemental_candidates(self, request, check, deadline, stop):
        return None

    def __init__(self, permit):
        self.permit, self.root = permit, permit.root
        self.scope = permit.policy["local_retrieval"]
        self.generation = self.scope["generation"]
        self.path = phase_a_stage.home(self.root) / "indexes" / self.generation / "index.sqlite3"
        self.documents = self.metadata()

    def metadata(self):
        # Metadata only, no activation/query/body scan. Exact immutable index is pinned.
        if digest(self.path.read_bytes()) != self.scope["index_sha256"]:
            raise PermissionError("The authorized staging index changed.")
        with sqlite3.connect(self.path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            rows = db.execute("select packet from source_records").fetchall()
        result = {}
        for (raw,) in rows:
            packet = json.loads(raw)
            if packet.get("book_id") in self.scope["allowed_books"]:
                result[packet["document_id"]] = packet
        if not result:
            raise PermissionError("No permitted versioned records in this index.")
        return result

    def validate(self):
        self.permit.check()
        if phase_a_stage.active(self.root) != self.generation:
            raise PermissionError("Staging generation changed; authorization is stale.")
        phase_a_stage.verify(self.root)

    def validate_answer(self, answer):
        self.validate()
        checked = set()
        for ref in answer.citations:
            span = ref.citation.span
            packet = self.documents.get(span.document)
            if not packet or packet["version"] != span.version:
                raise PermissionError("Reference version escaped its exact source grant.")
            if span.document in checked:
                continue
            checked.add(span.document)
            for kind in ("record", "raw"):
                if (
                    digest((self.root / packet[kind + "_path"]).read_bytes())
                    != packet[kind + "_sha256"]
                ):
                    raise PermissionError("Reference source bytes changed.")

    def narrow(self, unit, contexts, query):
        context = next(c for c in contexts if c.span.section == unit.citation.span.section)
        span = unit.citation.span
        required = set(terms(rewrites(query)[-1])) - GENERIC
        choices = []
        # Literal sentence boundaries. No reconstructed tables, inferred values or
        # dosing/instruction excerpts enter the educational answer candidates.
        for m in re.finditer(r"[^.!?\n]+(?:[.!?]|$)", context.text[span.start : span.end]):
            text = m[0].strip()
            if (
                not 35 <= len(text) <= 600
                or text.endswith("?")
                or re.match(
                    r"(?:explain|describe|list|identify|discuss|answer|review|click|watch|visit|read|select|practice|apply)\b",
                    text,
                    re.I,
                )
                or TREATMENT.search(text)
                or re.search(r"\b(?:take|administer|prescribe)\b", text, re.I)
            ):
                continue
            score = len(required & set(terms(text)))
            if score:
                start = span.start + m.start() + len(m[0]) - len(m[0].lstrip())
                choices.append((score, -start, start, start + len(text)))
        if not choices:
            return None
        _, _, start, end = max(choices)
        narrowed = span.model_copy(
            update=dict(start=start, end=end, sha256=digest(context.text[start:end].encode()))
        )
        citation = unit.citation.model_copy(update={"span": narrowed})
        return Evidence(
            id=digest(canonical(narrowed.model_dump())),
            citation=citation,
            matched_spans=(narrowed,),
            context_ids=unit.context_ids,
        )

    async def retrieve(self, request, check, deadline, stop):
        await check()
        self.validate()
        allowed = set(request.allowed_sources)
        if not allowed or not allowed <= self.documents.keys():
            return Response(outcome="not_authorized")
        paths, found, contexts = {}, {}, {}
        attempts = 0
        for i, query in enumerate(rewrites(request.query)):
            if stop.is_set() or time.monotonic() >= deadline:
                return Response(outcome="cancelled" if stop.is_set() else "timeout")
            await check()
            self.permit.consume("local")
            bound = request.model_copy(
                update=dict(
                    query=query,
                    allowed_sources=tuple(self.scope["allowed_books"]),
                    method="lexical",
                    rerank=False,
                    limit=5,
                    context_characters=min(24000, request.context_characters),
                )
            )
            response = await asyncio.to_thread(phase_a_stage.evidence, self.root, bound)
            attempts += 1
            candidates = [(f"query_{i}", response)]
            if i == 0:
                supplement = await self.supplemental_candidates(request, check, deadline, stop)
                if supplement is not None and supplement.evidence:
                    candidates.append(("dense", supplement))
            for name, candidate in candidates:
                path = self._candidates(candidate, request.query, allowed, found, contexts)
                # Preserve independent dense order, while lexical ties use literal relevance.
                paths[name] = path if name == "dense" else sorted(path, key=lambda r: (-r["score"], r["id"]))
            if found and i >= 1:
                break
        concepts = set(terms(rewrites(request.query)[-1])) - GENERIC
        metadata_rows = []
        for identity, item in found.items():
            packet = self.documents[item.citation.span.document]
            score = len(concepts & set(terms(packet.get("title", ""))))
            if score:
                metadata_rows.append(dict(id=identity, body=identity, score=score))
        paths["structured_heading"] = sorted(metadata_rows, key=lambda r: (-r["score"], r["id"]))
        ranking = fuse(paths, weights={"structured_heading": 0.7})
        selected, delivered = [], {}
        total = 0
        for candidate in ranking:
            item = found[candidate.id]
            extra = {k: contexts[k] for k in item.context_ids if k not in delivered}
            size = sum(len(c.text) for c in extra.values())
            if total + size > request.context_characters:
                continue
            selected.append(item)
            delivered.update(extra)
            total += size
            if len(selected) == request.limit:
                break
        await check()
        self.validate()
        return Response(
            outcome="candidate_evidence" if selected else "missing_evidence",
            evidence=tuple(selected),
            context=tuple(delivered.values()),
            attempts=attempts,
            generation=self.generation,
            index="phase-a-private-lexical",
            source_reference="phase-d-permitted-textbooks",
            warnings=(
                "Local lexical, dense and heading fusion with a literal relevance check."
                if paths.get("dense") else "Local lexical and heading retrieval; dense evidence unavailable for this answer.",
                "Canadian nursing educational reference, currency/applicability unassessed; not India-specific clinical guidance.",
            ),
        )

    def _candidates(self, response, query, allowed, found, contexts):
        result = {}
        pool = {c.id: c for c in response.context}
        concepts = set(terms(rewrites(query)[-1]))
        for unit in response.evidence:
            span = unit.citation.span
            packet = self.documents.get(span.document)
            if (
                not packet or span.document not in allowed or span.version != packet["version"]
                or unit.citation.license != "cc_by_4_0"
            ):
                continue
            item = self.narrow(unit, [pool[k] for k in unit.context_ids], query)
            if item is None:
                continue
            span = item.citation.span
            body = next(pool[k].text[span.start : span.end] for k in item.context_ids
                        if pool[k].span.section == span.section)
            result[item.id] = dict(id=item.id, body=body, score=len(concepts & set(terms(body))))
            found[item.id] = item
            contexts.update({k: pool[k] for k in item.context_ids})
        return list(result.values())
