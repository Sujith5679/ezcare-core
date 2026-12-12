"""Ephemeral types for the D graph and its source-linked result."""

from dataclasses import dataclass
from typing import Literal, NotRequired, Protocol, TypedDict

from ..registry import KnowledgeError
from ..retrieval.contracts import Candidate, Parent, Passage, Request
from ..retrieval.query import Query

VERSION = "ezcare.knowledge.agentic-retrieval.v1"
PROFILES = ("single", "adaptive", "multi", "corrective", "decompose", "selective", "full")
Terminal = Literal[
    "retrieved_unassessed",
    "insufficient_evidence",
    "clarification_required",
    "unsupported_scope",
    "review_required",
    "execution_failure",
]


@dataclass(frozen=True)
class Limits:
    rounds: int = 3
    formulations: int = 4
    invocations: int = 8
    candidates: int = 100
    rerank_passes: int = 0
    rerank_candidates: int = 50
    seconds: float = 15.0
    context_tokens: int = 4000
    top_k: int = 10

    def __post_init__(self):
        bounded = (
            (self.rounds, 3),
            (self.formulations, 4),
            (self.invocations, 8),
            (self.candidates, 100),
            (self.rerank_candidates, 50),
            (self.top_k, 50),
        )
        if (
            any(type(value) is not int or not 1 <= value <= maximum for value, maximum in bounded)
            or self.rerank_passes not in (0, 1)
            or not 0.05 <= self.seconds <= 30
            or not 0 <= self.context_tokens <= 8000
        ):
            raise KnowledgeError("The offline graph limits exceed the approved pilot bounds.")


@dataclass(frozen=True)
class Requirement:
    id: str
    wording: str
    kind: str
    anchors: tuple[str, ...]
    qualifiers: tuple[str, ...]


@dataclass(frozen=True)
class Step:
    text: str
    relation: Literal["original", "alternative", "independent"]
    strategy: Literal["exact", "ann", "phrase", "focused", "hybrid"]
    reason: str
    requirement: str = ""
    deeper: bool = False


@dataclass(frozen=True)
class Attempt:
    round: int
    formulation_id: str
    relation: str
    strategy: str
    reason: str
    requirement: str
    candidates: int
    new_child_ids: int
    duration_ms: float
    status: str


@dataclass(frozen=True)
class Gap:
    code: str
    requirement: str = ""
    collection: str = ""
    locally_actionable: bool = False


class Advisor(Protocol):
    """Future Gate­way-only adapter. Only finite and locally authorized choices cross it."""

    def __call__(self, phase: str, allowed_actions: tuple[str, ...]) -> str | None: ...


class State(TypedDict):
    version: str
    request_id: str
    request: Request
    profile: str
    query: NotRequired[Query]
    requirements: NotRequired[list[Requirement]]
    requested: NotRequired[tuple[str, ...]]
    available: NotRequired[tuple[str, ...]]
    terms: NotRequired[dict]
    manifest: NotRequired[str]
    plan: NotRequired[Step]
    attempts: NotRequired[list[Attempt]]
    candidates: NotRequired[list[Candidate]]
    coverage: NotRequired[dict]
    gaps: NotRequired[list[Gap]]
    conflicts: NotRequired[list[str]]
    eligibility: NotRequired[dict]
    remaining: NotRequired[dict]
    choice: NotRequired[str]
    progress: NotRequired[bool]
    terminal: NotRequired[Terminal]
    stop: NotRequired[str]
    passages: NotRequired[list[Passage]]
    parents: NotRequired[list[Parent]]
    trace: NotRequired[list[str]]
    clinical_review: NotRequired[Literal["pending"]]


@dataclass(frozen=True)
class Outcome:
    version: str
    request_id: str
    outcome: Terminal
    stop_reason: str
    profile: str
    manifest: str | None
    requested_collections: tuple[str, ...]
    available_collections: tuple[str, ...]
    evidence: list[Passage]
    parents: list[Parent]
    citations: list[dict]
    coverage: dict
    gaps: list[Gap]
    conflicts: list[str]
    eligibility: dict
    attempts: list[Attempt]
    corrective_actions: list[str]
    budget: dict
    timings_ms: dict
    clinical_review: Literal["pending"]
    trace: list[str]
    explanation: dict
