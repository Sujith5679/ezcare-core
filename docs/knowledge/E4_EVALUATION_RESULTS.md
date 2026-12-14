# E4 evaluation preparation results — 2026-12-14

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
