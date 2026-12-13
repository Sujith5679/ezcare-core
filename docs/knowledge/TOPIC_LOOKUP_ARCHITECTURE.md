# E2 topic lookup architecture

The deterministic lookup service is an owner-operated local library/CLI, separate from answer generation and the request-serving application. It uses indexed SQLite focus/aspect associations and exact canonical content references. Document-based B2/C/D retrieval is preserved alongside it.

```mermaid
flowchart LR
  Q[Typed offline request] --> M[Validate import manifests]
  M --> T[Exact focus or canonical topic / verified synonym]
  T --> A[Aspect and source/version/collection filters]
  A --> R[Aspect-specific candidate ordering]
  R --> G[Fresh A4 and current source authority]
  G --> C[Resolve permitted section and all required ancestors]
  C --> B[Enforce aggregate context budget]
  B --> F[Fresh final authority and source revalidation]
  F --> O[Candidate pointers / original context / explicit insufficiency]
```

`Lookup` accepts exact topic/focus selectors, one or several aspects, source identifiers or canonical document IDs, exact source versions, collections, language, jurisdiction and bounded context/row limits. There is no fuzzy intent classifier or unrestricted natural-language model endpoint. Canonical related links do not imply equivalence. Only source-linked reviewed publisher synonyms route as synonyms; no current real synonym is verified. Ambiguous or unverified terminology produces a structured diagnostic.

Filters do not bypass review or authority. `patient_education`, Hindi/Tamil, verified population applicability and IN-only applicability currently have no eligible records. Rejected, withdrawn or superseded candidates are omitted. Pending candidates can be inspected explicitly as candidates; `accepted_only` requires a recorded owner technical acceptance and still grants no clinical use.

The existing `clinical_guidelines` and `medical_references` collection filters derive from guideline/textbook source types alongside the original recovery collection labels. Indian affiliation does not grant `indian_healthcare` membership or verified Indian applicability.

## Source and context boundary

Every returned reference is checked against fresh A4 and canonical journal authority. The resolver verifies source version, raw/normalized bytes, content/section hashes, publisher/licence/jurisdiction metadata, current body/privacy gates and exact source ranges. Required ancestors must still be eligible and available; an empty permitted ancestor is represented as a verified empty context. A held nonempty section is never filled from recovery excerpts, registry data or another cached source.

Context budgets are aggregate per request. Repeated associations to the same document/version/section reuse one context charge; independent documents retain separate provenance and charges. All required qualification/ancestor context must fit. Otherwise the candidate is withheld with insufficiency and no truncated medical excerpt. Independent alternatives may still be returned if their complete contexts fit. Clinical adequacy is not inferred from a successful source/context check.

With `--context`, original section text is emitted once in a request-level `source_context` pool keyed by document, version, section and hash. Association results retain context pointers; they do not repeat excerpts. The pool's text is bounded by the aggregate character budget and is discarded if final authority verification fails. `inspect --context` separately exposes a single evidence pointer's original excerpt and required context for provenance review.

The service performs a fresh final authority/source check before exposing results. A concurrent stale generation, withdrawal, supersession or permission failure discards all affected output; no cached excerpt supplies a substitute. Read-only SQLite snapshots and request-scoped source caches do not survive the lookup. Local technical/lifecycle decisions are separate from A4 source authority and cannot reopen denied material.

## Performance and E5 boundary

Measure topic-index, aspect-index, source/context and initial/final authority costs separately from complete lookup. Memory uses a separate traced-allocation probe plus process RSS. The benchmark runs all 20 views and compares only existing historical dense/hybrid receipts; it generates no query or passage embeddings. B2 and E2 have different cohorts and queries, so the historical comparison establishes neither a paired speedup nor equivalent relevance. Nineteen documents overlap; this alone does not make the retrieval tasks equivalent.

E5 may propose generation-bound, revocable authority leases and incremental dependency checks. Such a design must bind exact source versions, permissions, review/lifecycle revisions and manifest generations; prove invalidation propagation and concurrency behavior; and retain final freshness checks. E2 implements no cross-request authority cache and does not weaken checks to meet a latency target.

The original knowledge schema/private roles, vector index, document RAG, Gateway boundary, source-operation gates and application isolation remain unchanged. [Contract](MEDICAL_EVIDENCE_CONTRACT.md) · [Engine/review workflow](STRUCTURED_MEDICAL_KNOWLEDGE.md) · [Measured results](STRUCTURED_KNOWLEDGE_RESULTS.md)
