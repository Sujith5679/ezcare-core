"""Typed configuration and offline result contract."""

from dataclasses import dataclass, field
from typing import Literal

from ..registry import KnowledgeError

VERSION = "ezcare.knowledge.retrieval.v1"
COLLECTIONS = (
    "patient_education",
    "clinical_guidelines",
    "biomedical_research",
    "medical_references",
    "indian_healthcare",
    "medical_terminology",
    "medication_knowledge",
)
FILTERS = ("specialty", "evidence", "source", "jurisdiction", "version")


@dataclass(frozen=True)
class Config:
    embedding_space: str = "bge-small-en-v1.5-b2"
    dense: Literal["exact", "ann", "off"] = "ann"
    lexical: Literal["plain", "weighted", "phrase", "prefix", "off"] = "weighted"
    dense_depth: int = 100
    lexical_depth: int = 100
    rank_constant: int = 60
    dense_weight: float = 1.0
    lexical_weight: float = 1.0
    top_k: int = 10
    parent_budget: int = 4000
    rerank_depth: int = 0
    rerank_seconds: float = 20.0
    expand_terms: bool = False
    exact_fallback: bool = True
    concurrent: bool = False

    def __post_init__(self):
        if (
            self.dense not in {"exact", "ann", "off"}
            or self.lexical not in {"plain", "weighted", "phrase", "prefix", "off"}
            or (self.dense == self.lexical == "off")
            or not 1 <= min(self.dense_depth, self.lexical_depth, self.top_k)
            or max(self.dense_depth, self.lexical_depth, self.top_k) > 100
            or not 1 <= self.rank_constant <= 200
            or not 0 < self.dense_weight <= 10
            or not 0 < self.lexical_weight <= 10
            or not 0 <= self.parent_budget <= 32000
            or self.rerank_depth not in {0, 20, 50, 100}
            or not 0.05 <= self.rerank_seconds <= 60
        ):
            raise KnowledgeError("Invalid offline retrieval configuration.")


@dataclass(frozen=True)
class Request:
    query: str
    collections: tuple[str, ...] = ()
    filters: dict[str, str] = field(default_factory=dict)
    explain: bool = False
    use_hints: bool = False

    def __post_init__(self):
        if (
            set(self.collections) - set(COLLECTIONS)
            or len(self.collections) != len(set(self.collections))
            or set(self.filters) - set(FILTERS)
            or any(not isinstance(v, str) or not 1 <= len(v) <= 100 for v in self.filters.values())
        ):
            raise KnowledgeError("Invalid offline retrieval filters.")


@dataclass(frozen=True)
class Diagnostic:
    code: str
    details: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Contribution:
    path: str
    rank: int
    score: float
    contribution: float


@dataclass
class Candidate:
    id: str
    body: str
    contributions: list[Contribution] = field(default_factory=list)
    fusion_score: float = 0.0
    fused_rank: int = 0
    reranker_score: float | None = None


@dataclass(frozen=True)
class Passage:
    rank: int
    fused_rank: int
    child_id: str
    parent_id: str
    document_id: str
    version_id: str
    source_version: str
    section_id: str
    section_ordinal: int
    child_offsets: tuple[int, int]
    child_text: str
    child_sha256: str
    source: str
    source_url: str | None
    publication: dict
    license: str
    clinical_review: str
    fusion_score: float
    retrieval_paths: list[Contribution]
    reranker_score: float | None


@dataclass(frozen=True)
class Parent:
    id: str
    section_id: str
    document_id: str
    source_version: str
    offsets: tuple[int, int]
    tokens: int
    text: str
    sha256: str


@dataclass(frozen=True)
class Result:
    version: str
    query_id: str
    query: dict
    configuration: dict
    manifest: str
    requested_collections: tuple[str, ...]
    available_collections: list[dict]
    filters: dict
    diagnostics: list[Diagnostic]
    candidate_counts: dict
    passages: list[Passage]
    parents: list[Parent]
    terminology: dict
    sufficiency: Literal["insufficient_evidence", "unassessed"]
    limitations: tuple[str, ...]
    timings_ms: dict
    explanation: list[dict]
