# Agentic retrieval state and result

The versioned graph state holds the request ID, original and normalized query, intent hints, requirements, active manifest, collections, verified terminology, current plan, attempts, candidate references, coverage, gaps, conflict indicators, eligibility, remaining budgets and terminal outcome. Candidate and context text live in transient local execution state. The offline `explain-graph` CLI optionally renders the derived query plan and node names.

| Result | Meaning |
| --- | --- |
| `retrieved_unassessed` | Potential supporting evidence passed source and scope checks. The evaluator leaves semantic and clinical adequacy unassessed. |
| `insufficient_evidence` | An explicit procedural evidence gap persists. Any accompanying passages remain individually verified and provisional. |
| `clarification_required` | A verified ambiguity needs the intended meaning. |
| `unsupported_scope` | Scope or detectable language falls outside the offline pilot. |
| `review_required` | Observable mixed outcomes surfaced for a comparison whose actual conflict needs review. |
| `execution_failure` | A deadline, cancellation, stale index or transport or integrity failure prevented eligible delivery. |

`Outcome` returns citations with document version, section, source URL, license, exact source offsets and hashes. It includes attempts, strategy choices, budget counts, timing and pending clinical review. `Gap` records the affected evidence requirement or collection and whether a bounded local correction is possible. These are research signals for the later reviewed workflow. Gateway fixture traces contain only finite action identifiers. Synthetic evaluation receipts store case IDs, scores, budget and procedure counts. [Architecture](AGENTIC_RAG_ARCHITECTURE.md)
