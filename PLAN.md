# Core development plan

## Current scope — V0.3.2 clinical memory and patient context — 2026-12-16

Owner accepts V0.3.1 at `1d33706c8d1c3c24d6b261047c627c8d478d59eb` and authorizes consented synthetic persistence/context in the existing chatbot. Use a separate socket-only PostgreSQL development database with the pinned Supabase image, forced RLS and an explicit owner-created synthetic-profile boundary. Reuse live account/session/MFA checks and the existing consent scope/revision pattern; existing patient RPCs grant staff no delegated access and remain unchanged. New profiles are fictional scenario profiles owned by their creator, not implicit access to application patient profiles. No real records, public RAG mixing, provider forwarding, diagnosis/drafts, OCR work or dependencies are enabled.

Implement explicit profile selection, purpose-specific consent, source-linked versioned facts, corrections/conflicts/staleness, revocation/deletion and bounded deterministic context. Only explicit record/selected-intake saves persist; chat history stays temporary. Historical intake reuse needs confirmation, with unsafe/stale/conflicting information left for clarification. Verify actual PostgreSQL persistence/RLS, cross-actor/session/profile isolation, stale writes, revocation before delivery, emergency bypass and the complete chatbot demonstration. Focused checks only. Stop after V0.3.2; V0.3.3 triage remains unimplemented. No commits or pushes. Preserve the OCR improvement backlog below.

Outcome: implemented consented PostgreSQL memory, explicit profile controls, versioned corrections, bounded context and confirmed intake reuse in the same private chatbot. **12 memory/context checks (11 PostgreSQL integration), 163 shared backend/auth checks and 53 frontend checks passed**, plus build/typecheck/lint and the complete Edge demonstration. [Launch and workflow](README.md#private-synthetic-clinical-memory--v032); [storage boundary](docs/DATABASE_DESIGN.md#v032-isolated-synthetic-clinical-memory). No new dependencies, providers, OCR changes or real-record capability. Ready for V0.3.3 — Triage and Emergency Intelligence; not started. Existing clinical/security/release gates and future durable multiworker session coordination, real Auth-stack acceptance, clinical verification, secure backup/erasure and broader clinical/language validation remain deferred. Earlier scope/outcome entries are historical.

## Current scope — V0.3.1 adaptive symptom intake — 2026-12-15

Owner accepts V0.2 as a private synthetic functional PoC at `8ccde1c3f95d9b85c7bb6e980f587e6b0eaec42f` and authorizes FR-04/WF-03 intake only. Extend the existing LangGraph/chat with consented, session-only synthetic intake, narrative extraction, missing-fact adaptive questions, explicit corrections and a structured uncertainty/provenance summary. Keep staff/MFA isolation, deterministic emergency interruption, no patient-facing clinical capability, no diagnosis/treatment/draft generation, no permanent records or live providers. Reuse existing interfaces without sending intake facts into reference/medication/report tools. INR 0; no dependency/model downloads.

Acceptance: complete a synthetic conversational intake in the existing chatbot; check adaptive skipping, unknowns, corrections, bounded state/turns, consent, role/session isolation, emergency/model outage, reset/revocation/cancellation and safe summary rendering. Focused functional/safety checks only. Stop after V0.3.1; V0.3.2 clinical memory/patient context remains unimplemented. No commit or push.

Outcome: implemented in the unified private chatbot with deterministic English extraction/question selection, 11 source-linked fields, explicit unknowns and correction controls. Intake uses **zero model calls**, at most **24 turns**, and existing bounded session/graph execution. **24 intake checks, 91 existing chat/knowledge/medication/report integration checks and 49 frontend checks passed**, plus build/typecheck, lint and a complete headless Edge conversation. [Run the synthetic journey](README.md#private-synthetic-intake--v031). V0.3.1 is ready for owner review and V0.3.2 — Clinical Memory and Patient Context; the latter has not started. Broader language/clinical accuracy, automatic authorized record context and existing security/release gates remain deferred. Earlier scopes/outcomes below are historical.

### Persistent improvement backlog — deferred OCR

Preserve the replaceable OCR interface and current safeguards. Do not implement now: portable open-source OCR; PaddleOCR/Tesseract evaluation; medical numeric and unit extraction accuracy; confidence scoring and uncertain-field verification; complex table and multi-column extraction; image preprocessing; handwritten prescription recognition; multilingual OCR; performance optimization.

## Current scope — V0.2.4 document/report understanding — 2026-12-15

Owner accepts V0.2.3 at `7ca4bfc98ed2f3e329f355801c9ba64ef553aa08`. Implement FR-03/WF-02 in the same private staff chatbot: bounded temporary synthetic uploads, actual local text-PDF/image/scanned-PDF extraction, source-located report fields and conservative report-range comparisons, F/E5 terminology education and reuse of prescription-text understanding. Compare only explicit, applicable report ranges/units; no diagnosis, dose modification, patient/clinical use or permanent records. Retain authorization, expiry/deletion, cancellation, parser isolation, malware-screening boundary and closed live-provider/real-corpus gates.

Acceptance: license/dependency assessment; actual extraction and browser demonstration with synthetic text/scanned PDFs; focused parsing, comparison, isolation, upload ownership/expiry/deletion and UI checks. Unavailable OCR dependencies must be reported truthfully, never replaced by mock extraction. No new evaluation framework, exhaustive campaign, diagnostic imaging, V0.3 implementation, commit or push. Earlier scopes below remain historical.

Outcome: V0.2.4 is implemented with actual pypdf/Windows OCR, source-bound findings and comparisons, temporary private upload lifecycle, existing F/medication integration and unified chat controls. **125 focused backend checks (26 document), 45 frontend checks, real browser demonstration, build/lint and historical preservation checks passed.** [Launch and remaining dependencies](docs/knowledge/V0_2_4_REPORTS.md). V0.2 private synthetic functional integration is complete; V0.3 is ready for separately requested synthetic implementation. Defer broader layouts/accuracy, OSS/other-platform OCR, verified real references, hostile-file/crash recovery and release-gate work; no V0.3 or real execution began.

## Current scope — V0.2.3 medication and prescription understanding — 2026-12-15

Owner accepts G at `078c7705c46672750c61bc5fa215c5e9efcfcda2`. Implement FR-02 as a private medication specialist in the existing supervisor/chat: reference-backed brand/generic/composition/strength/form resolution, conservative spelling suggestions and clarification, source-bound education through F, and literal synthetic prescription-text extraction with uncertainty. Reuse authorization, emergency routing, Gateway/E5 contracts and the unified UI; retain closed patient/clinical and real-acquisition/provider gates. No dose advice, prescribing, treatment changes, OCR/PDF pipeline, new RAG infrastructure or historical artifact changes.

Acceptance: demonstrate exact/ambiguous/spelling and synthetic prescription workflows in the private chatbot; focused resolution, extraction/provenance, injection, authorization/revocation, emergency and UI checks. Record India-relevant reference/licensing options without acquiring datasets. Preserve INR 0. Stop after V0.2.3, with V0.2.4 report understanding next; no commit or push. Existing scope/outcomes below remain historical.

Outcome: medication resolution, F-grounded education, literal synthetic prescription extraction and unified chatbot display are implemented. **138 backend checks (38 medication), 41 frontend checks, browser demonstration, build/type/lint and preservation checks passed.** [Launch, reference rights and limits](docs/knowledge/V0_2_3_MEDICATIONS.md). Deferred: permitted real medication data/verified abbreviation glossary, complex notation and broad clinical/accuracy/release checks. V0.2.4 is ready for separately requested synthetic implementation; no report/OCR work or real execution began.

## Current scope — G unified private chatbot — 2026-12-14

From `e27d4527aa5dfce00f51883b71dcdbc31b2b56b0`, connect the existing supervisor, F/E5 interfaces, Gateway and single React chatbot for authorized staff/synthetic sandbox questions. Reuse existing endpoints/session memory, keep emergency routing and final validation, and support cancellation, operational errors, abstention and cited evidence display. Default medical/real-retrieval/live-provider gates remain closed; no patient or clinical answering, delegated records, new retrieval infrastructure or historical artifact changes.

Acceptance: demonstrate React → HTTP → LangGraph supervisor → F → E5-compatible synthetic retrieval → mocked Gateway → validated cited UI; focused role/MFA/session/revocation, grounding, cancellation and failure checks. Provide an explicit loopback fictional launcher and a minimal real-execution handoff. Preserve INR 0 and the constitution. Stop after G; no actual corpus/provider execution, exhaustive regression, commit or push.

Implementation and launch instructions: [G integration](docs/knowledge/G_CHATBOT_INTEGRATION.md). Deferred: independently authorized real E5/Groq smoke and measurements; staff MFA onboarding/recovery and existing security/release gates; independent clinical accuracy, free paraphrasing, multilingual/accessibility/load coverage and full release regression. Earlier scope and outcomes below remain historical.

Outcome: G is implemented and the actual browser flow passed with fictional evidence/mocked providers, including abstention and emergency interruption. **149 focused backend checks (16 G), 34 frontend checks, build/type/lint and historical integrity checks passed.** Default real/clinical/patient gates remain closed. No further milestone or execution is started; stop at G completion.

## Current scope — F grounded medical answers — 2026-12-14

From latest E5 (`3ec6702`), implement a private, typed LangGraph knowledge agent using E5 and Gateway Contract 0.1. Reuse account/session/MFA, profile/consent and deterministic emergency policies. Keep patient/clinical answer delivery disabled; staff gain no patient-record privileges. Bound context, one model call, tokens, deadlines and cancellation; reject fabricated references, unsafe instructions and unsupported treatment requests. The initial grounded renderer uses model-selected complete source statements with exact citation/context bindings and explicit candidate-evidence limitations; free medical paraphrasing is deferred rather than certified by citation IDs alone.

Acceptance: synthetic end-to-end question → authorized E5-compatible retrieval → mocked Gateway → validated structured answer; focused checks for scope/consent revocation, emergency interruption, injection, irrelevant/contradictory/insufficient evidence, invalid citations and provider failures. Default feature/real-retrieval/live-provider gates remain closed. No actual corpus retrieval, embeddings, provider execution, infrastructure rebuild, historical artifact mutation, exhaustive regression, G integration, commit or push. Stop after F implementation and report G readiness.

Outcome: F's finite graph, application authorization/profile/consent guard, request-scoped E5 bridge, configurable Gateway path and source-bound renderer are implemented. **102 focused checks passed**, including 39 F cases and existing chat/Gateway checks. Answers are model-selected source-attributed extracts with complete qualifiers and validated references; arbitrary medical paraphrasing is deferred. [Contract, boundaries and G handoff](docs/knowledge/F_GROUNDED_ANSWERS.md). Stop after F; G is next. Real-corpus/provider execution, patient/clinical enablement and independent accuracy/clinical evaluation remain outside this authorization.

## Current owner scope — E4 execution, then E5 service — 2026-12-14

From `d4534bb`, execute only continuation `c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62`, `engineering6` / `evaluate`, under one new immutable 1,582-second receipt: inherit ten query vectors and two results, finish 52 records, at most 44 additional requests / 80 MiniLM pairs, zero embeddings, four threads / 2 GiB / 64 MiB, offline INR 0 and no existing database writes. Preserve all historical artifacts/deadlines and record actual outcomes/timing.

After successful E4 completion, implement E5 as a reusable retrieval service over E2/C/D/E3.1/E4: safely persistent local models, on-demand query encoding, hybrid/optional reranking, bounded corrective/agentic work, request-scoped reuse, timeouts/cancellation/fallbacks and cited structured evidence for F. Keep source/license/permission/provenance/freshness/isolation checks; archive pinned E4 source before edits. Use focused synthetic functional/safety checks only; no further real-corpus execution, exhaustive regression or benchmark framework. Stop after E5 implementation or a genuine safety/execution authorization boundary, before F. No patient/clinical exposure, commit or push. Earlier plan entries remain historical.

Outcome: E4 passed all 54 records (two inherited, 52 new) in 199.317 seconds, using 40 additional requests / 80 MiniLM pairs / zero embeddings. E5 private retrieval service is implemented with the requested model reuse, on-demand encoding, bounded retrieval/fallbacks, request-local caches and cited evidence interface. 108 focused checks passed, including 26 E5 cases. Historical artifacts remain intact. [Service contract and limits](docs/knowledge/E5_RETRIEVAL_SERVICE.md). Stop at E5 completion; F is the next implementation milestone, followed by G. Any real E5 corpus smoke/performance run requires its own authorization. Actual E5 latency/combined model memory, Linux containment, full integration/regression and independent medical accuracy remain deferred; no clinical/patient use is enabled.

## Current scope — minimal E4 continuation preparation — 2026-12-14

From `ed69d2e`, add only versioned manifest selection, historical input/provisional-result validation and inherited-result seeding in the existing E4 runner. Preserve original manifests, receipts, deadlines and checkpoints; reuse all ten query vectors and the two result payloads unchanged. Propose evaluation only: 52 remaining records, at most 44 additional requests / 80 MiniLM pairs, zero embeddings, 1,582 seconds of new execution allowance, unchanged four threads / 2 GiB tree memory / 64 MiB working storage / zero existing database writes / offline INR 0 limits. The new allowance plus the recorded 217.755-second interrupted run stays below the original 1,800-second budget; the old absolute deadline is never extended or reused as permission.

Acceptance: focused synthetic checks prove no re-encoding/replay, inherited provenance and fresh source validation, new receipt requirement, and separate accounting for the remaining work. Prepare the exact new checksum without executing it or creating an owner receipt. No exhaustive regression, new evaluation framework or review-only milestone. After separately authorized successful E4 completion, the next milestones remain E5, then F and G; none starts in this preparation task. Historical entries follow.

## Current owner scope — implementation-first PoC — 2026-12-14

Continue from `518bfe7`. Preserve the roadmap, modular architecture, constitution v1.1.0, INR 0 budget and historical records. Use concise specifications and focused functional/safety checks while building the integrated V0.2 PoC; defer exhaustive regression, accuracy benchmarking, model comparisons and extensive optimization. Constitutional release acceptance and critical safety/authorization failures remain binding.

1. Execute the existing E4 `engineering6` proposal `37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0`: separate `query_embeddings`/`evaluate` receipts with the same immutable start/deadline; ten query vectors / 203 tokens, existing 595 passage vectors, six cases, nine methods, at most 46 retrieval requests / 80 MiniLM pairs, 30 shared minutes, four model/hash threads, 2 GiB tree memory, 64 MiB working storage per operation, offline and zero existing database writes. Record actual outcomes/latency without semantic accuracy claims.
2. Only after successful E4 execution, implement practical E5 changes targeting measured major costs: safe local model reuse, reduced redundant computation, bounded execution/timeouts/fallbacks and a reusable retrieval interface for F. Preserve provenance, licensing, permissions, source/freshness and isolation checks. Preserve pinned E4/E3.1 artifacts before editing current code. Verify changes with focused synthetic checks; further real-corpus runs require separate authorization.

Acceptance: authorized E4 completes within its exact bounds; E5 changed paths pass focused functional/safety checks; measured and unmeasured performance are distinguished. Stop before F, additional execution authorization, or an unresolved critical correctness/safety issue. No patient exposure, clinical enablement, automatic commit or push.

Deferred backlog: integrated V0.2 exhaustive regression and end-to-end release matrix; independently adjudicated medical accuracy/leakage review; M3/Qwen passage indexes/model comparisons; broad performance/load and multilingual/accessibility validation. These remain future work, not claims of readiness or new preparation milestones.

Execution outcome: the authorized E4 run generated all ten query vectors / 203 tokens, then stopped after two successful retrieval requests because the storage monitor raced with SQLite journal deletion. The current helper now uses one non-following stat per entry and tolerates only disappeared files; 80 focused checks passed. Original proposal, receipts, checkpoints, failure record and executable bytes are preserved. No retry, deadline reset or additional retrieval occurred. **E5 is not started: successful E4 remains its prerequisite.** Continuing with the corrected helper needs a separately authorized versioned E4 continuation; preserve/reuse the completed query vectors and result provenance rather than regenerating them. Stop here at that execution boundary; F is not ready.

Earlier plan entries below are preserved historical scope and are superseded where this owner authorization differs.

## E4 functional PoC remediation — authorized 2026-12-14

From `d445788`, fix F01–F09 in place with focused regressions and one final full suite. Reuse E2/C/D, the existing 595-vector index and pinned local runtimes. Replace the accuracy pilot with a small nonclinical functional experiment, retaining the exact historical proposal. Correct mappings, evidence-unit selection, whole-context admission, structural failure handling, judgment preflight, checkpoint integrity and execution isolation. Remove redundant whole-cohort validation inside requests while keeping fresh source/rights/review checks and complete execution boundary verification. No real embeddings or corpus query execution is authorized by this implementation task. Stop at the actual execution approval boundary; no extra review milestone, patient exposure, E5/F/G, commits or pushes.

## V0.2.2-E4 authorized preparation — 2026-12-14

The owner accepted E3.1 execution at `93c17ad` and authorized Core-only E4 evaluation framework implementation, deterministic/synthetic verification, independent adjudication preparation and exact experiment proposals. Preserve all completed E3.1/B2 data, implementation provenance, manifest/approval/checkpoint/deadline/results and 808 pending decisions. Do not inherit the expired execution authority.

Acceptance: immutable dataset and source-family partition checks; blinded review materials for all 124 safety associations first; genuine pinned-runtime query encoding with separate scope/count/deadline guards; equivalent pre-ranking source/association/collection scope; metric arithmetic with no null/proposed ground truth; all nine synthetic retrieval comparisons; profiling of integrity versus retrieval stages; unchanged database/vector fingerprints; four E4 documents and an exact phased resource/authorization proposal. Review the 320 inherited questions, duplication/leakage, hard negatives, missing evidence, negation, population/jurisdiction and language limitations. Source and model bytes remain locally pinned; no downloads, publisher/provider calls, medical answers, real patient data, technical/clinical promotion, application integration, commits or pushes.

The initial separate execution proposal is `baseline20`: 20 BGE-small natural-query vectors / 362 tokens / zero passage vectors, then 100 read-only comparisons under distinct approvals. Independent labels and publication-family clearance remain prerequisites for medical evaluation. Optional ablations and M3/Qwen model-specific indexing remain separately gated, with exact preparation budgets. Stop at owner review; do not begin E5. [Architecture](docs/knowledge/RETRIEVAL_EVALUATION_ARCHITECTURE.md) · [Verification, limitations and exact proposal](docs/knowledge/E4_EVALUATION_RESULTS.md).

Preparation verification passed: 920 backend tests, 81 isolated synthetic SQL scenarios, Ruff and whitespace checks; unchanged B2/E3.1 database/vector and protected-file fingerprints; 156 preserved historical pins and fresh validation of 180 E4 implementation pins. No execution approval was created. The exact final checksum and remaining independent-review gates are in the results report.

## E3.1 execution completed for owner review - 2026-12-14

Approved executable `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96` completed embeddings, staging, isolated activation and retrieval smoke in 2,654.577 seconds / 44.243 minutes, with no deadline reset or manifest/code change. Generated 595 vectors / 138,230 input tokens; all 1,422 context bindings and 595 database/checkpoint identities verified; 8/8 actual smoke outcomes returned candidate evidence. All resource caps and B2 fingerprints are preserved. All 808 technical decisions remain pending. [Measured runtime, throughput, memory, storage, latency and limitations](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md).

Acceptance of this execution remains for owner review. No clinical/application retrieval, real patient data, E4, infrastructure remediation, model download, provider call, commit or push was introduced. F06 and all prior clinical/security/release gates remain open. The original absolute deadline remains fixed; do not replay or reset the run as part of review.

## E3.1 exact owner execution authorization

Execute only `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96` using the approved four scopes and one shared 90-minute deadline: 595 embeddings / 138,230 input tokens / 124 sources, unchanged Layout C/BGE-small/runtime and all existing resource caps. Measure actual runtime, end-to-end embedding throughput, memory, database/working storage, fixed retrieval latency and evidence-context completeness; compare B2 before/after. Do not change pinned code or the manifest, reset the deadline, download models, promote decisions, enable clinical/application retrieval or begin E4. Stop after execution for owner review.

## V0.2.2-E3.1 explicit resource-budget amendment

From accepted revision `f2da1e8`, prepare executable contract `ezcare.selective-execution.e31.2` with amendment `ezcare.resource-budget-amendment.e31.1`: only the cumulative deadline changes from 30 to 90 minutes. Preserve prior executable/history bytes and all other cohort, model/runtime, resource and sandbox limits. Close final validation, staging, activation and final-smoke deadline gaps; never reset a run or reuse authorization. No performance refactoring or medical execution is authorized by this preparation task.

Verified: 818 backend tests (40 new), Ruff, 30 + 27 + 24 PostgreSQL scenarios, one actual post-operation rollback probe, full new-manifest validation and unchanged B2 fingerprints. Final SHA-256 `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96`. All non-deadline limits and runtime identity match the prior executable; the additive SQL amendment applies only with the exact installation receipt and no existing execution state. [Evidence and exact authorization request](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md). Stop for separate owner approval; F06 and all security/clinical/release gates remain open. No medical embeddings, activation, E4, commits or pushes.

## V0.2.2-E3.1 executor implementation authorization

Final verification from `1f1506a` passed: 778 backend tests (65 E3.1), Ruff and 30 + 27 PostgreSQL scenarios, full source/model/runtime/code validation, and unchanged B2 baseline fingerprints. Executable SHA-256: `93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e`. The unchanged 30-minute completion gate remains open: measured estimates are 29.23-33.73 minutes for embeddings and roughly 40-50 for all scopes. Targeted budget fixes preserve current integrity/authorization checks; any owner approval is only for a bounded attempt, with no deadline extension. No medical execution is authorized. [Final evidence and exact authorization request](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md). Stop at owner review.

E3 revision `c97be79` is accepted. Implement and synthetically verify the bounded offline executor, pre-ranking topic/aspect/collection/review scope, association-specific context dependencies, complete dependency pins, resumable exact vector checkpoints and the separate `ezcare_e3_experiment` database. Preserve preparation SHA `7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327` as historical evidence; it grants no real execution approval.

Create a new executable manifest binding all code/runtime/model/source/review dependencies and resource limits. Before real embeddings or activation, print its exact checksum, counts, caps and changed dependencies, then require separate explicit owner approval. Current authorization stops after synthetic verification and preparation of that review artifact. Preserve all 808 pending owner decisions, the 320-question suite, all recorded coverage gaps, F06 and release gates. No publisher/provider calls, downloads, source-rights changes, real embeddings, clinical approval, chatbot integration, E4, commits or pushes.

## V0.2.2-E3 approved preparation

Implemented for owner review: shared eligibility, all-association investigation, 12 additional unapplied safety proposals, measured A/B/C layouts, exact C manifest/model configurations, source-family-separated E4 question preparation, common E2/C retrieval adapter, and a separate synthetic-only PostgreSQL schema reusing B2 migrations. Verification passed 713 backend and 26 frontend tests, 30 actual SQL scenarios and repository checks. [Exact results and remaining gates](docs/knowledge/SELECTIVE_INDEXING_RESULTS.md). Real medical indexing and E4 remain disabled pending separate approval.

The owner accepted E2 at `11b2135` and authorized E3 preparation: investigate all 808 associations with safety first; share operation-specific eligibility across structured and vector lookup; compare three layouts over at most the accepted 124 documents; prepare exact model/cohort/resource manifests; reuse the B2/C retrieval implementation in an isolated experimental database with synthetic vectors only. No technical decisions or clinical approvals are applied automatically.

Acceptance requires current-source/context and rights checks, distinct candidate/technical/future-clinical modes, collection boundaries, versioned manifests, actual synthetic PostgreSQL role/lifecycle tests, source-separated development/frozen evaluation preparation, backend/frontend regressions, and unchanged active B2 fingerprints. Real embeddings, medical index activation, downloads, publisher/provider calls, chatbot integration, E4, commits and pushes remain disabled. F06 and all prior security/clinical/release gates remain open. Record actual results and an exact authorization proposal before stopping for owner review.

## V0.2.2-E2 approved implementation

Implemented and verified for owner review: 396 pointer records, 808 associations, 100 catalogue topics and 20 focus views; all technical/clinical decisions pending. All 396 contexts validated; 179/180 cells resolved within the evaluation budget. Source-linked proposals expose semantic false positives without automatic approval. The 642 backend/26 frontend regressions and repository checks passed, with unchanged B2 fingerprints and no model/embedding/provider activity. [Results and remaining acceptance gates](docs/knowledge/STRUCTURED_KNOWLEDGE_RESULTS.md). E3 is not authorized by this completion.

The owner accepted E1.2 at `a5a3f9d` and authorized an offline structured candidate engine alongside document RAG. Import the exact 124-document/396-span cohort, preserve the 100-topic catalogue and 20 focus views, and keep related non-equivalent links distinct. Implement versioned pointer records, 808 topic/aspect associations, source-revalidated lookup/context, separate technical review, aspect-aware ranking, explicit insufficiency and invalidation. No automated clinical or terminology approval.

Verify all focused topics, prioritize every warning/precaution association, investigate false relevance/context, and prepare source-linked judgments requiring independent review. Measure lookup/authority/context latency, memory/storage and comparable existing dense-retrieval observations without generating embeddings. Preserve source holds, the five India proposals, NLM draft, F06 and release gates. No publisher access, model calls, vector writes, chatbot integration, E3, commits or pushes. Four E2 documents and Core status/startup documentation will record actual results and remaining acceptance limits.

## V0.2.2-E1.2 implementation scope

Verified for owner review: all 25,595 metadata candidates rechecked; 124 selected documents and 396 eligible source-span candidates across 20 focused views, with zero reviewed aspects or patient-education documents. The five acquisition review findings are addressed; 575 backend and 26 frontend tests and repository checks passed. The 200-document pilot and A4 authority are unchanged. [Results, exclusions, timings and proposed cohort](docs/knowledge/EXISTING_CORPUS_RECOVERY_RESULTS.md). Selective indexing, live Indian acquisition and E2 remain disabled pending separate owner review.

Owner-authorized offline recovery starts from committed E1 results at `f1016fd`. Recheck the complete 25,595-record metadata pool against current A4/current-source authority, then select actual permitted source spans for 20 engineering-priority views of the unchanged 100-topic catalogue. Preserve professional-reference, research and patient-education classifications, all clinical qualifications and pending review. Separate India affiliation, study population/location, guideline jurisdiction and reviewed applicability. Generate only local ignored manifests, aspect candidates, exclusions, India inventory and a proposed selective-indexing cohort.

Address exact licence recognition/conflicts, one staging/canonical storage cap, interruption-safe transfer accounting, cancellable bounded DNS/socket/reading execution and immutable manifest authorization. Targeted synthetic regressions must prove these fixes. Re-run backend/frontend regressions and verify unchanged B2 authority, data and vector fingerprints. Prepare exact Indian-source authorization proposals and one consolidated NLM draft; no correspondence, publisher access, embeddings, indexing, clinical approval, E2, commits or pushes. F06 and all release gates remain open.

## E1 approved acquisition continuation — 2026-12-12

The owner accepted investigation and authorized bounded government acquisition plus separately confirmed exact Wayne PDF routes. The initial batch executed: three SA medical raw objects were retained with conflicting item rights; zero new documents passed normalization or offline-index eligibility. NZ automated access and Wayne PDF access are blocked. The usable patient-education objective remains open. [Results and tested commands](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

- Completed: exact destination manifests; connected-peer HTTPS transport; reusable SA/NZ HTML adapters; canonical journal/E ledger integration; isolated A4 worker path; 100-topic restricted-candidate reporting; nine unsent clarification drafts.
- Verified: 519 backend cases, 26 frontend cases, lint/format/type/build and unchanged B2 authority and data/vector fingerprints. Synthetic fixtures verify rights-cleared parsing and A4; actual bodies stopped at item rights.
- Held: SA BY-NC-ND versus site CC BY 4.0 clarification; NZ robots permission and migrated-item terms; Wayne HTTP 403 and subsequent visual review. No general source activation or operation grant.
- Deferred: successful eligible-patient pilot, multilingual/India evidence, 100/300/500–1,000 expansion, clinical review, embeddings, additional indexing and E2. F06, authentication and release gates are unchanged. No commits or pushes.

The roadmap, Core boundaries and Gateway contract define the V0.1 exit gates. On 2026-12-09 the owner accepted V0.1 functional implementation and Gateway integration for local synthetic development and authorized V0.2.1. Infrastructure and authentication security acceptance remain deferred to Core hardening. F06 database-owner isolation remains open with its acceptance criteria intact. [Roadmap](docs/ROADMAP.md#delivery-objective) · [Core boundaries](docs/V0.1-BOUNDARIES.md) · [Gateway contract](../ezcare%20gateway/docs/CONTRACT.md) · [Status](STATUS.md)

| Order | Work | Acceptance criteria |
| --- | --- | --- |
| 1 | Scaffold a local Python 3.13 FastAPI application and a React, TypeScript, Vite and Tailwind landing page. Review dependency licenses and risks in scope. | Lockfiles install reproducibly. The versioned health route works with the allowed frontend origin. Errors and logs omit request and exception content. The page shows checking, connected and unavailable states based on a real health request. Offline tests, lint, formatting, type checking, build and a local connectivity check pass. |
| 2A | Inspect Stage 1, check local tooling and prepare the V0.1 database and security architecture. | Owner review of database and threat model designs. [Database design](docs/DATABASE_DESIGN.md) · [Threat model](docs/THREAT_MODEL.md) |
| 2B.1 | Configure local Docker/Supabase and migrate the PostgreSQL 17/pgvector foundation and five Core tables. | Verify actual images and loopback bindings, clean migration/reset, schema constraints, default-deny Core access and Stage 1 regressions. |
| 2B.2 | Implement consent receipts, database operations, policies, narrow RPCs, operator provisioning and transactional audit. Harden the Windows launcher and verify account-wide invalidation after MFA factor changes. | Exercise role isolation and authorized access with real caller roles, concurrent consent changes, audit atomicity and authenticated direct Data API calls. |
| 2B.2-R | Address the independent security review and preserve the six private Core tables and fifteen approved application RPCs. The owner approved a local signed-proof boundary. | Verify owner and operator separation through the full lifecycle, signed provisioning, consent, recovery containment and the amended disposable audit policy. Independently re-review the closure evidence. [Finding matrix](STATUS.md#stage-2b2-r-remediation) |
| 2B.3 | Implement email OTP, caller-scoped account/profile/consent operations, session handling and the role-aware application shell. Use isolated synthetic fixtures while F06 remains open. | Exercise signed tokens, authorization denials, patient journeys and shell states offline. Full-stack and security acceptance remain open for Core hardening. |
| 3 | Integrate the editable sibling Gateway and a restricted Core AI service for a nonclinical structured exercise. Prepare the optional Groq smoke for separate approval. | Verify mandatory Core guardrails, zero outbound attempts for rejected input, typed provider failures, and Core regressions against editable Gateway and an exact locally built wheel. |
| V0.2.1 | Build the patient chatbot, session-only conversation service and LangGraph supervisor. The owner accepted V0.1 functional work for synthetic development and authorized this scope. | Verify authenticated session isolation, bounded memory, independent emergency guidance, offline Gateway routing and safe fallbacks. Application help is the first working route. Specialist routes explicitly report unavailable. |
| V0.2.2-A | Owner accepted V0.2.1 for local synthetic development. Build the medical source registry, versioned dataset storage, bounded acquisition and normalized parsers. | Verify English MedlinePlus Health Topics acquisition, provenance and license filtering, incremental changes, quarantine, safe recovery and offline tests. Keep every output pending review. |
| V0.2.2-A2 | Owner accepted V0.2.2-A for local synthetic development. Preserve Health Topics and expand the corpus using bounded official collections toward 50,000 unique normalized items. | Report completed checkpoints, permissions, actual coverage and validation. Keep clinical approval separate and preserve a resumable acquisition handoff. |
| V0.2.2-A3 | Diversify the local medical reference corpus. The owner accepted its implementation and acquisition for synthetic development. | Preserve the A2 baseline, use exact publisher rights and report publications, chapters and terminology separately. |
| V0.2.2-A4 | Accepted for local synthetic development. The separate quality layer audits the corpus without changing its acquisition state. | Produced current per-record findings, reconstructable deltas, section holds and measured verification. |
| V0.2.2-B1 | Benchmark local retrieval models, chunking, similarity and Qwen embedding dimensions. | Enforce A4 document and section holds, compare identical eligible spans, measure resource and quality trade-offs and record whether the evidence supports a decision. |
| V0.2.2-B1.1 | Extend local retrieval validation and measure CPU and available local inference optimizations. | Preserve B1, verify full-section and held-out evidence coverage, and record a provisional decision with reproducible results. |
| V0.2.2-B2 | Private knowledge database and offline indexing of the authorized 200-document cohort. | Verify source rights, eligibility, database isolation, reproducibility and pilot retrieval. Full-corpus indexing, clinical use and chatbot integration require separate owner approval. |
| V0.2.2-C | Offline hybrid retrieval, optional cross-encoder and evidence context on the accepted B2 pilot. | Verify current eligibility, paired source-span evaluation, retrieval diagnostics and exact reproduction. Preserve clinical review and full-corpus and chatbot gates. |
| V0.2.2-D | Bounded LangGraph adaptive and corrective retrieval over the accepted 200-document pilot. | Verify request-wide operation limits, stale-evidence rejection, procedural gaps, and paired offline evaluation. Keep acquisition and generated answers gated. |
| V0.2.2-E | Controlled offline gap intake, retained source review, A4 replay and separate candidate staging. | Verify rights holds, isolated parsing, human review and fixture-only index planning. Preserve the active pilot. |
| V0.2.2-E1 | Patient-centric rights investigation and 100-topic metadata coverage audit. | Audit existing first-party permissions per operation, prepare exact source proposals and preserve all eligibility gates. Content acquisition requires separate approval. |
| Before release | Dedicated Core hardening milestone, including the deferred official Supabase Compose evaluation and remaining infrastructure closure. | Close F06 and remaining findings, complete pinned full-stack verification and obtain independent security re-review and owner acceptance. |

## Stage 1 risk checks

- Exercise invalid settings and CORS preflights from allowed and denied origins. Bind the documented development servers to loopback.
- Put synthetic canaries in request inputs and exceptions. Verify the response and operational logs keep them private and retain a server-generated correlation ID.
- Exercise loading, success, HTTP/network failures and malformed responses. Keep the sandbox indicator visible while the backend is unavailable. Stage 1 exposes one public application route, a health check with no clinical inputs or side effects.

## Stage 2B implementation acceptance criteria

Apply the [threat model test matrix](docs/THREAT_MODEL.md#threats-and-verification) with real local Supabase integrations alongside fast offline unit tests.

| Stage | Gate | Required evidence |
| --- | --- | --- |
| 2B.1 | Reproducible stack and migrations | Start an empty disposable Docker/Supabase stack and replay migrations after a guarded reset. Record the CLI and resolved service versions and digests. Verify a fixed vector expression, zero application embedding tables and actual loopback host bindings with unnecessary services disabled. |
| 2B.1 | Default-deny database and Stage 1 regression | Test schema constraints, effective ownership and grants under real database roles, forced RLS, empty Core Data API, and isolation of operator credentials from application files and the browser. Rerun backend and frontend tests, lint, type checking, build and loopback connectivity. |
| 2B.2 | Account and verification isolation | Test concurrent one-time admin bootstrap, lazy account initialization, self-promotion denials, verification and status changes with authenticated direct Data API calls and real caller roles. Verify no cross-role patient access and zero arbitrary role or owner updates. |
| 2B.2 | Consent and audit | Preserve purpose-specific scopes. Exercise missing, wrong-scope, granted, revoked, obsolete-notice and retried operations, including concurrent revocation and reads/writes. Verify that replaying a previously accepted no-op ID after a state change preserves consent history and that conflicting reuse of that ID is rejected. Check stale cache/queue fixtures and audit atomicity, append-only grants and safe summaries. Verify compatible migrations and fail-closed rollback before security rollout. |
| 2B.2–2B.3 | Auth session compatibility | Verify pinned Supabase-managed session, MFA and factor-change metadata before relying on it. Exercise cutoff equality and microsecond boundaries, refresh from a pre-cutoff session, factor change and stale `aal2` tokens. Use real caller roles through the Data API and real signed sessions through FastAPI. |
| 2B.3 | Auth, MFA and browser session | Complete local email OTP and reject bad, expired and replayed codes. Reject invalid, expired, wrong-project and service tokens. Prove `aal2` and fresh TOTP checks, sign-out, suspension and recovery hold. Keep privileged replacement and recovery completion disabled. Define and test page reload, token refresh and signed-out behavior without persistent token storage. |
| 2B.3 | Sandbox and handoff | Test sanitized auth/database failure, no elevated retry, no leaked credential canaries and zero live effects for forged actions or live-mode configuration. Verify Stage 1 regression and local/CI acceptance. Keep the V0.1 release gate open until Stage 3 consumer/provider verification and the separate smoke decision are settled. |

Account erasure and retention workflows remain deferred. Test fixtures stay synthetic and outside the released schema. Critical authorization and safety failures block acceptance.

Run the full-stack gates during Core hardening. Verify a fresh initialization, restart, migration and guarded disposable reset through the evaluated lifecycle. Require owner-only administration, loopback publication, separate service and operator credentials, trusted provisioning, recovery denials, the amended Auth field and reader boundary, zero prohibited SQL telemetry retention, and verified teardown without backup or export. Preserve the original privacy failure as historical evidence. [Bootstrap options](docs/IMPLEMENTATION.md#database-bootstrap-options) · [Closure status](STATUS.md#stage-2b2-r-focused-closure)

Keep privileged application operations disabled in Stage 2B.3, including doctor verification, account status changes, audit access, privileged provisioning and MFA enrollment, removal, replacement and recovery completion. Existing owner-operated containment and provisioning controls remain subject to their documented boundary and acceptance gates. The browser requires a new OTP sign-in after expiry or reload. The hardening milestone verifies real Supabase refresh behavior against cutoffs even though the Core browser does not store or use a refresh token.

The Stage 3 local wheel verifies the consumer against the selected Gateway source revision. Stable distribution and the exact official release pin remain separate gates. The optional live Groq smoke requires owner approval of the model, JSON mode, time and token budgets, credentials, terms, quota and no-spend conditions. Model preparation stays on its separate track. Clinical actions, medical reasoning, real data, paid resources and live model requests remain outside this task.

## V0.2.1 chatbot acceptance

- Exercise authenticated patient chat from the application shell, including loading, retry, stop waiting and new conversation. Cover server denial for guest, doctor and admin callers and session loss in the browser.
- Verify server-owned conversation state by subject and Auth session, including cross-user and cross-session attempts, in-flight cancellation, reset, retry and expiration. Bound message size, history and concurrent processing. Keep conversations out of persistent storage, telemetry and Gateway payloads.
- Verify the deterministic emergency path during model failure and assert zero Gateway attempts when it fires. Exercise both Gateway guardrails, invalid structured results and typed unavailable outcomes. Use mocked dependencies on the default path.
- Deliver nonclinical application assistance. Return explicit unavailable responses for unimplemented specialist categories. Keep patient records, retrieval, clinical reasoning, actions and live Groq outside this milestone.

## V0.2.2-A acquisition acceptance

- Record evidence for source access, reuse and review decisions. Enable the bounded Health Topics archive path and keep other source adapters disabled pending collection-specific work.
- Verify normalization, original URLs, checksums, language filtering, exact duplicate detection, quarantine and immutable version history. Test updates and interrupted processing against offline fixtures.
- Publish the central inventory and document the actual local acquisition. Keep all candidate versions separate from evaluation fixtures and from future approved retrieval data. F06 and the release acceptance gates remain open.

## V0.2.2-A2 corpus expansion acceptance

- Validate the unchanged Health Topics snapshot, acquire NLM Genetics and Medical Tests, then review exact Indian, WHO and CDC items before running authorized downloads.
- Expand through PMC Cloud and Europe PMC with per-item evidence type, rights and status checks. Persist raw and normalized versions, a resume journal, exclusions, storage measures and domain coverage.
- Validate cumulative checkpoints at 100, 1,000, 5,000, 10,000, 25,000 and 50,000 documents. Record verified progress and resource limits, including any shortfall.
- Keep all candidates pending clinical review and evaluation data separate. The F06 and V0.1 release gates retain their existing criteria. Runtime ingestion, retrieval, embeddings and database changes belong to later milestones.

### Continuation after the accepted 5,000-document checkpoint

- Preserve the 5,050-record starting corpus and its acquisition journal. Recheck ambiguous quarantine decisions against the publisher and retain each prior decision in history.
- Use licensed, date-partitioned PMC ESearch and ESummary for scalable discovery and checked PMC Cloud objects for full text. Keep Europe PMC REST available for supplemental cohorts and apply the same item-level JATS gates.
- Prioritize sparse clinical specialties and Indian healthcare. Map the frozen Health Topics snapshot using exact NLM groups and report primary and secondary tags separately.
- A2's implementation and 31,970-publication corpus are the baseline for A3. The overall 50,000-publication target remains open across the acquisition milestones.

## V0.2.2-A3 source diversification

- Preserve the existing journal and verified corpus. Pause untargeted PMC and Europe PMC discovery and acquisition. Use exact publisher-owned releases and prioritize textbooks, clinical guidance, patient education, Indian public health and structured terminology.
- Verify source and item rights, official acquisition channels, publisher-specific extraction, canonical versions and offline regression checks. Count book editions as publications and report child chapters, rare-disease terms and relationship rows separately.
- Deliver local inspection, permitted text export, an inventory and a preliminary quality audit. Preserve original wording and immutable versions. Escalate clinically significant text repairs and comprehensive quality control to A4.
- Complete A3 for owner review before A4. V0.2.2-B, runtime retrieval, embeddings, provider calls and clinical approval remain gated. F06 and the existing authentication and release acceptance criteria remain open. [Diversification evidence](docs/knowledge/SOURCE_DIVERSIFICATION.md)

## V0.2.2-A4 corpus quality acceptance

- Preserve the 31,998-publication, 32,018-record A3 starting corpus, its raw bytes, source registry and acquisition journal. Audit the current snapshot through a separate, versioned quality layer.
- Verify source fidelity, explicit privacy and content holds, clinical token preservation, report coverage and derived version replay. Attribute terminology and keep status reconciliation bounded and explicit.
- Record automated coverage and manual sampling separately. Clinical approval remains outside the automated pipeline. The 50,000-publication acquisition target and F06, authentication and release acceptance remain open. [Cleaning pipeline](docs/knowledge/CLEANING_PIPELINE.md)

## V0.2.2-B1 benchmark acceptance

- Pin the four official candidates and an isolated CPU runtime. Run progressive offline experiments against a source-versioned A4 sample. Record exact inputs, token limits, measurements and incomplete configurations.
- Keep model-independent known judgments and disjoint development and held-out document families. Freeze tuned configurations before held-out evaluation. Prove held-zone isolation through fixtures and actual selected spans.
- Stop for owner review of a justified choice or a documented inconclusive result. The corpus acquisition target is deferred. F06 and all existing security and release gates stay open. [Benchmark design](docs/knowledge/EMBEDDING_BENCHMARK.md)
- B1 delivered a provisional local validation configuration and an inconclusive production comparison. Review the held-out warning coverage, source-judgment limitations and projected hardware cost before authorizing B2. [Decision and resource estimates](docs/knowledge/EMBEDDING_MODEL_DECISION.md)

## V0.2.2-B1.1 acceptance

The owner accepted B1 as a completed local benchmark and authorized B1.1. The separate benchmark uses full eligible sample sections, new source-family judgment splits, bounded dense, BM25, fusion and reranking experiments, and matched inference profiles. Follow the evidence inventory, holdout and review policy before recommending a configuration. B2 and full-corpus embeddings require separate owner approval. [Extended benchmark](docs/knowledge/EXTENDED_RETRIEVAL_BENCHMARK.md)

- B1.1 measured five frozen configurations. All judged warning and contraindication spans were available in the 200-document pool. Rank-ten coverage remained inadequate. The review checkpoint retains a low-cost research baseline and records the incomplete larger model runs, the count-only checkpoint and independent adjudication needs. [Results](docs/knowledge/HYBRID_BENCHMARK_RESULTS.md) · [Model decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)

The owner accepted the implementation and five frozen evaluations for local development and authorized the B1.1 completion work. Resume the reference 200-document runs and exact count from their committed checkpoints. Preserve the original freeze. Analyze its failures descriptively and tune only on the original development queries. A new source-only, separately frozen test set with different judged source families is required before assessing modified rankings. [Completion protocol](docs/knowledge/EXTENDED_RETRIEVAL_BENCHMARK.md#b11-completion-protocol)

The authorized completion runs, exact corpus count and experiments are complete for owner review. Keep the corpus unindexed. The remaining decisions depend on independently adjudicated evidence, scoped clinical and language evaluation, eligible patient education and explicit owner approval. [Final decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)

## V0.2.2-B2 local knowledge database pilot

The owner accepted B1 and B1.1 and authorized persistent storage and an offline indexing pilot for the exact 200-document cohort. Use BGE-small solely for engineering verification with its pinned tokenizer, 384-token children, 800-token parents and 10% overlap. Stage document writes atomically, validate and activate a complete index, and recheck current A4 authority and withdrawal state at retrieval and rollback. Verify the migration, permissions and retrieval against the pinned Supabase PostgreSQL image with no network exposure. [Architecture and controls](docs/knowledge/KNOWLEDGE_DATABASE.md)

Measure exact and HNSW retrieval agreement independently of relevance. Retain the patient-education and medication gaps, independent adjudication, F06 and all release decisions. Full-corpus indexing requires separate owner approval.

## V0.2.2-C offline hybrid retrieval

The owner accepted B2 for local synthetic development and authorized C on its existing 200-document index. Combine independent dense and lexical retrieval with weighted RRF, bounded verified terminology, scope-aware exact fallback, optional MiniLM and eligible parent context. Use the original development cases and a separately frozen source-aligned test set. Preserve the B1 and B1.1 historical freezes.

Report measured quality, coverage, latency, role denials and span integrity. Keep all evidence pending clinical review and stop for owner review. Full-corpus indexing, chatbot integration and V0.2.2-D require separate approval. [C architecture](docs/knowledge/HYBRID_RETRIEVAL_ARCHITECTURE.md)

## V0.2.2-D offline adaptive and corrective retrieval

The owner accepted C for local synthetic development and authorized D on the same pilot index. Reuse exact dense, the existing lexical and terminology paths, and verified parent reconstruction. Plan bounded alternatives and corrections, record explicit gaps and keep semantic adequacy unassessed. Check authority before returning evidence and compare against single-pass dense with separate development and fixed judgments. Stop for owner review. Later acquisition, grounded answers, chatbot integration and full-corpus indexing require separate approval. [D architecture](docs/knowledge/AGENTIC_RAG_ARCHITECTURE.md)

## V0.2.2-E controlled offline knowledge acquisition

The owner accepted D for continued local synthetic development and authorized the E workflow. Consume controlled gap metadata, recheck coverage before intake, replay retained exact source items and keep review stages separate from the active evidence corpus. Verify timeout and resume, privacy and rights holds, synthetic index approval and rollback, and unchanged pilot fingerprints. Live publisher access, additional real indexing, clinical approval and V0.2.2-F remain gated. [E workflow](docs/knowledge/KNOWLEDGE_ACQUISITION_AGENT.md)

## V0.2.2-E1 patient-centric rights and coverage

The owner accepted E and authorized E1, including a separate bounded metadata-and-rights investigation. Audit all existing patient-education records, define three retrieval-priority tiers and operation-specific permissions, and establish 100 topics with provenance-based coverage. Prepare source, rights, acquisition and future-index review queues. Stop at the content-acquisition and rights-policy approval boundary. E2 and grounded medical answers require separate approval. [E1 results](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)
