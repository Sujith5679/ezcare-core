# EzCare — Development Roadmap
**Version:** 1.1 draft | **Updated:** 2026-12-14

## E4 evaluation preparation update — 2026-12-14

E3.1 execution at `93c17ad` is accepted. E4 prepares reproducible retrieval evaluation over the preserved Layout C index, independent safety/source-family adjudication, guarded metrics, natural-query encoding support and exact phased experiment budgets. Real query/passages embeddings, model-specific indexing and medical evaluation require distinct operation approvals; independent judgments and leakage clearance remain prerequisites for scoring. No application/clinical integration or automatic E5 continuation is authorized. [E4 results and exit boundary](knowledge/E4_EVALUATION_RESULTS.md).

## Delivery objective
V1.0 is a fully functional, reproducible open-source reference implementation with live, read-only hospital and doctor discovery and strictly sandbox-only clinical execution. Milestones are dependency-based, not calendar commitments. Development target INR 0.

| Release | Deliverables | Exit gate |
|---|---|---|
| V0.1 Foundation | Three repos, lightweight Codex harness, Docker and local Supabase, CI, guest/patient/doctor/admin boundaries, patient email OTP, doctor/admin MFA, profiles, consent, PostgreSQL/pgvector migrations and the Groq gateway adapter | Pass [core boundary tests](V0.1-BOUNDARIES.md#acceptance-criteria) and [gateway contract tests](../../ezcare%20gateway/docs/CONTRACT.md#acceptance-criteria) on a clean local setup. |
| V0.2 Medical assistant | PWA chat, supervisor, curated RAG, medication education, report parsing/OCR, temporary uploads | Grounded answers, ambiguous drug handling, report uncertainty and deletion tested |
| V0.3 Clinical intelligence | Adaptive intake, clinical memory, triage, emergency interruption, draft schema | Red-flag scenarios and model outage fallback pass; no draft leakage |
| V0.4 Doctor integration | Doctor onboarding/verification simulation, matching, review, live-chat pathway, demo prescriptions | Approve/modify/reject/request information paths; unauthorized release blocked |
| V0.5 Healthcare automation | Real discovery, preference ranking, sandbox bookings, manual handoff | Source provenance, unknown availability, confirmation and idempotency tested |
| V0.6 Proactive care | Durable follow-ups, escalation, family profiles, optional emergency contacts | Cross-profile isolation, job restart, missed check-ins and notification consent tested |
| V0.7 Medical model | Fine-tuned model, model card, evaluation, serving adapters | Regression against base/Groq; critical safety and contract gates pass |
| V1.0 Reference release | Integrated demo, docs, reproducible installation, security/accessibility review, published evaluation limitations | End-to-end synthetic journeys; no live clinical actions; licenses and cost controls reviewed |
| V2+ Research extensions | Imaging/injury assessment, voice, additional languages, hospital/ABDM integration, own foundation model research | Separate specs, evidence, compute and validation prerequisites |

## Parallel tracks
Application: V0.1 → V0.6 using Groq with synthetic data. Model: license review → baseline benchmarks → dataset preparation → QLoRA → held-out evaluation → serving → V0.7 integration. Safety: threat model and clinical test design from V0.1; expand tests with each feature. Documentation and CI evolve continuously. Model training must not block application development; model readiness remains a release dependency for the planned full V1.

## First implementation milestone
1. Use the three independent local repositories. Begin dependency, dataset and model license compatibility checks before adoption. GitHub organization, remote setup and final license choices remain separate decisions.
2. Create AGENTS.md, README.md, docs/, PLAN.md, STATUS.md and tests/ in each repository; link the canonical constitution.
3. Define gateway request/result schemas and sandbox action interfaces before agents.
4. Create local Compose stack, database migrations, auth and role/consent tests.
5. Implement synthetic Groq smoke test and provider failure handling; no real patient data.
6. Verify CI, local installation and versioned gateway dependency; then begin V0.2.

## Engineering workflow
Specify → plan → implement → verify → commit. Each feature has acceptance criteria, threat/clinical risk assessment, tests and docs. Cross-repo changes: gateway contract and release first, then app pin/update; model versions independently tracked. Proposed branch protection and PR review where contributors are available; solo development still requires automated checks and documented review.

## Release test matrix
Functional: all seven workflows and role journeys. Safety: emergency interruption, uncertainty, no unapproved treatment, sandbox separation. Security: prompt injection, IDOR/cross-patient access, consent revocation, malicious uploads, secret/log leakage. Reliability: restart checkpoints, retries, duplicate actions, provider outages. Model: medical grounding, multilingual quality, structured outputs, hallucinations and safety. Accessibility: keyboard, screen reader, mobile layout. Reproducibility: clean install from pinned versions and documented model artifacts. Quantitative thresholds to be set after baseline and clinical input; zero known critical authorization bypasses required.

## Dependencies and risks
Free compute and hosting quotas may change. Keep local development verifiable with offline fixtures and require hard spending controls for live providers. Medical datasets and drug references may be restricted; license audit before use. Real discovery coverage and booking availability may be incomplete; show unknowns and manual handoff. Clinical expertise may be unavailable; publish limitations, never claim validated medical use. Model may fail evaluation; iterate or defer full V1 rather than silently weakening gates. No deadlines or staffing assumptions have been approved.

## Lightweight Codex harness
Each repository maintains AGENTS.md (instructions), README.md (setup), docs/ (relevant specifications), PLAN.md (current milestone), STATUS.md (progress and blockers), and tests/ (automated verification). Keep instructions concise; use versioned cross-repository contracts and focused acceptance tests. Spec Kit, BMAD and custom skills are not mandatory. Add tooling only when recurring needs justify it. Do not commit unverified work or secrets.
