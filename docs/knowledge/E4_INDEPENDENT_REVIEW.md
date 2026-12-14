# E4 independent technical review

**Verdict: HOLD — do not authorize the current baseline20 accuracy experiment.**

Reviewed revision: `3980b805ca14582752cb67793613e88396011c8e` on 2026-12-14. Reviewed proposal SHA-256: `4923f7eb55ec2a3a440dcad8651276e5b12f6a93c38369bff8260a6922918549`.

This is an agent-authored technical assessment based on fresh source inspection, metadata inspection, adversarial nonmedical synthetic probes and read-only preservation checks. It is not independent human relevance adjudication or qualified clinical approval. No implementation fix, real embedding, medical evaluation query, model download, external provider call, technical/clinical review promotion, E5/F/G work, commit or push was performed. The implementation and existing proposal were left unchanged.

## Review scope and verification

Read the workspace/Core instructions, Constitution v1.1.0, current status/plan, all four E4 documents, E4 implementation and tests, relevant E2/C/E3 retrieval/resource/SQL boundaries, dataset audit, proposed queries, blinded adjudication packet, token counts, exact execution proposal and preserved execution receipts. The Constitution's current file SHA-256 matches its pin: `54340bbc896bb750ddd2ede35986b9cce3da7c80e3c1b53b5e9558a7d7e6e101`.

Fresh checks during this review:

- **194 existing E4/C/E3 Python tests passed in 3.92 seconds.** Command: `.\.venv\Scripts\python.exe -m pytest tests/test_retrieval_evaluation.py tests/test_retrieval_evaluation_boundaries.py tests/test_selective_knowledge.py tests/test_hybrid_retrieval.py -q -p no:cacheprovider`. The earlier 920-test/81-SQL-scenario record is historical evidence, not reported as a new full rerun.
- The proposal's exact bytes, **180 current implementation pins**, dataset pins, adjudication-packet hash and token-file hash match. Preparation was not rerun and no artifacts were regenerated.
- **All 60 protected B2/E3.1 files** match the preserved inventory. Historical ZIP verification matches **all 156 E3.1 implementation pins**. The old E3.1 validator's rejection of the evolved implementation remains intentional; no historical pin was replaced or bypassed as execution permission.
- A fresh **read-only** database audit matched all B2 historical fields and all **fourteen E3.1 table fingerprints**, including approval/index/deadline state. **595/595 database vectors** matched the unchanged checkpoint bytes and identities. Checkpoint SHA-256 remains `09bf51f76996efc39611eaf4a9266567990f587915f27869262efe752ade5533`.
- The database audit reused `scripts/verify_e4_database.py` with its receipt writer redirected to memory, so existing receipts were not rewritten. It executed metadata/vector-integrity SELECTs, not retrieval/evaluation questions. The container began stopped and was restored to stopped.
- The packet still contains 808 association forms, all 124 safety associations first, and 320 question forms. Assessment fields remain blank. No owner execution approval exists.

The preservation and default-deny controls are substantive strengths. Passing existing tests does not establish the correctness of the missing execution/scoring integration cases below.

Full model-weight/runtime byte scans and the 81 disposable SQL fixtures were not repeated for this review; their prior receipts were inspected. Fresh execution preflight must revalidate those actual dependencies before a future authorized experiment. No clinical/source relevance or language-equivalence score was calculated during this review.

## 1. Findings classified by severity

**High** means the issue prevents authorization of the intended accuracy experiment or a supported expansion. **Medium** means a correctness, reproducibility or measurement gap requiring closure before its affected path is used. No currently authorized clinical exposure or destructive historical modification was found.

### F01 — HIGH: baseline20 is not a meaningful top-k natural-language accuracy baseline

Evidence: [pilot selection](../../src/ezcare_core/knowledge/evaluation/preparation.py#L75), [topic/aspect/document association restriction](../../src/ezcare_core/knowledge/evaluation/adapter.py#L110), [shared candidate-store filtering](../../src/ezcare_core/knowledge/evaluation/adapter.py#L137), the exact proposal's `baseline20.evaluation_questions`, and the retained E3.1 binding metadata.

All twenty pilot questions use **one wording template**: `Find original warning context for {topic}.` Metadata inspection of the exact pre-ranking development scopes found:

| Indexed evidence units per question | Questions |
| ---: | ---: |
| 0 | 2 |
| 1 | 8 |
| 2 | 6 |
| 3 | 1 |
| 4 | 3 |

There are at most **nine child candidates** in any pilot scope. Constipation and dehydration have **zero** matching indexed warning units despite nonempty `allowed_sources`. These are known index/scope gaps, not independently established medical missing-evidence cases. Two proposed query vectors therefore have no candidate pool for the planned dense comparisons.

With at most four evidence units per scope, Recall@5/10/20 has little ranking discrimination; exact dense can enumerate every eligible child well before depth twenty. Eight questions have no evidence-unit ordering competition at all. Fixed-k precision also reflects this scope ceiling. Lexical misses, negative controls and context behavior can still be studied, but this does not establish broad medical search accuracy. Every method receives the topic, aspect and a topic-derived source whitelist; this measures **conditional ranking within an engineered scope**, not natural-language topic recognition or unrestricted retrieval over the 595-child index.

The wider inherited suite has 320 questions but only sixteen templates; 40 supplemental proposals remain excluded and are themselves template-derived. No independent realistic wording, hard-negative, missing-evidence, population or jurisdiction judgments exist. The 1,663 flagged publication pairs and zero heuristic cross-partition matches are screening results, not independent leakage clearance.

**Required action:** obtain independent source/question review before spending query embeddings; define whether the experiment is a functional smoke or an accuracy benchmark. For accuracy, prepare a new versioned, independently reviewed dataset and sufficiently competitive permitted candidate scopes, with explicit structural-gap controls and category denominators. Preserve the old suite. Any scope widening needs an explicit reviewed contract; do not remove authorization/eligibility filters as an optimization. Retaining baseline20 solely as a smoke requires an explicit revised purpose and prohibits model-selection or general accuracy claims.

### F02 — HIGH: passage-specific association IDs are cached as publication metadata

Evidence: [C publication cache](../../src/ezcare_core/knowledge/retrieval/service.py#L278), [passage-specific association metadata](../../src/ezcare_core/knowledge/selection/retrieval.py#L177), [per-slice revalidation](../../src/ezcare_core/knowledge/selection/retrieval.py#L250), and [E4 evidence projection](../../src/ezcare_core/knowledge/evaluation/execution.py#L58).

`RetrievalService.source()` caches the complete metadata result by `version_id`. E3's metadata callback includes `associations`, which belongs to each child slice. E4 subsequently trusts `passage.publication.associations` to identify the source evidence for that child. Revalidating each context row protects its source bytes but does not correct the cached association list emitted in the passage.

A nonmedical injected-reader probe returned children `a` and `b` in different sections of one publication, with association IDs `association-a` and `association-b`. Both emitted passages carried **`association-a`**. E4 can then attach a later child to the wrong evidence unit, reject its judged-span overlap, or misattribute recall/context credit.

The current warning-only pilot has one scoped evidence unit per publication, so the probe does **not** establish that this particular misattribution occurs in baseline20. It does establish that the shared projection is unsafe for the wider multi-aspect experiments. Existing slice-integrity tests do not test the emitted per-child associations.

**Required fix:** separate immutable publication metadata from per-child association/revision/context bindings. Preserve those bindings through assembly and test multiple sections/evidence units in the same version, including rejection and context-set differences.

### F03 — HIGH: the common ranking/scoring unit is not implemented consistently

Evidence: [structured versus vector hit construction](../../src/ezcare_core/knowledge/evaluation/execution.py#L37), [pre-deduplication truncation](../../src/ezcare_core/knowledge/evaluation/execution.py#L215), and [later metric deduplication](../../src/ezcare_core/knowledge/evaluation/metrics.py#L78).

One vector child expands into one hit per association; repeated children of one evidence unit remain repeated hits. The executor truncates this expanded list to twenty **before** `score()` collapses evidence IDs. Consequently duplicate chunks or association multiplicity can consume the entire window, dropping distinct evidence from the declared top-twenty evidence-unit comparison. Association iteration order can also assign separate ranks to units matched by one child without an explicit ranking rule.

A synthetic list containing twenty hits for A followed by B produced Recall@20 **1/3 after executor-style truncation versus 2/3 before that truncation**. No medical judgment was involved. The current pilot's small child pools do not trigger this particular >20-hit example; larger scopes can.

There is a further measurement asymmetry: structured hits receive the entire E2 pointer span, while vector hits receive child offsets. Vector output separately supplies complete permitted section context, but that delivered context is excluded from span coverage. A common scalar can therefore compare a full pointer with a child-only view of evidence whose surrounding text was also delivered. That may be a useful separately named layout diagnostic, but it is not an equivalent delivered-evidence metric without an explicit protocol.

**Required fix:** define and implement the common evidence-unit rank projection, tie/multiple-binding rule, deduplication and cutoff order. Bound any oversampling needed to obtain unique units. Report child representation and delivered-context coverage separately, using equivalent definitions across methods. Add end-to-end projection tests rather than testing metric arithmetic alone.

### F04 — HIGH: independent judgment completeness and source/partition validity are not fully preflighted

Evidence: [judgment defaults](../../src/ezcare_core/knowledge/evaluation/contracts.py#L40), [minimal independent gate](../../src/ezcare_core/knowledge/evaluation/authorization.py#L127), [question-map gate](../../src/ezcare_core/knowledge/evaluation/execution.py#L115), and [post-retrieval scoring gate](../../src/ezcare_core/knowledge/evaluation/metrics.py#L39).

The top-level approval binds the adjudication payload checksum, which is good. However, execution preflights only its provenance/status strings and question-ID set. Individual judgment schemas and completeness are checked after retrieval. Duplicate question records are silently collapsed by a dictionary. The preflight does not verify each gold span's source/version against the question's partition/allowed-source map, its offsets/hash against currently permitted source bytes, or its required context locators. `Span.sha256` is schema-checked but never validated against source content by this scoring path.

At item level, grade and hard-negative nulls block scoring, but all eight assessment fields can remain null; warning/precaution/population facets and required context can default to empty without distinguishing unreviewed from explicitly not applicable. A synthetic provenance-form probe with filled grades/negative flags and every assessment blank still produced semantic metrics. This is not evidence of human adjudication and no such labels were stored.

**Required fix:** validate the complete adjudication payload before any evaluation query. Reject duplicate questions, missing or unresolved required judgments, cross-partition/wrong-version gold sources, invalid source spans/hashes and unreviewed applicable safety/context dimensions. Permit separately documented full-pool relevant evidence outside existing mappings only under the approved partition/source contract. Represent independently reviewed “not applicable” explicitly. Owner confirmation and provenance strings must remain declarations backed by actual external reviewers; this technical review cannot supply them.

### F05 — HIGH: the execution entry point does not verify the claimed database isolation boundary

Evidence: [evaluation entry point](../../src/ezcare_core/knowledge/evaluation/execution.py#L256), [E4 validation](../../src/ezcare_core/knowledge/evaluation/authorization.py#L33), [direct SQL transport](../../src/ezcare_core/knowledge/evaluation/adapter.py#L149), [execution database transport](../../src/ezcare_core/knowledge/selection/execution_db.py#L15), and [existing container verifier](../../src/ezcare_core/knowledge/pilot_db.py#L71).

The E4 reader correctly uses a fixed database, explicit read role, action whitelist, base64-encoded payload, read-only transaction, statement timeout and active-index identity check. However, neither `run_evaluation()` nor its validator invokes the existing container verifier or checks the installed SQL receipt before reading. The direct transport trusts the named container. Hashing local SQL source files does not establish that those functions are installed in the current database.

Thus network-none mode, no published ports/bind mounts, pinned image, server version and TCP-disabled state are verified by the **separate audit script**, not enforced by the proposed execution entry point. The fresh review audit found the present container compliant; no actual exposure or SQL drift is alleged. The defect is failure to reject a changed boundary before a future approved run.

**Required fix:** add a read-only execution preflight binding the actual pinned container/configuration, installation receipt and completed index/vector provenance. Retain transaction-local scope/snapshot/final assertions. Do not initialize, migrate, reset, stage or reactivate the existing experiment to perform this check. F06 remains open regardless.

### F06 — HIGH: structural retrieval failures can become successful semantic result rows

Evidence: [shared adapter's sanitized failure result](../../src/ezcare_core/knowledge/selection/retrieval.py#L295), [absence normalization](../../src/ezcare_core/knowledge/evaluation/execution.py#L88), [score/commit loop](../../src/ezcare_core/knowledge/evaluation/execution.py#L218), and [metrics' use of outcome](../../src/ezcare_core/knowledge/evaluation/metrics.py#L125).

The adapter appropriately withholds evidence on source, context, encoding or ordinary value errors. But `score()` still calculates ordinary semantic metrics for such an empty failure result; `outcome` affects only the absent-evidence metric. The executor marks the row complete whenever `semantic` is non-null. A synthetic source-failure probe returned `recall@5 = 0` and `not_scored = null`. With a corrupt query cache, vector methods can consequently accumulate apparent zero-recall results while structured lookup succeeds, and the phase can count all rows as completed.

Absence normalization also searches a small set of substrings instead of enumerating validated outcomes. A synthetic `vector_source_slice_mismatch` diagnostic under an insufficient-evidence result was normalized to `missing_evidence`. This is a classifier counterexample, not a claim that the current pilot emits that exact combination. Nested C diagnostics are not considered by that top-level scan either.

**Required fix:** define typed successful-empty, unavailable-index, context-budget, source-integrity, encoder, timeout and authorization outcomes. Keep structural failures out of semantic relevance aggregates, record them explicitly and fail the experiment's structural acceptance gate. Count successful scored comparisons separately from failed/reserved operations. Unknown diagnostics must fail closed for missing-evidence success. Preserve genuine independently judged absence as a separate case.

### F07 — MEDIUM: completed checkpoint payloads are not revalidated on resume

Evidence: [query resume loop](../../src/ezcare_core/knowledge/evaluation/encoding.py#L137), [planned-count success return](../../src/ezcare_core/knowledge/evaluation/encoding.py#L202), [result resume loop](../../src/ezcare_core/knowledge/evaluation/execution.py#L150), and [query-vector consumption checks](../../src/ezcare_core/knowledge/evaluation/adapter.py#L211).

Query generation skips rows marked `complete` without reading their payloads, then returns the planned query count. An isolated temporary checkpoint with `state='complete'` and payload `not-json` was reported as **one query vector completed**; no encoder or worker was called. The probe mocked authorization/validation in its temporary root only and created no real approval. The result ledger similarly trusts complete-state rows without validating stored metrics/hits or a payload checksum.

Query consumption does check tag, model, query identity, runtime/vector hashes, dimensions and norm. That protects consumption against many accidental corruptions, but it does not make the producer's resume-success claim correct; together with F06, a consumption failure may contaminate comparison results rather than invalidate the phase.

**Required fix:** verify every reused complete row, exact expected identity/count, payload checksum, finite normalized vector, manifest/model/runtime binding and historical generation receipt. Validate resumed result payloads too. Retain one-time reservations and immutable deadlines; corruption must not silently trigger re-encoding under the old count approval. Persist actual verified counts and worker resource/token receipts.

### F08 — MEDIUM: context-budget admission differs between structured and vector methods

Evidence: [structured skip-and-continue policy](../../src/ezcare_core/knowledge/structured/service.py#L186) versus [vector pooled-context exception](../../src/ezcare_core/knowledge/selection/retrieval.py#L228).

Structured lookup retains fitting results and skips a later candidate when its required context would exceed the aggregate budget. The vector adapter instead throws when the pooled required context exceeds the same limit and discards all evidence. Equal numerical budgets therefore do not mean equal admission behavior. Multi-aspect structured results also apply a per-aspect limit before the later global E4 cutoff, rather than a common global candidate-ranking rule.

Metadata inspection found the nominal pilot's per-question union of eligible required contexts at **no more than 19,228 characters**, with no individually oversized scoped unit. Therefore an aggregate overflow is **not established for baseline20**. This is a confirmed policy mismatch affecting larger future comparisons, not a fabricated current failure.

**Required fix:** specify and test a common whole-context admission policy and the relationship between ranking, final result count and context budget. Never truncate required qualifications or bypass held context to equalize counts.

### F09 — MEDIUM: operation-wide resource enforcement and instrumentation remain incomplete

Evidence: [query parent and final commit](../../src/ezcare_core/knowledge/evaluation/encoding.py#L108), [evaluation parent validation](../../src/ezcare_core/knowledge/evaluation/execution.py#L256), [bounded worker](../../src/ezcare_core/knowledge/selection/execution_resources.py#L146), [generation checks](../../src/ezcare_core/knowledge/evaluation/adapter.py#L124), and [saved result fields](../../src/ezcare_core/knowledge/evaluation/execution.py#L231).

The worker has real Windows Job Object containment and repeated deadline/memory/storage checks. CPU/model/hash thread settings and zero network/download budgets are explicit. These strengths should be retained. Nevertheless, expensive outer validation runs before worker containment; its full hashing/source checks are not interruptible by the worker deadline or hard memory limit. Query generation has no fresh final receipt/deadline check after its last commit or all-complete resume. The worker helper has no final deadline/storage recheck after `communicate()` returns; the evaluation wrapper adds receipt checks, but the whole invocation is not one uniformly bounded region. Four model threads also must not be presented as an OS-wide four-CPU quota.

Profiling labels do not fully separate the requested work: `query_encoding` in the evaluator times checkpoint access, not the encoder's inference; `review_generation` times a digest after the substantive review/source checks already occurred in validation; optional reranking is not connected to the real E4 executor. C's own component/end-to-end timings exist but are discarded from the saved E4 payload. Naming twelve stages does not establish that every stage is measured in an executable experiment.

**Required fix:** test operation-wide boundary/final-commit checks, preserve verified resource/token receipts and save request-wide timing plus the reused C timings with precise definitions. Reconcile inference versus cache access and actual review-check costs. These are E4 verification requirements, not permission to build an E5 authority cache.

## 2. Technical readiness of each retrieval method

| Method | Implemented at the reviewed revision | Readiness |
| --- | --- | --- |
| Structured topic/aspect | Existing E2 service plus E4 scope projection and loop | Callable after real approvals/judgments, but intended accuracy experiment blocked by F01/F03–F06; full spans and context admission need explicit comparison semantics. |
| Dense exact | Existing C exact pgvector path; E4 BGE query-checkpoint reader | Same blockers; projection/cache defects also affect larger scopes. Baseline20 exhausts its small scopes before meaningful top-k competition. |
| Lexical | Existing C/PostgreSQL lexical path and E4 profile | Real path exists; same shared output/scoring/isolation blockers. It does not require query vectors itself. |
| Weighted hybrid | C fusion injection and deterministic .75/.25 min/max fusion | Algorithm exists, including constant-score/tie rules. Real experiment shares all projection and scoring blockers; synthetic arithmetic is not quality validation. |
| RRF | Existing C fusion, equal weights, constant 60 | Algorithm exists and is covered by existing tests; the experiment remains blocked by shared methodology/output controls. |
| MiniLM reranking | Existing C reranker; synthetic E4 scorer/ordering probe; phase budget | **Not an executable E4 medical experiment.** Baseline executor explicitly rejects this phase. No E4 real scorer wiring, pair accounting, failure/fallback policy or complete profiling path. A fixture can skip reranking when no scorer is supplied. |
| Multi-query | D lexical-form planning and a synthetic multi-read loop | **Preparation/fixture only.** No approved medical execution/variant-vector routing and combined ranking/judgment integration. |
| Selective corrective | Planned variant and synthetic externally supplied `correction_needed` flag | **Preparation/fixture only.** No E4 production insufficiency trigger, correction budget consumption and combined-result executor. |
| Query decomposition | D clause/qualification planner; sixty proposed original/subquery inputs | **Preparation/fixture only.** Proposal has no evaluation-question records for this phase; independent intent/aspect judgments and result aggregation are not implemented. |

Evidence for the last four statuses: [fixture-only dispatcher](../../src/ezcare_core/knowledge/evaluation/comparisons.py#L78), [baseline-only execution gate](../../src/ezcare_core/knowledge/evaluation/execution.py#L124), and [phase definitions](../../src/ezcare_core/knowledge/evaluation/preparation.py#L242). The false `execution_ready` flags for these phases accurately disclose that later work is needed. They must not be interpreted as “all nine real experiments implemented.”

Model-specific assessment:

| Model | Verified design | Remaining blocker |
| --- | --- | --- |
| BGE-small | Existing local revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`; query prefix; CLS; L2; 384 dimensions | Query-role code is real, but current tests use injected encoders. Close preflight/checkpoint/resource gaps and finalize a meaningful approved question set first. |
| BGE-M3 | Local revision `5617a9f61b028005a4858fdac845db406aefb181`; no query prefix; existing CPU ONNX dense CLS; L2; 1,024 dimensions | Generic query worker supports it; E4 medical retrieval access rejects non-BGE-small. Its new 595-passage index/executor is not implemented. |
| Qwen3 | Local revision `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3`; exact instruction/newline prefix; last unmasked token; L2; native 1,024 dimensions | Same separate passage/index/executor gap. No width-reduction experiment or cross-model vector reuse is authorized. |

The existing [DenseEncoder query/pooling implementation](../../src/ezcare_core/knowledge/benchmark_dense.py#L168) is reused, not replaced. Local-only loading, fast tokenizer, special tokens, no truncation and reference float32 execution are appropriate. English-only baseline evidence and provisional historical cross-language results establish no Hindi, Tamil, Hinglish or Tanglish medical coverage. No translation approval was found.

## 3. Required fixes and remaining blockers

Before the next authorization review:

1. Resolve F01's experiment purpose and scope, keeping structural index gaps distinct from semantic absence. Avoid embedding questions whose approved experiment has no indexed candidates unless explicitly budgeted as structural controls.
2. Correct per-child binding preservation, rank projection/cutoffs, judgment preflight, structural failure handling, checkpoint reuse and execution isolation. Add synthetic end-to-end tests through the actual E4 adapter/executor interfaces, including same-publication/different-evidence rows, duplicate-heavy windows, corrupt completed rows and mismatched gold partitions.
3. Close affected context/resource/profiling gaps before the larger experiments; record a precise failure policy and resource accounting. Existing passing tests mock most approval/model boundaries and do not invoke `generate_queries`, `evaluate_phase` or `run_evaluation` end to end. Do not mistake the 194 passing cases for those integration proofs.
4. Obtain actual independent publication-family review and exact-source relevance adjudication. The 808 blank association forms and 320 blank question forms are materials, not judgments. Prioritize all 124 safety associations. Require independent agreement/resolution provenance and permitted complete context; never promote the 32 historical agent proposals into labels or technical decisions.
5. Prepare and review a **new** manifest/checksum after any implementation, dataset, scope or configuration change. Preserve the reviewed proposal as historical preparation; do not patch its pins or create an execution receipt for it during remediation.

For later frozen execution, add an auditable development-result/configuration freeze receipt binding the selected profiles and dataset before frozen access. Current [receipt validation](../../src/ezcare_core/knowledge/evaluation/authorization.py#L94) has phase-specific authority but no predecessor/result-lock dependency. Explicit owner phase approval remains necessary; the narrative `baseline_first` field alone does not enforce freeze sequencing. Keep development/frozen review views separate; the current adjudication packet contains both partitions in one file.

All F06, privacy/security, authentication, clinical and release gates remain open. Clinical validation and independent language/medical evidence are separate blockers to any clinical or multilingual claim. They are not satisfied by this report or by a future retrieval score.

## 4. Assessment of baseline20 authorization and resource budgets

The proposal is exact and reproducible as a preparation artifact: bytes/pins match; model/runtime revisions, source identities, child geometry, partition versions and input counts are recorded. Its `execution_ready: true` should be read as an implementation flag, **not this review's readiness verdict**.

| Operation | Current exact proposal | Assessment |
| --- | --- | --- |
| Query generation | 20 BGE-small query vectors; 362 input tokens; no passage vectors; 1,800 seconds | Separate E4 approval is correctly required; do not authorize until question/purpose and preflight/checkpoint issues are resolved. Two current questions have empty indexed scopes. |
| Evaluation | 100 logical method/question comparisons; 21,600 seconds; independent adjudication checksum required | HOLD. Code/protocol defects and missing actual judgments remain. These are not 100 SQL statements: one vector lookup makes several reads and repeated integrity passes. |
| Resources | Four model/hash threads; batch 16; 2 GiB parent/worker tree; 64 MiB per-operation working directory; zero existing-DB writes | Worker controls exist, but operation-wide limits need F09 closure. The existing PostgreSQL container is an independent resource boundary. No paid, network, download or existing-index growth scope is granted. |

The six-hour evaluation ceiling is a **bounded attempt, not demonstrated feasibility**. Source inspection identifies roughly one full validation per comparison, repeated whole-cohort generation checks around vector requests, and a further final generation check in E4. On normal current-pilot paths, including the two empty scopes, this can reach approximately **499 validator invocations and 103 full runtime scans** for evaluation including its parent/worker boundaries. The two query batches add approximately seven full validations/runtime scans. Fail-closed paths can reduce those counts; these are control-flow estimates, not measurements of medical execution.

Every E4 validation hashes all three primary model artifact sets, even for a BGE-only phase, and rebuilds the full source/binding closure. Preserved receipts record ~21–23 seconds for a full source pass and substantial runtime-scan variation (~21–83 seconds across observations). Multiplying these costs makes multi-hour validation overhead plausible before significant ranking work. The 48-hour later-phase caps do not solve the methodological problems or demonstrate practical completion.

Avoid repeating model/layout Cartesian products or new embeddings merely to profile this overhead. First capture accurate existing-stage counts/timings and remove demonstrably redundant work only through a separately reviewed equivalent dependency closure and fresh manifest. Request-local immutable-object reuse may be investigated; persistent unverified authority caching, skipped source checks and E5 implementation are not authorized. Do not benchmark away the source, review, permission, context or final freshness guarantees.

The later M3/Qwen counts (595 passages each; 153,055 / 135,080 exact passage tokens; 20 targeted queries each), six/twelve-hour per-operation caps, 6 GiB memory and isolated model-index proposals are useful planning. They are not executable authorization candidates until those executors and their real accounting/isolation are implemented and reviewed. MiniLM's 400-pair/512-token bound and the multi/corrective/decomposition counts are likewise planning ceilings, not completed execution support.

## 5. Recommended sequence for completing E4

1. **Owner reviews this HOLD and authorizes a bounded remediation scope**, with no real embeddings/evaluation. Fix the identified implementation/control defects and add adversarial synthetic integration cases. Preserve all existing manifests/checkpoints/indexes and remain at INR 0.
2. **Complete independent evidence and dataset review.** Review source families, all safety associations first, realistic query wording, exact relevant spans, full-pool negatives, negation/uncertainty, population/jurisdiction and genuine absent-evidence cases. Keep original technical decisions pending unless separately changed by the owner; any such change invalidates the old proposal.
3. **Specify a meaningful small first experiment.** Keep Layout C/BGE-small as the reference, but define the common ranking unit and competitive authorized candidate pool, category coverage, controls, failure policy and paired reporting. Version and freeze the reviewed question/source partitions. Do not edit the old frozen suite in place or silently broaden scope.
4. **Prepare a new exact proposal and repeat technical review.** Include current code/runtime/model/source/vector/index identities, independent judgment hashes, verified query/token counts, strict operation-wide limits and the fresh read-only isolation preflight. Keep query generation and evaluation receipts distinct. Human approval must identify the new checksum and operation; no E3.1 deadline/approval carries forward.
5. **Only after explicit query-generation approval**, produce the approved natural-query vectors with exact validated checkpoint/accounting receipts. Review completion and integrity before the separate medical-evaluation authorization. No extra inference, retries or resumed regeneration may exceed the approved counts.
6. **Only after independent adjudication and explicit evaluation approval**, run the small controlled BGE comparison. Reject structural failures as quality evidence; retain raw rankings, source bindings, context diagnostics, scored/excluded denominators and measured component/end-to-end/resource receipts. Review the result before expanding development execution.
7. **Implement/review targeted optional executors**, one ablation at a time. MiniLM, multi-query, corrective and decomposition need real E4 integration and accounting; M3/Qwen need independently authorized passage generation and isolated model-specific indexes. Retain equivalent source/collection/review/context conditions. Avoid the full Cartesian product.
8. **Freeze development decisions before frozen evaluation.** Bind chosen profiles/parameters and independent judgments to an owner-reviewed freeze receipt, then separately authorize the exact frozen run. Report limitations and contamination if later changes are made. Do not tune on frozen outcomes or automatically proceed to E5, F or G.

## 6. Final verdict

**HOLD.** Historical preservation, explicit separate E4 receipts, source/partition guards and arithmetic primitives provide a useful foundation. They do not make the current baseline20 proposal ready for an accuracy experiment. The dataset/candidate ceiling, missing actual adjudication, shared output/scoring defects and execution preflight gaps require resolution. Several other proposed methods are intentionally preparation/fixture-only and are not sufficiently implemented for controlled medical execution.

This review authorizes no remediation implementation, embedding generation, medical evaluation, clinical approval, index alteration or later milestone. Stop for owner review and a new explicit instruction.
