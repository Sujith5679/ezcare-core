# Corrective retrieval and termination

Each cycle assesses candidate text and current section metadata for observable overlap, qualifier wording, source types, jurisdiction and required collections. Candidate matches remain unassessed for relevance and clinical applicability. Mixed positive and null outcome wording across sources may warrant review of populations, endpoints and study design.

The planner can prioritize an unresolved independent clause, use a verified spelling, try an eligible heading-backed lexical probe, or switch to exact dense plus quarter-weight lexical fusion at increased candidate depth. An explicit HNSW experiment can fall back to exact within identical filters. Different sources remain separate even if their conclusions differ. The existing MiniLM worker can rerank one limited prefix when enabled.

The request ledger permits up to three rounds, four distinct formulations, eight retrieval invocations, 100 candidates per path, one optional rerank pass with at most 50 candidates, and a default 15-second deadline. Terminology queries, nested lexical searches and exact fallback each consume a retrieval invocation. A ranked step retains the original formulation as an alternative source of evidence. The ledger rejects repeated strategy/formulation/depth combinations and caps the correction cycle independently of the graph recursion backstop.

Stop reasons distinguish budget exhaustion, repeated plans, lack of observed progress, unsupported or unavailable scope, unresolved needs, cancellation, deadline expiration and stale authority. The final eligible spans are reloaded, reconstructed and checked against a fresh A4 receipt and the current database epoch. Terminated operations discard their evidence, citations and previous coverage references when integrity cannot be established.

Unresolved local scope is recorded as a structured gap. It can be reviewed by a later milestone without triggering acquisition here. [Timing and quality results](AGENTIC_RAG_EVALUATION.md)
