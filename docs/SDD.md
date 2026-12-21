# EzCare — System Design Document
**Version:** 1.1 draft | **Updated:** 2026-12-07 | **Status:** Approved V0.1 decisions incorporated

## 1. Architecture

**Phase E integration:** the same monolith composes genuine isolated Supabase
OTP/TOTP, consented PostgreSQL archives/facts, retained exact-source doctor handoff,
version-bound review/delivery, appointment reauthorization and monitoring history.
Fixed-service Docker transport keeps the Auth network internal-only. Bounded
client scheduling does not cache authorization or responses. Patient collection
never grants private clinical answering; fresh sessions require exact reassignment
and review rather than restoring old approval. No new framework/Gateway contract.
[Persistence, actual demonstrations and limits](PHASE_E.md).

The application is a modular monolith with a reusable gateway package and a separate model lifecycle. V1.0 delivers the full reference workflows with strictly sandbox-only clinical execution. Live hospital and doctor discovery is read-only and isolated from clinical action adapters.

```mermaid
flowchart TD
 U[Patient PWA / Doctor / Admin] --> B[FastAPI application and authorization]
 B --> S[Safety screening and LangGraph supervisor]
 S --> W[Specialized workflows and agents]
 W --> G[Reusable AI gateway]
 G --> M[Model adapters: Groq / Ollama / vLLM]
 W --> T[Authorized tool executor]
 T --> D[Live discovery / sandbox actions]
 W --> R[Retrieval and clinical evidence]
 B --> P[(PostgreSQL + pgvector)]
 R --> P
 B --> O[Private object storage]
 B --> Q[Redis / Celery workers]
 Q --> W
```

Core owns authorization and safety checks at entry, during workflows and before delivery or actions. Emergency guidance has a deterministic fallback. Prescriptions and bookings in the reference release are simulated through backend-controlled paths. See the [V0.1 backend boundaries](V0.1-BOUNDARIES.md) for the enforcement contract.

## 2. Technology baseline
| Layer | Choice |
|---|---|
| UI | React, TypeScript, Tailwind, PWA; REST and SSE; WebSockets for live chat/status where needed |
| Backend | Python, FastAPI, Pydantic; LangGraph orchestration, LangChain integrations |
| Tools | MCP and native APIs behind scoped executor |
| Data | PostgreSQL with pgvector and Supabase Auth with mandatory doctor/admin MFA. Private Storage, Redis and Celery support later document and job workflows. |
| Documents | PyMuPDF and PaddleOCR candidates; validate licenses and extraction quality |
| Gateway | In-process Python package and caller-supplied guardrail hooks for V0.1. A separate service and additional guardrail libraries are outside V0.1. |
| Models | Groq initially, with synthetic inputs only. QLoRA/Unsloth/Hugging Face for training, Ollama/llama.cpp local and vLLM cloud in later milestones. |
| Quality | Pytest, Playwright, DeepEval candidate; Langfuse/OpenTelemetry with redaction |
| Delivery | Docker Compose and local Supabase preferred for development. GitHub Actions, MkDocs and lightweight Codex harness. |

## 3. Agent responsibilities
| Role | Inputs and outputs | Allowed tools |
|---|---|---|
| Supervisor | Intent, routing, task state; bounded delegation | Workflow dispatch only |
| Clinical | Symptoms and authorized records → risk assessment and clinician draft | Evidence, structured drug checks |
| Knowledge | Question → grounded explanation | Curated RAG, trusted source search |
| Document | Extracted report → structured findings and uncertainty | Document parser, evidence retrieval |
| Medication | Verified drug identity → educational explanation and safety flags | Drug reference lookup |
| Discovery | Specialty, location, preferences → sourced options | Read-only search/maps APIs |
| Appointment | Selected option → confirmed sandbox action or manual handoff | Scoped booking adapter |
| Monitoring | Scheduled check-in → recovery summary/escalation | Authorized case history, notification proposal |
| Care coordination | Case and review status → clinician queue and authorized demo release | Case workflow transitions |

Roles are logical graph nodes/subgraphs, not separate services. Deterministic services own permissions, emergency fallback, approval, scheduling and prescription release. Bound graph steps, timeouts, token budgets and retries; no unrestricted agent loops.

## 4. Workflow and state contracts
Shared state: request/session ID, actor and active patient IDs, consent scope, intent, risk flags, relevant record references, evidence references, draft, approval status, tool proposals/results, trace ID and policy/model versions. Persist checkpoints with patient isolation. Never store hidden model reasoning as a clinical record.

Clinical state: intake → assessed → draft → awaiting review → approved/modified/rejected/needs information/live consultation → demo released → monitoring → closed/escalated. Emergency interrupts any state. Approval binds doctor identity, exact draft version, patient and timestamp; modifications invalidate prior approval. Backend validates all transitions. Booking state: proposed → confirmed by user → executing → confirmed/failed/unknown; unknown triggers reconciliation, not blind retry. Monitoring jobs are durable, idempotent, timezone-aware and cancellable; missed responses are not evidence of recovery.

## 5. Reusable AI gateway
The gateway owns provider adaptation, request and output validation, guardrail hooks and typed failures. Core supplies healthcare policy and permitted context and owns action authorization. The [gateway V0.1 contract](../../ezcare%20gateway/docs/CONTRACT.md) specifies the initial fixed Groq path. A prompt registry, task routing, streaming and normalization of tool proposals remain later capabilities. Routing or model changes require regression checks and approval. Any future fallback provider must have equivalent privacy controls. Paid services and automatic paid fallbacks require explicit approval.

## 6. Data and memory
Logical entities: accounts, patient profiles, caregiver grants, doctor credentials/status, preferences, consent events, documents, extracted findings, clinical cases, case revisions, approvals, demo prescriptions, appointments, follow-up schedules/check-ins, notifications, conversations, checkpoints, evidence sources/chunks, audit events. Use foreign keys, transactions and row-level policies plus backend checks. Separate public knowledge and patient vector collections/access paths. Retrieval filters authorization before ranking; embeddings are sensitive when derived from patient data.

Conversation memory is bounded and temporary; long-term nonclinical preferences are user-reviewable/deletable; clinical memory requires consent, provenance and verification. Distinguish patient-reported, extracted, AI-inferred and clinician-verified facts. Temporary uploads use expiry and deletion; permanent storage only after consent. Define retention, deletion propagation, backup and restoration policies before release. No real patient data in demo, training, logs or Git. Private storage, signed URLs, encryption, file size/type checks, malware screening, secrets management and audit access controls.

## 7. Evidence and discovery

E3 adds source-linked selection preparation, shared operation/review/collection eligibility and the common offline E2/C adapter. Accepted E3.1 executed 595 BGE-small vectors in an isolated candidate database, with historical implementation/approval/deadline receipts preserved. E4 adds evaluation tooling over E2/C/D: exact partition/collection/association scope before ranking, independent adjudication forms, guarded metrics, pinned natural-query encoding support and request-local latency profiling. Its read-only authorization contract is separate from the expired E3.1 execution authority. New real embeddings and medical evaluation require separate approval; independent labels/leakage review, clinical mode and application retrieval remain gated. [E4 architecture](knowledge/RETRIEVAL_EVALUATION_ARCHITECTURE.md) · [Benchmark](knowledge/MEDICAL_RETRIEVAL_BENCHMARK.md) · [Selective indexing](knowledge/SELECTIVE_INDEXING_ARCHITECTURE.md)

V0.2.2-E2 adds a local structured candidate registry alongside document RAG, using the existing SQLite/owner-CLI pattern. The versioned medical-evidence contract normalizes source-span pointers, topic/aspect associations, terminology and revision-bound technical review. Deterministic lookup enforces current A4/source authority, complete required context and fresh final revalidation. Candidate coverage, semantic review and qualified clinical review remain separate; no application integration, answer generation, embedding or index activation follows. [Structured engine](knowledge/STRUCTURED_MEDICAL_KNOWLEDGE.md) · [Contract](knowledge/MEDICAL_EVIDENCE_CONTRACT.md) · [Lookup architecture](knowledge/TOPIC_LOOKUP_ARCHITECTURE.md)
Curated knowledge from appropriate ICMR, MoHFW, WHO and licensed sources; track title, URL, version, date, jurisdiction and license. Live retrieval only from trusted sources for clinical evidence; verify before ingestion. Hybrid lexical/vector retrieval and structured drug references; insufficient evidence triggers uncertainty. Retrieval abstraction allows later Qdrant migration. pgvector minimizes infrastructure but may compete with transactional workloads; benchmark and separate if needed.

Discovery adapters: OpenStreetMap/Overpass and permitted web search, official hospital pages. Respect terms, attribution, quotas and caching. Send only minimum location and specialty data. Return provenance and freshness and mark unconfirmed availability as unknown. V1 bookings use sandbox adapters exclusively. Manual handoff provides a verified contact or link. Live action adapters are outside the V1 reference implementation.

## 8. API boundaries (proposed)
Auth/profile/consent, chat streaming, document upload/delete, clinical cases/review, discovery, appointments, follow-ups, admin verification and audit endpoints. Every endpoint validates actor, active profile and permissions. Use versioned schemas, correlation IDs, idempotency keys for writes, explicit error states and integration contract tests. SSE streams safe status or validated educational text; never stream unapproved clinical drafts to patients. PWA must not cache sensitive records by default.

## 9. Model development
General-purpose open-weight instruction model, not existing medical specialization. Benchmark Qwen/Llama/GLM/Gemma/GPT-OSS variants; target 4–8B where feasible, not a fixed size. Check licenses, GPU fit, multilingual performance and structured outputs. Prepare licensed datasets for medical reasoning, adaptive questioning, explanations, tool use, uncertainty and safety. QLoRA, versioned training configs, deduplication, leakage checks and held-out evaluation. Publish weights/adapters only when permitted. RAG supplies current evidence; fine-tuning does not guarantee clinical accuracy. No automatic learning from patient conversations. Compare base, fine-tuned and temporary models using clinician-reviewed cases, safety, grounding, tool reliability, language and efficiency; critical failures block integration.

## 10. Repositories and integration
- `ezcare`: PWA, API, agents, medical policies, data migrations, Docker Compose, product specs and end-to-end tests.
- `ezcare-gateway`: domain-neutral package, adapters, plugin contracts, tests and independent releases.
- `ezcare-medical-model`: data manifests, training/evaluation configs, serving definitions and model cards; large artifacts external.

Keep the three sibling repositories independent. Use an editable gateway package in local development and an exact released package version for stable core integration. Verify gateway and core contract compatibility in CI, release gateway changes first, then update the core pin. The model track has no V0.1 runtime dependency and integrates later through a versioned inference contract that tracks weights, configuration and evaluation. Keep secrets and real records out of Git.

## 11. Deployment and failure handling
Prefer Docker Compose and local Supabase for development. Local verification uses synthetic fixtures and can run without cloud credentials. Optional candidates remain Cloudflare Pages, Oracle free VM, Supabase and Groq for staging, Kaggle/Colab for training, Hugging Face for artifacts, and Modal/vLLM or local quantized inference for serving. Validate dependency, dataset and model licenses before use. Verify provider terms, quotas and zero-cost controls before live calls. Paid services and automatic paid fallbacks require explicit approval. Use synthetic cases only throughout development and in the reference release. Label simulations and keep clinical actions inside the sandbox. Future clinical deployment requires separate governance, threat model, incident response, monitoring, backup recovery and legal/clinical review. Model outage returns safe limited guidance; job failures retry with bounds and dead-letter review; unknown booking status reconciled; discovery outage offers manual search guidance.

## Phase B implementation organization - 2026-12-18

The modular monolith and all existing contracts remain. Chat contracts/policy/graph construction are leaves under `orchestration/`; session ownership and authorized execution stay in `chat.py`. Shared bounded JSON reading lives in `api/dependencies.py`, with domain authorization unchanged. Frontend feature answers share session types and loopback transport; A2 acquisition/staging is an owner CLI, separate from application retrieval. Gateway validation and Groq payload parsing are separate from provider execution; Model preparation has no training runtime. [Final three-repository folders and verification](PHASE_B.md). No new service, framework, model/provider activation or clinical retrieval follows.
