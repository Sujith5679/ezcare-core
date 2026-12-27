# EzCare Core

The [final application handoff](docs/FINAL_APPLICATION.md) covers local startup,
provider configuration, practice scheduling, data staging and verification.
The [pre-training results](docs/PRETRAINING_ENGINEERING.md) record the active
educational archive, India map directory, local MedGemma check, OCR comparison
and training review material.

The normal local site now offers guest tools, patient accounts and doctor
accounts. See the [integrated application guide](docs/INTEGRATED_APPLICATION.md)
for Docker preparation, separate Uvicorn and Vite commands, the second sample
pair, source scopes and verification.

The patient and clinical workspaces use a shared responsive layout with separate
pages for Chat, records, appointments, discovery and case workflows. Windows
startup, the isolated walkthrough, knowledge and directory preparation, and
verification are documented in the [workspace guide](docs/WORKSPACE_REDESIGN.md).

## Run EzCare locally

Start Docker Desktop in Linux container mode. Run the additive database and
Supabase Auth setup from Core once, and rerun it after upgrades.

```powershell
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment clean
```

Start the FastAPI backend from Core in one PowerShell terminal.

```powershell
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

Start the frontend from Core in a second terminal.

```powershell
Set-Location frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173**. To launch both application services together,
run `& '.\.venv\Scripts\python.exe' scripts/run_application.py --frontend`
from Core after database setup. Patients and doctors register with an email
address and password. Email confirmation and email recovery are disabled for
local use. Doctors and administrators still need an authenticator and approved
role. Change an existing password under **Account security**. Clinical services
and real patient records are disabled.
[Setup, existing passwordless accounts and role approval](docs/CLEAN_APPLICATION_SETUP.md).

The activated local education index supports cited questions such as “What is
drug absorption?” in the same Chat. Index preparation is an owner operation
that runs independently of application startup. Clinical workflows use the
isolated sample-data profile with the same frontend, backend and login page.
[Knowledge preparation and verification](docs/PRODUCT_INTEGRATION.md).

### Doctor review and demo accounts

The clean application uses administrator-assisted registry and identity review
before a doctor role can be granted. The demo uses real local password and TOTP
sign-in with fictional clinical data in separate test volumes.
[Doctor verification and the demo walkthrough](docs/CLEAN_APPLICATION_SETUP.md#doctor-and-administrator-approval).

## Phase F — evaluation and remediation

Phase F adds explicit optional autosave, fixes family-consent withdrawal of saved
chat, improves short-page OCR orientation and adjacent-table extraction, and
connects source-scoped historical E5 retrieval alongside permitted pharmacology.
Actual bounded local retrieval and 20B/120B routing measurements are recorded;
20B remains the default. The live permit is sealed. Historical genuine-Auth RAG
timed out and public discovery/acquisition remained blocked; no clinical accuracy
or training-readiness claim. Engineering evaluation and focused remediation are
complete for owner review, including genuine Auth/SQL and restart continuity.
[Setup, results and remaining limits](docs/PHASE_F.md).

The existing setup/launch commands below remain valid and default to offline mode.
No V0.7, real clinical execution, commit or push. Earlier phase entries are history.

## Phase E — integrated local synthetic application

The existing app now connects genuine local OTP/TOTP, responsive patient/doctor/
caregiver/admin workspaces, consented PostgreSQL chat and medical facts, report
review, exact doctor handoff/review/demo delivery, appointments and monitoring.
Actual care, role and restart journeys passed. Appointment browser discovery, booking,
rescheduling and cancellation. [Setup, demonstrations and limitations](docs/PHASE_E.md).

From Core, with existing packages, Docker Desktop and cached images ready:

```powershell
.venv\Scripts\python.exe scripts/prepare_phase_e.py
.venv\Scripts\python.exe scripts/prepare_conversations.py
.venv\Scripts\python.exe scripts/run_application.py --environment development --frontend
```

Open **http://127.0.0.1:5173**. Use the isolated test environment for `.test`
email registration. Doctor/admin roles require TOTP and owner provisioning.
Default inference is offline. The approved eight-response live demonstration is
complete and its receipt sealed; no expired permit is renewed. All prescriptions,
bookings and notifications are simulated. Real-patient use and clinical execution
remain disabled. No Phase F, training, commit or push. Earlier entries are history.

## Phase D - permitted real references in the existing chatbot

The private application now supports versioned CC BY textbook retrieval without sending it to a model, separately authorized source-grounded Groq explanations, real RxNorm name candidates and improved OCR/intake/report/doctor-reference workflows. Deterministic emergency, consent/profile/MFA, source freshness and simulated clinical-action gates remain. [Run instructions, bounded execution results and known limits](docs/PHASE_D.md).

The completed demonstration used 17 bounded Groq responses. Live discovery returned no listings and retained diagnostic/manual fallback. The original offline launch remains available; the old Phase C permit and the expired Phase D time window do not authorize renewed execution. No real-patient clinical use, Phase E or model training.

## Phase C - configurable live Groq, offline retained

The same private synthetic chatbot now supports an explicitly permitted live Gateway runtime for routing, nonclinical conversation, adaptive extraction, source-validated explanations and fictional doctor drafts. Default launch stays offline. [Setup, exact live-execution bounds, source-sharing gates and current verification](docs/PHASE_C.md). The authorized live/browser demonstration completed with 24 bounded 20B requests; the permit is consumed. Final report/draft handoff passed. No mocked result is presented as live. A legacy OCR ready-window timeout remains open. No real corpus activation, embeddings, training, clinical use, commit or push.


## Prior milestone: Phase A2 and Phase B

Dataset diversification now uses isolated collection-aware acquisition/staging, with [actual acquisition results and remaining source blocks](docs/knowledge/PHASE_A2_RESULTS.md). Core chat contracts, deterministic policy, graph construction and bounded API JSON parsing are separated; feature answer components share the loopback transport. Gateway contract 0.1 and all historical knowledge artifacts remain intact. [All three folder structures and verification](docs/PHASE_B.md) - [Roadmap](docs/ROADMAP.md).

Launch the existing offline synthetic chatbot and frontend from Core:

```powershell
.venv\Scripts\python.exe scripts/run_demo.py --frontend
```

Open `http://127.0.0.1:5173`, choose Private staff sandbox and use the ephemeral launcher token. No provider credentials are needed. The launcher never installs packages or starts Docker. For prepared PostgreSQL family workflows, retain `scripts/prepare_family.py`, then use `scripts/run_demo.py --feature family --frontend`; all older launch commands remain compatible. `--check` verifies imports without starting services. Phase C Groq integration, training and clinical delivery remain disabled.


## Phase A - medical knowledge expansion

The accepted V0.1-V0.6 synthetic app is preserved. Phase A adds owner-operated publisher OER acquisition and a separate rights-filtered lexical staging index, with no training, embeddings or application activation. [Results, rights decisions and offline commands](docs/knowledge/PHASE_A_RESULTS.md) - [Pre-training roadmap](docs/ROADMAP.md). From Core, run `.\.venv\Scripts\ezcare-knowledge.exe acquisition phase-a verify` or `acquisition phase-a query --query "pharmacology"` after staging. These commands inspect local evidence and generate no clinical answer.

## Fictional family profiles and caregivers — V0.6.3

The same application now supports explicit isolated family-profile selection, scoped and revocable caregiver access, simulated guardian verification, caregiver-reported check-ins and optional fictional in-app emergency-contact receipts. Private drafts and doctor assessments remain restricted. [Launch and synthetic demonstration](docs/V0_6_3.md): run `scripts/prepare_family.py`, then `python -m ezcare_core.private_chat_demo --family` in Core's environment. Choose **V0.6 family identities** at sign-in and use distinct tabs. Guidance never waits for notifications. INR 0; no real clinical use, external notifications, live providers or V0.7.

## Reported recovery and simulated escalation — V0.6.2

Patient Chat/Overview now show timestamped reported progress and check-in history, with clinical recovery unknown. The assigned doctor sees private, source-bound synthetic review alerts for reported worsening, potential side effects, repeated missed reports and unresolved concerns. Exact-revision acknowledgement/review/resolution and handoffs reuse the existing case and follow-up controls. No treatment is changed automatically, and missing reports never imply recovery or safety.

[Launch and run the fictional journey](docs/V0_6_2.md): run `.venv\Scripts\python.exe scripts/prepare_recovery.py`, then `.venv\Scripts\python.exe -m ezcare_core.private_chat_demo --monitoring` and the existing frontend. All alerts are simulated in-app; actual clinical execution, external notifications and live providers remain disabled. INR 0. Earlier notes below describe historical milestone gates.

## Synthetic follow-ups and check-ins — V0.6.1

The existing doctor dashboard, patient Chat and Overview now support doctor-defined fictional follow-up plans, explicit patient/notification consent, PostgreSQL jobs and simulated in-app reminders. Patients submit or decline unverified synthetic check-ins; missed responses never imply recovery. Worker leases, bounded retries and exact-source/session checks preserve safe recovery and pause on authorization loss.

[Launch and complete the synthetic follow-up journey](docs/V0_6_1.md). Run `.venv\Scripts\python.exe scripts/prepare_monitoring.py`, then `.venv\Scripts\python.exe -m ezcare_core.private_chat_demo --monitoring`, and the existing frontend. Use distinct signed-in V0.4 identities in separate tabs. All outputs are labelled simulations; no real treatment schedule, SMS, email, push, live provider or clinical execution is enabled. INR 0. Earlier milestone notes below describe their historical gates.

## Synthetic appointment management — V0.5.2

The existing Chat and patient Overview now support consented fictional appointment proposals, exact-detail confirmation, booking, atomic rescheduling, cancellation and unknown-outcome receipt reconciliation. All outputs say **SIMULATED — NOT A REAL APPOINTMENT.** Real discovery listings get source-backed manual links/contact only. No external booking/contact, payment, reminder, live LLM or clinical action is enabled.

[Launch and complete the appointment journey](docs/V0_5_2.md). From Core run `.venv\Scripts\python.exe scripts/prepare_appointments.py`, then `.venv\Scripts\python.exe -m ezcare_core.private_chat_demo --appointments`; start the existing frontend with `npm.cmd run dev -- --host 127.0.0.1`. On sign-in select **V0.5 synthetic appointment patient** and use the launcher's patient token. This uses the existing isolated PostgreSQL container and preserves its volume. INR 0; V0.5 synthetic foundation ready for owner review. No further live discovery attempt, V0.6, commit or push. Earlier milestone notes below describe their historical gates.

## Read-only healthcare discovery — V0.5.1

The existing chatbot now finds and ranks hospital, clinic and doctor/practice listings using explicit public location, radius, specialty, language, budget and accessibility preferences. It explains matches and unknowns, displays source/timestamp/attribution cards, and records an explicit preferred selection with a non-executing appointment handoff. Discovery is separate from clinical memory and case assignment.

[Launch, source policies and limits](docs/V0_5_1.md). Run the existing `private_chat_demo` and frontend without Docker for the offline synthetic demonstration. Real read-only Overpass/DGHS execution needs a separate short-lived, exact-query permit; checking the live-search box alone does not enable it. Real fees, credentials, ratings and availability are never invented. No booking, automated contact, payment, scheduling, clinical execution or live LLM provider is enabled. INR 0.

## Authorized simulated prescription and patient delivery — V0.4.3

Assigned fictional doctors can prepare and explicitly release an exact approved demo artifact. Patients view and acknowledge it in Chat or Overview. Every output says **SIMULATED — NOT VALID FOR MEDICAL USE.** Medication/care entries are fixed imaginary placeholders without real medicines, doses or regimens. Private drafts/evidence/approval proofs remain hidden from patients.

[Launch and complete the full synthetic journey](docs/V0_4_3.md). Use the existing `scripts/prepare_care.py`, `private_chat_demo --care` and frontend commands below. The helper adds the isolated delivery ledger without resetting previous data. Current MFA, assignment, consent, exact approval, source freshness and emergency checks govern every delivery. On-screen output only; printable export, actual prescription issuance, clinical execution and live providers remain disabled. INR 0. V0.5 and monitoring schedules are not started.

## Fictional doctor review and consultation — V0.4.2

The assigned-case dashboard supports simulated approval, immutable modifications, rejection, clarification requests and private two-way fictional consultation. Decisions bind the exact content, assignment and context versions. Clinical drafts and approval proofs remain assigned-doctor-only. V0.4.3 adds a separate patient-safe fictional artifact; actual clinical release and prescriptions remain disabled.

[Launch and complete the patient/doctor workflow](docs/V0_4_2.md). Use the existing `scripts/prepare_care.py`, `private_chat_demo --care` and frontend commands below; the helper installs the additive isolated review schema without resetting earlier data. All messages/proposals use non-actionable fictional fixtures, with no live provider or cost.

## Fictional doctor onboarding and case assignment — V0.4.1

With Docker Desktop running, start the distinct patient/doctor/admin journey from Core:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_care.py
.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo --care
```

Run `npm.cmd run dev` in `frontend`. At the loopback sign-in page, open **Private staff sandbox**, check the **V0.4 fictional identities** option and paste the role's launcher token. Use separate tabs for the patient, two doctors and admin. [Complete onboarding, matching and assignment walkthrough](docs/V0_4_1.md), then continue with [V0.4.2 review](docs/V0_4_2.md). Source sessions must remain active; verification and decisions are fictional. Prescriptions and clinical execution remain disabled.

## Clinician-only synthetic clinical drafts — V0.3.4

The unified chatbot generates versioned fictional drafts from adaptive intake, explicitly authorized profile memory, confirmed report transcriptions, deterministic triage and source-bound fictional evidence. Bodies remain outside ordinary chat history behind doctor/MFA and source-revision checks. Generated drafts move to an exact-version **awaiting review** handoff. V0.4.2 adds separate case-scoped simulated review; clinical release remains disabled.

[Launch the fictional source-draft journey and review its contracts/limitations](docs/V0_3_4.md). Uses the existing `private_chat_demo --memory`, local OCR and offline Gateway providers, with no new downloads or cost. Earlier milestone documents describe their historical exit scope; current V0.4.2 behavior is documented above.

## Private synthetic triage, hybrid intake and OCR — V0.3.3

The existing private chatbot now combines explicitly authorized clinical memory and user-confirmed temporary report transcriptions for structured synthetic urgency assessment. Hybrid intake uses a bounded, validated Gateway path with a mocked provider and deterministic fallback. Local Tesseract adds actual English/Hindi printed OCR, orientation/layout extraction, engine scores and source-preserving correction controls. Emergency guidance runs locally even when the entire backend is unavailable.

[Launch the complete journey, installation/licenses and remaining limitations](docs/V0_3_3.md). No clinical accuracy claim, diagnosis, treatment, patient clinical delivery or live provider is enabled. Stop after V0.3.3; V0.3.4 has not started.

## Private synthetic clinical memory — V0.3.2

With Docker Desktop running and the existing pinned Supabase image cached, run from Core:

```powershell
.\.venv\Scripts\python.exe scripts/prepare_clinical_memory.py
.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo --memory
```

Run `npm.cmd run dev` from `frontend` in another terminal. Open `http://127.0.0.1:5173/sign-in`, use **Private staff sandbox** with the ephemeral launcher token, then **Chat**. The launcher simulates staff/MFA; its stable fictional owner ID lives in ignored `local-data/clinical-memory-demo-actor.txt`, while tokens and active-profile selection remain temporary. Normal startup keeps clinical memory disabled. The helper creates/starts only `ezcare-clinical-memory-v032`, retains its named volume, uses no published ports and never downloads or resets an existing database.

In **Clinical memory**, create **Alpha**, grant explicit synthetic storage/retrieval consent, and add an `allergies` fact with made-up wording and a `synthetic:` source reference. Create **Beta** to see a separate empty profile; switch back to Alpha. Confirm temporary intake processing, choose **Start intake and confirm displayed history**, and describe `I have mild pain in my left knee since yesterday for two days, getting worse.` Complete the adaptive follow-ups; the confirmed allergy is reused. **Correct record allergies** appends a revision; **Revision history allergies** retains the original. **Persist selected intake facts** saves only selected, newly supplied facts; unchanged imported history is not duplicated. Memory mutations clear derived chat so a new intake uses current context.

**Revoke memory consent** clears derived views and prevents subsequent retrieval; regrant does not reopen old consent epochs. **Erase profile and all recorded revisions** removes its live records/history, including revoked records. Logout clears session selection, while consented records persist across app/database restarts. Report/document facts can be recorded explicitly with provenance; this milestone does not automatically import uploads or extend their expiry. The contract reserves clinician verification, but the request API cannot issue it. [Storage, limits and deferred deployment work](docs/DATABASE_DESIGN.md#v032-isolated-synthetic-clinical-memory) · [Verification/readiness](STATUS.md).

## Private synthetic intake — V0.3.1

The owner accepted V0.2's private synthetic functional PoC. Adaptive intake now runs in the same chatbot; [current scope and limits](PLAN.md) and [verification](STATUS.md) supersede the historical milestone notes below. Normal startup leaves intake disabled.

With existing local dependencies, run `.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo` from Core and `npm.cmd run dev` from `frontend` in another terminal. Open `http://127.0.0.1:5173/sign-in`, use **Private staff sandbox** with the launcher's ephemeral token, then **Chat**. This launcher simulates staff MFA and uses fictional evidence/mocked providers; it is not real authentication or clinical care.

Confirm synthetic temporary processing and choose **Start synthetic intake**. Try `I have mild pain in my left knee since yesterday for two days, getting worse.` Answer the adaptive questions about other symptoms, history, allergies, current medicines and reported risks; `Unknown` or `Skip` preserves uncertainty. Use **Correct duration** and send `Correct duration: for three days`. **Show intake summary** / **Continue intake** also work as messages. `I cannot breathe` interrupts immediately with existing emergency guidance. **New conversation** clears intake and temporary consent; sign-out/session expiry clears the session.

The deterministic English parser retains literal reported/extracted wording and source turns; uncertain extraction needs review. It creates no AI inferences, diagnosis, treatment or clinical draft. Intake is capped at 24 turns with zero model calls; existing knowledge, medication and report interfaces remain available separately. V0.3.2 clinical memory and automatic record/report import are deferred. No real patient input is permitted.

E4 retrieval evaluation preparation is complete for owner review: independent-adjudication forms for all 808 associations (124 safety associations first), guarded relevance metrics, nine synthetic comparison paths, genuine query-encoding support and exact phased budgets. The inherited 320-question suite and E3.1 experiment are preserved. New real embeddings and medical evaluation remain separately gated; F06 and every clinical/security/release gate remain open. [E4 results and exact approval boundary](docs/knowledge/E4_EVALUATION_RESULTS.md) · [Benchmark](docs/knowledge/MEDICAL_RETRIEVAL_BENCHMARK.md)

Accepted E3.1 offline execution completed in **44.24 minutes**: **595 verified embeddings, isolated candidate activation and 8/8 retrieval smoke outcomes**. Database size is **21.83 MiB**; B2 fingerprints and all review decisions are unchanged. Clinical/application retrieval remains disabled. Its expired execution authority is preserved as historical evidence and grants no E4 permission. [Actual measurements, limitations and review receipts](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md)

E3 preparation adds shared offline eligibility and a selective-index proposal over the accepted 124-document cohort. The recommended C layout has **595 proposed child embeddings**, recorded context dependencies and explicit protected-unit gaps. **No real vectors or medical activation are authorized or performed.** From Core, run `.\.venv\Scripts\ezcare-knowledge.exe selection investigate`, `selection prepare`, `selection validate` or `selection lookup fever --aspect precautions`. [Architecture](docs/knowledge/SELECTIVE_INDEXING_ARCHITECTURE.md) · [Results, exact authorization proposal and commands](docs/knowledge/SELECTIVE_INDEXING_RESULTS.md)

E3 passed **713 backend tests (71 new)**, **26 frontend tests**, 30 actual PostgreSQL fixture scenarios, lint, formatting, TypeScript and build. All 808 owner technical decisions and clinical reviews remain pending. The separate synthetic database exercises retrieval/lifecycle behavior; real medical dense/hybrid lookup reports not authorized. E4, chatbot integration, publisher/provider calls and F06/authentication/release acceptance remain separate gates.

E2 implements an offline structured evidence registry alongside document RAG: **396 source pointers, 808 associations and 20 populated focus views** over the unchanged 100-topic catalogue. All relevance and clinical review remains pending; no medical facts or answers are generated. Start from Core with `.\.venv\Scripts\ezcare-knowledge.exe structured build`, then `structured lookup fever --aspect warning_signs` or `structured queue --limit 12`. The engine revalidates current source authority and full required context before returning candidates. [Workflow/runbook](docs/knowledge/STRUCTURED_MEDICAL_KNOWLEDGE.md) · [Measured results](docs/knowledge/STRUCTURED_KNOWLEDGE_RESULTS.md)

E2 passed **642 backend and 26 frontend tests**, lint, formatting, TypeScript and build. The B2 pilot is unchanged. Publisher access, embeddings, clinical approval, patient-education rights, chatbot integration, E3 and all F06/security/release gates remain outside this implementation acceptance.

E1.2 recovered **124 documents and 396 source-span candidates across 20 focused topics** from the existing corpus: 65 professional references, 59 biomedical reviews and zero patient-education documents. All remain pending clinical/aspect review. Run `acquisition recover-corpus`, `verify-recovery` and `recovery-proposals` through the existing local CLI. Generated source spans and manifests stay under ignored `data/corpus/recovery-e1.2/`; the proposed cohort is not indexed or connected to the chatbot. [Recovery workflow and PowerShell commands](docs/knowledge/CORPUS_RECOVERY.md) · [Measured results](docs/knowledge/EXISTING_CORPUS_RECOVERY_RESULTS.md)

The five acquisition review findings have targeted fixes: exact licence recognition, aggregate artifact storage, durable conservative transfer reservations, process-bounded DNS/socket/reading cancellation, and immutable manifest authorization. Legacy acquisition receipts are offline-only; E1.2 does not retry blocked publishers. [India proposals](docs/knowledge/INDIA_SOURCE_PROPOSALS.md) and [one consolidated NLM permission draft](docs/knowledge/NLM_PERMISSION_REQUEST.md) await owner review. Patient-education rights, F06 and all clinical/security/release gates remain open.

The E1 approved acquisition batch has run locally. Three SA patient-education pages were retained under item-rights hold; no new document is eligible. NZ automated access and Wayne's PDF are blocked by publisher restrictions. Existing rights and release gates remain open. [Actual counts, source evidence and continuation commands](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

To inspect the batch offline from this directory, run `.\.venv\Scripts\ezcare-knowledge.exe acquisition patient-centric-batch`. It reuses the canonical journal and E ledger, makes no uncached publisher requests, and does not index content. Exact authorized URLs and metadata receipts are in `data/registry/patient-{government-batch,wayne-batch,acquisition-receipt}.json`; downloaded medical files stay outside Git. Final checks: 519 backend and 26 frontend tests passed, plus lint, format, TypeScript and build. The active B2 pilot is unchanged.

EzCare is an India-first, self-hostable healthcare research platform. The patient chatbot uses a local supervisor and EzCare Gateway for demo workspace help. V0.2.2-A2 expands the separate public-reference corpus through bounded publisher acquisition. Use synthetic patient data exclusively. The V1.0 reference release keeps clinical execution sandbox-only and real healthcare discovery read-only.

The knowledge CLI runs from the Core repository using its Python 3.13 uv environment. Start with `py -3.13 -m uv run --locked ezcare-knowledge corpus-stats` for the local corpus or `py -3.13 -m uv run --locked ezcare-knowledge fixture` for an offline synthetic exercise. [Ingestion and resume commands](docs/knowledge/INGESTION.md) · [Corpus verification](docs/knowledge/CORPUS_RESULTS.md)

`continue-research` resumes public-reference acquisition from the current data root. It uses bounded publisher requests, retains the queued candidates and writes cumulative validation checkpoints. V0.2.2-A2 remains open toward 50,000 eligible documents. [PowerShell continuation command](docs/knowledge/INGESTION.md#continue-toward-50000)

## Local setup on Windows PowerShell

Use Python 3.13 with the Windows Python launcher and Node.js 24.15+ on the 24 line or Node.js 26+. npm is included with Node.js. Keep the Gateway checkout beside Core as `ezcare gateway`. Core's lock installs the sibling as an editable package, and the first install downloads registry dependencies from PyPI and npm. [Gateway repository](https://github.com/Sujith5679/ezcare-gateway)

From the Core repository root, set up and start the backend in one terminal. Copy the example on first setup and keep your local `.env` on subsequent runs.

```powershell
py -3.13 -m pip install --user uv==0.13.13
Copy-Item .env.example .env
py -3.13 -m uv sync --locked --no-managed-python
py -3.13 -m uv run --locked --offline python -m ezcare_core
```

In a second terminal at the Core root, start the frontend.

```powershell
Set-Location frontend
Copy-Item .env.example .env
npm.cmd ci
npm.cmd run dev
```

Open <http://127.0.0.1:5173>. The footer checks the public backend health endpoint. In this startup mode, sign-in is unavailable by default. The backend's OpenAPI UI is available at <http://127.0.0.1:8000/docs>.

### Exercise patient sign-in without Supabase or Docker

Stop the regular API with Ctrl+C and start the isolated Auth and RPC fixture from the Core root. Keep the frontend running.

```powershell
py -3.13 -m uv run --locked --offline python tests/supabase_fixture.py
```

Open the frontend, choose **Get started**, enter `patient@example.test`, then use the fixture code `246810`. Try setting up a made-up profile, giving and withdrawing consent, signing out, and signing in again. `second-patient@example.test` lets you check a separate patient workspace. The fixture uses ephemeral signing keys and in-memory records that reset when it stops. It delivers no mail. This command binds only IPv4 loopback on port 8000 and exercises the same FastAPI routes and JWT verifier through an in-process upstream transport. Doctor and admin shells are exercised in automated tests. Reloading the browser or letting the access token expire requires signing in again.

### Try the patient chatbot

Sign in through the same fixture and choose **Chat** in the patient menu. Try “How do I manage consent?” followed by “How do I do that?” Use **New conversation** to clear the chat. The API keeps up to eight completed turns for the current Auth session in process memory. Signing out, expiry, or restarting the fixture clears that state. The offline classifier needs no provider key. Clinical and discovery routes display a capability-unavailable message. Use made-up text only. Preliminary screening recognizes a small set of English emergency phrases and cannot rule out emergencies. [Chat API, graph and limitations](docs/IMPLEMENTATION.md#v021-unified-chatbot-and-supervisor)

## Medical source datasets

From `ezcare core`, install the locked dependencies and run the offline exercise. It creates a separate synthetic evaluation dataset and requires no application server.

```powershell
py -3.13 -m uv sync --locked
py -3.13 -m uv run --locked --offline ezcare-knowledge fixture
py -3.13 -m uv run --locked --offline ezcare-knowledge list-datasets
```

For the approved MedlinePlus Health Topics release, use `download`, `process` and `validate` with the `medlineplus_health_topics` source ID. Only `download` and `check-updates` need publisher access. Outputs stay local and pending clinical review. [Full command reference](docs/knowledge/INGESTION.md) · [Data navigation](data/README.md)

For the full local corpus, run the following from `ezcare core` after the locked setup. Generate the catalogue once before using it for repeated searches.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe document-inventory
.\.venv\Scripts\ezcare-knowledge.exe list-documents --source ncbi_bookshelf --title Nursing --limit 6
.\.venv\Scripts\ezcare-knowledge.exe list-documents --source niddk --domain nutrition
.\.venv\Scripts\ezcare-knowledge.exe quality-audit
.\.venv\Scripts\ezcare-knowledge.exe validate-corpus
```

A3 adds item-pinned nursing textbooks, NIH patient education, scoped WHO guidance, Indian maternal-health guidance and separate Orphadata terminology. General research acquisition is paused. All candidates stay local and pending clinical review. [Acquisition, inspection and export](docs/knowledge/INGESTION.md#v022-a3-diversification-commands) · [Measured results](docs/knowledge/SOURCE_DIVERSIFICATION.md)

A4 is an offline quality step. From Core, run `.\.venv\Scripts\ezcare-knowledge.exe resume-cleaning --batch-size 64 --workers 8` to process pending local records, then `.\.venv\Scripts\ezcare-knowledge.exe validate-cleaned-corpus`. The quality index records source checks, document and section holds, and derived deltas. [Exact commands](docs/knowledge/INGESTION.md#v022-a4-quality-and-cleaning) · [Measured quality results](docs/knowledge/CORPUS_QUALITY_RESULTS.md)

B1 evaluates retrieval in an offline CLI. Run the setup commands from `ezcare core`, which contains Core's `pyproject.toml`. The lexical benchmark uses Core's existing environment. Transformer and ONNX experiments use the separate locked CPU runtime and authorized pinned weights. [B1 startup and resume](docs/knowledge/INGESTION.md#v022-b1-local-retrieval-benchmark) · [Benchmark results](docs/knowledge/BENCHMARK_RESULTS.md) · [Model decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)

B1.1 completed the offline three-model comparison on 200 documents and the exact corpus chunk count. It includes the frozen holdout, a separate source-first test, targeted ranking and reranking experiments, and a source-linked failure review. Full-corpus indexing remains gated. [PowerShell commands](docs/knowledge/EXTENDED_RETRIEVAL_BENCHMARK.md#powershell-reproduction) · [Measured results](docs/knowledge/HYBRID_BENCHMARK_RESULTS.md)

B2 adds the isolated PostgreSQL knowledge pilot for the authorized 200-document cohort. Use the owner-operated CLI for offline inspection and search. [Pilot commands and results](docs/knowledge/KNOWLEDGE_PILOT_RESULTS.md)

C adds offline dense and lexical fusion, terminology and collection filters, optional MiniLM reranking, and budgeted parent context to that same pilot. The CLI returns source-linked passages and diagnostics. [C commands and measurements](docs/knowledge/HYBRID_RETRIEVAL_RESULTS.md)

D uses a bounded LangGraph to plan, retry and assess evidence retrieval against the same local pilot. Use `pilot adaptive`, `pilot corrective` or `pilot explain-graph` to inspect source-linked evidence, gaps and execution limits. [D runbook and evaluation](docs/knowledge/AGENTIC_RAG_EVALUATION.md)

E adds a separate offline candidate workflow. Use `acquisition patient-education-audit` for the A4 rights breakdown, `acquisition exercise --mode retained` for exact local replay and `acquisition exercise --mode fixture` for synthetic review and rollback. [E runbook and results](docs/knowledge/KNOWLEDGE_ACQUISITION_RESULTS.md)

E1 adds `acquisition patient-centric-audit` for the existing 4,280 patient-education records and 100-topic coverage matrix. Use `acquisition patient-centric-plan` for the owner rights and acquisition queue. [E1 results](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

| Setting | File | Default and use |
| --- | --- | --- |
| `EZCARE_PORT` | `.env` | `8000`. The API binds to `127.0.0.1`. |
| `EZCARE_LOG_LEVEL` | `.env` | `INFO`. Also accepts `WARNING` or `ERROR`. |
| `EZCARE_CORS_ORIGINS` | `.env` | JSON array of exact loopback origins. The defaults are `http://127.0.0.1:5173` and `http://localhost:5173`. Use origins without a trailing slash. |
| `EZCARE_SUPABASE_URL`, `EZCARE_SUPABASE_PUBLISHABLE_KEY` | `.env` | Both unset for ordinary Stage 2B.3 startup. These settings configure the adapter for an owner-controlled, approved local integration environment. It requires a canonical `http://127.0.0.1:<port>` and a project publishable key. |
| `VITE_API_BASE_URL` | `frontend/.env` | `http://127.0.0.1:8000`. Change this when you change the backend port. Restart Vite or rebuild after editing a Vite setting. Browser settings are public. |

## Local Gateway exercise

From the Core root after `uv sync --locked`, run the fixed nonclinical shape exercise with the mocked provider.

```powershell
py -3.13 -m uv run --locked --offline python scripts/smoke_core_gateway.py
```

The mock runs through Gateway Contract `0.1`, local JSON Schema validation and both mandatory Core guardrails. It needs no provider credential. The FastAPI app has no AI route. The exercise accepts the configured `openai/gpt-oss-20b` model ID, with a 10,000 ms deadline, an approximate 8,192-input-token budget and a 512-output-token cap by default. Set `EZCARE_AI_MODEL_ID`, `EZCARE_AI_TIMEOUT_MS`, `EZCARE_AI_MAX_INPUT_TOKENS` and `EZCARE_AI_MAX_OUTPUT_TOKENS` in the process environment. Budget overrides may lower these ceilings. Retries and provider fallback are disabled. These guardrails cover one synthetic task and have no clinical validation. [Contract and exact wheel procedure](docs/IMPLEMENTATION.md#stage-3-gateway-integration)

The optional live path requires separate owner approval of model, JSON Object Mode, budgets, service terms, credentials, quota and no-spend conditions. After approval, provide `GROQ_API_KEY` through a protected server-side process environment and invoke the same script with `--live`. It performs one bounded attempt with the fixed fixture. Keep the key out of source files, command arguments and browser settings. Current verification used the offline path. [Status](STATUS.md#stage-3-gateway-integration)

## Verification commands

Run from the Core repository root after installing dependencies.

```powershell
py -3.13 -m uv run --locked --offline pytest
py -3.13 -m uv run --locked --offline ruff check src tests
py -3.13 -m uv run --locked --offline ruff format --check src tests
Set-Location frontend
npm.cmd test
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
```

Use `npm.cmd run preview` from `frontend` to serve the production build locally on port 5173 after stopping the Vite development server.

## Local database on Windows PowerShell

The following runbook records the existing infrastructure workflow. Use the isolated fixture above for Stage 2B.3. F06 remains open and the official Compose evaluation and full-stack security gates are deferred to Core hardening before release. [Current status](STATUS.md#stage-2b3-authentication-and-application-shell)

Use only synthetic data. Start Docker Desktop with the WSL 2 Linux engine if eligible for free Desktop use. The verified Windows x64 stack is recorded in the implementation report and the Supabase image lock. The first CLI download and container start require access to GitHub and the public container registry. The stack needs no hosted Supabase account, paid service, external SMTP or LLM credential. [Docker Desktop licensing](https://docs.docker.com/subscription-billing/desktop-license/) · [Resolved infrastructure](docs/IMPLEMENTATION.md#resolved-infrastructure) · [Supabase image lock](supabase/images.lock.json)

From the Core repository root, check the engine and install the official CLI into ignored local data.

```powershell
wsl.exe --list --verbose
if ($env:DOCKER_HOST) { throw 'Unset DOCKER_HOST before starting the local stack.' }
$env:DOCKER_CONTEXT = 'desktop-linux'
$dockerServer = docker.exe version --format '{{.Server.Os}} {{.Server.Version}} {{.Server.Arch}}'
if ($LASTEXITCODE -ne 0 -or $dockerServer -notlike 'linux *') { throw 'Start Docker Desktop in Linux container mode.' }
$dockerServer
docker.exe compose version

$CliDir = Join-Path (Get-Location) 'local-data/supabase-cli-3.5.0'
New-Item -ItemType Directory -Force -Path $CliDir | Out-Null
$Zip = Join-Path $CliDir 'supabase_3.5.0_windows_amd64.zip'
Invoke-WebRequest -UseBasicParsing 'https://github.com/supabase/cli/releases/download/v3.5.0/supabase_3.5.0_windows_amd64.zip' -OutFile $Zip
$Expected = 'a02d6d50ebf7462fe6bf5b2e9c602e573ac4a3d98f7c86a2eb4177544b23f284'
if ((Get-FileHash -Algorithm SHA256 $Zip).Hash -ne $Expected) { throw 'Supabase CLI checksum mismatch.' }
Expand-Archive -LiteralPath $Zip -DestinationPath $CliDir -Force
$Cli = Join-Path $CliDir 'supabase.exe'
$env:SUPABASE_TELEMETRY_DISABLED = '1'
$env:DO_NOT_TRACK = '1'
if ((& $Cli --version) -ne '3.5.0') { throw 'Unexpected Supabase CLI version.' }
```

**Stage 2B.2-R is on HOLD for database-owner isolation.** The commands below record the pinned lifecycle for closure verification. Use them for operator-accessible environments only after an owner-exclusive bootstrap path is verified. CLI 3.5.0 stable mode initializes PostgreSQL with a stock owner password and uses the same credential over the published database port for setup. The named-login rules install after that traffic. Loopback binding protects against remote listeners and leaves local principals on the same host inside the exposure. [Closure status](STATUS.md#stage-2b2-r-focused-closure)

The migration guide's `[db].password` setting applies to commands that read the local connection configuration. Stable startup and reset of the primary database do not use it for initialization. The official self-hosted Compose configuration can set a fresh database password at initialization and requires an approved local lifecycle and separate service credentials before use here. [Bootstrap options](docs/IMPLEMENTATION.md#database-bootstrap-options)

The Core launcher compiles a Windows Docker argument wrapper, checks the locked images and runs the official CLI. The wrapper rewrites supported `create` mappings to `127.0.0.1`, accepts the CLI's internal `run` without host publication, and rejects unsupported publication commands and options. The launcher verifies both Docker and Windows listeners and stops the named stack if startup or verification fails.

```powershell
py -3.13 scripts/prepare_local_supabase.py prepare
if ($LASTEXITCODE -ne 0) { throw 'Local credential setup failed.' }
py -3.13 scripts/prepare_local_supabase.py start
if ($LASTEXITCODE -ne 0) { throw 'Local stack startup failed.' }
py -3.13 scripts/prepare_local_supabase.py migrate
if ($LASTEXITCODE -ne 0) { throw 'Local migration failed.' }
py -3.13 scripts/verify_local_supabase.py
if ($LASTEXITCODE -ne 0) { throw 'Local stack verification failed.' }
```

The development stack uses `127.0.0.1:55321` for Auth and PostgREST, `127.0.0.1:55322` for PostgreSQL and `127.0.0.1:55324` for Mailpit. Keep `supabase/.env` and `supabase/signing_keys.json` in owner-controlled storage. The Stage 1 app requires its existing environment settings only. Studio, analytics, Storage, Realtime, Edge Functions and the pooler are disabled.

Create a separate disposable stack for migration replay and the Stage 2B.2 integration suite. It uses test ports `56321`, `56322` and `56324`, its own keys and a distinct database volume. The verification script checks the disposable marker, actual stack identity, expected ports and credentials before resetting. The integration runner installs the synthetic fixture functions in that disposable database. The marked project's stop command removes its exact labeled database volume. Run one verification stack at a time on these ports.

```powershell
$TestId = py -3.13 scripts/prepare_local_supabase.py prepare-test
if ($LASTEXITCODE -ne 0) { throw 'Disposable project setup failed.' }
try {
    py -3.13 scripts/prepare_local_supabase.py start $TestId
    if ($LASTEXITCODE -ne 0) { throw 'Disposable startup failed.' }
    py -3.13 scripts/verify_local_supabase.py $TestId
    if ($LASTEXITCODE -ne 0) { throw 'Clean migration verification failed.' }
    py -3.13 scripts/verify_local_supabase.py $TestId --reset
    if ($LASTEXITCODE -ne 0) { throw 'Disposable migration replay failed.' }
    py -3.13 scripts/verify_database_operations.py $TestId --amended-audit-policy
    if ($LASTEXITCODE -ne 0) { throw 'Database authorization verification failed.' }
} finally {
    py -3.13 scripts/prepare_local_supabase.py stop $TestId
}
```

The amended check applies only to generated identities in two approved Auth sinks on an owner-controlled disposable stack. The original assertion still runs and reports its failure separately. Keep Docker logs and Auth audit rows accessible only to the owner and trusted infrastructure administrators. Disable exports and backups for these fixtures and verify container, volume, network and copied credential-directory removal after the run. The amended content check alone cannot certify these controls. [Audit policy](docs/THREAT_MODEL.md#audit-credentials-and-sandbox)

Stop the development stack from the Core root. Normal shutdown preserves its local database volume.

```powershell
py -3.13 scripts/prepare_local_supabase.py stop
```

### Named local database operator

After the owner-exclusive lifecycle passes closure verification, the database owner creates one dedicated login per operator. The launcher installs PostgreSQL rules that require SCRAM-SHA-256 for TCP connections under the `ezcare_operator_` prefix and reject local-socket connections for those names. The database verifies the authenticated session identity before performing operator work. Docker administrators, database superusers and migration owners are trusted infrastructure. Operators use a host PostgreSQL client (`psql.exe` on `PATH`) over the verified loopback port and need no Docker access. Set passwords interactively and keep them out of application settings.

```powershell
docker.exe --context desktop-linux exec -it supabase_db_ezcare-core-local psql -X -U supabase_admin -d postgres
```

```sql
create role ezcare_operator_owner login noinherit nocreatedb nocreaterole nobypassrls;
grant ezcare_operator to ezcare_operator_owner with inherit true, set false;
set password_encryption = 'scram-sha-256';
\password ezcare_operator_owner
\q
```

The ordinary operator can suspend a selected privileged synthetic account and start the recovery hold. The host client prompts for the password.

```powershell
$AuthUserId = Read-Host 'Synthetic Auth user UUID'
py -3.13 scripts/operate_local_database.py start-recovery $AuthUserId --login ezcare_operator_owner
```

### Owner-only signed provisioning

Create a separate owner-only PostgreSQL login. Keep its password in the owner's protected credential store. Never grant this login or its role to a named operator. Use a trusted owner OS session with an owner-controlled checkout and PostgreSQL client. The password is passed only to a short-lived local client process. Trust also extends to the Docker administrator, database superuser, migration owner and Auth signing-key administrator.

```sql
create role ezcare_verifier_owner login noinherit nocreatedb nocreaterole nobypassrls;
grant ezcare_proof_executor to ezcare_verifier_owner with inherit true, set false;
set password_encryption = 'scram-sha-256';
\password ezcare_verifier_owner
```

The selected synthetic identity signs in with email OTP and verifies one TOTP factor before the owner grants the role. Present a current access token from that session and independently authenticate the named operator at the hidden prompts. The verifier uses the installed Core Node.js runtime for ES256 verification against the project key pinned in the owner-controlled configuration. Run one of the following for the selected target.

```powershell
py -3.13 scripts/operate_local_database.py bootstrap-admin $AuthUserId --login ezcare_operator_owner --verifier-login ezcare_verifier_owner
py -3.13 scripts/operate_local_database.py provision-doctor $AuthUserId --login ezcare_operator_owner --verifier-login ezcare_verifier_owner
```

After successful provisioning, sign in again with OTP and step up with the retained factor in the operator workflow. A replay cannot assign the role again. V0.1 supports suspension and recovery hold. Replacement enrollment and completion stay disabled. Losing the factor can permanently lock out the affected synthetic identity, including the sole administrator. The owner may reconstruct the disposable sandbox with new identities. The Stage 2B.3 browser has no privileged step-up or administration workflow. [Closure status](STATUS.md#stage-2b2-r-focused-closure)

## Project documents

- Product, architecture and safety requirements. [PRD](docs/PRD.md) · [SDD](docs/SDD.md) · [Roadmap](docs/ROADMAP.md) · [Constitution](docs/CONSTITUTION.md)
- Stage scope, decisions and verification. [Plan](PLAN.md) · [Status](STATUS.md) · [Implementation](docs/IMPLEMENTATION.md)
- Data and authorization architecture. [Database design](docs/DATABASE_DESIGN.md) · [Threat model](docs/THREAT_MODEL.md)
