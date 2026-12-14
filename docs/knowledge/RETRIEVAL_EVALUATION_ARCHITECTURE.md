# E4 retrieval evaluation architecture

E3.1 execution at `93c17ad` is accepted. E4 prepares evaluation tooling, synthetic verification, independent adjudication materials and a separate experiment proposal. It grants no medical evaluation or embedding execution permission. INR 0, Core-only, offline, candidate-only operation and all existing release gates remain in force.

## Reuse and boundaries

E4 adds an evaluation package under `knowledge/evaluation`; it does not replace retrieval. E2 `Store`, `Authority`, `Service`, topic/aspect resolution and current eligibility remain authoritative. `selection.OfflineRetrieval` routes E2 structured requests and C exact dense, PostgreSQL lexical, provenance assembly, RRF and optional reranking. C has one additional injectable fusion callback, defaulting to its unchanged RRF. E4's score-weighted comparator uses that callback. D's `requirements` and `lexical_form` prepare bounded query variants and decomposition. No new graph, search engine, vector database or application endpoint is introduced.

```mermaid
flowchart TD
 P[Immutable E4 proposal and separate operation approval] --> G[Dataset, implementation, runtime and current source checks]
 J[Independent relevance and publication-family review] --> E[Medical evaluation gate]
 G --> E
 E --> S[Exact partition and common Layout C evidence scope]
 S --> R[Existing E2 / C retrieval adapter]
 R --> F[Fresh final authority and context validation]
 F --> M[Evidence-unit and source-span metrics]
 M --> O[E4-only result and profiling receipts]
```

Preparation reads current source context for review; it does not execute the question suite. Synthetic comparisons use explicitly fictional marker/folder text and injected vectors/scorers. Those scores establish arithmetic and control-flow correctness only.

## Historical implementation preservation

The executed E3.1 manifest remains exactly `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96`. Its implementation revision is `e7d9788b306fb3123ee9162a30700d56ec455bec`. The original approval, checkpoint, deadline, vectors, context bindings and execution receipts remain untouched.

[Historical reference](../../data/evaluation/e4/e31-reference.json) records all 156 original checkout SHA-256 pins, historical Git blob identities where tracked, and an immutable local ZIP checksum. The ZIP contains exact checkout bytes, including ignored runtime metadata pinned by the original executable; those ignored files have no historical Git blob. Git versus checkout comparisons permit only CRLF/LF differences and record both byte identities. ZIP member hashes must match the original executable, independently of the current tree.

**E4 additions and the two explicit adapter changes deliberately invalidate E3.1's current-tree implementation equality.** The old validator must reject the evolved tree. E4 never suppresses that rejection, rewrites historical pins or invokes E3.1 execution authorization. Historical byte verification is a separate read-only operation, not permission to replay the old executor. The original absolute deadline remains expired and is not read as an E4 budget.

## Separate E4 authorization

The local canonical `data/corpus/evaluation-e4/proposal.json` binds the historical reference, exact source/index identities, all 595 Layout C children, binding digest, source/review generation, runtime, three model artifacts/profiles, dataset file checksums, tokenizer counts and current implementation/test/script pins. Its checksum is the execution identity. Preparation records `execution_approved: false` and creates no owner receipt.

Each phase and operation requires its own `ezcare.e4-owner-approval.1` receipt: `query_embeddings`, `evaluate`, `passage_embeddings` or `model_index`. Receipts identify the exact E4 manifest, phase, operation, local owner and independent absolute start/deadline. No E3.1 receipt is accepted. Separate query and evaluation budgets cannot substitute for one another. Persisted run metadata binds the entire receipt; changing it cannot restart an existing run. Reservations are committed before work. Interrupted reservations remain consumed and cannot automatically regenerate embeddings or replay queries.

The implemented first execution path is BGE-small Layout C and the five baseline comparisons. Optional ablations have deterministic synthetic support and exact preparation budgets. M3/Qwen passage/index operations and real optional ablations still require their own executor implementation review as well as operation approval. A proposal for these later operations is not an installed indexing capability. Only `baseline20` is the initial execution approval candidate; no later phase runs automatically.

Medical evaluation additionally requires independently cleared publication-family/leakage review and an independent judgment payload whose checksum appears in the evaluation approval. Each question must have current dataset/generation-bound judgments. Query encoding approval alone grants no evaluation authority; technical owner decisions and clinical approvals are separate records.

## Equivalent scope and read-only index access

Every phase uses exact `allowed_sources` and source versions from one partition. E4 restricts both E2 and C association pools **before ranking** to evidence represented by the completed Layout C bindings. Each request retains the same topic, aspects, collections, candidate review mode, depth 20, result limit 20 and 32,000-character complete-context budget. Scope is not widened to fill an empty result. Full-registry coverage and known Layout C omissions are reported separately and are not removed from an independently defined end-to-end relevance denominator.

An E4 request verifies its exact query, partition, sources, version map, topic/aspect scope and method. The shared adapter then performs current source/permission/context eligibility. SQL receives only the permitted associations before dense or lexical ranking. Reader responses must remain bound to the exact completed index. E4 opens **read-only transactions**, uses the existing NOLOGIN reader and exposes only `state`, `terms`, `exact`, `lexical`, `context`, `assert`. It exposes no staging, activation, review, rollback, migration or generic SQL operation. Historical SQL approval rows remain provenance of the existing active index; E4 permission is checked independently before every new read.

Natural query vectors come only from E4 query checkpoints, tagged `natural_query` and bound to exact query text, model and vector checksum. They cannot come from an E3.1 passage checkpoint. Every fresh encoder invocation explicitly uses `DenseEncoder.encode(..., "query")`. Batch inputs are reserved and claimed once; normalization, dimensions, token lengths, runtime receipts and final deadlines are checked before commit. The existing network-denying bootstrap, credential-stripped subprocess environment, Windows Job Object, memory, cancellation and storage controls are reused. Failed or expired work cannot produce a successful result receipt.

## Profiling and E5 handoff

Request-local nested spans cover runtime integrity, manifest validation, global authority, review generation, query encoding/cache access, database communication, dense ranking, lexical ranking, fusion, reranking, source-context resolution and final validation. Inclusive and exclusive timings are reported separately. Database reads measure total server function time with ordered materialized CTEs; dense/lexical server timings include their SQL scope checks. Client residual includes process/transport time. These are not claims of isolated vector arithmetic or wire latency. Existing C component timings remain available.

E3.1's vector path validates once with full runtime hashing, then invokes a fresh full-cohort generation validator four times around the adapter/C service. Source checks, repeated implementation/model checks and one full runtime hash can plausibly dominate the reported ~60 seconds. This is a control-flow explanation, not a newly measured medical-query decomposition. E4 profiles allowed validation components without running evaluation questions; query/ranking stages remain unmeasured until separately approved execution.

E5 recommendations: measure these spans on the approved baseline; compare SQL server and client residual; quantify duplicated full-cohort checks; only then propose a generation-bound revocable validation lease with exact dependency/invalidation proofs. No persistent unverified authority cache, skipped integrity checks or E5 implementation is introduced.

See [benchmark](MEDICAL_RETRIEVAL_BENCHMARK.md), [assessment](EVIDENCE_RELEVANCE_ASSESSMENT.md) and [actual results/approval proposal](E4_EVALUATION_RESULTS.md).
