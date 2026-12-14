# E4 implementation and functional experiment — 2026-12-14

## Authorized continuation completed — 2026-12-14

Executed committed `d4534bb` with exact proposal `c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62`, `engineering6` / `evaluate`. Its new immutable window was **21:49:14.268–22:15:36.268 IST**; completion was **21:52:33.585 IST**. Actual wall time **199.317 seconds**, accepted worker time **195.820 seconds**. **54/54 records passed**: two inherited payloads preserved exactly, 52 new records, **40/44 additional retrieval requests**, **80/80 MiniLM pairs**, **zero embeddings**. The dataset produced 36 candidate-evidence results and 18 known index-gap controls. All semantic scores remain null; no medical accuracy, independent judgments or clinical validation is claimed.

| Method | Four search-case latencies, seconds: min / median / max |
| --- | --- |
| Structured | 1.436 / 1.549 / 1.852 |
| Dense exact | 3.061 / 3.206 / 3.464 |
| Lexical | 2.965 / 3.112 / 5.186 |
| Weighted hybrid | 3.377 / 3.603 / 4.521 |
| RRF hybrid | 3.196 / 3.409 / 3.680 |
| MiniLM | 4.215 / 4.364 / 10.921 |
| Multi-query | 6.436 / 6.747 / 6.982 |
| Corrective | 3.256 / 3.410 / 3.528 |
| Decomposition | 3.371 / 3.684 / 9.470 |

These request times include source/eligibility checks and any method-specific attempts; the two inherited request timings are retained. Controls issue no retrieval and are excluded from this table. Corrective retrieval stopped after the first sufficient result in each search case, consuming four fewer requests than its maximum. Profile totals include global authority **74.754 s**, database communication wall **43.116 s** (client residual **22.323 s**), source/context **21.325 s**, runtime integrity **21.582 s** and reranking **10.326 s**. Nested inclusive spans must not be summed as independent wall time.

Peak observed executor tree **918,675,456 bytes**; result working storage **556,987 bytes**. All caps passed. The runner's fresh source/runtime/index/database checks completed successfully, comparing all fourteen E3.1 tables and B2. The 595 passage vectors, 60 protected files, ten historical lineage inputs, old deadlines/receipts/checkpoints and two inherited result payloads are unchanged; container restored to stopped. Completion and resource receipts are in `data/corpus/evaluation-e4/results-<checksum>-engineering6/`. Final checkpoint SHA-256: `8d9e459252618c52ff78a870575ec37244013785b18158e8de614502d678d288`. All 187 pinned executable files were archived before E5 edits in `history/engineering6-<checksum>.zip`; current-tree changes do not rewrite or revive the historical execution pins.

E5 implementation then proceeded with focused synthetic checks only. [Private service, limits and unmeasured performance](E5_RETRIEVAL_SERVICE.md). No further real-corpus execution, model download, provider call, medical answer, patient/clinical enablement, commit or push occurred. Historical preparation/interruption records follow.

## Minimal continuation proposal — not executed — 2026-12-14

From committed `ed69d2e`, the existing E4 runner now resolves an additive versioned proposal and can seed a new result ledger with the two exact historical payloads. It reads all ten original query vectors from their original read-only checkpoint. Original manifests, receipts, checkpoints, result provenance and deadlines remain unchanged. Historical receipts are checked at their original start solely to establish provenance; a new receipt is required for any continuation execution.

**Exact continuation SHA-256:** `c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62`.

Local immutable manifest: `data/corpus/evaluation-e4/proposal-c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62.json`. Preparation/validation receipt: `continuation-preparation-<checksum>.json` in the same directory. `proposal.json` still contains the original interrupted proposal.

| Continuation scope | Proposed bound |
| --- | --- |
| Inherited work | **10 completed query embeddings / 203 original tokens; two validated provisional result records**, preserved byte-for-byte. No regeneration or replay. Their source/query/runtime/context/receipt bindings are checked before reuse; source/permission/index freshness is checked at execution boundaries. |
| Remaining work | **52 records:** 34 search-method results plus 18 known index-gap controls issuing no query. At most **44 additional retrieval requests / 80 MiniLM pairs**; inherited requests do not consume this additional allowance. Successful completion combines two inherited and 52 new records, with explicit inherited provenance. |
| New embeddings/index work | **Zero query or passage embeddings**, zero rebuilding/staging/activation; reuse the unchanged **595-vector** E3.1 index. Encoding operations are excluded from this proposal. |
| Execution budget | One new **1,582-second / 26m22s** immutable window, starting only after owner authorization. Recorded prior elapsed time is 217.755263 seconds; combined allowances stay below the original 1,800 seconds. Original start/deadline remain fixed historical facts. Four model/hash threads, 2 GiB executor-tree memory, 64 MiB new evaluation working storage. |
| Safety/cost | Existing source/version/association/collection scope, licensing, integrity and freshness checks, read-only isolated database, zero existing database writes, offline execution and **INR 0**. Semantic scores remain null; no human judgments, clinical approvals or patient/application exposure. |

**153 focused tests passed**, including 11 new continuation cases for expired historical receipts, content-addressed selection, encoding/evaluation denial, changed input hashes, current source/context validation, inherited result copying, no replay and remaining-budget accounting. Changed-file Ruff lint/format and Git whitespace checks passed; no exhaustive regression was run. Final proposal validation passed all **187 current implementation pins**. Read-only verification matched B2, fourteen E3.1 table fingerprints, all 595 passage vectors and 60 protected files. Original query/result checkpoint hashes remain `92da77b637ca75058f2231764be9db52f2f9757975717d171316b0b681df5cce` / `11438d92acb1cf2d1272d936311eea2d664bc8c4faa321e44bb00777e137fc41`; the two original payload hashes are also bound in the new manifest.

**Await owner authorization** for the exact new checksum, phase **`engineering6`**, operation **`evaluate`**, and the proposed 1,582-second window. No new execution receipt, query/result run directory, embedding, retrieval request, clinical judgment, commit or push was created. After authorization, use the existing `python scripts/run_e4.py experiment --manifest-sha <checksum>`; its worker uses the corrected storage helper, preserves imported payloads and enforces the additional work cap. No query-encoding operation is needed or permitted. Successful E4 completion precedes E5, then F and G; none is begun by this preparation.

## Authorized functional execution — incomplete — 2026-12-14

The owner authorized the exact `engineering6` checksum `37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0` from revision `518bfe7`. Its two separate receipts use **21:09:01.519–21:39:01.519 IST**, one immutable 30-minute window. A launch-wrapper timezone-data error occurred before invoking either operation; continuation retained those exact receipts/start/deadline. No model input or retrieval was repeated.

| Actual work | Measured result |
| --- | --- |
| Query encoding | **10/10 query vectors, 203 tokens**, zero passage vectors. Operation wall time **164.251 s**; accepted worker time **159.004 s**; peak observed executor tree **1,067,114,496 bytes**, below 2 GiB. |
| Query-batch components | One actual encoder call **0.540 s**; two runtime-integrity scans **19.861 s** and two full source closures **18.007 s** inside that encoding worker. These component times exclude other parent/startup/validation work; they are not total query latency or a warm-model benchmark. |
| Fever / structured | **candidate_evidence**, five unique units, **1.852 s** request end-to-end. E2 lookup **1.710 s**, including **1.323 s** authority verification. |
| Fever / dense exact | **candidate_evidence**, five unique units, **3.464 s** request end-to-end. C sub-operation **1.514 s**; dense path **0.246 s**, context **0.411 s**, initial/final eligibility **0.394/0.251 s**. Embedding access **0.133 ms** reads an already generated checkpoint vector; it is not live encoder inference. |
| Bounds consumed | **2/54** planned result records, **2/46** maximum retrieval requests, **0/80** MiniLM pairs. Query/result directories **114,983 / 32,768 bytes**, below 64 MiB each. Existing 595 passage vectors reused. |
| Experiment outcome | **Interrupted**, at **217.755 s** elapsed from the original start, before the deadline. No verified evaluation completion receipt or evaluation peak-memory receipt was returned. Remaining methods/cases were not executed. All recorded semantic scores are null; no medical accuracy or clinical approval is claimed. |

The parent storage monitor called `is_file()` and then `stat()` while SQLite deleted `results.sqlite3-journal` between those calls. The resulting `FileNotFoundError` terminated the evaluation worker. This was a filesystem accounting race, not a recorded retrieval/source-integrity failure or budget overrun. The partial result rows remain provisional because whole-phase verification did not finish.

The current `selection/execution_resources.py` fix obtains one `lstat()` per entry and ignores only `FileNotFoundError` for vanished transient entries. Links/reparse points remain rejected, and permission errors propagate. **80 focused tests passed**, including the deletion race and fail-closed link/permission cases; changed-file Ruff lint/format and Git whitespace checks passed. No exhaustive regression or additional corpus run was performed.

Original executable bytes (all 184 pins) are preserved in local `history/engineering6-<checksum>.zip`, archive SHA-256 `e4b6660a31e040b0bb47e9496e4fa8d5f0921c73e01dc6581f3e6675a1a1caea`, alongside the exact historical proposal copy. Both owner receipts, the completed ten-vector checkpoint, two-row result checkpoint and failure receipt remain unchanged. Local `execution-summary-<checksum>.json` records actual counts/timings/checkpoint hashes; `post-failure-preservation-<checksum>.json` records a read-only final preservation check. B2, fourteen E3.1 table fingerprints, **595 passage vectors** and **60 protected files** match their original identities. The container is restored to stopped.

**Stop at execution authorization.** The approved checksum pins the old helper. It cannot authorize corrected code, and no retry or deadline reset was attempted. A separately authorized versioned continuation must preserve/reuse the completed query vectors and partial-result provenance. **E5 was not started**, because the owner made it conditional on successful E4 execution. The limited measurements identify meaningful authority/runtime validation costs, but seven methods, warm interactive performance, model reuse and any E5 speedup remain unmeasured. **F — grounded medical answers is not ready.** No patient/clinical exposure, independent human judgment, provider call, download, commit or push occurred.

## Historical remediation and proposal — superseded execution status

The following preparation record predates the owner authorization and interrupted execution above. Its previous statements that no E4 embeddings/queries had run describe that historical point only.

Remediation from `d44578825be676c8a64923cdb8c96481f4739a13` is implemented. **No real E4 embedding or corpus retrieval/evaluation query has run.** The next boundary is owner authorization of the concrete functional experiment below. The [independent review](E4_INDEPENDENT_REVIEW.md) remains the historical record; no additional review-only milestone is introduced.

## F01–F09 implementation

| Finding | Implemented change |
| --- | --- |
| F01 — ineffective accuracy pilot | Replaced the executable baseline20 plan with six explicit engineering cases in `data/evaluation/e4/engineering-cases.json`. Four distinct prompts use all nine mapped aspects and have 17/16/18/19 indexed evidence units, rather than singleton warning pools. Two empty warning scopes are index-gap controls that issue no query and establish no medical absence. All labels remain null; no accuracy claim is made. |
| F02 — wrong association projection | `retrieval/service.py` keys emitted metadata by publication **and child**; `selection/retrieval.py` retains only that child's validated, admitted associations. Multiple bindings on one child use stable evidence-ID/association-ID order. |
| F03 — ranking/deduplication/coverage | `evaluation/execution.py` groups evidence units before the final cutoff and retains their admitted child spans. Vector candidates are bounded at 100 per path; the top five unique units are selected in ranked order. Structured uses its existing aspect order and evidence ranking with the same global five-unit limit. Multi-query unit rankings use RRF. `metrics.py` measures delivered permitted context across methods and reports representation-span recall separately. |
| F04 — incomplete medical judgments | `dataset.py` preflights the whole payload before retrieval: duplicate/missing questions, provenance, exact dataset/generation, all eight assessment fields, explicit aspect/context review, allowed source/version, span bytes/hash and permitted context hashes. Reviewed empty aspect/context sets mean not applicable; blank/unreviewed sets do not. This validates supplied judgments and creates none. |
| F05 — isolation not enforced at entry | `preflight.py` runs the existing pinned-container verifier and checks installed SQL receipt, database function digest, fourteen historical table fingerprints, B2 identity and passage-checkpoint identity at evaluation boundaries. SQL remains read-only through the fixed database/read role and scoped function; no migration, initialization, staging or activation is called. |
| F06 — failures scored as zeros | Explicit outcome/diagnostic allowlists distinguish valid empty retrieval, index gaps and context limits from integrity and reranking failures. Structural failures get no semantic metrics and failed result rows; a phase with failed rows reports failed. Engineering rows always have null semantic scores. |
| F07 — trusted completed checkpoints | Completed query rows are checked before skipping/reuse: exact input, model/runtime/manifest, vector hash, dimension, finite values, normalization, tokens, row set and original owner receipt. Interrupted reservations stay consumed. Result resumes verify payload hash/schema/identity, state and cumulative work budgets. Query and evaluation receipts must share their original start/deadline. Completion binds the final result-checkpoint hash. |
| F08 — inconsistent context handling | Both paths admit complete required context in rank order, share identical context only once, skip units that exceed the aggregate budget and continue to fitting units. Required qualifications are never truncated. Source/context corruption remains an integrity failure. |
| F09 — containment/overhead/profiling | Expensive validation executes inside the existing hard-bounded worker; final deadline/memory/storage checks run after worker communication and before accepting completion. Exact token/resource receipts and request/C timings are saved. Actual encoder inference and query-checkpoint reads have separate timing names. Full runtime, selected model and cohort closure run at phase boundaries; per-request fresh authority, slice, rights, review-generation, SQL scope/snapshot/final checks remain. Unused M3/Qwen artifacts are no longer repeatedly hashed. No persistent authority cache or E5 work was added. |

Structured, dense exact, lexical, weighted hybrid and RRF reuse E2/C. MiniLM now uses the existing local scorer with a 20-pair depth and explicit failure reporting; multi-query uses at most two deterministic wordings, corrective retrieval tries the second only when fewer than five unique units were found, and decomposition uses D's conservative maximum-three wording plan. All nine are wired through the same E4 executor and covered with synthetic dependencies. Real model performance remains unmeasured. BGE-M3/Qwen require different passage indexes and are excluded; their generic encoding support does not imply index readiness.

## Verified outcome

**337 affected tests passed. One final full backend regression passed 956 tests in 41.06 seconds**, including 36 focused remediation cases. Regressions cover shared-publication associations, duplicate-heavy rankings, delivered versus representation spans, context admission, complete adjudication preflight, corrupted/resumed query and result checkpoints, shared deadlines, all nine runner paths, and final worker budget checks. Ruff lint and format passed for 169 Python files; Git whitespace checks passed. SQL and frontend code did not change; their historical integration results below are not reported as rerun.

Fresh final validation passed all **184 current implementation pins**. Read-only verification matched B2, all fourteen E3.1 table fingerprints, **595/595 database vectors against original checkpoint bytes**, **60 protected files** and **156 historical implementation pins**. Existing audit receipts were captured in memory instead of overwritten; the database container was restored to its initially stopped state. Local receipt: `data/corpus/evaluation-e4/remediation-verification.json`. No publisher/provider calls, downloads, actual embeddings, corpus queries, independent judgments, technical/clinical approvals, commits or pushes occurred.

## Simplified execution proposal

Canonical manifest: `data/corpus/evaluation-e4/proposal.json`, contract `ezcare.retrieval-evaluation.e4.2`, phase **`engineering6`**, purpose **`engineering_functional`**. SHA-256:

`37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0`

| Scope | Bound |
| --- | --- |
| Inputs | Four development searches: fever, asthma, headache, diabetes; two known empty warning-scope controls: constipation, dehydration. Identical exact source-version, mapped-association and three-collection scope across methods; frozen partition unused. |
| Query encoding | **10 BGE-small query embeddings / 203 exact tokens**, one batch of at most 16; existing pinned query-role encoder, no passage-vector substitution. Tokenizer-only counts are already verified without loading weights. |
| Existing data | Reuse all **595** BGE-small passage vectors and the existing E3.1 index in `ezcare_e3_experiment`; zero corpus rebuilds, existing-vector/index writes, staging or activation. |
| Retrieval | Nine methods × six cases = **54 result records**, including 18 control records without retrieval; maximum **46 retrieval requests** (each may make several scoped SQL calls), **80 MiniLM query/passage pairs**, 100 candidates per path, five unique evidence units and 32,000 whole-context characters per request/merged result. |
| Time/CPU/memory | **One shared 1,800-second / 30-minute absolute deadline across encoding and evaluation**, including validation. Four model/hash threads (not an OS-wide CPU quota); 2 GiB executor-process-tree memory. Existing database container limits remain unchanged. Caps are limits, not measured completion promises. |
| Storage/access | 64 MiB new working storage per operation (128 MiB combined maximum); zero authorized database growth/writes and zero new passage-vector payload. Offline local models only; no network, download, provider, patient/application or clinical action. |
| Output | Unique-unit ordering, source associations/context, candidate counts, typed outcomes, attempts, work counters, component/end-to-end timings and resource/checkpoint receipts. **No semantic accuracy score, generated medical answer, human judgment or clinical validation.** |

The original baseline20 proposal is preserved exactly at `data/corpus/evaluation-e4/proposal-4923f7eb55ec2a3a440dcad8651276e5b12f6a93c38369bff8260a6922918549.json`. Its original token counts, audit/adjudication packets and historical reports remain intact. Its e4.1 contract cannot authorize the new e4.2 executor.

## Next execution boundary

**Await owner authorization for this checksum and the two `engineering6` operations, `query_embeddings` and `evaluate`.** They require separate existing-format receipts with the same start and absolute deadline; approval can cover both operations together. No receipt has been created. Following authorization, `python scripts/run_e4.py queries --manifest-sha <checksum>` generates only the ten planned query vectors, then `python scripts/run_e4.py experiment --manifest-sha <checksum>` runs the bounded functional experiment using that checkpoint. Both entry points deny execution without their matching approval.

Use the functional results to select the next small development experiment or correct concrete failures. Independently adjudicated medical accuracy evaluation remains a distinct later scope requiring real external reviewers, publication-family/leakage clearance, full exact-source relevance/safety/context judgments and an approved dataset. This experiment supplies none of those judgments. M3/Qwen indexing, patient integration and E5/F/G are outside this proposal. F06, authentication, clinical, privacy/security and release gates remain open.

## Historical preparation record — superseded proposal

The remainder records the original preparation and baseline20 proposal for provenance. Its readiness statements, budgets and checksum are superseded by the remediation and functional proposal above.

E3.1 execution at `93c17ad` is accepted. E4 delivers the evaluation framework, deterministic/synthetic verification, blinded independent-adjudication preparation and a separate exact experiment proposal. **No E4 medical evaluation query, real query/passage embedding, clinical approval or model-assisted assessment was executed.** No E5 work, publisher request, live Groq/provider call, model download, generated medical answer/fact, commit or push occurred.

## Preserved baseline

The completed index still has 595 BGE-small 384-dimensional vectors; 124 stored / 118 searchable documents; 500 sections; 391 parents; 1,422 association bindings and 2,720 context rows. All 808 technical decisions and all 320 question judgments remain pending/null. Clinical approvals remain zero. No B2 or existing E3.1 rows were modified.

Read-only database audits compare every B2 historical fingerprint and SHA-256 row fingerprints of fourteen E3.1 tables, including active index, vectors, bindings, contexts, executable, approval and deadline state. All 595 database vector byte sequences are compared with the original read-only checkpoint, input and identity receipts. Local before/after receipts: `data/corpus/evaluation-e4/database-{before,after}.json`. The container is restored to its initially stopped state after each audit.

The original E3.1 executable SHA-256 remains `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96`. Original checkpoint SHA-256: `09bf51f76996efc39611eaf4a9266567990f587915f27869262efe752ade5533`. The independently inspectable implementation reference is [e31-reference.json](../../data/evaluation/e4/e31-reference.json); all 156 original pins are preserved in local archive SHA-256 `3241a990a710479fd774ed7540a522808d0f2c0615131924d51de9267f56dce1`, tied to implementation commit `e7d9788b306fb3123ee9162a30700d56ec455bec`.

E4 intentionally changes current implementation equality through new evaluation modules and two explicit shared-adapter changes. The old E3.1 validator rejects the current tree; regression coverage requires this rejection. The original manifest, approval, expired deadline, checkpoint and execution results remain byte-identical. Historical validation is not execution authorization.

## Dataset and adjudication preparation

The 320 inherited questions still use 16 templates, eight intent types and 20 focus views in two separate 160-question partitions. Source partitions remain 72 development / 52 frozen documents across 63 conservative families. Eight frozen diarrhoea cells lack permitted sources. They are not independently judged absent-evidence cases.

The E4 metadata audit proposes 1,663 related-publication pairs out of 7,626 possible pairs, with zero detected cross-partition pairs under its rules. This includes transitive family membership, whereas the historical direct-signal audit listed 1,554 pairs. Neither count is independent leakage clearance. No source was repartitioned. Forty supplemental natural-language wording proposals are separate, null-labeled and excluded from the initial execution scope.

The blinded local packet contains **808 association forms**, with **all 124 safety associations / 106 spans first**, plus 320 question-review forms. Every source/context pointer was revalidated; the forms retain exact source/version/offset/hash/revision dependencies and permitted-context pointers. No relevance grade, technical decision, independent label or medical translation was assigned. [Assessment contract and recovery root cause](EVIDENCE_RELEVANCE_ASSESSMENT.md).

Dataset file SHA-256 values:

| Artifact | Exact SHA-256 |
| --- | --- |
| Unchanged E3 suite file | `90e7867acd2af46b347b637e1c2ce1b48d9a91540176add9d52b3ae1c2cf95d6` |
| E4 dataset audit | `6cacb1480f201e2624877a86951c67396494f9bab2c44962edd8e5c6b696523b` |
| Supplemental query proposals | `8c8c4bf161cc6164b14692657fff30570418f38e0991528077d57e0d2b5e8ea9` |
| Blinded local adjudication packet | `d5b730531550070c8d92ca51dab02b08b67928b12bfb977567e999926a2747eb` |

## Implemented verification

Metrics have hand-calculated checks for recall@5/10/20, precision@5/10, MRR, graded nDCG@10, unioned evidence spans, warning/precaution/population spans, negative retrieval, per-unit context and absent-evidence outcomes. Null/proposed/incomplete labels and unknown hits block semantic scoring. Clinical validity remains unassessed.

All nine comparison paths have deterministic synthetic marker/folder fixtures, fixed scopes/depths and injected encoders/scorers. MiniLM fixture scores are synthetic; no actual reranker was loaded. Real natural-query support uses the existing pinned `DenseEncoder` query role in a bounded, network-denying worker. It is separately approval-gated and was tested with injected encoders, not real query embeddings.

**920 backend pytest cases passed in 63.24 seconds, including 102 new E4 cases.** Ruff lint and formatting passed for all 166 Python files; Git whitespace checks passed. The inherited **30 + 27 + 24 = 81 PostgreSQL scenarios passed** in two newly created disposable E4 synthetic databases, with exact namespace/role adaptation of the existing migrations and rollback-only fixtures. Both databases and their new roles were removed. Tests never ran against the live B2 or E3.1 data. Frontend files are unchanged; the accepted 26-test/lint/type/build result is retained and is not reported as rerun.

Final before/after database checks matched every B2 field and all fourteen E3.1 table fingerprints. **595/595 database vectors matched the unchanged checkpoint bytes and identities. All 60 protected B2/E3.1 files and 156 historical implementation pins matched.** No owner receipt was created. The shared adapter's collection scope is explicit and identical across all baseline methods, preventing natural-language query hints from changing the candidate pool for only one method.

## Latency investigation

Historical E3.1 observations remain ~1.26 seconds structured and ~60 seconds vector/lexical/hybrid including validation. They use stored passage-vector smoke fixtures and establish no natural-query accuracy. No new medical query was run to profile latency.

The final tokenizer/preparation pass measured full runtime byte verification at **83.318 seconds**, four local model/reranker artifact verifications together at **9.876 seconds**, full-cohort source/binding verification at **21.242 seconds**, and the two-pass blinded context-packet preparation at **24.098 seconds**. An earlier runtime scan took 25.550 seconds, illustrating substantial workstation/I/O variability. These are different preparation operations, not a medical retrieval latency decomposition or a speedup. Exact final measurements are in `preparation-results.json`. An initial Windows UTF-8 stdin failure in the new tokenizer bootstrap was corrected; the final pass explicitly decoded UTF-8 and tokenized all 595 permitted strings without loading model weights or generating vectors.

The old control flow performs one full runtime/source/implementation validation and four further complete generation/source validations per vector lookup. This explains a plausible large integrity-overhead component. E4 now records nested inclusive/exclusive spans for all twelve requested stages, plus ordered SQL server-time/client-residual receipts. Dense/lexical server spans include scope validation and are not pure ranking arithmetic. Unexecuted query encoding, medical SQL ranking, reranking and full-query stages are unmeasured. [Architecture and E5 recommendations](RETRIEVAL_EVALUATION_ARCHITECTURE.md#profiling-and-e5-handoff).

## Exact phased proposal

Canonical local manifest: `data/corpus/evaluation-e4/proposal.json`. Its source identities, 595 child locators, model revisions/profiles, runtime, checksums, exact per-query token counts, operations, storage and implementation pins are explicit. The inherited runtime remains 24,639 files / 749,437,678 bytes, SHA-256 `e8b4cd05f40b103eec8bde1f542fc71d438c7dcdb7d9c7392178ce8c72b4b619`. All three local model artifact sets were verified; the tokenizer-only pass loaded no model and generated no embedding.

| Separate phase | New query vectors / exact tokens | New passage vectors / exact tokens | Maximum retrieval calls |
| --- | ---: | ---: | ---: |
| Initial `baseline20` | 20 / 362 | 0 / 0 | 100 |
| Remaining development | 140 / 2,794 | 0 / 0 | 700 |
| Frozen | 152 / 3,667 | 0 / 0 | 760, plus 40 explicit partition-unavailable outputs |
| M3 targeted exact-dense | 20 / 231 | 595 / 153,055 | 20 |
| Qwen targeted exact-dense | 20 / 491 | 595 / 135,080 | 20 |
| Optional MiniLM | 0, reuse baseline queries | 0 | 20; at most 400 pairs × 512 tokens |
| Optional multi-query | 20 / 322, plus baseline reuse | 0 | 40 |
| Optional corrective | 0, reuse baseline/multi-query vectors | 0 | 40 maximum, conditional second pass |
| Proposed decomposition | 60 / 1,248 | 0 | 60 |

BGE Layout C passage inputs remain 138,230 tokens, max 384; M3 tokenizer max is 477 and Qwen max is 443 on the same 595 strings. M3/Qwen passage generation and model-specific indexing remain separately authorized and require a reviewed executor. Optional real ablations are preparation-only; their deterministic synthetic orchestration is complete. Decomposition wording is a separate query proposal requiring independent review. No geometric compatibility or cross-model vector reuse is assumed.

Only `baseline20` is the initial approval candidate. It uses the 20 inherited development warning questions, existing BGE-small 384-dimensional model/Layout C and unchanged index `d20a45fb...` in `ezcare_e3_experiment`, with the same explicit three collections and exact permitted source-version/association scope across the five profiles. Its **query generation maximum is 1,800 seconds**; its **separately approved evaluation maximum is 21,600 seconds / six hours**. These independent absolute budgets cannot reset or inherit E3.1 time. Caps are bounded attempts, not measured completion promises; integrity overhead remains substantial.

Each baseline operation uses four model/hash threads, batch at most 16, 2 GiB parent/worker process-tree memory and 64 MiB new working storage per operation. Reads target only the existing index/current sources; writes target only E4 query/result/profiling checkpoints. **Existing-database writes and growth allowance are zero.** Query payload is 20 × 384 × 4 = 30,720 float32 bytes before metadata. No download, network, provider, patient, application or clinical operation is permitted.

Later development/frozen query caps are two hours each and evaluation caps 48 hours each, deliberately disclosed planning maxima for expensive validation-heavy repetitions. They are not requested for automatic execution; review the pilot and consider an independently approved optimization proposal before committing to them. M3/Qwen use four threads, batch 16, 6 GiB parent/worker memory, 64 MiB working storage, at most 256 MiB per new isolated model database and 2,441,880 passage-vector payload bytes each. Each of their four separately authorized operations is capped at six/twelve hours respectively. Optional MiniLM/multi/corrective/decomposition evaluation caps are one/two/two/three hours; their exact operation-specific caps are in the manifest. CPU/memory limits apply to the executor tree; existing socket-only PostgreSQL container limits are retained independently. No host, Docker, schema or release-security limit is relaxed.

## Owner-review boundary

**Final E4 proposal SHA-256:**

`4923f7eb55ec2a3a440dcad8651276e5b12f6a93c38369bff8260a6922918549`

Fresh final validation passed in **53.558 seconds**, checking all **180 current implementation pins**, preserved historical archive, source/context/review generation, exact dataset/token-budget files, all three model artifact sets and the complete unchanged runtime. Receipt: `data/corpus/evaluation-e4/final-validation.json`. That validation executed zero evaluation questions and generated zero vectors; it does not grant execution authority.

Approval must identify the **final E4 checksum**, `baseline20`, and the specific operation. A query-only approval would permit exactly 20 new BGE-small natural-language query vectors / 362 tokens, no passage vectors, under the 30-minute/four-thread/2-GiB/64-MiB offline limits. It grants no evaluation permission.

Medical evaluation additionally requires independently cleared publication families and complete exact-source relevance judgments. The owner must separately approve that judgment payload checksum, the E4 checksum, the baseline phase, 100 bounded read-only comparisons and the six-hour evaluation cap. Preparation cannot fill those independent labels. There is no approval receipt now, and all medical scores remain null. No final model/layout selection, automatic review promotion, chatbot integration or E5 follows.

F06, authentication, clinical validation, privacy/security and every release gate remain open.

## Reproduction

From Core's existing local environment, `python scripts/prepare_e4.py` performs current-source checks, tokenizer-only counts and proposal preparation. `--reuse-token-counts` retains the exact already prepared counts while refreshing current integrity/pins. `python scripts/synthetic_e4_report.py` runs the nonmedical toy comparisons. `pytest -q -p no:cacheprovider` runs offline regressions. Database verification scripts need the existing Docker service and restore the original container state; they perform only read-only audits or isolated disposable synthetic tests. No command here grants execution authority or creates an owner receipt.
