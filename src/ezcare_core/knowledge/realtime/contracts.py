"""Evidence-only interface for the future grounded answer agent."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator

from ..documents import canonical, digest
from ..evaluation.contracts import Span
from ..structured.contracts import ASPECTS, Aspect, Contract, Hex


class Request(Contract):
    query: Annotated[str, Field(min_length=1, max_length=400)]
    topic: Annotated[str, Field(min_length=1, max_length=120)]
    allowed_sources: Annotated[tuple[str, ...], Field(min_length=1, max_length=124)]
    aspects: tuple[Aspect, ...] = ASPECTS
    method: Literal[
        "hybrid", "dense", "lexical", "structured", "multi_query", "corrective", "decomposition"
    ] = "hybrid"
    rerank: bool = False
    limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 5
    context_characters: Annotated[int, Field(strict=True, ge=1, le=32000)] = 32000
    seconds: Annotated[float, Field(ge=0.05, le=60, allow_inf_nan=False)] = 30

    @model_validator(mode="after")
    def scope(self):
        if (
            not self.aspects
            or len(set(self.aspects)) != len(self.aspects)
            or len(set(self.allowed_sources)) != len(self.allowed_sources)
        ):
            raise ValueError("Retrieval needs an explicit unique source/aspect scope.")
        if any(not 1 <= len(s) <= 200 for s in self.allowed_sources):
            raise ValueError("Invalid source identity.")
        return self


class Citation(Contract):
    span: Span
    url: str
    publisher: str
    license: str
    license_url: str
    attribution: str
    jurisdiction: str
    published_on: str | None = None
    revised_on: str | None = None

    @model_validator(mode="after")
    def provenance(self):
        for url in (self.url, self.license_url):
            parsed = urlsplit(url)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
            ):
                raise ValueError("Citation needs safe HTTPS provenance.")
        if not all(
            value.strip()
            for value in (self.publisher, self.license, self.attribution, self.jurisdiction)
        ):
            raise ValueError("Citation provenance is incomplete.")
        return self


class Context(Contract):
    id: Hex
    span: Span
    text: str

    @model_validator(mode="after")
    def integrity(self):
        if (
            self.span.start != 0
            or len(self.text) != self.span.end
            or digest(self.text.encode()) != self.span.sha256
            or digest(canonical(self.span.model_dump())) != self.id
        ):
            raise ValueError("Evidence context bytes/identity changed.")
        return self


class Evidence(Contract):
    id: str
    citation: Citation
    matched_spans: tuple[Span, ...]
    context_ids: tuple[Hex, ...]


class Response(Contract):
    contract: Literal["ezcare.retrieval.e5.1"] = "ezcare.retrieval.e5.1"
    outcome: Literal[
        "candidate_evidence",
        "missing_evidence",
        "context_limited",
        "index_scope_empty",
        "unsupported_scope",
        "not_authorized",
        "timeout",
        "cancelled",
        "unavailable",
    ]
    evidence: tuple[Evidence, ...] = ()
    context: tuple[Context, ...] = ()
    warnings: tuple[str, ...] = ()
    timings_ms: dict[str, float] = {}
    attempts: Annotated[int, Field(strict=True, ge=0, le=3)] = 0
    generation: str | None = None
    index: str | None = None
    source_reference: str | None = None
    clinical_review: Literal["pending"] = "pending"
    answers_generated: Literal[0] = 0

    @model_validator(mode="after")
    def bindings(self):
        pool = {c.id: c for c in self.context}
        if len(pool) != len(self.context) or len({e.id for e in self.evidence}) != len(
            self.evidence
        ):
            raise ValueError("Duplicate evidence/context identity.")
        if self.outcome != "candidate_evidence" and (self.evidence or self.context):
            raise ValueError("Failed or empty retrieval cannot release evidence.")
        if self.outcome == "candidate_evidence" and not self.evidence:
            raise ValueError("Candidate evidence is empty.")
        for item in self.evidence:
            if not item.context_ids or not set(item.context_ids).issubset(pool):
                raise ValueError("Evidence is missing required context.")
            source = item.citation.span
            if any(
                (pool[key].span.document, pool[key].span.version)
                != (source.document, source.version)
                for key in item.context_ids
            ):
                raise ValueError("Context crossed a citation's source version.")
            text = next(
                (
                    pool[key].text
                    for key in item.context_ids
                    if pool[key].span.section == source.section
                ),
                None,
            )
            if (
                text is None
                or source.end > len(text)
                or digest(text[source.start : source.end].encode()) != source.sha256
            ):
                raise ValueError("Citation does not match its delivered context bytes.")
            if not item.matched_spans:
                raise ValueError("Evidence needs a matched source span.")
            for span in item.matched_spans:
                if (
                    (span.document, span.version, span.section)
                    != (source.document, source.version, source.section)
                    or span.start >= source.end
                    or span.end <= source.start
                    or span.end > len(text)
                    or digest(text[span.start : span.end].encode()) != span.sha256
                ):
                    raise ValueError("Matched source span changed.")
        if set(pool) != {key for item in self.evidence for key in item.context_ids}:
            raise ValueError("Unbound source context cannot be released.")
        return self
