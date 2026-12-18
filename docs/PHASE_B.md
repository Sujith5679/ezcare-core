# Phase B - Incremental architecture and codebase cleanup

From Core `9b5714bf175b2e0edf295bd2d7731e9e0c99146c`; Gateway baseline `b94b3ba2dbfa5a45d1e164106a08323aba944605`. Model's existing scaffold had no initial commit and remains uncommitted. Three independent repositories are retained. No dependency/version/lockfile or public Gateway contract change; no new framework, service, provider, training runtime or UI redesign.

## Final folder ownership

```text
ezcare core/
  src/ezcare_core/
    main.py, config.py, ai.py, supabase.py   application composition, config, Gateway tasks, Auth adapter
    api/                                   routes and existing auth dependencies
      dependencies.py                      bounded JSON reader/schema helper
    chat.py                                session lifecycle + authorized supervisor execution; compatibility exports
    orchestration/                         contracts.py, policy.py, graph.py, limits.py
    knowledge/                             preserved acquisition/RAG/index/evaluation implementations
      diversification/                     Phase A2 permits, source parsers, retained-review reuse, staging/query
    medications/, documents/               medicine education, replaceable OCR and temporary uploads
    intake.py, hybrid_intake.py             intake contracts and offline hybrid agent
    clinical_memory/, triage.py, drafts/    authorized memory, deterministic triage, clinician-only drafts
    care/, discovery/, appointments/       doctor/case workflows, read-only discovery, sandbox booking
    monitoring/, family/                   scheduler/recovery, family/caregiver authorization
  frontend/src/
    App.tsx, EntryPages.tsx, Workspace.tsx   composition, entry and layouts
    PatientChat.tsx                         chat/session state and integrated controls
    features/{intake,documents,medications,knowledge}/  extracted answer/summary components
    api/{session,transport}.ts              shared session types and loopback/no-store transport
    api/client.ts                          compatibility API facade and existing contract validators
    api/{appointments,monitoring}.ts        feature clients
    ui.tsx, safety.ts                      existing shared UI/hooks and deterministic emergency floor
  scripts/run_demo.py                       one-command offline launch, existing modes preserved
  supabase/                                every historical migration/development schema preserved
  data/, local-data/                       governed metadata / ignored source and generated artifacts

ezcare gateway/
  src/ezcare_gateway/
    gateway.py                             provider execution, budget/retries, redacted completion telemetry
    validation.py                          request/output checks and policy hooks
    provider.py, models.py, schemas.py       unchanged provider/public contract/schema boundaries
    groq_provider.py                        fixed SDK lifecycle/transport/failure normalization
    groq_payload.py                         local request assembly and response parsing
    config.py, errors.py                    reusable typed configuration/failures
  scripts/smoke_groq.py                     existing local-check default; no live run performed
  tests/, docs/, pinned dependency files

ezcare model/
  src/ezcare_model/datasets/provenance.py    bounded read-only metadata handoff inspector
  scripts/inspect_dataset.py                owner CLI; no network or training
  configs/{preprocessing,training}/         disabled preparation settings; no model/runtime selected
  preprocessing/, pipelines/, evaluation/  future ownership, no executed training/evaluation pipeline
  artifacts/, serving/                     external-artifact policy and replaceable Gateway contract handoff
  data/manifests/                           reviewed metadata only; datasets/checkpoints remain ignored/external
  tests/test_provenance.py, docs/STRUCTURE.md
```

## Actual changes

Core's chat module went from 1,260 to 676 lines. Contracts and deterministic routing policy are leaves; graph construction is separate from session ownership and authorization. Existing imports from `ezcare_core.chat` remain compatible, including the runtime timeout override used by existing checks. Domain services now import leaf policy/contracts instead of pulling in the session service. The extracted draft node still uses the original clinician-only outcome builder and was exercised explicitly for abstention/no patient delivery.

A shared API reader replaces cross-domain imports of Chat's body parser. It preserves the original JSON-only MIME check, 16 KiB limit, five-second body deadline, typed failures and cancellation behavior. Existing actor/session/profile/consent/MFA checks remain in their domain dependencies. No RLS/migration or patient access rule was changed.

PatientChat went from 473 to 343 lines by extracting intake summaries, report, medication and grounded-answer views into feature folders. The API facade shrank from 641 to 553 lines; session types and the shared origin/timeout/no-store/no-redirect transport are separate, and appointment calls now reuse that transport. Component markup, citations, uncertainty, corrections, emergency controls and staff/patient visibility are preserved. Existing UI hooks/components remain reusable; Phase E styling/redesign is deferred.

Gateway's execution module shrank from 215 to 151 lines and its Groq adapter from 211 to 170. Input/output/policy validation and Groq payload parsing have explicit boundaries; existing approved models/provider protocol, retries, redaction and contract 0.1 remain unchanged. There is no new routing/fallback mechanism. Phase C actual Groq configuration/execution is separate; the earlier package-release gates remain open.

Model now has a working standard-library metadata inspector plus explicit preparation/config/pipeline/evaluation/artifact/serving ownership. It rejects raw text/messages, patient identifiers, credentials, missing provenance and execution-authorized input. The real nine-row Core A2 metadata handoff returned zero training clearance. No training dependencies, source bodies, evaluation framework, model or serving endpoint were added.

Confirmed unused imports and a redundant Gateway constant were removed. Source generation and raw datasets remain ignored; historical scripts, migrations, receipts, locked dependencies and integrity-bound knowledge implementations were retained. Protected historical modules were not cosmetically reformatted. No claim that every legacy large module has been rewritten follows from this incremental cleanup.

## Launch and verification

From Core: `.venv\Scripts\python.exe scripts/run_demo.py --frontend`. This launches the same offline synthetic API and Vite UI, with no installation, Docker startup or live-provider request. Use `--feature family` only after the existing isolated PostgreSQL preparation; all earlier direct launch commands remain valid. `--check` imports the offline app without starting services. Gateway and Model README files document their local checks and Core's canonical roadmap. Environment templates keep credentials absent and frontend configuration limited to the loopback origin.

- **207 distinct focused Core checks passed** across changed acquisition, chat/intake/Gateway consumers, auth/safety, retained-source gates and the extracted draft node. Repeated subset runs after fixes are not added to the count.
- **90 frontend checks**, TypeScript/production build and ESLint passed; all frontend clients share the changed transport boundary.
- **89 existing Gateway offline checks** passed (83 execution/provider cases plus six smoke-script mocks). Windows temp-directory setup errors were resolved using a fresh Core-local test directory; no live smoke was executed.
- **Three Model standard-library checks** passed, plus the actual metadata handoff, changed-code compilation/imports and Ruff/format/whitespace checks.
- **Integrated loopback Edge demonstration passed**: sign in with a distinct fictional doctor session, synthetic source-attributed answer/citation display, missing-evidence abstention, deterministic emergency guidance and empty local/session storage. Screenshot/helper are ignored: `local-data/phase-b-chat-demo.png`, `local-data/phase_b_browser.py`. Verification services were stopped.
- Dataset source/index/code/span checks and **81 historical baseline pins**, plus the separately recorded A4 quality-index hash, remained intact. No historical vector rebuild or new embeddings.

Docker Desktop's engine was stopped/unavailable, so actual PostgreSQL/RLS integration was **not rerun**. There were no SQL/schema/RLS changes; current API authorization and safety paths were exercised with the existing offline fixture. This limitation is explicit, not a new SQL verification claim. A broader full database journey, clinical accuracy, load tests and optimization remain deferred; constitutional release gates are not waived.

Stop after Phase A2/B for owner review. [Dataset results and source-access limits](knowledge/PHASE_A2_RESULTS.md) - [Updated roadmap](ROADMAP.md). INR 0; no actual Groq integration, real-patient use, live clinical action, training, commit or push.
