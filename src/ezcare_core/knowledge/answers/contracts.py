"""Typed internal question/answer contract; all medical statements remain source-attributed."""

from typing import Annotated, Literal
from uuid import UUID

from pydantic import ConfigDict, Field, field_validator, model_serializer, model_validator

from ...ai import DEFAULT_MODEL
from ..documents import digest
from ..realtime.contracts import Citation, Context
from ..structured.contracts import Contract


class Question(Contract):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    text: Annotated[str, Field(min_length=1, max_length=400)]
    active_profile_id: UUID | None = None

    @field_validator("text")
    @classmethod
    def visible(cls, value):
        from ..retrieval.query import preprocess

        return preprocess(value).normalized


class Topic(Contract):
    id: Annotated[str, Field(min_length=1, max_length=120)]
    name: Annotated[str, Field(min_length=1, max_length=120)]
    aliases: Annotated[tuple[str, ...], Field(min_length=1, max_length=12)]
    sources: Annotated[tuple[str, ...], Field(min_length=1, max_length=124)]


class Settings(Contract):
    enabled: bool = False
    real_retrieval_authorized: bool = False
    live_provider_authorized: bool = False
    allow_reference_context: bool = False
    provider: str = "groq"
    model_id: str = DEFAULT_MODEL
    allowed_models: frozenset[str] = frozenset({DEFAULT_MODEL})
    seconds: Annotated[float, Field(ge=0.05, le=60, allow_inf_nan=False)] = 30
    provider_timeout_ms: Annotated[int, Field(strict=True, ge=1, le=10000)] = 5000
    max_input_tokens: Annotated[int, Field(strict=True, ge=1024, le=16384)] = 8192
    max_output_tokens: Annotated[int, Field(strict=True, ge=32, le=512)] = 256
    context_characters: Annotated[int, Field(strict=True, ge=1, le=32000)] = 12000
    max_sources: Annotated[int, Field(strict=True, ge=1, le=5)] = 3
    rerank: bool = False
    retrieval_method: Literal["corrective", "lexical"] = "corrective"


class Reference(Contract):
    id: str
    citation: Citation
    required_context_ids: tuple[str, ...]


class Statement(Contract):
    text: str
    citation_id: str
    required_context: tuple[Context, ...]
    source_text: str | None = None
    synthesis_checked: bool = False

    @model_serializer(mode="wrap")
    def compatible(self, handler):
        value = handler(self)
        if not self.synthesis_checked:
            value.pop("source_text", None)
            value.pop("synthesis_checked", None)
        return value


class StructuredAnswer(Contract):
    title: str
    introduction: str
    statements: tuple[Statement, ...]
    format: Literal["source_attributed_extracts", "evidence_grounded_explanation"] = (
        "source_attributed_extracts"
    )


class RequestError(Contract):
    code: str
    message: str


class AnswerResult(Contract):
    contract: Literal["ezcare.grounded-answer.f.1", "ezcare.grounded-answer.d.1"] = (
        "ezcare.grounded-answer.f.1"
    )
    request_id: str
    status: Literal[
        "completed", "abstained", "denied", "unavailable", "timeout", "cancelled", "invalid"
    ]
    answer: StructuredAnswer | None = None
    citations: tuple[Reference, ...] = ()
    evidence_availability: Literal[
        "not_checked", "candidate", "insufficient", "irrelevant", "conflicting"
    ] = "not_checked"
    uncertainty: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    safety_outcome: Literal["research_only", "emergency", "blocked", "disabled"]
    emergency_message: str | None = None
    error: RequestError | None = None
    model: dict[str, str] | None = None
    usage: dict[str, int | None] | None = None
    clinical_review: Literal["pending"] = "pending"
    patient_delivery_enabled: Literal[False] = False

    @model_validator(mode="after")
    def grounding(self):
        refs = {r.id: r for r in self.citations}
        if len(refs) != len(self.citations):
            raise ValueError("Duplicate citation reference.")
        if self.answer is None:
            if self.citations:
                raise ValueError("References require a validated answer.")
            return self
        if (
            self.status != "completed"
            or self.safety_outcome != "research_only"
            or self.evidence_availability != "candidate"
            or not self.answer.statements
            or set(refs) != {s.citation_id for s in self.answer.statements}
        ):
            raise ValueError("Answer state and citations disagree.")
        for statement in self.answer.statements:
            synthesized = self.answer.format == "evidence_grounded_explanation"
            if synthesized:
                from ...phase_d.synthesis import anchored

                if (
                    self.contract != "ezcare.grounded-answer.d.1"
                    or not statement.synthesis_checked
                    or not statement.source_text
                    or not anchored(statement.text, statement.source_text)
                ):
                    raise ValueError("Generated claim lacks conservative source validation.")
            ref = refs[statement.citation_id]
            pool = {c.id: c for c in statement.required_context}
            if len(pool) != len(statement.required_context) or set(pool) != set(
                ref.required_context_ids
            ):
                raise ValueError("Required source qualifications are incomplete.")
            span = ref.citation.span
            if any(
                (c.span.document, c.span.version) != (span.document, span.version)
                for c in pool.values()
            ):
                raise ValueError("Statement context crossed source versions.")
            text = next((c.text for c in pool.values() if c.span.section == span.section), None)
            if (
                text is None
                or span.end > len(text)
                or (statement.source_text if synthesized else statement.text)
                != text[span.start : span.end]
                or digest((statement.source_text if synthesized else statement.text).encode())
                != span.sha256
            ):
                raise ValueError("Medical statement is not the bound source wording.")
        return self
