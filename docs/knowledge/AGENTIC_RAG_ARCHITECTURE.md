# V0.2.2-D offline agentic retrieval

D uses the existing Python 3.13 and LangGraph 1.3.0 lock. A compiled `StateGraph` orchestrates C's retrieval operations on the isolated B2 index. The graph stores transient state in one invocation and uses the existing knowledge reader role. [LangGraph overview](https://docs.langchain.com/oss/python/langgraph/overview) · [Database boundary](KNOWLEDGE_DATABASE.md)

```mermaid
flowchart TD
    Start --> V[Validate synthetic educational scope]
    V --> A[Analyze and identify evidence requirements]
    A --> S[Select collections and check terminology]
    S --> P[Plan an allowlisted retrieval]
    P --> R[Execute bounded retrieval]
    R --> E[Assess observable coverage]
    E --> C[Choose a correction or stop]
    C -->|Distinct permitted plan and remaining budget| R
    C --> M[Merge candidates and optionally rerank]
    M --> F[Assemble and revalidate evidence]
    F --> End[Return a structured outcome]
    V -->|Blocked scope| End
    S -->|Missing collection or ambiguous term| End
    R -->|Deadline, cancellation or stale snapshot| End
    F -->|Revalidation failed| End
```

Scope, query requirements, collection selection, retrieval, assessment, correction, merge and final context have separate node responsibilities. The typed runtime owns the retrieval interface, the authority stamp, the database epoch, and the request-wide ledger. No graph checkpoint, external tracer or application route is configured. Eligibility metadata is reused inside an invocation and verified authoritatively at the end.

The optional Gateway exercise uses Contract 0.1 with both guardrails and a fixture-only provider. It sends a finite set of already-authorized corrective action identifiers. No request text, evidence, database parameters, URLs or credentials enter that payload. The graph independently validates the returned choice against the current options. Decomposition and evidence assessment remain deterministic. [State and result](AGENTIC_RAG_STATE.md) · [Adaptive planning](ADAPTIVE_RETRIEVAL.md)

The current seams are the query-to-requirements planner, the bounded formulation and strategy planner, the source-row-to-coverage evaluator, and the allowlisted corrective-action advisor. A later decomposition adapter would propose source spans in the original question. A rewrite adapter would propose alternate formulations under the same scope, and a relevance adapter would propose findings for existing evidence identifiers. Core must validate those outputs and keep authorization, eligibility, SQL and budgets in the deterministic workflow.
