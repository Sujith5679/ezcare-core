# E3 selective indexing architecture

E2 revision `11b2135` is accepted for offline development. E3 prepares a versioned experimental index; it does not authorize real embeddings, medical activation, answer generation or application retrieval. The maximum source cohort remains the accepted 124 documents and 396 source pointers, with 808 unadjudicated associations.

## Existing components reused

- E2 `Store`, `Authority`, topic resolution and structured lookup remain the source-pointer reference path.
- B1/B2 `benchmark_chunks.make_chunks` supplies protected source units and exact offsets. The existing pinned BGE-small fast tokenizer runs in the locked B1 environment with special tokens and truncation disabled. No model weights are loaded by preparation.
- B2's eight migration files, local socket transport, staged document/vector checks, current-source findings, exact/lexical search and atomic index switching are reused. The original migration files are unchanged.
- C `RetrievalService`, query preprocessing, exact dense/weighted lexical search, RRF, provenance assembly and final snapshot assertions supply the common adapter's vector paths. No second ranking framework is introduced. D's agentic workflow is unchanged and is not connected to this engine.

```mermaid
flowchart TD
 R[Typed offline request] --> M{Retrieval path}
 M -->|structured| S[Existing E2 lookup]
 M -->|dense / lexical / hybrid| V[Existing C retrieval service]
 S --> E[Shared operation / review / collection policy]
 V --> X[Isolated E3 fixture database and SQL scope]
 X --> E
 E --> A[Current A4 / exact source / required context]
 A --> F[Fresh source and review generation verification]
 F --> O[Candidate references and bounded original context / explicit unavailable]
```

## Index namespace and roles

The existing pinned, network-disabled B2 PostgreSQL container hosts a **separate database**, `ezcare_e3_fixture`, with schema `selection_private` and NOLOGIN roles `ezcare_e3_owner`, `ezcare_e3_ingest`, `ezcare_e3_read`. No port, container, image, wrapper, paid service or application grant is added. Core request roles cannot enter the schema. Forced RLS and no direct reader/indexer table grants preserve the existing function boundary.

Migration adaptation changes only the schema and role names. Source migration hashes, adapted hashes and the E3 overlay hash are checked on reuse. The overlay exposes checked `control`, `stage` and `hybrid` functions. Base/internal functions are revoked from reader/indexer roles. **Only explicitly labelled synthetic fixture identities/configurations can stage or activate.** The CLI has no real medical uploader or activation command. Database-owner isolation and authentication acceptance remain unresolved; these fixture checks do not close F06.

E3 adds immutable manifests, child-to-evidence/aspect/revision bindings, source-context dependencies, append-only synthetic review receipts and vector checksums. Checksums cover PostgreSQL's canonical vector text representation; they do not claim to be model-output float32 binary receipts. Real-vector checksum fields in the preparation manifest remain null because real vectors do not exist.

## Layouts and context

A embeds full permitted sections using existing 384-token children, 800-token local parents and 10% overlap. B applies the same protected chunker to exact recovered ranges, then rebases offsets to canonical sections. C keeps source-section child units overlapping recovered spans and links complete recorded section/ancestor context. The common canonical section format accounts for source storage separately from embedding inputs.

Children and local parents never cross protected oversized units. Recorded complete context is resolved separately through current E2 authority; an A4-held section can never be reconstructed from database/cached excerpts. A complete section/ancestor link establishes source integrity, not clinical sufficiency: unresolved cross-references, narrow populations and external tables still require semantic/context review. Oversized or partially unrepresented spans are reported explicitly. C does not eliminate those omissions.

## Lifecycle and integration

Preparation emits an exact manifest binding source identities/versions/hashes, all child locators and context links, source/review generations, policy/code pins, tokenizer/model revisions and resource caps. `selection validate` checks those pins and current sources. The manifest records all execution permissions as false; a valid checksum grants no execution authority.

Synthetic staging verifies source slices, vector dimensions/checksums and required-context hashes. Activation checks complete staging and bindings. Atomic switches and rollback reuse B2 control operations. Current review/lifecycle/context denial applies to historical indexes, so rollback cannot resurrect rejected or withdrawn/superseded evidence.

The common adapter keeps structured lookup usable without Docker or embeddings. Dense/lexical/hybrid medical paths return `medical_index_and_real_embeddings_not_authorized`. Synthetic fixtures can exercise those paths through C with injected dependencies. Every returned source slice is verified even when C reuses publication metadata for other slices from the same document. Full original context is pooled once and bounded; final authority failure discards all output. No answer-ready collection or patient endpoint is introduced.

## E5 authority boundary

The common generation must bind A4/current-source generation, document/version/content/permissions, technical and clinical review revisions, source and local lifecycle, context-section permissions, policy/operation/mode, index/model/layout and deny state. SQL snapshots include review/context changes; Python performs fresh final source and review checks. E5 may optimize this only through independently tested generation-bound revocation/invalidation. E3 adds no persistent authority lease/cache. [Policy](KNOWLEDGE_SELECTION_POLICY.md) · [Eligibility](UNIFIED_EVIDENCE_ELIGIBILITY.md) · [Results](SELECTIVE_INDEXING_RESULTS.md)
