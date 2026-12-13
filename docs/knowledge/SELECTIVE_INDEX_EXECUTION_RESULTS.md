# E3.1 selective executor verification results

Resumed from committed revision `1f1506a` on 2026-12-13. The remaining manifest and B2 checks are complete. The measured execution-budget issue received targeted fixes and regression tests. **Verification is complete for the proposal; owner execution approval and the 30-minute completion gate remain open.** The complete workflow is not demonstrated to fit the unchanged deadline. This supersedes the usage-limit interruption recorded at `1f1506a`.

No medical embeddings, medical index activation, publisher/provider requests, downloads, source-rights changes, clinical approvals, chatbot integration, E4, commits or pushes occurred. F06, authentication and all security/release gates remain open. All 808 actual technical review decisions remain pending.

## Final executable proposal

SHA-256 (both exact file bytes and canonical manifest):

`93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e`

Artifact: `data/corpus/selection-e31/executable-manifest.json`; report: `executable-report.json`; completed full validation: `final-validation.json`. These local generated artifacts remain ignored by Git. The final full validation took **22.278 seconds** and verified all 153 implementation/dependency pins, source/model/rights/context/review dependencies, complete runtime identity and unchanged geometry/resource caps. A final independent full recheck after documentation updates passed in **27.688 seconds** at the same checksum. No owner approval receipt exists. Any pinned dependency change requires regeneration and fresh checksum-specific approval.

The previous E3.1 executable `41d2844bc41069b72897cc43c59ec48a6574d058ba58fda005e38546b96491f5` passed source/model/implementation validation and two identical full-runtime scans before these changes. It is preserved locally as `executable-manifest-41d2844bc41069b72897cc43c59ec48a6574d058ba58fda005e38546b96491f5.json`. It is superseded and cannot authorize the changed implementation. Historical E3 preparation remains unchanged at `7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327`; acceptance of that artifact grants no execution scope.

The proposal retains **124 sources / 118 documents with children / 595 children / 138,230 embedding tokens / 1,422 association bindings**, Layout C, and the existing `BAAI/bge-small-en-v1.5` revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`. Exact tokenizer, model weight and source pins are rechecked. All gaps remain explicit: 33 unrepresented spans, 20 partial spans, six unrepresented safety spans and eleven partial safety spans. No source or clinical coverage was promoted.

| Limit | Unchanged bound |
| --- | ---: |
| Model CPU threads / batch size | 4 / 16 |
| Cumulative deadline, including resume and later phases | 30 minutes |
| Process memory | 2 GiB |
| Database storage | 256 MiB |
| Working storage | 512 MiB |
| Maximum new child vector payload | 918,680 bytes |
| Model downloads / network access | 0 / disabled |

## Integrity and authorization

The existing SQL remediation requires topic, aspect, association IDs, collection and review mode before dense/lexical ranking. Context sets belong to each child/association pair. A rejected mapping or held qualification cannot borrow another association's context. Candidate inspection, technical review and unavailable clinical retrieval remain distinct.

The socket-only `ezcare_e3_experiment` database remains separate from active B2 and `ezcare_e3_fixture`, with forced RLS, NOLOGIN owner/indexer/reader roles, immutable manifest/scoped owner approvals, exact staging metadata and approval-bound activation. The request-serving API has no index access. Synthetic SQL writes roll back. A fresh query after SQL verification found **zero manifests, approval rows, embeddings and active indexes** in this experiment.

The executor retains finite normalized 384-dimensional float32 checks, deterministic input/vector identities, transactional checkpoints, interruption/resume validation, hard Job Object memory containment, cancellation/deadline monitoring, credential-stripped environment and a network-denying worker bootstrap. The stored deadline never resets on resume. A missed deadline denies further execution/activation; there is no automatic extension or larger batch.

## Measured overhead and budget remediation

The old control flow required **116 complete runtime hashes for 38 embedding batches**. At the measured warm sequential hash cost of 32.506 seconds, hashing alone would take **3,770.698 seconds / 62.845 minutes**. Initial cold hashing took 279.826 seconds; a separate sequential scan took 97.991 seconds. This was a demonstrated budget failure, independent of medical inference.

The targeted fixes are:

- Four bounded hashing queues still hash every byte of the same files, preserve row ordering and produce exactly the same runtime digest. No timestamp-only or persistent hash cache was introduced.
- Each isolated medical worker verifies the entire runtime before and after its batch. The parent checks the exact checksum/runtime/pre-and-post receipt before committing, and independently hashes the runtime at whole-run boundaries. Duplicate parent full-runtime scans are removed. The embedding phase now requires **78** complete hashes; all four scopes on their successful normal paths require approximately **89**.
- Source/context checks deduplicate repeated immutable evidence only within one read-only validation request. Every association still receives its own permission check. A fresh final source authority and review generation are checked; the cache dies with the request.
- Deterministic ordering by document ID then child ID reduces the source dependency closure of each capped batch. Before/after parent checks and the worker check revalidate every document, child, evidence and required context in that batch, plus current global authority/review generation. Full-cohort checks remain at execution boundaries.
- Each staged write revalidates its entire document/context closure against fresh authority. Full staging boundary checks remain. Code, dependency locks and model/tokenizer bytes are still checked for every validation.

The complete runtime is unchanged: **24,639 files / 749,437,678 bytes**; installed tree SHA-256 `e8b4cd05f40b103eec8bde1f542fc71d438c7dcdb7d9c7392178ce8c72b4b619`. Python is 3.13.17; CPU torch 2.10.0+cpu, NumPy 2.3.5, transformers 4.57.6, tokenizers 0.22.2, safetensors 0.7.0, ONNX Runtime 1.23.2 and filelock 4.5.0 are unchanged.

| Measurement | Actual result |
| --- | --- |
| Updated complete runtime hashes, three passes | 12.043 / 15.508 / 13.684 s; identical original digest |
| Fresh full-cohort source validation | 8.326 s; all 1,422 original bindings identical |
| All 38 source-local batch source checks, one pass each | 106.267 s total; 1-7 documents per batch |
| Sample complete one-document validations, including code/model checks | 1.693 / 1.598 / 1.491 s |
| Separate worker/model startups on the two fixed synthetic marker sentences | 39.147 / 7.021 / 7.278 s |
| Maximum observed probe parent/worker memory | 793,182,208 bytes |

Probe vectors were validated and discarded. Only the two existing fixed nonclinical shelf/folder marker sentences were encoded. These short probes measure process/import/model-startup cost; they do not establish medical batch throughput.

**Budget conclusion: completion within 30 minutes is not established and should not be assumed.** For 595 children in 38 batches, the measured warm costs suggest approximately **29.23-33.73 minutes for embeddings alone**. This estimate includes 78 full hashes, three source-closure checks per batch, about 303.685 seconds for one cold and 37 warm worker startups, three full-cohort checks, an assumed 0.4-second code/model overhead per validation, a provisional 90 seconds for longer inference and 30 seconds for checkpoint/miscellaneous work. Those last allowances are estimates, not measured medical execution. Cold scans, contention or longer inference can increase the result. Staging, activation and eight fixed structured/dense/lexical/hybrid smoke cases add further checks and work; a rough full-workflow estimate is **40-50 minutes**, exceeding the existing 30-minute cap.

The redundant work has been reduced without granting new scope, caching across requests, dropping relevant integrity/authorization checks or increasing limits. The remaining performance limitation is explicitly open; this report does not mark the execution-budget acceptance criterion passed. Any owner approval under this manifest permits only a bounded attempt, which may expire before all embeddings or later phases complete. Further optimization would require another implementation pin and manifest review; increasing the cap is not authorized by this task.

Timing and methodology receipts are preserved locally in `resume-baseline-profile.json`, `resume-hash-only.json`, `resume-worker-costs.json`, `resume-optimized-profile.json`, `resume-coarse-hash.json`, `resume-grouped-batch-profile.json`, `resume-document-validation-costs.json` and `execution-budget-estimate.json`.

## Final B2 comparison

The final read-only comparison matched **every field** of the preserved `b2-before.json` baseline; receipt: `b2-after.json`. No active B2 writes occurred. The verification container was returned to its initially stopped state.

| Baseline field | Unchanged fingerprint |
| --- | --- |
| Active index | `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52` |
| Authority | `446cc482a5e3ce0298dda34af2f6717adb5ddfd0ae0216a860e144168d4859c4` |
| Documents | `2fd92e897aec9c398b6b1101f65274d4` |
| Sections | `0737b3226782fe14ad5c070052af5e8a` |
| Parents | `ef0efb9fd13e6bec3543476dd381dde7` |
| Children | `9a37abef5311641bddbb2b670f3cbe9f` |
| Vectors | `506b7f57010eb5d74153981d8c4b08d6` |

The five data fingerprints use the baseline's ordered-row MD5 comparison, not SHA-256 authorization. The model, runtime, executable and source integrity pins use their existing cryptographic contracts.

## Verification results and remaining gates

- **778 backend pytest cases passed** in 50.66 seconds, including **65 E3.1 cases**, twelve added during this resume. New cases cover runtime-receipt mismatch, post-encoding runtime changes, fresh final source checks, per-association denial, batch before/after validation, revocation before commit and exact source-local batch membership/input preservation.
- Ruff lint and formatting passed for all 136 Python files.
- **30 existing plus 27 E3.1 PostgreSQL scenarios passed again**. All fixture writes rolled back; the experiment retains zero vectors/approvals/active indexes. Receipt: `resume-sql-verification.json`.
- The accepted `1f1506a` frontend result remains **26 passing tests**, plus lint/TypeScript/build. Frontend files were not changed or retested during this backend-only resume.
- The original manifest and regenerated final manifest passed their respective current pin checks. Final exact-file and canonical SHA-256 agree. Source/layout/model/token/storage/memory/deadline caps are unchanged.

The 320-question suite and null judgments are unchanged. The existing 1,554 publication-pair audit has zero detected cross-partition matches, requiring independent leakage/relevance adjudication; this is not an independent leakage guarantee. No frozen-partition tuning, medical relevance judgment, clinical suitability claim or E4 work occurred.

Actual medical vectors, medical indexing throughput/build time, real retrieval latency and medical activation are **not executed**. F06, authentication hardening and all clinical/security/release acceptance gates remain open.

## Exact owner authorization request - not granted

> Do you explicitly authorize one local, offline, candidate-only E3.1 attempt for executable SHA-256 `93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e`, with scopes `embeddings`, `stage`, `activate` and `retrieval_smoke`, limited to the pinned 124-source cohort, at most 595 child embeddings / 138,230 embedding tokens, existing BGE-small CPU weights, four model CPU threads, batches of at most 16, a single cumulative 30-minute deadline that cannot reset on resume, 2 GiB process memory, 256 MiB database storage, 512 MiB working storage and 918,680 new vector payload bytes, solely in `ezcare_e3_experiment`? Activation would be offline candidate-only; smoke checks would reuse existing child vectors and generate no extra query embeddings. This is a bounded attempt: measured estimates exceed the cap for the full workflow and may exceed it for embeddings, so expiration can leave the experiment incomplete. No deadline extension, active B2 change, application/clinical retrieval, real patient data, network/provider calls, downloads, review promotion or E4 is authorized.

This separate approval is required by the owner's E3.1 instructions; implementation acceptance does not grant execution. No authorization command or approval receipt has been created. Stop here for owner review.

## Read-only local verification

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge execution status
& $knowledge execution validate --manifest-sha 93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e
```

`authorize`, `embed`, `stage`, `activate`, `rollback` and `smoke` remain separate owner operations. Do not invoke them from this verification handoff without the required explicit approval. E4 remains unauthorized.
