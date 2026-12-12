# Adaptive retrieval planning

The planner preserves the NFC-normalized query and the original wording. Exact dense search is the general first path. Explicit scoped identifiers use the lexical association path, and a quoted phrase can use PostgreSQL phrase search. Additional qualifiers outside a quote keep the whole query on the dense path. Collection and explicit metadata filters apply to all searches.

An unavailable required collection yields a gap. A known ambiguous abbreviation requests clarification. A dictionary identifier needs an eligible source association before driving evidence retrieval. A spelling or alias from a verified source association can provide an alternative formulation. Classification relationships remain provenance.

Deterministic decomposition recognizes semicolon-separated clauses and explicit second retrieval verbs. It preserves original wording and distinguishes separate evidence requirements from rewrites for the same requirement. If a split would detach a qualifier from the following clause, the planner keeps the complete wording. Focused lexical queries retain numerical, unit, population, temporal and negation wording while removing common search scaffolding. [Query and label comparisons](AGENTIC_RAG_EVALUATION.md)

The offline English pilot flags detectable unsupported scripts and scopes. Its explicit refusal patterns cover patient-specific requests, emergency wording and direct attempts to override instructions. Pattern coverage is limited. The separate application emergency guardrails retain their existing role.
