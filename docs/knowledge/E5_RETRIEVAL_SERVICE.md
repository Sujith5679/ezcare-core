# E5 private retrieval service

Implemented for the local nonclinical PoC; no patient/API route or answer generator is enabled. The fixed reference is the completed E4 continuation over the unchanged 595-vector E3.1 index. Real E5 corpus execution requires separate owner authorization.

The synchronous Python interface is `ezcare_core.knowledge.realtime.RetrievalService`. A trusted host must supply `authorize(request)` to enforce its approved actor/source scope. It is checked before queueing, before dispatch and before evidence release. The default denies execution. F must bind this callback and cancellation to the application's deterministic authorization/consent/session policy; model output cannot grant access.

```python
from ezcare_core.knowledge.realtime import Request, RetrievalService

# The host supplies these values under its separately authorized execution scope.
with RetrievalService(data_root, authorize=approved_scope_check) as service:
    result = service.retrieve(
        Request(query=wording, topic=focus, allowed_sources=permitted_sources,
                method="corrective", rerank=True),
        cancelled=cancel_event.is_set,
    )
```

One isolated worker retains local BGE-small and optional MiniLM instances across requests. The existing pinned runtime is verified once per worker; model files are verified around initial loading. Model replacement requires a new approved reference/process. Query vectors and verified source loads are cached only within a request/authority snapshot; final checks open fresh authority snapshots. No evidence/result/query-vector cache crosses requests, and no query vectors are written to disk.

Supported methods are structured, exact dense, lexical, RRF hybrid, multi-query, selective corrective and conservative decomposition. E2/C provide retrieval/context checks; D/E4 provide the maximum-three-attempt planner and unique-unit projection. Optional reranking is limited to 20 pairs per attempt. Encoder runtime unavailability can fall back to verified lexical retrieval; unavailable/overlength reranking retains verified fused order with an explicit warning. Source/permission/hash/generation failures release no evidence.

Requests default to 30 seconds, capped at 60, including queueing and cold initialization. Windows Job Objects enforce a 2 GiB worker-tree budget; four model threads and 64 MiB temporary storage limits reuse existing controls. Timeout/cancellation discards the worker tree. The existing socket-only database must already be running under owner control; this service does not migrate, initialize, stage or activate it. Source/index/function fingerprints are checked at request boundaries; SQL uses the existing fixed read role and read-only scoped transport.

`Response` carries typed outcomes, unique evidence units, matched spans, full context with byte hashes, HTTPS citations, source versions, publisher/license/attribution/jurisdiction/dates, review generation and timings. Citation ranges are checked against delivered context. `clinical_review` stays `pending`; `answers_generated` is zero. This is input for F, not a generated medical answer or clinical validation.

Verification: 108 focused checks passed, including 26 E5 cases with synthetic models/evidence and actual synthetic IPC cleanup. E4 measured retrieval medians are recorded in [E4 results](E4_EVALUATION_RESULTS.md). Real E5 cold/warm latency, combined loaded-model memory and end-to-end chatbot performance are unmeasured; no E5 corpus request was executed. Linux containment, broader optimization/model comparison and independently adjudicated accuracy remain deferred. F implementation can consume this interface with synthetic fixtures; clinical/security/release gates remain open.
