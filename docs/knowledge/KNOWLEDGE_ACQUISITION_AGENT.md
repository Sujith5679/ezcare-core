# V0.2.2-E controlled knowledge acquisition

E is a separate, bounded LangGraph workflow for the local owner CLI. It accepts D gap signals or a non-identifying topic from the fixed taxonomy. It inspects the original read-only acquisition journal and current A4 metadata, selects retained item routes, and uses the existing parsers and A4 to check permitted bytes. Candidate state goes to a separate SQLite ledger under `data/corpus/`. [Existing source and A4 architecture](INGESTION.md) · [Eligibility](RETRIEVAL_ELIGIBILITY.md)

```mermaid
flowchart TD
    R[Validate and deduplicate gap] --> C[Inspect local coverage]
    C --> S[Select retained source routes]
    S --> D{Justified exact local inspection?}
    D -->|Coverage, ambiguity or source review needed| F[Record structured stop]
    D -->|Exact retained or synthetic item| I[Discover identity and check permissions]
    I -->|Held or withdrawn| H[Record metadata-only hold]
    I -->|Permitted| W[Verify and normalize in bounded worker]
    W --> A[Apply A4 and detect duplicates]
    A --> P[Stage candidate and audit history]
    P --> F
    H --> F
    W -->|Cancel or deadline| X[Store resumable checkpoint]
    F --> O[Optional local owner review]
    O --> T[Synthetic fixture index proposal only]
```

The source journal and current B2 manifest are read-only in E. The parser runs in a short-lived process with an allowlisted input and sanitized JSON output. Python audit hooks deny sockets, child spawning and writes, and the parent terminates the child on a parse deadline or cancellation. This boundary remains limited to reviewed local XML and JSON receipts and synthetic fixtures. Production operating-system parser isolation, PDF approval and a live acquisition transport remain separate gates.

Discovery requests, admitted sources, candidates, local artifact bytes, staged database size, parsing, processing, graph transitions and elapsed time are bounded. An interrupted stage leaves committed decisions intact. Metadata discovery runs synchronously at controlled boundaries, so the measured deadline applies to worker waiting with explicit reporting for process startup, cleanup and local metadata overhead. External traces and persistent graph checkpoints are disabled.

The opt-in Gateway fixture sends one registered action identifier under Contract 0.1. Both guardrails apply, retries are zero, and the result carries zero authorization. Deterministic policy owns transitions and budgets. [Results](KNOWLEDGE_ACQUISITION_RESULTS.md)
