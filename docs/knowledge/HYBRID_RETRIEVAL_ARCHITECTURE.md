# Offline hybrid retrieval for the 200-document knowledge pilot

V0.2.2-C is an owner-operated Core package. It reuses the existing indexed B2 manifest and network-disabled PostgreSQL container. The only new database entry point is `knowledge_private.hybrid(jsonb)`, which is executable by the scoped no-login knowledge reader. The service takes a typed request and injectable embedding, reranking and storage interfaces. [B2 database boundary](KNOWLEDGE_DATABASE.md)

```mermaid
flowchart LR
    A[Offline CLI] --> B[Normalize query and select collections]
    B --> C[Check current A4 authority and active index]
    C --> D[Exact terminology lookup]
    C --> E[Local query embedding]
    E --> F[Exact or bounded HNSW search]
    D --> G[GIN lexical search and scoped identifiers]
    F --> H[Reciprocal rank fusion]
    G --> H
    H --> I[Optional local MiniLM]
    I --> J[Reload eligible passages and parent spans]
    J --> K[Recheck source authority and database snapshot]
    K --> L[Structured evidence and diagnostics]
```

## Processing and selection

- NFC and whitespace normalization preserve the original query, clinically meaningful symbols and wording. Bounded exact probes recognize ORPHAcodes, MeSH identifiers, potential abbreviations and full names. A dictionary hit applies to evidence only through a currently eligible section association. Multiple matching codes prevent automatic expansion. Source-provided Orphadata classifications retain their CC BY 4.0 provenance and never create new synonym links.
- Explicit collections and metadata apply consistently to dense, lexical, terminology and context SQL. A document can match several requested collections through one chunk. Strong patient-education and medication-reference hints select their unavailable collections unless the caller supplies an explicit scope. Other hints are advisory by default and can be enabled explicitly. No hint claims clinical intent validation.
- The dense interface accepts a registered space. PostgreSQL checks dimensions and uses the registered cosine or inner-product metric. The current CLI binds only the exact BGE-small runtime identity. HNSW uses the dedicated compatible expression index, with a bounded pool of 100 to 600 candidates. If the requested depth underfills, the optional exact fallback keeps the same filters. [pgvector filtering](https://github.com/pgvector/pgvector/tree/v0.8.2#filtering)
- Lexical lookup uses the existing `simple` tsvector and GIN index. The weighted profile keeps original terms, boosts full-query and phrase matches, and uses approved title and heading fields for ranking. Independent literal AND, phrase and explicit single-token prefix modes expose parser trade-offs. Exact code matching uses the structured association table. PostgreSQL ranking differs from the archived BM25 benchmark. [PostgreSQL text search](https://www.postgresql.org/docs/17/textsearch-controls.html)
- Weighted RRF sums `path_weight / (rank_constant + rank)`, with defaults of 60 and equal weights. Each unique child gets at most one contribution per path. A terminology association influences the lexical path and receives no independent vote. Raw score scales stay separate in the trace. [Original RRF formulation](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf)
- Context comes from current database rows. Exact duplicate child text within the same source version and section is deduplicated, and each repeated parent span is included once. Entire parents must fit the token budget. Different sources and different wording retain their own ranks. Available publication, audience and jurisdiction fields are returned from hash-checked canonical metadata. Source/date metadata receives no automated clinical applicability grade.

The reader validates the external A4 stamp and verifies the active manifest and withdrawal snapshot when context is fetched and when the call is finalized. The existing security-definer boundary and forced RLS retain the same scope. Retrieved strings are data for offline inspection. [Contract](RETRIEVAL_CONTRACT.md) · [Threat model](../THREAT_MODEL.md)
