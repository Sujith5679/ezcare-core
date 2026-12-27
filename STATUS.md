# Core status

## Pre-training engineering from `66f3ea0`

Activated 2,033 audited vectors. The combined acquired archive serves 2,550
vectors across 2,235 documents. Two guest chatbot answers contained five
citations from the new tranche. The JATS paragraph repair staged 2,395 additional
vectors across 685 documents. Three Open RN PDFs staged 191 pages with exact
source references, and two publisher exports staged 107 chapters. The local
India map directory contains 81,293 sourced healthcare features. MedGemma 2 ran
on CPU and produced a verified guest answer through Gateway. Model split 2,224
review-only candidates. Tesseract and experimental PaddleOCR recovered all 12
numeric fields in the synthetic table set. Training clearance is zero, and doctor
credential review remains manual.

[Measured results, runtime checks and remaining gates](docs/PRETRAINING_ENGINEERING.md)

## Final application and pre-training preparation

Started from `7a3286f`. The clean PostgreSQL workflow has operator-reviewed
doctor credentials, doctor-published availability, and local practice booking,
atomic rescheduling and cancellation. The isolated case conversation now has
durable read cursors, authorized sample report references and in-app unread
notifications. Test and ordinary accounts still use separate storage.

The ordinary Gateway path supports offline, free-only configured Groq and
local Ollama. GPT-OSS 20B returned a validated reply with two source pointers.
Other calls preserved cited extract fallback. The owner-approved local cohort
staged 2,033 vectors from 1,798 additional publications and left the active
index unchanged. Training clearance remains at zero. [Runbook, evidence and
outstanding acceptance](docs/FINAL_APPLICATION.md)

Edge verified clean patient and pending doctor onboarding, role denial and
two-session sample messaging with a shared transcription and read receipt.
Rollback-only PostgreSQL checks exercised credential review and scheduling
isolation. The final application runs on the clean loopback profile.

## Integrated local application, 2026-12-27

The existing React app now has public, guest, patient and doctor routes.
Guests can keep personal logs on-device, use the assistant and sample OCR,
and explicitly copy selected records to a PostgreSQL patient archive. The test
database has separate consultation-note migrations and a second MFA-enabled
sample account pair. Docker readiness and independent Uvicorn and Vite startup
were restored using the existing images and volumes.

Activated a separate educational index with 517 local BGE-small vectors from
437 permission-eligible documents. Verified current citations, a genuine
Groq paraphrase and cited fallback when response validation blocked generation.
The same directory returns 11 official-source hospital listings across Delhi,
Bengaluru, Chennai and Vellore. Edge verified an idempotent guest import and
a two-browser consultation that retained its transcript after a restart. The
isolated walkthrough recorded a simulated reminder and completed check-in.
See the [launch and verification record](docs/INTEGRATED_APPLICATION.md)
for browser captures, source coverage, permitted execution and remaining work.

## Workspace redesign, 2026-12-27

Added shared desktop and mobile patient and doctor layouts, compact associated
workflow routes, a dedicated chat composer, and official Delhi hospital search.
Activated 189 educational passages across 20 topics from 85 existing documents
with 111 newly encoded and 78 reused vectors. A genuine Groq response failed
the source-word guard and the chatbot returned a cited extract. Four sourced
Delhi listings and focused offline evidence checks passed. Existing datasets,
clinical restrictions and authorization boundaries remain in force.

Uvicorn and Vite started independently and public Edge screenshots were saved.
Docker Desktop's Linux engine failed to restart. Supabase sign-in, populated
dashboard screenshots and end-to-end care workflows remain pending for this
revision. [Launch and verification evidence](docs/WORKSPACE_REDESIGN.md)

## Unified local product integration, 2026-12-26

The normal Uvicorn factory and React navigation now serve both clean accounts
and the isolated sample workflows. Core built and activated 924 persistent
BGE-small passage vectors from 70 permitted pharmacology chapters. Existing
lexical resources and historical indexes are preserved. Edge displayed a
genuine GPT-OSS 20B explanation with two exact citations, reloaded a consented
conversation, interrupted an urgent message, and opened the doctor case queue
after TOTP. The existing fictional assignment was reconfirmed using actual
sample credentials without creating a duplicate. Public discovery fell back
to official links after HTTP 403 and 504. Local Tesseract recovered 12 of 12
expected numeric values in the small fixture comparison. LOINC terminology was
staged separately for review. [Runbook, metrics and limits](docs/PRODUCT_INTEGRATION.md)
· [Dataset inventory](docs/knowledge/DATASET_INVENTORY.md)

Broad evidence coverage, real discovery listings, unrestricted live dialogue,
validated clinical features and production readiness remain open. The live
demonstration cost INR 0. No training, commit or push.

## Doctor credentials and demo walkthrough, 2026-12-26

Applied the additive clean credential-review migration. Manual review uses NMR
and IMR source references and independent identity evidence. Registration and
council matching, duplicate checks, active-status evidence, revision history,
suspension and a 365-day recheck gate are in PostgreSQL. Current verification
and the existing signed owner approval are both required for the clean doctor
role. No permitted public registry API was identified and no actual clinician
was verified during validation.

Created the two requested test-only Supabase password accounts and enrolled the
fictional doctor in real TOTP. Verified both roles, cross-role denials, retained
synthetic intake, confirmed report transcription, draft and consented assignment
through the existing services. The case survived application restart and was
reconfirmed without creating a duplicate. The clean account census was unchanged
by demo setup. An isolated, rolled-back PostgreSQL review check passed matching,
identity-proof rejection, duplicate denial, expiry metadata, suspension and
revisioned audit. The clean API refused the test login, while the test API returned
a fictional medication result. Edge verified both isolated dashboards, doctor
TOTP, patient Chat, the doctor case queue and logout. Build, frontend lint, 98 frontend tests and 87
focused backend tests passed, with two database-gated backend skips. The demo
credentials are disclosed only in the local interactive terminal.
[Walkthrough](docs/CLEAN_APPLICATION_SETUP.md#persistent-demo-accounts)

## Local registration recovery, 2026-12-26

The registration 503 was traced to Docker's unavailable Linux engine. After
Docker recovered, its clean profile and conversation database was still stopped.
Restarted that database on its existing volume and configured it to start with
Docker. Real local API checks passed for registration, persisted profile,
session retrieval, logout, and sign-in with one generated patient account.

## Local password authentication, 2026-12-26

The clean application defaults to Supabase email-and-password registration,
sign-in and authenticated password changes. It uses local automatic confirmation
without treating an email address as verified ownership. Doctor and administrator
access keeps TOTP and explicit owner approval. The email-code flow remains an
optional configuration. Password-based signup cannot take over an existing
passwordless identity. Email recovery and clinical execution remain disabled.

Docker recovered after starting its WSL distribution. Additive preparation
installed the password migration in the existing clean database and retained
its volumes and pre-existing Auth user. Uvicorn and Vite started separately.
Edge verified the public patient registration, doctor registration and sign-in
screens. Frontend tests, lint and the production build passed (98 tests).
Focused backend checks passed 87 tests with two database-gated skips.
Automatic approval review reached its usage limit before the complete
browser run could start. The real authenticated registration, password-change,
logout, role-isolation and persistence demonstration is still pending.
[Startup and browser verification](docs/CLEAN_APPLICATION_SETUP.md)

## Local application transition, 2026-12-25

Implemented on Core `f1c2d8a1a52865457a26d2563d9e97ae9b5eda01`. Database preparation
is an additive command. Uvicorn and Vite launch independently. The clean profile
uses configurable TLS SMTP with no Mailpit fallback. Mailpit setup is limited to
the isolated test profile. Passwordless registration, sign-in and recovery share
Supabase OTP. Doctor and administrator access retains TOTP and signed owner
approval. Public pages and role workspaces use neutral application copy and
explicit unavailable states. Accounts, family profiles and opt-in conversation
history use existing stores. The clean application excludes simulated clinical
routes and keeps patient clinical execution closed.

Headless Edge verified the public pages, responsive layout and disabled-SMTP
state against separately started Uvicorn and `npm run dev`. All 98 frontend tests,
lint and the production build passed. Focused backend checks passed 93 with four
database-gated skips. The Docker engine timed out during isolated Auth provisioning,
and a graceful Docker Desktop restart timed out while stopping its processes.
The authenticated patient and doctor browser journeys and PostgreSQL persistence
need re-verification against a responsive database. Brevo delivery needs a free
project's SMTP login, SMTP key, verified sender email and one received message.
Medical registration verification, clinical workflows, live inference, real
retrieval and OCR remain unavailable in the clean application. [Setup and handoff](docs/CLEAN_APPLICATION_SETUP.md)

## Pre-V0.7 data expansion, 2026-12-24

Core started at `73fe49dd18c585fdde7f4a143280c3bb05ef3c69`. Local
reconciliation verified 55,245 unique Wikipedia articles and 82 links to
exact manual export revisions. PMC continuation 002 closed on a timeout at
1,280 committed pages and 351 publications. The current audited research
total is 28,061, with Wikipedia, chapters, guidance and community material
accounted for separately. The manual inbox contains no owner textbook files.
New PMC and supplementary manifests await grouped approval. No training is
cleared. [Data expansion](docs/knowledge/DATA_EXPANSION.md)

## Pre-V0.7 — implementation in progress, 2026-12-23

Core began at `89435ce8702ca77b4e4a0210ee717f2b589bae97`. Clean and test Auth and
clinical storage use fresh isolated containers, volumes and credentials. The clean
census was zero before and after genuine test-profile patient OTP, consented chat
archive retrieval, doctor OTP/TOTP with owner provisioning, empty queues, staff
archive denial and emergency interruption. The default UI routes to genuine account
registration and preserves the explicit development launch. Edge passed the public
desktop/mobile layout and doctor registration entry checks in UI-only mode.

58 test modules were organized into four suites. The first collection found 1,364
tests. Focused Core verification passed 65 with four database-gated skips, frontend
98 passed, and the manual import fixture passed separately. Historical reports,
source rights and original migrations remain in place.

The first approved acquisition stopped before publication requests. On December 23
the owner launched the data-only continuation. The first OAI response returned
HTTP 200, then a `PermissionError` interrupted transfer before the first page
committed. Both earlier receipts are closed. The runner now handles transient
Windows receipt errors. The owner approved a separate PMC-only continuation on
December 23, and pages are committing to its isolated journal. The run writes
its final counts and stop reason to `dataset-results.json` when it exits.
[Dataset work](docs/knowledge/DATASET_COMPLETION.md).
The discovery attempt stopped on robots rules with
zero listings. Auth-to-RAG browser validation, PaddleOCR comparison and independently
reviewed, balanced training data remain incomplete. The full browser run was
blocked by an unresponsive Docker engine. The bounded Desktop restart also timed
out. UI-only browser evidence and genuine Auth API evidence are recorded separately.
V0.7 training remains gated.

Standalone English Wikipedia staging is implemented. Wikimedia metadata
verification pinned the 2026-12-01 article snapshot and index at
27,417,603,654 bytes. Four offline checks passed for range resume and
verification, assessment checkpoints, selective extraction, manual
deduplication and XML rejection. The owner approved the pinned download.
The dedicated PowerShell run produced a 56,646-title WikiProject Medicine
manifest and began the archive download.
The owner's 50-page XML export was verified and archived for deduplication.
A publisher connection stalled after 7,255,097,344 XML bytes had been saved.
On December 24 one manual resume used the existing receipt. The archive
request returned HTTP 206 at the saved offset and appended new bytes. The
focused timeout and resume suite passed all five checks.
A second timeout and an early response end left 20,219,805,274 XML bytes saved.
The 10:00 IST resume reached 22,498,360,922 bytes before a connection reset.
At 11:05 IST, archive request 6 of 16 resumed from that offset and saved
26,711,539,290 bytes before a connection reset. Archive request 7 resumed
from that checkpoint with HTTP 206 under the same receipt at 11:34 IST.
Both Wikipedia archives passed their publisher checksums. The runner began
the local index scan. Final extraction and deduplication counts are pending.
[Wikipedia runbook](docs/knowledge/WIKIPEDIA_ACQUISITION.md)

[Clean setup](docs/CLEAN_APPLICATION_SETUP.md) · [Dataset work](docs/knowledge/DATASET_COMPLETION.md) · [Repository hygiene](docs/REPOSITORY_CLEANUP.md)

## Phase F — engineering evaluation complete for owner review, 2026-12-22

Core HEAD is `42f12a76799815af11b533d60fbb1b2f38bc14c6`; changes are uncommitted.
Gateway remains `2b909dd4770042a90118054a1908a1ede1f1d14b`, contract 0.1 unchanged;
Model's original scaffold now adds metadata-only family-separated preparation.
Fixed reproduced family-withdrawal archive leakage, added explicit optional
autosave and request reductions, improved OCR short rotation/adjacent tables,
whole-call public timeouts and isolated E5 dependency loading. Historical artifacts
and Constitution unchanged. [Actual findings and limits](docs/PHASE_F.md).

Approved bounded execution is sealed. Direct corrected historical retrieval
10/10 and pharmacology 10/12 evidence probes; 20B/120B routing labels 7/8 and 8/8,
default unchanged. Genuine MFA pharmacology explanation passed. Historical Auth
chat timed out; an additional probe was rejected by automatic approval review
under the no-retry rule and not executed. Public acquisition/discovery failed;
zero new publications/listings. Paddle metadata only, no runtime comparison.
Consolidated Core: 1357 passed, one due-time fixture failure; the corrected complete
isolated escalation lifecycle passed. Intermediate 409/503/Docker-unavailable runs
are retained. Fourteen focused checks, 98 frontend checks/build/lint, 91 unchanged
Gateway checks and seven Model checks pass. Genuine OTP/MFA role/caregiver/
appointment APIs, corrected offline browser and actual new-process/database
restart journey pass: persistence/source hashes retained, old release denied,
fresh review/release succeeds and deletion blocks draft access. Bounded local GET
reconnection never replays mutations. Detailed limits/results are in the report.
Phase F is engineering evidence; independent clinical validation and balanced
held-out data remain missing. V0.7 is not training-ready. No training, commit or push.
Earlier entries are historical.

## Phase E implemented — ready for owner review, 2026-12-21

Core HEAD remains `aac1acaa85a7d3ccb47662d5fc2f918cb18e5873`; changes are uncommitted.
Gateway is clean `2b909dd4770042a90118054a1908a1ede1f1d14b`; Model's untracked scaffold
is untouched. Constitution hash and historical corpus/index/vector artifacts are
unchanged. Real local Auth, responsive role UI, consented PostgreSQL history and
facts, patient-to-doctor retained source/draft handoff, exact approval/delivery,
explicit appointment restoration and patient-safe monitoring history are connected.
Fresh-session reauthorization never revives an old approval or delegated capability.

Actual care and role browser journeys, backend/database/worker restart continuity,
94 frontend checks/build/typecheck/lint, nine focused backend checks (four actual
PostgreSQL checks) and two privacy/permit checks passed. Appointment browser
discovery, booking, rescheduling and cancellation passed. Eight genuine 20B
responses used 5,092 input / 547 output tokens, median
2.644 s including pacing; the Phase E receipt is sealed. Failed initial UI/polling
attempts were retained and corrected. [Launch, receipts and limits](docs/PHASE_E.md).

Phase E implementation is complete for owner review. INR 0; no downloads, actual
clinical execution, real patient use, new corpus
activation/embeddings, notifications/bookings, Phase F, training, commit or push.
Privileged recovery, production hardening/portability, clinical validation and all
historical improvement backlogs remain open. Earlier entries are historical.

## Phase D implemented; bounded real-reference demonstrations completed - 2026-12-18

Continued clean Core `1e8b3196b79f4ce2b94a033e11b7ecc3208febd4`; preserved Gateway Phase B/C work and Model scaffold. Real CC BY textbook retrieval now runs in the existing chatbot/E5 evidence graph, independently from Groq sharing. Added lexical/structured fusion, corrective queries, exact source-pointer explanations, safer adaptive intake, real RxNorm name candidates, OCR deadline/performance/field-confidence improvements, clinician-only educational background and latest-window progress handling. No new framework, embeddings or training.

Actual authorized execution: 17 Groq 20B responses, 17,735 input/2,431 output tokens reported; median latency including pacing 6.38 s. One generated explanation passed source/support checks; five guarded generations fell back. Real API/browser journeys passed citations, memory reuse/correction, draft/background/model binding, revocation, outage/emergency and empty browser storage. 25 local queries; seven public requests/361,824 source-body bytes. RxNorm version/names acquired; discovery remained unavailable (Overpass timeout/502, DGHS robots 403), no conditional PDF or retry. The earlier discovery cause cannot be proved retrospectively. [Setup, actual results and limits](docs/PHASE_D.md).

OCR readiness/correction/deletion now passes; shared queue/processing bounds replace the mismatched ten-second test window. Warm direct/contained measurements were 1.636/4.027 s, with unchanged source verification and no accuracy claim. Docker restored with existing volume/RLS; three real consent/draft/recovery workflows passed. Focused suites, frontend build/typecheck/lint and 90 frontend checks passed; final changed-contract suite: 125 passed. Historical integrity verified unchanged A2 generation/all 81 pins and Phase A/all 76 pins; changed-file Ruff, compilation and whitespace checks passed. Recurring Docker shutdown cause remains unproven; AutoStart=false and safe diagnostics are documented.

Phase D execution is complete and its 30-minute lease has expired; its counters/expiry must not be reset. Offline mode remains available. Clinical/real-patient gates remain closed. Remaining coverage, Paddle/handwriting, portability, clinical/semantic accuracy and discovery limits are explicit. Stop before Phase E; no model training, commit or push. Earlier entries are historical.

## Phase C implemented and live synthetic demonstration completed - 2026-12-18

Continued Core `432622f633140c38c87c38d0dfcc699903186d85`, preserving Gateway Phase B work and Model's uncommitted scaffold. Added one durable bounded Groq runtime through contract 0.1, environment-selected approved model, structured/local output guards, cancellation, no retry/fallback, rate-limit cooldown and metadata-only metrics. The same LangGraph/private chatbot wires routing/conversation, hybrid intake, grounded medicine/report education and fictional doctor draft selection to it. 20B remains baseline; 120B is documentation/catalogue assessment only. Offline mode, emergency interruption, consent/profile/MFA/current-source checks and doctor authority remain. [Setup and current execution state](docs/PHASE_C.md).

All 101 selected Core and 91 Gateway checks passed across final targeted runs; all 90 frontend checks, build/typecheck/lint passed. Docker and the prior isolated socket-only PostgreSQL fixture were restored without pulls/reset/deletion; ten real consent/RLS/memory/draft/MFA/family checks passed. One legacy OCR image-report check still exceeded its ten-second ready window on the narrow permission recheck; OCR code is unchanged and the final text-report demonstration passed. Historical A/A2 index and authority verification passed. Docker was unreachable again at final cleanup; no fixture reset/deletion was performed and its final container state could not be rechecked. Owner-approved free-only execution consumed 24 20B requests plus one catalogue GET: 18 provider responses and six integration errors, with 11,135 input / 1,002 output tokens reported (failed-call usage unknown). Median observed latency including pacing: 5.91 s. Live conversation, cited fictional answers, medication education, consented memory, browser adaptive intake, report education and exact-model clinician draft passed across the final demonstrations. A separate browser local-outage/emergency continuation passed without more API calls. Both model IDs were visible; no 120B inference. The earlier incomplete functional receipt is preserved alongside final clinical/browser results. No real corpus activation, new embedding, training, Phase D, commit or push. Earlier entries are historical.


## Phase A2/B implemented; clinical acquisition remains constrained - 2026-12-18

Continued clean Core `9b5714bf175b2e0edf295bd2d7731e9e0c99146c`. Actual read-only canonical/A4/Phase A index queries reconcile 31,998 historical publications plus 20 chapter records, current quality/queue holds, and the unchanged 957-chunk textbook index. No repeat full corpus audit or vector rebuild. Two explicitly approved A2 batches made 15 requests: **eight new records, zero new publications**. Retained five general Biology Stack Exchange items under curation hold and three ChEMBL_37 compound-name records; clinical/Indian medication fields stay unknown. One existing CC BY postpartum review contributes 22 gated sections; another remains body-held. Final isolated A2 index: **nine normalized records, 35 chunks (32 reused research + 3 chemical)**, no new vectors or clinical activation. Textbook 403, Wikipedia robots restriction, initial XML 406 and corrected bounded timeouts/503 are preserved. The late retained-identity check was corrected before any further acquisition; no further network attempt. [Dataset counts/rights/limits](docs/knowledge/PHASE_A2_RESULTS.md).

Core chat contracts/policy/graph and shared API JSON parsing are separated with compatibility imports; feature answer components and one loopback/no-store transport reduce duplicated frontend logic. Gateway execution, validation/policy and Groq payload parsing are separated without changing contract 0.1 or the Core dependency pin. Model now has a standard-library metadata inspector and disabled preparation/config/pipeline/evaluation/serving boundaries. The nine-row metadata handoff has zero training clearance. Existing scaffold files and all three independent histories remain preserved. [Final folders and launch](docs/PHASE_B.md) - [Named roadmap](docs/ROADMAP.md).

**207 distinct focused Core checks, 90 frontend checks, production build/typecheck/ESLint, 89 Gateway offline checks, three Model checks, compilation/imports and changed-file Ruff/whitespace passed.** The isolated Edge demonstration passed fictional doctor sign-in, source-attributed synthetic answer/citations, missing-evidence abstention, deterministic emergency guidance and empty browser storage; services stopped. 81 historical baseline pins and the separately recorded A4 quality-index hash stayed unchanged. Actual PostgreSQL/RLS integration was **not rerun** because Docker's engine was unavailable; no SQL/schema/RLS changes were made. No new accuracy benchmark, training/evaluation framework, live model/provider or clinical accuracy claim.

The 50,000-publication target and broad specialty/India/guideline/drug/clinical-case/multilingual expansion remain incomplete. Source rights/privacy/currency holds and the complete historical OCR, clinical, discovery, model, scheduling and security backlog remain. INR 0. **Stop after A2/B for owner review. Phase C Groq integration, Phase D/E/F execution, V0.7 training, real-patient clinical use, commit and push are not started.** Earlier entries are historical.


## Phase A implemented; approved OER batch completed - 2026-12-18

Continued `c343f2ccdf24e1f914fc1b49c1225b4b3e34fc6b`. Recovered the actual canonical source/journal/index authority metadata and reused completed A4/E1.2 audits. Historical accounting remains **31,998 publications + 20 chapter records**; the original journal and vector artifacts were preserved. The owner's two pinned bounded approvals acquired **three complete publisher textbook exports, ten chapter pages and rights/robots evidence**, in 21 requests at INR 0. No purchase, restricted-source bypass, publisher contact or dependency/model download.

The existing acquisition CLI now normalizes publisher HTML/XHTML chapters and stages exact source-linked text with separate RAG/fine-tuning/evaluation/redistribution decisions, item-rights precedence, privacy/currency/section holds, protected chunking and provenance-preserving deduplication. Final separate generation: **212 normalized chapter records; 141 currency-held; 17 privacy/narrative quarantines; 75 rights-held objects; 71 eligible/section-restricted records - 957 lexical chunks**. A book-level CC BY label does not override the pharmacology absorption chapter's NC-SA license; older/superseded books remain excluded. Three section repetitions retain alternate provenance. No chapter count is promoted to publication count.

**59 focused tests passed**, plus Ruff/whitespace, 12 bounded real lexical probes (11 with hits; absent canary empty), existing E5 evidence-contract handoff and source/index integrity. **76 historical authority/fingerprint receipt pins remain unchanged.** These are engineering checks, not clinical validation; no full corpus/vector re-audit, new evaluation framework, dense/reranker model execution or medical accuracy claim. [Actual acquisition receipts, rights findings, local commands and limitations](docs/knowledge/PHASE_A_RESULTS.md) - [21-entry publisher catalogue](docs/knowledge/phase-a-source-catalogue.json) - [Revised pre-training roadmap](docs/ROADMAP.md).

The 50,000-publication goal remains incomplete. Broader specialty/India/language coverage, current guidelines, drug-reference permissions, synthetic case provenance, rights/currency review and text-variant deduplication remain open. Further network batches require new exact bounded authorization; consumed/expired permits grant no continuation. Phase F accuracy benchmarks and future preparation/training are deferred. All previous OCR, clinical accuracy, discovery, model, security and release backlogs remain. **Stop after Phase A for owner review: no V0.7 training, embeddings, redistribution, application activation, commit or push.** Real-patient use, live providers and clinical execution remain closed. Earlier entries are historical.


## V0.6.3 family, caregiver and emergency contacts implemented — 2026-12-18

Continued clean revision `64b1af9510250145ddd67dc61fd62fab83cc9d68`. The existing app now has explicit isolated fictional family profiles, separate consent, profile-bound appointments/records/follow-ups, cleared chat/UI context and stale-request fencing. Distinct caregivers receive only exact-profile/session scopes granted by the owner or an admin/MFA-controlled simulated guardian verification. Caregiver check-ins retain actual reporter/grant/revision and unverified `caregiver_reported` provenance. No impersonation, actual identity documents, private draft/doctor-assessment access or implicit staff access.

Additive forced-RLS PostgreSQL tables record scoped grants/revocation, minimal audits and optional opted-in in-app fictional contact receipts. Revocation immediately blocks retrieval/actions and clears caregiver selection; regrant requires fresh selection. Family-consent withdrawal invalidates prior case approvals and appointment consent epochs, preventing revival on regrant. Existing exact clinical source/session/MFA gates remain authoritative. Emergency guidance is local and deterministic before notification work, including with the whole API stopped; no external contact/dispatch occurs. Corrected an observed Windows asynchronous pipe-setup stall in the existing database transport using bounded subprocess calls off the event loop, retaining cancellation slots until completion.

**59 distinct focused backend checks and 90 frontend checks passed**, plus actual PostgreSQL/RLS, current-MFA/session, cross-profile/stale-request, guardian/grant/consent revocation, caregiver reporting and non-resurrection checks; build/typecheck, lint/Ruff and whitespace checks passed. The local Edge → React → HTTP → PostgreSQL demonstration passed separate identities, profile switching with isolated records/appointments, scoped appointment display, opted-in simulated contact delivery, revocation and emergency guidance with the API stopped. Browser local/session storage stayed empty. Ignored evidence: `local-data/v063-caregiver-demo.png` and `local-data/v063_browser_smoke.py`. [Launch, contracts and limitations](docs/V0_6_3.md).

The trusted-host private sandbox retains ten-minute session/source restrictions. Switching the owner away can pause clinical follow-ups; full restart needs safely re-established owner/source capabilities. Actual guardianship/legal consent, richer demographics, durable cross-session delegation and retention remain deferred alongside the complete historical OCR/clinical/discovery/model/security backlog. Historical records/index/vector artifacts and earlier schemas/receipts are preserved. INR 0; no new dependency/download, live discovery/provider, external notification, real clinical execution, commit or push. **Stop after V0.6.3 for owner review, completing the synthetic V0.6 foundation. V0.7 is not started.** Earlier entries are historical.

## V0.6.2 reported recovery and simulated escalation implemented — 2026-12-17

Continued clean revision `6aa6e53e78f2299f2908af34bd9ca67027d99ba0`. Added bounded, provenance-bearing longitudinal progress reports to the existing patient Chat/Overview and private synthetic review/alerts for the assigned doctor. Deterministic English prototype rules distinguish reported improvement, unchanged symptoms, reported deterioration and insufficient information; they flag explicit worsening, potential effects with unknown causality, repeated missed check-ins and unresolved concerns. Missed/declined reports never imply recovery, and no flag absence establishes safety. No treatment/medication schedule changes or validated clinical claims.

An additive forced-RLS ledger binds private delivery/actions to current actor/session/profile, MFA, case/consent/approved sources and observation/job snapshots. One alert per plan/rule prevents duplicates; current evidence/revisions govern pending → acknowledged → under-review → resolved decisions and idempotent audit records. New evidence can reopen review, while unrelated improvement never silently resolves concerns. Revocation erases private bodies; source/appointment/assignment/consultation changes prevent stale delivery. A bounded dirty-ID queue reuses the local worker without persisting credentials or exposing records to its restricted role. Doctor actions hand off to existing fresh-plan/patient-consent and consultation controls. [Launch and actual limits](docs/V0_6_2.md).

**50 distinct focused backend checks (14 recovery cases, including real PostgreSQL integration, plus 36 existing chat cases) and 87 frontend checks passed; production build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** Coverage includes negation/unknown/conflicting reporting, potential/unresolved concerns, missed/declined outcomes, source references, actual alert lifecycle/replay/deduplication, SQL patient/staff isolation, consent erasure, new check-in consent, consultation source closure and emergency interruption before database work. Test time advances affect only identified synthetic fixture jobs.

The local Edge → React → HTTP → supervisor/PostgreSQL demonstration passed approved fictional care, a consented multi-occurrence plan, reported improvement then deterioration/potential effects, assigned-doctor-only simulated alerts and acknowledgement, and repeated missed check-ins with patient status unknown. Patient DOM contained no private review/alerts. Browser local/session storage remained empty; fixed emergency guidance hid controls with the API stopped. Ignored screenshots: `local-data/v062-recovery-patient-demo.png`, `local-data/v062-recovery-doctor-demo.png`; helper: `local-data/v062_browser_smoke.py`. Verification services are stopped with the isolated volume and records retained.

No live discovery/provider, external notification, dependency/model download, actual clinical execution or cost. Historical knowledge/index/vector artifacts and all OCR/clinical/discovery/model improvements remain preserved. This is an unvalidated, session-bound synthetic PoC; independent clinical validation, richer language/temporal interpretation, cross-plan context, durable cross-session/distributed authorization, retention and performance work remain deferred. **Stop after V0.6.2 for owner review. V0.6.3 is not started; no commit or push.** Earlier entries are historical.

## V0.6.1 synthetic follow-ups implemented — 2026-12-17

Continued clean revision `05a57ef874e68bb3a1a066c62287388b4bd0c39d`. Added doctor-defined, immutable fictional follow-up schedules/questions bound to exact approved demo-delivery and optional patient-consented appointment monitoring targets. Explicit patient consent and per-plan in-app notification preferences govern scheduled/active/paused/completed/cancelled/expired plans. The existing doctor dashboard, patient Chat and Overview share the same monitoring service; the supervisor routes requests to authorized controls. Every output is labelled **SIMULATED — NOT MEDICAL CARE. NO EXTERNAL NOTIFICATION.** No treatment timing is inferred or changed autonomously.

The existing isolated PostgreSQL database now holds bounded jobs, leases, idempotent operation receipts, audit events and timestamped unverified patient-reported check-ins. A local worker handles pending work, restart recovery, at most three attempts, duplicate prevention, missed windows and cancellation. Missed detection has its own timestamp and creates no patient response or recovery inference. Current actor/session/profile, doctor MFA, assignment, consent and exact source revisions are checked before retrieval/execution/delivery. Source/appointment changes or unavailable authorization pause work; capabilities/bearer tokens are never persisted. The restricted worker role can enumerate opaque IDs and pause/expire metadata, not read records or deliver reminders. Full application restart without safely restored earlier authorizations pauses execution; the private session restrictions remain intact.

**50 distinct focused backend checks passed (14 monitoring cases including timezone/bounds and pre-retrieval isolation; 36 existing chat checks), 82 frontend checks, build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** Checks include consented aftercare, revocation after completion, unknown recovery, actual PostgreSQL RLS/staff isolation, exact source invalidation, real synthetic appointment revision/replay binding, lease restart recovery, retry exhaustion, authorization expiry, suppressed notifications, missed/expired states and emergency guidance before database work. [Launch, interfaces and limitations](docs/V0_6_1.md).

The local Edge → React → HTTP → LangGraph/PostgreSQL demonstration passed approved fictional care/release, doctor dashboard schedule confirmation, patient consent in a distinct signed-in session, durable worker restart recovery, one simulated reminder, and an unverified patient Chat check-in. Browser local/session storage remained empty. Fixed emergency guidance hid controls with the whole API stopped. Ignored screenshot: `local-data/v061-followup-demo.png`; reusable ignored helper: `local-data/v061_browser_smoke.py`. Verification services are stopped with the isolated volume retained. Initial redundant source-wrapper calls were replaced with existing scoped guard/approval/delivery primitives; pre-retrieval scope filtering and appointment binding preservation on replay were tightened. Interrupted test fixtures were retained; no broad cleanup was performed.

No dependency/model download, live discovery/provider, actual clinical execution, SMS/email/push, paid resource, commit or push. Historical schemas and source/index/vector artifacts and all OCR/clinical/discovery/model improvements are preserved. Initial scope supports India/UTC timezones and bounded question choices; durable cross-session/multiworker authorization, retention, richer language/timezone support and independent clinical validation remain deferred. V0.6.2 assessment and doctor escalation are disabled; only a doctor-restricted structured observation interface is prepared. **Stop after V0.6.1, ready for owner review; V0.6.2 is not started.** Earlier entries are historical.

## V0.5.2 synthetic appointment foundation implemented — 2026-12-17

Continued clean revision `35d43a4eda5f8ec8d7c7eb1426480cc54a7eeb9e`. The existing LangGraph supervisor routes appointment requests to deterministic guidance and authorized tools within the same patient Chat/Overview. V0.5.1 exact selected handoffs authorize fictional provider/slot proposals only; every book/reschedule/cancel action requires fresh explicit confirmation bound to profile, appointment/source details, consent revision, expiry and exact hash. All outputs prominently say **SIMULATED — NOT A REAL APPOINTMENT.** Real listings offer sourced manual links/contact with unknown availability and cannot create synthetic bookings.

Additive tables in the existing isolated synthetic PostgreSQL database use a dedicated no-login runtime and forced RLS for actor/session/profile/current-consent isolation. Explicit purpose-specific consent precedes persistence. Backend transactions record proposed/confirmed-by-user/executing/terminal events, serialize reservations, reject provider and patient/time conflicts, bind idempotent operation receipts, make rescheduling atomic and reconcile unknown sandbox receipts without re-execution. Revocation deletes that scope's bodies/events and releases holds; stale epochs/revisions/selections, expired sessions and staff access fail closed. Rechecks precede delivery; responses are no-store. A future exact-revision monitoring reference has scheduling disabled. [Launch, contracts and limits](docs/V0_5_2.md).

**66 distinct focused backend checks passed (10 appointments plus 56 discovery/chat), 78 frontend checks, production build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** Checks exercise the full lifecycle, competing confirmations, provider/patient slot conflicts, immutable confirmation hashes, atomic failure, unknown reconciliation, persistence across app restart with the same authorized session, real PostgreSQL RLS/profile/session isolation, consent revocation, staff denial, manual handoff and database-independent emergency interruption. The real local Edge → React → HTTP → LangGraph → PostgreSQL demonstration completed discovery → selection → explicit confirmation → booking → rescheduling → cancellation, then emergency guidance with the whole API stopped. Browser local/session storage remained empty; screenshot `local-data/v052-appointments-demo.png` is ignored. Aborted demonstration records were retained after automatic review rejected broad cleanup; tests choose free fictional times instead of erasing other records.

No live discovery attempt, external contact/booking/payment, new dependency/model download or cost occurred. The earlier V0.5.1 authorized smoke remains unsuccessful: two attempts, zero usable listings/accepted response-body bytes, DGHS PDF not reached, no narrower failure reason retained. Source diagnostics and broader reviewed provider coverage remain in PLAN.md alongside all OCR/clinical/model improvements. Historical Auth/application/clinical/care/knowledge schemas and source/index/vector artifacts are preserved. Verification services are stopped with the isolated volume retained. Persistence and emergency latches remain private-session/trusted-host PoC mechanisms, not production cross-session/distributed scheduling or clinical authorization; real booking, clinical execution, live providers and existing security/release gates remain closed. **Stop after V0.5.2 for owner review, completing the synthetic V0.5 foundation. V0.6 is not started. No commit or push.** Earlier milestone entries are historical.

## V0.5.1 read-only discovery and preference ranking — 2026-12-17

Continued clean committed revision `361b56ce568645e45b6c5489c48799e5506e114b`. The existing LangGraph supervisor and Chat now collect explicit public location/radius/type preferences, optionally specialty/language/INR budget/accessibility/preferred doctor, and return bounded source/provenance cards with deterministic match/unknown explanations. Conservative deduplication preserves conflicts and possible distinct branches. Fees, ratings, credentials and availability are never invented; doctor tags may describe practices. An explicit, expiring, actor/session-bound selection creates only a versioned appointment handoff, with booking/clinical-context/patient-identifier flags false. Public discovery stays separate from clinical memory and synthetic care assignments. [Launch, source terms and limits](docs/V0_5_1.md).

Reusable Overpass and DGHS adapters accept only numeric coordinates/radius/facility types. Live execution defaults closed behind an exact-query, expiring request/byte permit; optional preferences are matched locally. Source terms/attribution were reviewed separately, robots refusals/unknown responses fail closed, parsing is contained and bounded, and cache hits retain retrieval timestamps. Provider outages yield partial public results or genuine official manual-directory links, never synthetic substitutes. No geocoder, GPS access, external LLM, contact, booking, payment or monitoring action was introduced.

**80 distinct focused backend checks passed:** 20 discovery/parser/ranking/privacy/authorization/bounds/robots checks plus 60 shared chatbot/intake checks. Coverage includes actual isolated extraction of a synthetic directory PDF, natural clarification/refinement, preferred-doctor constraints, unknown/conflicting fields, unsafe URLs, source/field references, exact live gate/wire projection/cache, 429/oversized-source fallback, stale/cross-session/reset selection, revocation before delivery and emergency preemption. **74 frontend checks, production build/typecheck, ESLint, changed-file Ruff/format and whitespace checks passed.** The offline Edge journey passed natural discovery, clarification, specialty/language/budget ranking, preferred-doctor priority, explicit selection/handoff and emergency guidance with the API stopped; browser storage stayed empty. Source attribution is visible. Screenshot: ignored `local-data/v051-offline-discovery-demo.png`.

Owner separately authorized one Connaught Place hospital smoke (3 km, at most three HTTPS requests/3 MiB, fifteen-minute permit, no retries). It completed through the same browser/Chat but returned **no usable live listings**: two request attempts, zero accepted source-body bytes; the DGHS PDF was not reached. Both adapters reported unavailable/permission-limited/unsupported; precise upstream failure status was not retained, so no narrower cause is claimed. The official manual-directory fallback and emergency guidance with the API stopped passed. No retry, alternate host, fixture substitution or paid fallback occurred. Public receipt: ignored `local-data/v051-live-smoke.json`; screenshot `local-data/v051-live-discovery-demo.png`. Real listing/contact accuracy and actual official-layout coverage were not verified by this smoke.

No dependencies/downloaded models, database/schema change, paid resource or historical knowledge/index/vector mutation. Constitution and OCR/clinical/model backlogs remain preserved. Broader authorized source connectivity/schema coverage, public-source diagnostics, general geocoding, credential/availability verification, cross-platform official parsing and production/multiworker source budgets remain limited/deferred. Clinical/patient clinical-answering and live LLM gates remain closed. Stop after V0.5.1 for owner review; booking and V0.6 are not started. No commit or push. Earlier entries are historical.

## V0.4.3 authorized fictional prescription and patient delivery — 2026-12-17

Continued clean committed revision `3dc267b7b8664d33cbcfff17e7903a83d2d4f35e`. The existing care service now projects the explicitly approved fictional care proposal into an immutable patient-safe artifact labelled **SIMULATED — NOT VALID FOR MEDICAL USE.** It contains fixed imaginary medication/care placeholders, fictional patient/doctor references, ID, approved revision and issue/expiry timestamps. Assigned-doctor MFA and an effective exact V0.4.2 approval are required to prepare and explicitly confirm its exact hash; approval alone never releases it. Patients view and acknowledge only released safe output in Chat or Overview, with private drafts/evidence/proofs still hidden. [Launch, contracts and limitations](docs/V0_4_3.md).

The additive isolated PostgreSQL/forced-RLS ledger serializes prepare/release/acknowledgement with case review and assignment. Immutable bodies/events bind exact approval/content, case/profile/doctor, source/policy/model versions, consent/context and lifecycle revision. Identical operation retries are idempotent; altered input and new-operation duplicate transitions fail closed. Every delivery rechecks live source/session/profile/consent, approval author, emergency and review sequence. Review/context changes transactionally invalidate and erase bodies; reassignment/withdrawal/source purge, suspension and expiry prevent further access. A cached authorized assignment now enables emergency interruption before review first opens; bounded best-effort persistence reuses the existing deterministic emergency transition. The future monitoring target contains versioned references only, with scheduling/follow-ups disabled.

**48 distinct focused backend checks passed:** ten delivery checks, the existing complete review/consultation and memory-RLS checks, and 36 shared chatbot checks. Coverage includes simultaneous releases, identical retries versus altered/new-operation duplicates, explicit confirmation, private prepared output, acknowledgement, immutable modification, missing approved care proposal, source correction, consent, withdrawal/reassignment, suspension, expiry, role/MFA/profile/session boundaries, restart denial and emergency outages/before-review interruption. The expiry fixture was corrected to expire the assignment session while preserving immutable source bindings. **71 frontend checks, build/typecheck, ESLint, changed-file Ruff/format and whitespace checks passed.** Unrelated directory refreshes no longer close an unchanged assigned-case view; relevant assignment/verification changes still close it.

The real four-identity Edge demonstration passed intake → triage → source-bound draft → patient-confirmed assignment → review/simulated approval → exact preview/explicit release → patient Chat and Overview display → acknowledgement → emergency hiding. Private drafts/proofs stayed hidden; browser storage stayed empty. Screenshot: ignored `local-data/v043-patient-delivery-demo.png`. The smoke script's Unicode-label assertion was corrected for Windows pipe encoding; the application label was unchanged. No OCR accuracy evaluation was rerun.

All schema receipts matched. Verification services are stopped; the development volume and historical B2 pilot are retained. Temporary case/review/message/demo bodies are cleared; consented fictional scenario profiles, directory records and nonclinical audit metadata remain. No new dependency/download, model/provider call, cost or historical knowledge/index/vector change. Constitution and OCR/clinical/model backlogs remain unchanged. Actual prescription issuance, patient clinical use, clinical execution, real records and live providers remain disabled. Fixed fixtures do not establish clinical accuracy; durable multiworker authorization, real Auth/security/retention acceptance and independent validation remain deferred. Printable export is deferred. **V0.4 Doctor Integration is complete as a private synthetic PoC, ready for owner review. Stop after V0.4.3; V0.5 is not started.** No commit or push. Earlier entries are historical.

## V0.4.2 fictional review and consultation — 2026-12-16

Continued committed revision `5f1136a502a361f5a6f85a39e901792b70c2a93c`. The assigned-case dashboard now displays authorized case context, evidence/provenance, safety flags and uncertainty, with simulated approval, immutable modification, rejection and clarification requests. Patient Chat receives only permitted case status and source-labelled fictional messages. Consultation follows requested → accepted → active → completed across distinct patient/doctor sessions. Admin retains onboarding controls without clinical-content access.

The additive PostgreSQL/forced-RLS ledger stores immutable review revisions, decision events and case messages. Exact approval proofs bind doctor/session/verification, patient/profile, case/assignment/consent, reviewed content UUID/hash, original source/policy/model target, context revision, sequence and server timestamp. Modification, new information, source/consent/auth drift, expiry, reassignment or suspension invalidates effective approval. Delivery rechecks sources, authorization and the review sequence. No prescription or clinical release exists; both contract gates remain false. [Launch, walkthrough, contracts and limits](docs/V0_4_2.md).

The real four-identity headless Edge demonstration passed source handoff/patient confirmation, approval → immutable modification → clarification/response → two-way consultation through completion → fresh exact-version approval → rejection → local emergency interruption. Patients never received drafts/proofs; browser storage stayed empty. Screenshot: ignored `local-data/v042-review-consultation-demo.png`. The harness was corrected to foreground/register new patient tabs and verify uniquely labelled doctors rather than retained historical demo names. One benign Windows connection-reset callback occurred during tab/request cancellation; the workflow passed. A local text report fixture reused existing extraction/correction controls; this milestone did not rerun OCR accuracy evaluation.

**100 distinct focused backend checks passed:** nine review checks, five existing assignment/MFA/consent/RLS checks on actual PostgreSQL, and 86 existing chat/intake/document checks. The final 14 database checks passed together after the delivery guards changed, including concurrent context drift, revoked approval-author session and receiving-profile drift. **67 distinct frontend checks, production build/typecheck, ESLint, changed-file Ruff/format and whitespace checks passed.** A wording assertion was resolved while preserving the fictional-verification label; a focus/cancellation check ensures pending decisions cannot leave controls stuck or retain old acknowledgement. Both additive schema receipts matched without a reset.

Verification services are stopped with the development volume retained. Temporary case payloads, review bodies and consultation messages are cleared; fictional directory/source profiles and nonclinical audit metadata remain. No dependency/download, live provider, real patient record or historical knowledge/index/vector change. INR 0; the constitution pin and OCR/clinical/model backlogs are preserved. Source, consent-session and approval-author capabilities remain process scoped; restart fails closed. Finite fictional message/modification catalogues are not general clinical consultation or clinical validation. Durable multiworker authorization, real Auth/clinical/security acceptance and existing production retention/release gates remain deferred. Stop after V0.4.2 for owner review; V0.4.3 is interface preparation only. No commit or push. Earlier entries are historical.

## V0.4.1 fictional onboarding, matching and assignment implemented — 2026-12-16

Continued clean committed revision `a925434103174d52dc86e94da411fde48edca126`. Existing dashboards/chat now support fictional doctor qualifications/registration/specialties/languages/availability/fees, admin/MFA-only simulated verification/rejection/suspension, and deterministic patient-preference matching. Preferred eligible doctors are first; alternatives/exclusions explain declared specialty/language, fee/location, known availability and verification. Availability is never invented and specialty is never inferred from a model. Profile edits require fresh fictional verification.

A distinct synthetic patient explicitly accepts an exact V0.3.4 awaiting-review target and chooses a doctor in Chat. The isolated PostgreSQL queue binds patient/application profile, separate clinician-owned source scenario/consent/revisions, chosen doctor/verification revisions and consent/session. Offers are metadata only; snapshots materialize only after patient confirmation. Forced-RLS payloads exclude patients/admins/unassigned doctors, with a metadata-only source-consent bridge and no longitudinal record grant. Live source/patient/doctor checks, exact target/version checks, expiry, reassignment, withdrawal/cancellation, suspension and corrections prevent stale delivery. Clinical approvals, prescriptions and execution remain closed. [Launch and limits](docs/V0_4_1.md).

**161 distinct focused backend checks passed**, including nine V0.4.1 checks, real PostgreSQL/RLS payload isolation, matching/confirmation, target/profile tampering, source correction/consent, suspension, session/restart denial and existing memory/chat/intake/report/knowledge/medication checks. **63 frontend checks, build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** The real four-identity Edge journey passed onboarding, administrative verification, patient choice/consent, assigned-only case reading, reassignment, suspension/withdrawal and emergency guidance after stopping the API. Browser storage stayed empty. Screenshot: ignored `local-data/v041-case-assignment-demo.png`. PostgreSQL checks exposed and fixed row-lock permission handling without granting patients profile edits or assigned doctors assignment-edit rights. The intentional API stop emitted a benign local connection-reset warning while polling.

Only the existing isolated development database was extended; application/Auth/knowledge databases and historical corpus/index/vector artifacts were untouched. No dependency/download, external registry/provider, payment or real-patient record. INR 0; constitution and OCR/clinical/model backlogs preserved. Services are stopped with the volume retained. Fictional directory/demo records remain; failed test materializations are removed. Source capabilities are session/process scoped, so restart requires fresh offers; this is not production registration verification, multiworker authorization or durable clinical review. **Stop after V0.4.1, ready for owner review. No clinical approval, prescription, V0.5, commit or push.** Earlier entries are historical.

## V0.3.4 clinical draft foundation implemented — 2026-12-16

Continued clean committed revision `ca80cba5b213620d4e8d12b9dbde39b7f7097bd9`. The existing LangGraph/chat now composes adaptive intake, explicitly authorized synthetic memory, confirmed report transcriptions, fresh deterministic triage and F-grounded fictional evidence into `ezcare.clinical-draft.0.3.4.1`. Drafts include source-labelled case facts/assertions/corrections, fictional differential considerations, support/conflicts, non-actionable mock proposals, allergy/medication wording, safety flags, unknowns/uncertainty and citations. Missing required facts/evidence or invalid Gateway selections abstain; emergency interruption precedes generation. No confirmed diagnosis, actual medicine/regimen, prescription, clinical release or live provider is generated/enabled.

Bodies remain in bounded session memory outside ordinary chat history, streaming, public RAG and permanent clinical records. Doctor/MFA-only reads and exact-version pending-review handoff recheck actor/session, active owned profile/consent epoch, intake/context/report/evidence/catalog/policy/model revisions. Corrections, deletion, expiry, revocation, profile switches and reset invalidate content/references. Admin/patient/other actors or sessions cannot access drafts. The future review target binds exact content/source hashes; only generated → awaiting-review exists, with approval/modification/rejection/release disabled. At most three attempts/versions and two bounded offline Gateway selections per eligible attempt; no retries or raw clinical context in provider inputs. [Launch, contracts and limitations](docs/V0_3_4.md).

**191 distinct focused backend checks passed**, including 17 draft cases for lifecycle/hash/generation bounds, missing information/evidence, fabricated citations, source invalidation/expiry/catalog drift, correction during generation, and role/MFA/session/profile/actor/privacy boundaries; shared intake/chat/memory/knowledge/report/medication checks passed. **60 frontend checks, production build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** A polling allowance was aligned with bounded extraction startup under concurrent local load; the patient-role check correctly accepts the existing memory guard's denial. Two functional intake defects were fixed: explicit unfamiliar symptoms must not be discarded when extracting other fields, and a correction to “unknown” must remain unknown.

The real headless Edge → React → HTTP → supervisor → isolated PostgreSQL demonstration passed: consented history, actual local OCR and source correction/confirmation, adaptive intake/triage, clinician-only grounded fictional draft, exact-version awaiting-review handoff, correction/invalidation/version-2 regeneration, consent revocation and emergency guidance with the entire API stopped. Browser local/session storage stayed empty. Screenshot `local-data/v034-clinical-draft-demo.png` is ignored; temporary uploads/drafts were cleared on shutdown. One new revoked fictional demonstration profile remains alongside earlier demo profiles; verification services are stopped with the memory volume retained and the knowledge pilot untouched.

The constitution pin, historical knowledge/index/vector artifacts and remaining OCR/clinical backlog are preserved. No dependency/model download, OCR improvement, real-patient record, external provider, paid resource, commit or push. Fictional proposal matching does not establish general clinical generation/accuracy; independent clinical review, learned-model integration, durable/multiworker drafts and existing Auth/security/release gates remain open. **Stop after V0.3.4. V0.3 Clinical Intelligence is complete as a private synthetic foundation, ready for owner review and separately authorized V0.4. V0.4 has not started.** Earlier entries are historical.

## V0.3.3 triage, hybrid intake and advanced OCR implemented — 2026-12-16

Continued committed revision `54f8e39a85b3c05ae57217384d4c6d3576ea17e5`. The existing unified chatbot/LangGraph supervisor now produces bounded synthetic urgency assessments using current intake, explicitly authorized profile memory/allergies/medications and explicitly confirmed temporary report transcriptions. Reasons, evidence/source references, missing facts and uncertainty remain visible. Deterministic emergency screening runs before agents and memory; a public database-independent endpoint and frontend local interruption preserve fixed guidance during full backend outage. No LLM can lower a local positive. No diagnosis, treatment, prescribing, drafts, real records or patient clinical delivery is enabled.

Hybrid intake uses the unchanged Gateway contract with validated literal spans, negation/temporal assertions, natural corrections and adaptive template questions. Only the mocked offline provider is enabled; deterministic fallbacks remain. Limits: 24 turns, 48 observations, at most one call/turn and 12/session, no retries and bounded deadlines/tokens. Authorized memory remains outside provider inputs/public RAG. Existing actor/session/role/MFA/profile/consent checks and pre-delivery rechecks remain enforced; no automatic chat persistence.

Actual local Tesseract 5.5.3 adds preprocessing, confidence-gated orientation, simple table/layout and numeric/unit/range extraction, source coordinates, genuine word scores and revisioned transcription correction/confirmation. Windows fallback and upload containment/screening/expiry/deletion remain. Owner-approved binaries, English/Hindi/orientation data, pinned Pillow/PDFium and the separately approved extraction helper total **55,847,612 unique artifact bytes**, INR 0, under ignored local storage; no system-wide installation or elevation. PaddleOCR received a documented capability/license assessment, not an executed comparison; its runtime/models were not downloaded. [Run, contracts, licenses and limitations](docs/V0_3_3.md).

**174 focused backend checks passed**, including 22 V0.3.3 cases, actual Tesseract/Hindi/rotated/scanned extraction, Windows fallback, report source revision/deletion, memory privacy/authorization, intake/chat and medication integration. **57 frontend checks, build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** The real headless Edge → React → HTTP → supervisor → isolated PostgreSQL demonstration passed: consented prior allergy/medication reuse, actual OCR and source correction/confirmation, adaptive negation/duration correction, combined urgency assessment and immediate emergency guidance after stopping the entire backend. Browser storage stayed empty; screenshot `local-data/v033-triage-demo.png` is ignored. Failed script fixtures were erased; one final V0.3.3 fictional profile and the two earlier demonstration profiles remain. Verification services are stopped with the memory volume retained; the knowledge pilot was untouched.

Limits: unreviewed prototype triage/English extraction, no independent clinical accuracy; simple layouts and printed English/Hindi only, no reliable handwritten-prescription recognition. The lossy PDF fixture misread `?` as `2`; low score/source-unreadable flags remain visible, comparisons are withheld and confirmation leaves effective value unknown. Remaining OCR/clinical work is recorded in PLAN.md. The constitution pin and historical corpus/index/vector artifacts are unchanged. Existing security/clinical/release gates and owner review remain open. **Stop after V0.3.3. Ready for owner review; V0.3.4 not started. No commit or push.** Earlier milestone entries are historical.

## V0.3.2 clinical memory and patient context implemented — 2026-12-16

Continued clean accepted revision `1d33706c8d1c3c24d6b261047c627c8d478d59eb`. Added a reusable clinical-memory/context service and controls to the existing private chatbot. Owner-created fictional profiles support demographics, conditions/history, allergies, current/previous medication facts, prior intake symptoms, report findings/document references and observations. Records carry original source/reference, patient/profile identity, database timestamps, origin, verification/uncertainty, consent scope/grant and append-only revisions. Explicit corrections retain history and omitted observation/expiry metadata; conflicting entries remain visible. Clinical verification is represented but cannot be asserted by request input; extracted/AI information is never automatically verified.

Persistence uses the cached pinned Supabase PostgreSQL image in a **separate socket-only development container/database/volume**, with forced RLS on all four data tables and no request-role login/TCP listener. Existing application/Auth/knowledge databases and patient RPCs were untouched. Application account/session/MFA checks are reused; staff role alone grants no access to application patients or another actor's fictional profiles. Explicit per-session profile selection, purpose-specific consent, profile-bound writes/retries, optimistic revisions and checks before delivery prevent scope drift. Revocation invalidates derived chat, denies old consent epochs even after regrant, and supports deletion of all profile revisions. SQL/API telemetry canary checks passed. The restart test exposed a data-directory mode problem; the boot command was fixed without resetting its volume, and persistence across database/app restart passed.

The context builder filters by owner/profile/consent before deterministic relevance selection, limits context to **20 facts / 12,000 fact-JSON characters**, and reports missing, conflicting, outdated and unavailable-source information. Explicit confirmation can reuse suitable history/allergy/current-medication/risk facts in V0.3.1; old symptoms, AI inferences, unknown/stale/conflicting facts and expired-source findings cannot silently answer current questions. No raw records reach providers/public RAG. Only explicit fact creation or selected intake fields persist. Profile switches and memory changes clear derived chat; emergency delivery bypasses the memory store and strips cached retrieved context during an outage. Browser views refresh on focus/every ten seconds; backend checks apply to every retrieval/delivery.

**12 focused memory/context checks (11 PostgreSQL integration) and 163 existing intake/chat/knowledge/medication/Auth checks passed; 53 frontend checks, build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** An inherited CORS assertion was updated for the already-enabled document DELETE method; unsupported PATCH and actual profile DELETE remain denied. Real headless Edge → React → HTTP → PostgreSQL demonstration passed: consented record creation, isolated Alpha/Beta profiles, complete intake reusing a confirmed allergy, selected intake persistence, correction/revision history and consent revocation with no further retrieval. Browser storage stayed empty. Local screenshot: `local-data/v032-memory-demo.png` (ignored). [Reproduce](README.md#private-synthetic-clinical-memory--v032). Obsolete fixtures were erased; the final two fictional demonstration profiles/consent histories remain in the retained volume, with the verification container stopped and the existing pilot untouched. Simulated staff/MFA remains a demo adapter; this does not close full Auth-stack, clinical or release acceptance.

The constitution checksum and persistent nine-item OCR improvement backlog are unchanged. No OCR work, new dependency/model download, live provider call, real patient record, clinical draft, commit or push occurred. **Stop after V0.3.2. Ready for V0.3.3 — Triage and Emergency Intelligence; not started.** The isolated adapter requires a trusted local Docker host and a single API process; clinical verification issuance, multiworker coordination, backup/WAL erasure and existing clinical/security/release work remain deferred. Earlier milestone notes below are historical.

## V0.3.1 adaptive symptom intake implemented — 2026-12-15

Continued clean committed revision `8ccde1c3f95d9b85c7bb6e980f587e6b0eaec42f`; owner accepts V0.2 as a private synthetic functional PoC. Implemented the FR-04/WF-03 intake portion in the existing chatbot/LangGraph supervisor. The session-scoped summary collects symptoms, onset, duration, severity, location, progression, associated symptoms, history, allergies, medications and reported risks. Narrative extraction skips supplied details; pain/rash concerns change question priority. Unknown answers stay unknown; source wording/turns, extraction uncertainty and explicit corrections remain visible. Current field corrections supersede earlier source wording. AI-inference provenance is reserved in the contract; no inferences or assessment are generated.

Trusted composition enables intake only in the explicit private synthetic launcher; ordinary startup stays disabled. Existing staff/MFA authorization, actor/session isolation, temporary-processing consent and pre-delivery reauthorization remain enforced. No profile/record access, automatic report import, permanent storage, diagnosis, prescription, personalized treatment, clinical draft or patient clinical capability was added. Knowledge/Gateway, medication and report interfaces remain separate and reusable; intake facts are not forwarded to them. Intake uses deterministic English rules with zero model calls and at most 24 turns, retaining the existing 1,000-character input, 8-turn chat window and bounded graph/session limits. Emergency guidance bypasses intake, consent prompts and graph/model outages, then stops further intake questions. Reset/withdrawal, logout and expiry clear intake; cancellation, reset during execution and authorization failure cannot commit partial state.

**24 new intake checks and 91 existing focused chat/knowledge/medication/report checks passed; 49 frontend checks, build/typecheck, ESLint, changed-file Ruff and whitespace checks passed.** A real headless Edge → React → HTTP → supervisor synthetic conversation passed: consent, multi-fact narrative, adaptive questions, unknown allergy, full structured summary, duration correction, emergency interruption and withdrawal/reset; browser storage stayed empty. Local screenshot: `local-data/v031-intake-demo.png` (ignored). [Manual demonstration](README.md#private-synthetic-intake--v031). This verifies the functional synthetic path, not broad natural-language understanding or clinical accuracy. No exhaustive benchmark, new evaluation framework, dependency/model download or live-provider call was used.

All nine requested OCR improvements are recorded in the persistent [PLAN.md backlog](PLAN.md#persistent-improvement-backlog--deferred-ocr); the replaceable OCR interface and safeguards are unchanged. The constitution checksum and historical corpus/index/evaluation artifacts remain unchanged. No real patient data, database migrations, corpus operations, commits or pushes occurred. **Stop after V0.3.1. Ready for V0.3.2 — Clinical Memory and Patient Context, which has not started.** Human review of this change and existing clinical/security/release gates remain open; private synthetic PoC readiness does not authorize clinical deployment. Earlier milestone notes below are historical.

## V0.2.4 medical report understanding implemented — 2026-12-15

Continued clean accepted V0.2.3 revision `7ca4bfc98ed2f3e329f355801c9ba64ef553aa08`. Implemented FR-03/WF-02 in the unified private staff chatbot: temporary attachment → bounded local extraction → LangGraph report node → original source fields/range arithmetic → F/E5-compatible terminology education or V0.2.3 printed-prescription parsing. No separate application, permanent clinical records, patient/clinical capability or V0.3 workflow was added.

Actual local extraction works for UTF-8 text, embedded-text PDF, scanned PDF, PNG/JPEG and printed prescription PDF. Existing BSD-3-Clause pypdf is reused; installed Windows PDF/OCR APIs provide **actual English OCR**, including word pixel locations, without downloads. This engine is an optional Windows OS dependency, not an open-source OCR engine. PyMuPDF AGPL/commercial and PaddleOCR Apache-2.0 candidates were assessed but not adopted; a fully open-source/portable OCR deployment still needs permitted installed engine/model artifacts and containment support. Neither chosen extractor supplies numeric confidence: confidence remains null, OCR is flagged for review and its values are not compared or treated as confirmed prescription identities. [Capabilities, licensing, commands and limitations](docs/knowledge/V0_2_4_REPORTS.md).

The report result separates literal test/value/unit/range/flag/date/qualification fields, deterministic comparisons, F source extracts and uncertainty. Only explicit supported labels/header-defined tables and unambiguous report-provided ranges/units are compared; missing/censored fields, unit mismatch, conditional applicability and OCR remain unassessed. No external normal range, diagnosis, dosage correction or abbreviation expansion is invented. Source text stays local; F receives only a trusted general terminology question. Document instructions are blocked and no partial medical content streams.

Temporary sources bind actor/session/MFA and expire within ten minutes/token expiry, with explicit delete, logout/shutdown cleanup and attachment-derived chat-history redaction. Current limits: 4 MiB / 3 pages, two documents per session / sixteen globally, two concurrent parser workers, 30-second extraction and 1 GiB per process tree. Private Windows ACLs, signatures/UTF-8, PDF restrictions, cancellation and source hashes are enforced. No antivirus engine is installed: the demo truthfully uses a **generated synthetic-file hash allowlist**, and unconfigured/unknown screening fails closed. Bounded retry handles a tested Windows terminating-renderer deletion race; all generated temporary upload copies were removed after verification. The allowlist does not authorize general hostile-file or patient ingestion.

**125 focused backend checks passed**, including **26 document cases**, plus **45 frontend checks** including four new attachment/report cases; build/type checking/ESLint, changed-file Ruff and whitespace checks passed. Six actual extraction cases cover TXT, text/scanned PDF, PNG, JPEG and printed prescription PDF. A headless Edge browser demonstrated text-PDF findings/citations, actual scanned-PDF OCR with comparisons withheld, prescription reuse, explicit deletion/history redaction, emergency interruption and empty browser storage. No mocked OCR was used to claim extraction, and no exhaustive regression/OCR benchmark or clinical accuracy campaign was run.

The constitution pin, 60 protected files, ten E4 lineage inputs, archived code and completed E4 checkpoint remain unchanged. No real patient data, real-corpus retrieval, embeddings, model/dependency downloads, live provider calls, existing database writes, human/clinical approvals, commits or pushes occurred. **V0.2 private synthetic functional integration is complete; V0.3 Clinical Intelligence is ready for separately requested synthetic implementation, not started. Stop after V0.2.4.** Broad report layouts/handwriting/languages, open-source/other-platform OCR, real evidence/abbreviation data, clinical validation, hostile-file/crash-recovery hardening and existing authentication/privacy/security/release gates remain open. Earlier statuses remain historical.

## V0.2.3 medication and prescription understanding implemented — 2026-12-15

Owner accepts G at clean revision `078c7705c46672750c61bc5fa215c5e9efcfcda2`. Implemented FR-02's private `MedicationAgent` and read-only medication-reference interface, integrated into the existing LangGraph supervisor, FastAPI chat and single React chatbot. Brand/generic/composition lookup filters strength/form and release modifiers; ambiguity, conflicting details and approximate spellings require confirmation. Reference identity is hash-bound, dated and scoped. The included DEMO-Luma/fictionalin formulations and display-marker properties are explicitly fictional; no real drug identity or clinical fact is asserted.

After identity resolution, general education reuses F, the E5 evidence contract, Gateway and existing citation/qualification renderer. Prescriber intent, personalized dosing/treatment changes and unsupported pair-specific interaction assessments are not inferred. Synthetic prescription text is parsed locally into literal names, strengths/forms, dose and dispensing quantities, frequency, duration and abbreviation tokens. Original lines, offsets, remaining wording and uncertainty are retained; no prescription arithmetic, schedule expansion, correction, approval or release occurs. BD/OD/etc. remain unexpanded pending a permitted verified glossary. Prescription text never reaches the provider. The UI displays reference identity/provenance, confirmation choices, source extracts and clearly separate unverified prescription fields.

**138 focused backend checks passed**, including **38 medication cases**, plus **41 frontend checks** including seven new medication cases. Frontend build/type checking/ESLint, changed-file Ruff and Git whitespace checks passed. A real headless Edge → React → HTTP → supervisor → medication → F/E5-compatible fictional evidence → mocked Gateway → validated UI demonstration passed: ambiguous brand, explicit label confirmation, cited education, literal prescription/BD uncertainty, emergency interruption and empty browser storage. Existing knowledge and medication follow-ups retain separate bounded context. No exhaustive regression, benchmark framework or medical accuracy claim was added.

[Launch examples, reference/licensing assessment and limitations](docs/knowledge/V0_2_3_MEDICATIONS.md). NPPA, IPC/NFI, CDSCO and RxNorm primary reference/rights pages were assessed; no drug dataset, monograph or paid publication was acquired. Real brand/clinical coverage and verified abbreviation expansions require source-specific permission and authoritative versioned data; real acquisition/retrieval/model/provider execution remains separately authorized. Default specialist/real-reference/provider gates remain closed; only the explicit private launcher enables fictional fixtures and simulated staff/MFA. Actor/session/MFA, privacy/profile/consent, emergency, source and no-patient/no-clinical boundaries remain enforced. Existing authentication/privacy/security/release gates remain open.

The constitution pin, **60 protected files**, **ten E4 lineage inputs**, execution code archive and completed E4 result checkpoint remain unchanged. No real-corpus retrieval, embeddings, model downloads, live provider operations, database writes, human/clinical approvals, commits or pushes occurred. **V0.2.3 implementation is complete; ready for V0.2.4 Medical Report Understanding using synthetic fixtures. Stop here.** Image/PDF/OCR and report interpretation have not started; broader accuracy, complex notation, multilingual/accessibility/load and release regression remain deferred. Earlier entries remain historical.

## V0.2.2-G private chatbot integration implemented — 2026-12-14

Continued clean revision `e27d4527aa5dfce00f51883b71dcdbc31b2b56b0`. Connected the existing LangGraph supervisor, F medical agent, E5-compatible retrieval and Gateway to the existing FastAPI chat endpoints and single React chatbot. Trusted application composition enables only current doctor/admin MFA sessions for nonclinical synthetic/reference research. Normal startup leaves medical answering disabled; patient chat retains application help only. No patient profiles, delegated record access, prescriptions or clinical actions were added.

The chat displays validated source extracts, inline citation links, source/version/license provenance, required qualifications, uncertainty/limitations and insufficient-evidence outcomes. Existing bounded session memory, replay/reset and stop/retry controls are retained; narrow follow-ups carry only a trusted topic. Privilege changes discard incompatible history, final delivery rechecks the session/account, cancellation reaches F/E5 and application shutdown closes the retrieval adapter. Medical content is buffered and validated before release; no streaming is enabled.

**149 focused backend checks passed**, including **16 G integration cases**, plus **34 frontend checks** including eight new medical-display cases. Frontend build/type checking/ESLint, changed-file Ruff checks and Git whitespace checks passed. A real headless Edge → React → local API → supervisor → F → synthetic retrieval → mocked Gateway → validated UI smoke passed, including abstention and emergency interruption; browser storage stayed empty. One fictional answer displayed in approximately **0.12 seconds**. This observation does not measure real E5/Groq latency or medical accuracy. No exhaustive regression/benchmark campaign was run.

The explicit loopback demo launcher supplies a ten-minute **simulated staff/MFA session**, fictional evidence and a mocked Groq provider; it needs no database, downloaded models or provider key. [Launch, demonstration and real-execution prerequisites](docs/knowledge/G_CHATBOT_INTEGRATION.md). The existing real E5/Gateway adapters remain available through trusted composition with separate closed execution flags. Real corpus/query/model/provider operations need new owner authorization and bounded budgets, a functioning local Supabase MFA staff session, permitted source/index/model artifacts and supported E5 containment. Staff provisioning/MFA recovery, existing authentication/privacy/security/release gates, independent clinical accuracy, broad accessibility/multilingual/load checks and full release regression remain unresolved/deferred. Answers remain source extracts with candidate evidence; free medical paraphrasing is deferred.

The constitution checksum, **60 protected B2/E3.1/E2 files**, **ten E4 lineage inputs**, archived execution code and completed E4 result checkpoint match their historical pins. No real-corpus retrieval, new embeddings, live provider calls, database writes, model downloads, human/clinical approvals, commits or pushes occurred. **G implementation is complete; stop here.** The private fictional end-to-end PoC is demonstrable; patient-facing/clinical use and release remain disabled. Earlier status entries are historical.

## V0.2.2-F grounded answer layer implemented — 2026-12-14

Continued clean latest E5 revision `3ec6702f67b480e5189f3d55cd4e21d353d6c5eb`. Implemented private `knowledge.answers.MedicalKnowledgeAgent`: a finite LangGraph for question/safety screening, topic/aspect planning, authorized E5 retrieval, whole-context packing, one configurable Gateway Contract 0.1 call and final source/citation validation. `AnswerResult` exposes structured source-attributed statements, verified references/context, evidence availability, uncertainty, limitations, safety outcome, status and sanitized errors. [Interface and G handoff](docs/knowledge/F_GROUNDED_ANSWERS.md).

Reused application token/account/session/MFA policies and existing profile/consent RPCs. Actor scope is rechecked before retrieval, provider dispatch and release; own-profile grants/notices/revisions are checked without adding delegated staff privileges. F remains staff-only for general reference/synthetic research: patient calls, clinical use and staff requests for patient profiles are denied. No profile facts or auth identifiers reach Gateway; the E5 async bridge uses request-local authorization context and cancellation. The existing deterministic emergency interruption bypasses model/graph failures. The patient supervisor remains unchanged and medical capability remains unavailable there.

Grounding is deliberately extractive: the model selects relevant retrieved IDs; Core renders complete source wording plus required qualifications, checking exact text/range hashes and source versions. Fabricated IDs/URLs, unbound medical prose, unsafe instructions and personalized treatment/prescription requests are rejected. Possible conflicting wording, irrelevant/insufficient/oversized context cause abstention; operational failures retain distinct statuses. Candidate evidence is never promoted to clinical validation. Free medical paraphrasing and independent semantic/clinical adjudication remain deferred.

**102 focused checks passed (39 F cases plus existing chat/Gateway tests)**, with synthetic evidence/patients and mocked providers only. Changed-file Ruff lint/format and Git whitespace checks passed. No exhaustive regression or benchmarking framework, actual retrieval/embeddings, live provider calls, downloads, clinical approvals, historical E4/E5 artifact changes, commits or pushes. Feature, real-retrieval and live-provider defaults remain disabled; Groq is available only through the existing Gateway adapter under separate execution authorization.

**F implementation is complete; ready for G's authorized chatbot integration using the typed interface and synthetic fixtures. G has not begun.** G must retain staff/synthetic scope, application authorization/consent checks, final validation before delivery and the closed patient/clinical gates. Real-corpus/Groq smoke, clinical use and broader evaluation require their respective authorization. F06, authentication, privacy/security and release gates remain open.

## E4 completed; E5 retrieval service implemented — 2026-12-14

Continued `d4534bbad3c1ffc119dac8b7b9eef07d772ccf58`. Executed exact continuation `c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62`, `engineering6` / `evaluate`, under its new immutable **21:49:14–22:15:36 IST** window. Completed at **21:52:33 IST**, **199.317 seconds** wall / 195.820 seconds accepted worker time: **54/54 records**, two inherited and 52 new, **40 additional retrieval requests / 80 MiniLM pairs / zero embeddings**. There are 36 candidate-evidence results and 18 index-gap controls; semantic accuracy stays null. Peak executor tree **918,675,456 bytes**, working storage **556,987 bytes**. All limits passed; original deadlines/checkpoints and the 595 passage vectors remain unchanged. [Actual timings](docs/knowledge/E4_EVALUATION_RESULTS.md).

Implemented the private `knowledge.realtime` E5 service: persistent isolated BGE/MiniLM workers, on-demand natural-query encoding, structured/dense/lexical/hybrid and bounded D/E4 multi-query/corrective/decomposition paths, optional reranking, request-local vector/source-load caching, hard timeouts/cancellation, verified lexical/fused-order fallbacks and typed evidence/citation/context output. The trusted host authorizer defaults to denial and is rechecked before dispatch/release. Source/license/permission/generation/index checks remain fresh; no patient/API route, clinical mode or answer generation is enabled. [Interface and operational limits](docs/knowledge/E5_RETRIEVAL_SERVICE.md).

**108 focused checks passed**, including 26 E5 cases and a real synthetic IPC timeout/cleanup check. Changed-file Ruff lint/format and Git whitespace checks passed; no exhaustive regression or benchmark framework was run. E4 source for all 187 execution pins was archived before E5 edits. B2/E3.1 files, old query/result checkpoints, original receipts/deadlines, ten lineage inputs and completed E4 results remain unchanged; E4's final database checks passed and its container was restored to stopped. No additional real-corpus requests, embeddings, model downloads, provider calls, human judgments, clinical approvals, commits or pushes occurred during E5.

Measured E4 medians: structured **1.549 s**, dense **3.206 s**, RRF hybrid **3.409 s**, MiniLM **4.364 s**. Its profile attributes 74.754 s to global authority and 43.116 s wall time to database communication; these are instrumented categories, not an E5 speedup claim. E5 model reuse/invalidation/fallbacks are checked with synthetic dependencies; **real E5 cold/warm latency and combined loaded-model memory are unmeasured** and require a separately authorized run. The existing hard containment is Windows-specific; broader optimization, Linux support, full integration/regression and independent medical accuracy remain deferred.

**Stop at E5 implementation completion. F is ready for grounded-answer implementation against this private evidence interface using synthetic checks; F/G have not begun.** Host application authorization/consent wiring and any real-corpus E5 smoke require their proper scope. F06, authentication, clinical/privacy/security and release gates remain open; patient/clinical deployment is not enabled.

## E4 versioned continuation prepared — authorization pending — 2026-12-14

Continued clean revision `ed69d2ea589aac12d6744cf0eb3ea2a494abf5df`. Added content-addressed manifest selection and minimal inheritance support in the existing E4 runner. The original ten query embeddings and two provisional result payloads remain byte-identical; preparation validated their historical receipts, hashes, runtime/input identities and current permitted source/context. Old receipts prove provenance only and cannot grant new execution permission. Original manifests, checkpoints, receipts and absolute deadlines are unchanged.

**Continuation SHA-256: `c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62`.** Phase `engineering6`, operation **`evaluate` only**: 52 remaining records (34 search results and 18 index-gap controls), at most **44 additional retrieval requests / 80 MiniLM pairs**, **zero new embeddings**. Proposed new execution window **1,582 seconds / 26m22s**; plus the recorded 217.755-second interrupted run this stays below 1,800 seconds. The old deadline is neither extended nor replayed. Retain four model/hash threads, 2 GiB executor-tree memory, 64 MiB new evaluation storage, existing 595-vector index, zero existing database writes, offline execution and INR 0.

**153 focused tests passed**, including 11 continuation checks; changed-file Ruff lint/format and Git whitespace checks passed. Final validation verified 187 current pins, unchanged B2/fourteen E3.1 table fingerprints/595 passage vectors/60 protected files, and unchanged inherited payload/checkpoint hashes. No exhaustive suite, embeddings, retrieval requests or new owner receipt were produced. [Exact proposal and authorization boundary](docs/knowledge/E4_EVALUATION_RESULTS.md). Await owner authorization for this checksum/phase/operation and a fresh immutable start/deadline; no continuation run directory exists. After successful authorized E4 completion, E5 remains next, followed by F and G. No clinical exposure, commit or push.

## Implementation-first PoC — E4 interrupted; E5 blocked — 2026-12-14

Continued clean revision `518bfe7e7670dacfce019c679fbc39ac1ebf62c6`. Updated workspace/Core AGENTS.md and PLAN.md for focused implementation-first checks and a short deferred backlog, retaining constitution v1.1.0, the original roadmap, modular architecture, INR 0 and all safety/release gates. Historical entries remain below.

Executed the owner-authorized exact E4 proposal `37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0`. Separate receipts share start **21:09:01 IST** and unchanged deadline **21:39:01 IST**. **Ten query embeddings / 203 tokens completed**, zero passage embeddings; query operation 164.251 seconds, peak tree memory 1,067,114,496 bytes. Evaluation recorded **2/54 result rows**: fever structured **1.852 s**, dense exact **3.464 s**, five evidence units each, semantic scores null. Only two retrieval requests and zero MiniLM pairs were used. A transient SQLite journal disappeared during storage accounting, terminating the worker at 217.755 elapsed seconds; no successful phase completion exists. [Actual outcome and limits](docs/knowledge/E4_EVALUATION_RESULTS.md).

Fixed the narrow storage-monitor race in the current working tree, with **80 focused tests** and changed-file Ruff checks passing. Missing transient files are skipped; links/reparse points and permission errors still fail closed. No full regression or new accuracy/performance framework was run. The pinned E4 proposal/receipts/checkpoints remain unmodified; original 184-file executable bytes are archived. Fresh read-only preservation checks match B2, fourteen E3.1 table fingerprints, all 595 passage vectors and 60 protected files; container restored to stopped. No additional retrieval, re-encoding, reset, provider call, download, clinical approval, patient exposure, commit or push occurred.

**E4 is incomplete; E5 was not started because its explicit success prerequisite was not met. F is not ready.** The approved checksum pins the old helper, so executing corrected code needs a versioned continuation and fresh owner execution authorization; do not replay old receipts, alter the pinned manifest or reset its deadline. Preserve/reuse the ten completed vectors and partial-result provenance in that continuation. Measured query-batch inference was 0.540 s; its two runtime scans took 19.861 s and two source closures 18.007 s. Other methods, warm interactive operation and E5 improvements remain unmeasured. F06, authentication and clinical/security/release gates remain open. Stop at this actual execution boundary.

## V0.2.2-E4 remediation implemented — execution authorization pending — 2026-12-14

Implemented the owner-authorized F01–F09 remediation from `d44578825be676c8a64923cdb8c96481f4739a13`. Per-child associations, evidence-unit ranking/deduplication, delivered-context coverage, whole-context admission, complete medical-label preflight, typed failures, checkpoint validation and execution resource checks are corrected. All nine methods now share the bounded functional runner, including MiniLM, multi-query, selective corrective retrieval and conservative decomposition. Full runtime/model/cohort checks run at phase boundaries; fresh request-level source, rights, review and database checks remain. [Changes, verification and execution proposal](docs/knowledge/E4_EVALUATION_RESULTS.md).

The historical baseline20 proposal is preserved byte-for-byte and superseded by `engineering6`: four development searches (16–19 eligible indexed units each) and two known index-gap controls, nine methods, 54 result records, at most 46 retrieval requests and 80 reranker pairs. Proposed work is **10 new BGE-small query vectors / 203 tokens, zero new passage vectors**, reusing the existing 595 vectors. Both operations share one immutable **30-minute total deadline**, four model/hash threads, 2 GiB executor-tree memory and 64 MiB working storage per operation. No medical accuracy scoring, patient/application access or database mutation is proposed. Proposal SHA-256: `37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0`.

Verification: **337 affected tests passed; one final full suite passed 956 tests in 41.06 seconds**, including 36 focused remediation cases. Ruff lint/format (169 Python files) and Git whitespace checks passed. Fresh proposal validation verified 184 current pins; all 156 historical pins, 60 protected files, B2 fingerprints, fourteen E3.1 table fingerprints and 595/595 database/checkpoint vectors remain unchanged. Historical audit receipts were not rewritten; the container is restored to stopped. No real embeddings, retrieval/evaluation queries, model downloads, provider calls, human judgments, clinical approvals, commits or pushes occurred.

**Stop at execution authorization.** No owner execution receipt exists. Owner approval must bind the proposal checksum and both `engineering6` operations (`query_embeddings`, `evaluate`) to the same start/deadline; either operation remains separately denied without its receipt. Independent adjudication remains required for any later medical accuracy evaluation. M3/Qwen passage indexes remain unimplemented and outside this experiment. F06, authentication, clinical/security/release gates remain open; E5/F/G have not begun. Earlier entries below describe historical states, not current executable proposals.

## V0.2.2-E4 independent technical review — HOLD — 2026-12-14

Reviewed committed revision `3980b805ca14582752cb67793613e88396011c8e` without changing its implementation or proposal. [Independent technical review](docs/knowledge/E4_INDEPENDENT_REVIEW.md) records findings, method readiness, resource-budget assessment and the recommended execution sequence. **Do not authorize the current baseline20 accuracy experiment.** Its twenty single-template questions have at most four indexed evidence units each, with two empty scopes; independent judgments are absent. Additional output/projection, judgment preflight, structural-failure scoring, checkpoint and execution-isolation gaps require remediation review. Optional real ablation/model-index executors remain incomplete.

Fresh review verification passed 194 existing E4/C/E3 tests. All 180 current implementation pins, 156 preserved historical pins and 60 protected files match. A fresh read-only audit matched B2, fourteen E3.1 table fingerprints and all 595 database/checkpoint vectors; historical receipts were not rewritten and the container was restored to stopped. Synthetic probes exposed cases absent from the passing tests. No implementation fixes, real embeddings, medical evaluation queries, human/clinical adjudication, external calls, downloads, index changes, E5/F/G, commits or pushes occurred. F06 and all prior gates remain open. Stop for owner authorization of any next scope.

## V0.2.2-E4 preparation completed for owner review — 2026-12-14

The owner accepted E3.1 execution at `93c17ad`. E4 adds an evaluation layer over existing E2/C/D components: strict relevance metrics, partition/source-version isolation, independent review forms, three pinned-model query profiles, read-only E4 authorization and twelve-stage latency instrumentation. All nine retrieval comparisons have deterministic synthetic verification; optional real ablation/model-index executors remain separately gated. [Results and exact authorization boundary](docs/knowledge/E4_EVALUATION_RESULTS.md).

The inherited 320 questions remain unchanged and null-labeled. Their 16 templates, 63 source families, eight unavailable frozen cells and lack of independent relevance/leakage adjudication limit medical accuracy claims. The new blinded packet covers all 808 associations, with all 124 safety associations first; 40 supplemental query proposals are separate and excluded from the initial experiment. No independent or clinical labels were assigned and no technical decisions were applied.

The initial proposal generates at most 20 new BGE-small query vectors / 362 tokens, zero passage vectors, followed only under separate approval and independent adjudication by 100 read-only comparisons. Original E3.1 implementation bytes/pins, executable, approval, expired deadline, vectors, bindings, checkpoint, database and results are preserved. E4 intentionally invalidates E3.1 current-tree pin equality; the old validator remains fail-closed, with separate historical archive/Git verification. [Historical reference](data/evaluation/e4/e31-reference.json).

**920 backend tests (102 new E4 cases), 81 disposable PostgreSQL scenarios, Ruff lint/format and Git whitespace checks passed.** B2 and fourteen E3.1 table fingerprints match before/after; all 595 database/checkpoint vectors, 60 protected files and 156 historical implementation pins are unchanged. Final proposal SHA-256: `4923f7eb55ec2a3a440dcad8651276e5b12f6a93c38369bff8260a6922918549`. No E4 medical evaluation queries or real embeddings, model downloads, publisher/Groq/provider calls, generated medical answers/facts, real patient data, application integration, automatic approval, E5, commits or pushes occurred. Frontend is unchanged. F06, authentication and every clinical/security/release gate remain open. Stop for owner review.

## V0.2.2-E3.1 owner-approved execution completed - 2026-12-14

All four explicitly authorized scopes for executable `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96` completed from pinned implementation `e7d9788` in **44.243 minutes / 2,654.577 seconds**, under the original shared 90-minute deadline. Actual run: 2026-12-13 23:29:32 to 2026-12-14 00:13:47 IST; unchanged deadline 2026-12-14 00:59:32 IST. No manifest/source/runtime changes, deadline reset/extension, downloads, provider calls, repeated vector generation, commits or pushes. [Actual execution report and receipts](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md)

Generated and verified **595 new embeddings / 138,230 input tokens**, zero reused and zero new query embeddings. Embedding phase: **27.390 minutes**, delivered throughput **0.362054 vectors/s / 84.112 tokens/s**, including all verification/startup/checkpoint overhead. Peak observed parent/worker memory: **1,064,116,224 bytes / 1,014.820 MiB**; working directory **1,291,887 bytes / 1.232 MiB**. All existing limits were respected.

Staged 124 documents, 500 sections, 391 parents, 595 vectors and 1,422 child/association bindings / 2,720 context rows. The exact candidate index is persisted active only in `ezcare_e3_experiment`; 118 documents have searchable children. Database size after execution: **22,894,259 bytes / 21.834 MiB**; actual vector payload **918,680 bytes**. All 595 database/checkpoint identities and all 1,422 context bindings passed the final audit.

**8/8 actual smoke lookups returned candidate evidence.** Structured lookup latency was 1.230-1.290 seconds; scoped dense/lexical/hybrid latency was 59.216-60.901 seconds including full integrity/source checks and passive observation. No failed phases or smoke outcomes. Fever lexical returned two candidates against the maximum of three, with an explicit insufficiency diagnostic; no substitute evidence was fabricated.

All B2 baseline fingerprints and all 808 pending technical decisions are unchanged. Existing coverage gaps and independent relevance/leakage review gates remain. The verification container was returned to its initially stopped state while preserving candidate index/checkpoint data. Clinical/application retrieval remains disabled; F06, authentication and every clinical/security/release gate remain open. No E4 work began. Stop for owner review of this execution.

## Verified 90-minute resource amendment - historical pre-execution state

Resumed from `f2da1e8`; the owner accepted the implementation/final verification and requested a revised authorization proposal. Executable SHA-256: `d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96`. Full source/model/runtime/code validation passed with 156 implementation pins. The previous `93c9c15f...` executable and historical `7bc8fa30...` preparation are preserved byte-for-byte. No old authorization or checkpoint is transferred. [Final amendment evidence and exact owner request](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md)

Versioned amendment `ezcare.resource-budget-amendment.e31.1` changes **only the cumulative deadline, 30 to 90 minutes**. The 124-source / 595-child / 138,230-token cohort, Layout C, pinned BGE-small/runtime, four CPU threads, batch size 16, 2 GiB memory, 256 MiB database, 512 MiB working storage, 918,680-byte vector payload and zero downloads/network are unchanged. No further performance refactoring was performed. The accepted 40-50-minute workflow estimate is below the proposed maximum; actual medical execution remains unmeasured.

Deadline enforcement now covers post-batch validation/checkpoint transactions, final staging validation, activation/rollback database transactions and every smoke result including the last retrieval. Later phases require the existing same-checksum deadline and cannot mint a replacement. The explicit additive SQL amendment was applied only to the exact unused experiment; no reset or active-run migration is permitted.

**818 backend tests (40 new), Ruff lint/format, 30 + 27 + 24 PostgreSQL scenarios and one additional actual post-operation transaction rollback probe passed.** All B2 fingerprints match the preserved baseline. The experiment retains zero manifests, approvals, indexes, vectors and active indexes. Frontend remains unchanged with the accepted revision's 26-test/lint/type/build evidence retained.

No medical embeddings, activation, real owner execution approval, downloads, network/provider calls, clinical retrieval, E4, commits or pushes occurred. All 808 technical decisions remain pending. F06, authentication and every clinical/security/release gate remain open. Stop at the separate owner-approval boundary for this exact new checksum and scopes.

## Accepted 30-minute E3.1 proposal at f2da1e8 - historical verification

Resumed from `1f1506a` without repeating the completed implementation. The final executable passed full source/model/runtime/implementation validation in **22.278 seconds**. Exact file/canonical SHA-256: `93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e`; 153 implementation pins, 24,639 runtime files / 749,437,678 bytes. The old `41d2844...` executable is preserved and superseded. No real execution approval exists. [Final results and exact authorization request](docs/knowledge/SELECTIVE_INDEX_EXECUTION_RESULTS.md)

The final B2 active-index/authority and all document/section/parent/child/vector fingerprints match the preserved baseline. **778 backend tests (65 E3.1 cases)**, Ruff lint/format and **30 + 27 PostgreSQL scenarios** passed. Synthetic SQL rolled back; the experiment retains zero manifests, approvals, vectors and active indexes. Frontend is unchanged; the accepted revision's 26-test/lint/type/build result is retained, not reported as rerun.

Measurements demonstrated the prior 116 full hashes alone required over 62 warm minutes. Equivalent four-queue hashing, worker pre/post receipts, request-local source deduplication and complete batch/document dependency closures reduce redundant work while retaining fresh authority, individual permission checks and full-cohort boundaries. The unchanged runtime digest matches. Updated hashes took 12.043-15.508 seconds; separate fixed nonclinical worker probes took 39.147 / 7.021 / 7.278 seconds with vectors discarded.

**The 30-minute completion gate is not passed.** The 595-embedding phase is estimated at 29.23-33.73 warm minutes; the full staging/activation/smoke workflow roughly 40-50 minutes. These are estimates, not medical execution measurements. The 30-minute cumulative deadline remains unchanged and cannot reset on resume. Any exact owner approval would permit only a bounded attempt that may expire incomplete; no claim of full-workflow feasibility is made.

The validated proposal retains 124 sources, 118 documents with children, 595 children, 138,230 tokens and 1,422 association bindings, with every prior coverage gap. All 808 actual decisions remain pending. No medical embeddings, activation, downloads, publisher/provider calls, source-rights changes, clinical retrieval, chatbot integration, E4, commits or pushes occurred. F06, authentication and all security/release gates remain open. Stop at owner review.

## V0.2.2-E3 preparation ready for owner review — 2026-12-13

The owner accepted E2 at `11b2135`. E3 investigated all **808 associations**, prioritizing **124 safety mappings / 106 spans**. Automated findings remain separate from the retained 20 and additional 12 source-inspection proposals: **15 proposed rejections / 17 context-required proposals**, with zero applied owner decisions or clinical approvals. [Findings and measured proposal](docs/knowledge/SELECTIVE_INDEXING_RESULTS.md)

Shared operation-specific eligibility protects structured lookup and the E3 adapter over the existing C retrieval service. Candidate, technical and unavailable clinical modes remain distinct. Current A4, exact source/rights/section/context checks and fresh final revalidation are retained. Patient education, verified Indian knowledge, real verified synonyms and Hindi/Tamil coverage remain unavailable.

The A/B/C dry runs produced **6,112 / 735 / 595 children**. C is proposed for offline research with complete recorded context dependencies and explicit oversized-unit gaps. Manifest SHA-256: `7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327`. All real execution flags remain false. The separate `ezcare_e3_fixture` database reuses B2 migrations and scoped roles; 30 rollback-only SQL scenarios passed. No fixture vector/index is retained.

Verification passed **713 backend tests (71 new E3 cases)**, **26 frontend tests**, Ruff lint/format, ESLint, TypeScript and build. Common structured lookup across 20 topics measured P50 3,968.888 ms / P95 4,274.131 ms on this run; checks remain uncached across requests. The question suite contains 320 unadjudicated questions, 72 development / 52 frozen source documents, and independent leakage/relevance review gates before E4 scoring or tuning.

No publisher/provider calls, real vectors, medical activation, chatbot integration, E4, commits or pushes occurred. F06, authentication and all clinical/security/release gates remain open. The five India proposals and NLM draft are unchanged and unsent. Stop after E3 preparation for owner review.

## V0.2.2-E2 ready for owner review — 2026-12-13

The owner accepted E1.2 at `a5a3f9d` and authorized the local structured engine. E2 imported **396 source-pointer records from 124 documents and 808 focus/aspect associations**, with 100 catalogue topics, 20 populated focus views, 180 automated candidate cells and zero verified medical aspects/synonyms. Related, non-equivalent catalogue links remain distinct. No patient-education or Hindi/Tamil coverage was claimed. [Actual results](docs/knowledge/STRUCTURED_KNOWLEDGE_RESULTS.md)

All 396 required contexts validated against current A4/source authority. At the default evaluation budget, 179/180 aspect cells returned complete source context; one safety cell reported insufficiency. The priority queue contains 124 warning/precaution associations covering 106 spans. Source inspection produced ten proposed rejections and ten context-required proposals, requiring owner adjudication; **all 808 actual decisions remain pending** and clinical approvals remain zero.

Versioned pointer contracts, deterministic topic/synonym/aspect/source/version/collection lookup, aspect-aware ranking, explicit missing evidence, revision-bound technical review and lifecycle invalidation are implemented. Lookups perform fresh initial/final authority and source checks and never reconstruct held context from cached excerpts. Source integrity remains separate from semantic relevance and clinical applicability.

Verification passed **642 backend cases (67 new E2 cases)**, **26 frontend cases**, Ruff lint/format, ESLint, TypeScript and build. Forty lookups over all 20 focus views measured complete P50 1,318.270 ms / P95 1,497.905 ms; fresh authority dominates. SQLite registry size is 3,149,824 bytes. Historical dense timings are reported with cohort/query limitations and no new embedding generation. B2 document, section, parent, child and vector fingerprints and A4 authority are unchanged.

No publisher requests, correspondence, provider calls, generated medical answers, embeddings, real vector writes, active B2 changes, chatbot integration, E3, commits or pushes occurred. The five India proposals, consolidated NLM draft, F06, authentication, clinical and release gates remain open. Owner review is the next step.

## V0.2.2-E1.2 ready for owner review

Offline recovery from `f1016fd` rechecked all **25,595** previously metadata-eligible records against current A4/current-source authority. **21,925** retained permitted body passages after existing gates; **3,666** individual-narrative/quotation records and four records without permitted passages were excluded. Actual selection contains **124 documents and 396 exact source-span candidates across 20 focus views**: 60 guidelines, five textbook records and 59 review articles. Professional references: 65; biomedical research: 59; patient education: zero. [Measured report and source-span matrix](docs/knowledge/EXISTING_CORPUS_RECOVERY_RESULTS.md)

All 180 focus/aspect cells have automated candidates, including 43 warning and 68 precaution spans; independently reviewed coverage remains zero. The India inventory separates 924 affiliation, 358 population-wording, 315 location-wording and two guideline-jurisdiction candidates, with zero verified clinical applicability. No Hindi/Tamil translation provenance was established. Five source-specific proposals and one consolidated unsent NLM draft await owner review.

The five acquisition review findings have targeted fixes and synthetic regressions: exact licences/conflicts, aggregate staging/canonical storage, durable conservative transfer charges, process-bounded DNS/socket/reading cancellation and immutable manifest authorization. Legacy receipts are offline-only. Verification passed **575 backend cases (56 new E1.2 cases)** and **26 frontend cases**, plus lint/format/TypeScript/build. The complete scan took 1,596.559 seconds; finalization took 17.844 seconds. Current source-span verification passed. Active A4 authority and the B2 manifest, all data fingerprints and every vector fingerprint are unchanged.

No publisher requests, source activations, embeddings, new real indexing, clinical approval, chatbot integration, E2, commits or pushes occurred. Patient-education rights, F06, authentication and all security/release acceptance gates remain open. The selected cohort is an unactivated proposal for owner review.

## Current E1 acquisition outcome — 2026-12-12

**Initial authorized batch executed; eligible patient-education objective blocked.** Three SA publications were retained once as raw HTML (194,286 bytes). All conflict with the site's CC BY 4.0 notice because their own metadata declares BY-NC-ND; no permissive resolution was applied. NZ robots disallows this crawler, and Wayne's separately approved exact PDF redirect returned 403. New normalized documents and eligible offline-index candidates: zero. [Full results](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

Government: 16 requests / 3,015,417 response-body bytes. Wayne: 3 requests / 2,079 bytes. Both stay within separate owner budgets. Existing 4,258 NLM and 22 NIH holds remain. Source-linked topics stay 93/100; eligible topics, reviewed warning/precaution aspects, Hindi, Tamil and India-applicable evidence stay zero. No embeddings, new index rows, chatbot integration or E2.

Verification passed 519 backend tests (44 new), 26 frontend tests, Ruff lint/format, ESLint, TypeScript and build. The existing 200-document B2 pilot, its active authority, all 6,678 vector values and other recorded fingerprints are unchanged. New source entries remain disabled; metadata and E review records do not authorize runtime retrieval. F06, authentication/security hardening, clinical review and release acceptance remain open. No commits or pushes.

- **Complete** — Harness approved and Constitution v1.1.0 ratified. The PRD and SDD set V1.0 clinical execution to sandbox-only and live healthcare discovery to read-only.
- **Stage 1 accepted** — The owner accepted the local FastAPI and React scaffolds based on the implementation report. [Implementation report](docs/IMPLEMENTATION.md) · [Local setup](README.md#local-setup-on-windows-powershell)
- **Stage 2A approved** — The owner approved five Core tables, append-only consent, caller JWTs through Supabase RPCs, owner-operated provisioning, TOTP recovery, PostgreSQL 17/pgvector and local CLI-managed Docker. Exact infrastructure versions were approved subject to verification. [Database design](docs/DATABASE_DESIGN.md) · [Threat model](docs/THREAT_MODEL.md)
- **Stage 2B.1 accepted** — The owner accepted the implementation report and the resolved infrastructure versions and digests. [Verification](#stage-2b1-verification-on-2026-12-07) · [Windows runbook](README.md#local-database-on-windows-powershell)
- **Stage 2B.2 ready for owner review** — The approved receipt table, transactional RPCs and named operator operations are implemented. Privileged factor changes use the operator recovery boundary. [Verification](#stage-2b2-verification-on-2026-12-08)
- **Stage 2B.2-R pending independent re-review** — The remediation closes unbound privileged operations and records the remaining proof, log privacy and verification gates. [Finding matrix](#stage-2b2-r-remediation)
- **Stage 2B.3 implementation accepted** — The owner accepted the local synthetic authentication and application shell on 2026-12-09. Infrastructure and authentication security acceptance remain deferred to Core hardening. [Plan](PLAN.md#stage-2b-implementation-acceptance-criteria)
- **Stage 3 verified locally** — Core passed the editable and exact-wheel Gateway checks with mocked responses. The live smoke and official package release remain separate gates. [Verification](#stage-3-gateway-integration)
- **V0.1 functional implementation accepted** — The owner accepted Core and Gateway integration for synthetic development. F06 and the remaining security and release acceptance gates stay open. [V0.1 exit gates](PLAN.md#stage-2b-implementation-acceptance-criteria)
- **V0.2.1 accepted** — The owner accepted the chatbot and supervisor for local synthetic development and authorized V0.2.2-A. [Chat verification](#v021-unified-chatbot-and-supervisor)

## Stage 1 verification on 2026-12-07

| Check | Result |
| --- | --- |
| Backend on Windows with Python 3.13.17 | 21 pytest cases passed. Ruff lint passed and all 10 Python source and test files passed the formatting check. |
| Frontend on Windows with Node.js 26.14.0 and npm 11.21.3 | 6 Vitest cases passed in one file. ESLint, strict TypeScript and the Vite production build passed. |
| Local browser smoke | Headless Microsoft Edge reached the API from the Vite development origin. With the API stopped, keyboard retry showed the unavailable state. After restart, keyboard retry restored the connected state. The sandbox label remained visible, the 375 px viewport had no horizontal overflow, and the production preview connected to the same API. |
| Dependency and Git checks | Verified locked Python and npm installs. Checked Git ignore rules for local environment files, virtual environments, caches, installed packages and generated output. Both lockfiles and environment templates are eligible for Git. |

The first package install requires access to PyPI and npm. Browser verification covered Edge keyboard interaction and the mobile-width smoke case. Cross-browser and screen-reader coverage remain open. Full V0.1 boundary verification spans Stages 2B and 3.

## Stage 2A verification on 2026-12-07

- Reviewed workspace and Core instructions, the canonical product, design and release documents, Core and gateway V0.1 contracts, and the Stage 1 source, tests and dependency locks. The Constitution SHA-256 matches the workspace pin.
- Observed Python 3.13.17, uv 0.13.13 through the Python module, Node.js 26.14.0 LTS and npm 11.21.3 through `npm.cmd`. Docker, Supabase CLI and `psql` were unavailable on PATH and Docker/Supabase were absent in the additional paths checked. WSL readiness and the candidate stack's runtime compatibility remain unverified. [Local stack inspection](docs/DATABASE_DESIGN.md#local-setup-and-test-data)
- Confirmed HTTPX2 2.18.1 is a deliberate development dependency consumed by Starlette 1.10.0's TestClient. Node.js 26 matches frontend engine requirements and the recorded Stage 1 run. Stage 2A verification covers the reviewed source, documentation and tool metadata. Infrastructure and database acceptance tests remain Stage 2B evidence. [Dependency review](docs/DATABASE_DESIGN.md#stage-1-dependency-review)

## Stage 2B.1 verification on 2026-12-07

| Check | Result |
| --- | --- |
| Windows and services | Windows x64 with WSL 2 Linux containers, Docker Engine 29.10.1 and official Supabase CLI 3.5.0 passed. PostgreSQL 17.12, Auth v2.199.0, PostgREST 16.6, pgvector 0.8.2 and the Mailpit/Kong image digests were verified against the images in use. [Resolved infrastructure](docs/IMPLEMENTATION.md#resolved-infrastructure) |
| Network exposure | Both unwrapped CLI startup modes showed wildcard listeners and were stopped. The Core launch path explicitly binds Docker-published ports to `127.0.0.1`. Docker and Windows checks confirmed three loopback listeners on both stacks. Unneeded services were disabled and a synthetic six-digit OTP was captured in Mailpit. |
| Clean migration and replay | Both versioned migrations applied to an empty disposable database and replayed after a guarded local reset. The verification tool refused a reset with no disposable ID and refused the development project ID. The development startup, migration listing, verification and shutdown commands also passed. |
| Access and credentials | SQL verified the five-table inventory, fixed vector distance, constraints, dedicated owner, forced RLS, absent policies and denied grants as `anon`, `authenticated`, `service_role` and `authenticator`. The table owner was also denied rows with forced RLS. PostgREST denied `accounts` in the empty API schema (404) and the private schema (406). JWKS exposed only the public signing key. Generated elevated credentials were absent from application source, templates and the frontend build. SQL fixtures rolled back. |
| Stage 1 regressions | 21 pytest cases and 6 Vitest cases passed. Ruff lint/format, ESLint, TypeScript and the production build passed. Headless Edge confirmed dev connectivity, keyboard recovery, the sandbox label at 375 px and production preview connectivity. |

## Stage 2B.2 review on 2026-12-07

The owner subsequently approved the consent design amendment. The original schema stored operation IDs only on `grant` and `revoke` transition rows. A duplicate grant with a new ID could succeed as a no-op while consent was active. The same ID could then be misread as a fresh grant after revocation. The amended design stores accepted no-ops as receipts and uses the latest receipt revision to reject previously unseen requests based on an older decision. [Consent design](docs/DATABASE_DESIGN.md#consent-transactions-and-audit-for-stage-2b2)

| Check | Result |
| --- | --- |
| Windows Docker wrapper | 7 of 8 probes passed against a stub executable. Both supported `create` publish forms were rewritten to `127.0.0.1`. Invalid, attached, publish-all and explicitly addressed mappings were rejected within `create`. The wrapper propagated a child mapping failure with no retry. It forwarded a publish request outside `create` unchanged. The probe opened no listeners. Close this command-handling gap before the disposable integration run. |
| Pinned Auth source | TOTP verification associates a factor with a session and records an authentication method timestamp. Unenrollment downgrades sessions associated with the removed factor. The inspected path does not enforce account-wide invalidation of pre-change privileged sessions. Prove the required behavior with two factors and real sessions, including fresh step-up on a downgraded session, or require operator-mediated invalidation before exposing privileged operations. [TOTP verification](https://github.com/supabase/auth/blob/v2.199.0/internal/api/mfa.go#L637-L683) · [Factor downgrade](https://github.com/supabase/auth/blob/v2.199.0/internal/models/factor.go#L421-L435) · [Session scope](https://github.com/supabase/auth/blob/v2.199.0/internal/models/sessions.go#L330-L332) |
| Existing regressions | 21 pytest cases and 6 Vitest cases passed. Ruff lint and format, ESLint, TypeScript and the Vite production build passed. |
| Stage 2B.2 integration | 0 real Auth or database integration cases run. No temporary stack was started. Migration replay, effective database privileges, cutoff precision, protected races, audit atomicity and runtime credential and log checks remain pending. |

These findings are the baseline from the first review. Stage 2B.3 has a separate implementation gate. [Acceptance criteria](PLAN.md#stage-2b-implementation-acceptance-criteria)

## Stage 2B.2 verification on 2026-12-08

| Check | Result |
| --- | --- |
| Database integration | 77 cases passed in the complete disposable run. Two supplemental cases passed for exact operator proof issuer validation and direct additional-factor denial below Auth's factor limit. Two short-token cases passed for an expired, locally issued access token with a live session and for a malformed bearer. |
| Data boundary | Verified effective grants and forced RLS on six Core tables, fifteen invoker RPCs, patient isolation, direct Data API denials, trusted role assignment, append-only receipt and audit permissions, and sanitized service logs with synthetic canaries. |
| Consent and audit | Verified accepted no-ops and replay before and after revocation and re-grant, operation ID conflicts, patient scoping and rejection of the unsupported scope. Verified concurrent duplicates, delayed unseen decisions, rollback on receipt and audit failure, and a queued fixture read that rechecks consent after revocation. |
| Privileged access | Verified named database operator authentication, competing admin bootstrap, `aal1` denial and scoped `aal2` access, microsecond cutoffs, recent TOTP independent of refresh, and a protected mutation queued behind suspension. Two different TOTP factors backed active sessions. Recovery cut off both, blocked direct factor changes, required Auth session revocation before removal, then required a new verified factor and new OTP/TOTP to resume. Ordinary admin reinstatement could not bypass recovery. |
| Infrastructure | The original foundation, ordered upgrade, fresh application of all nine migrations and guarded reset/replay passed against the locked Windows stack. Docker and Windows listeners were confined to loopback. The three disposable projects created for this work were stopped and their database volumes removed. |
| Offline regressions | 58 pytest cases passed, including 21 existing backend cases and 37 Docker wrapper cases. Ruff lint and formatting passed. Six Vitest cases passed, along with ESLint, TypeScript and the Vite production build. |

Self-service additional-factor enrollment and verified-factor removal remain closed for privileged accounts. The pinned Auth handlers enforce session assurance and give PostgreSQL no proof of the incoming bearer's assurance. The Stage 2B.2 database boundary therefore requires an operator-led reset after suspension and Auth-wide session revocation. The integration test used a real global Auth logout to verify revocation and an isolated owner database session to exercise factor removal. Stage 2B.3 still owns the normal Auth administration workflow, FastAPI and browser authentication, and review of a safe self-service factor management path. [Threat model](docs/THREAT_MODEL.md#privileged-mfa-policy)

The only released consent purpose is `synthetic_record_storage_and_access`. The integration verified denial of another purpose and independent operation IDs across patients. A second accepted purpose and persistent cache or delivery paths remain future scope. [Database design](docs/DATABASE_DESIGN.md#consent-transactions-and-audit-for-stage-2b2)

## Stage 2B.2-R remediation

Independent review findings, remediation and evidence recorded on 2026-12-09.

| Finding and severity | State | Root cause and remediation | Changed files and regression | Actual verification and remaining limits |
| --- | --- | --- | --- | --- |
| F01 High | Fixed | Container-loopback HBA trusted the supplied operator name. The launcher installs explicit named-login SCRAM rules, rejects the socket route and the database derives attribution from authenticated identity. The ordinary operator client connects from the host. | `prepare_local_supabase.py`, `operate_local_database.py`, migration `01000`. The real database runner checks invalid credentials, alternate login and audit attribution. | Missing and wrong passwords, another operator's password and local sockets were denied. Two authenticated TCP operators produced distinct audit references. The Windows host command requires `psql.exe`. The authentication test used the installed container client against the same PostgreSQL SCRAM rules. Docker and superusers remain trusted. |
| F02 High | Fixed | Empty input previously selected development. Mutating verification uses the mandatory disposable resolver and verifies configuration, labels, ports and mounted volume before writes. | `prepare_local_supabase.py`, both verification runners and `test_disposable_target.py`. | Invalid arguments, missing markers and mismatched project or ports were rejected in offline tests. Live runs passed the pinned disposable identity checks. |
| F03 Medium | Partially fixed | Provisioning now requires the single verified TOTP factor before promotion. The factor mutation guard and provisioning serialize on the target identity. The role transition invalidates all prior sessions for Core access. | Migration `01100`, the local signed verifier and Auth integration. | Doctor provisioning and first admin bootstrap now use signed proof. Additional and replacement enrollment for privileged accounts remain closed. Pinned Auth does not bind replacement enrollment to the authorized session at the factor mutation. |
| F04 Medium | Blocked | Pinned Auth includes email addresses in its operational audit payload and its persisted Auth audit table. Its logging controls adjust level and destination, and the database switch does not change emitted event fields. | `verify_database_operations.py` checks actual service logs and counts identifying Auth audit rows without emitting their values. | Both raw sinks failed the enhanced canary check. The pinned managed CLI exposes no supported field redaction that can retain the required redacted security events and prevent raw retention. The applied configuration still uses the original service. [Pinned audit implementation](https://github.com/supabase/auth/blob/v2.199.0/internal/models/audit_log_entry.go#L109-L175) |
| F05 Medium | Fixed | An advisory lock alone allowed stale transaction visibility. A partial unique audit index enforces one initial bootstrap event. | Migration `01000` and concurrent audit-insert test. | Exactly one attempt committed at READ COMMITTED, REPEATABLE READ and SERIALIZABLE. This verifies the uniqueness invariant. Re-run end-to-end competing provisioning after proof approval. A later admin replacement has a distinct audit event. |
| F06 Medium | Open for database-owner isolation | The owner-approved local component independently authenticates the named operator, verifies pinned ES256 proof, obtains the Auth identity and calls the exact operation through a separate owner-only SCRAM login. The database rechecks the live proof and deadline after taking locks. | Migration `01100`, `operate_local_database.py`, end-to-end direct SQL denials and signed proof tests. | Both privileged provisioning operations passed the signed-proof checks. A successful role transition atomically advances the cutoff and prevents a replay. The legacy SQL grants remain revoked. The database bootstrap lifecycle remains blocked. Recovery completion remains unavailable under F03. |
| F07 Medium | Fixed | CLI 3.5.0 invokes `volume rm -f`. The wrapper admits the exact verified disposable target during guarded reset, with scoped cleanup on interruption. | `LoopbackDocker.cs`, `prepare_local_supabase.py`, `verify_local_supabase.py`, `test_loopback_docker.py` and `test_disposable_target.py`. | All ten migrations replayed through the guarded reset. Locked image digests and Windows and Docker loopback listeners passed. The interruption test verifies the cleanup call and target through fault injection. |
| F08 Medium | Fixed | An implicit temporary schema could precede `pg_catalog`. The released definer paths explicitly put `pg_temp` last. Runtime roles lack permanent CREATE in the tested Core and Supabase schemas. | Migrations `01000` and `01100`, temporary-domain and effective privilege checks in the integration runner. | Application, named operator and verifier connections with an identically named temporary domain preserved authorization. Catalog tests verified effective TEMP, schema CREATE, proof-executor membership and definer paths. |
| F09 Low | Fixed | Separate snapshots could combine inconsistent authorized reads. Stable functions share the query snapshot for account, consent history and consent state. Mutations recheck authorization after their lock wait. | Migration `01000` and concurrent account and consent read regressions. | Promotion exposed patient state or denial for the old bearer. Queued suspension returned active state before commit and denied afterwards. Concurrent consent history and state remained coherent. Both fixture-write orderings passed. |

The migration `01000` run passed 67 authorization and behavior checks before the Auth log gate failed. A second disposable stack passed the foundation SQL suite, populated historical consent upgrade and two short-token checks. The populated upgrade preserved both historical operation IDs, transition links, timestamps and contiguous revisions. Historical provisioning and recovery assertions remain in the runner. [Historical seed](supabase/tests/historical_receipts_seed.sql) · [Backfill assertions](supabase/tests/historical_receipts_verify.sql)

The migration `01100` run passed 91 database and Auth checks before the retained-log assertion failed. The Auth service log matched a synthetic privacy canary, and `auth.audit_log_entries` retained 52 identifying rows from the fixture. The eleven-migration clean install and guarded replay passed on the pinned local stack, including image and listener inspection. The database retained six private forced-RLS Core tables and fifteen application invoker RPCs. Offline verification passed 77 pytest and six Vitest cases, Ruff, ESLint, TypeScript and the frontend build.

The runner used the same owner proof code, built-in Node crypto and separate SCRAM sessions as the operator CLI. It used the pinned container's `psql` client because the Windows host client was unavailable. The Data API accepted the re-signed positive control and rejected nine locally signed issuer, audience, type or assurance cases. Two concurrent real bootstrap requests produced one committed admin and audit event at READ COMMITTED. The prior audit-index invariant checks at REPEATABLE READ and SERIALIZABLE remain valid. The verified provisioning function deliberately requires READ COMMITTED for post-lock checks.

Recovery checks exercised an attributed hold, two cutoff-denied sessions, denial of real Auth-admin factor deletion while sessions remained, real user-scoped global logout, Auth-admin factor deletion after revocation, and denial of replacement and completion. The pinned admin routes offer factor removal and metadata updates. The user global-logout test uses the target's bearer. Owner-admin revocation and safe replacement enrollment and reinstatement remain unverified and unavailable through Core. [Pinned Auth routes](https://github.com/supabase/auth/blob/v2.199.0/internal/api/api.go#L350-L378)

The owner provisionally accepted F01, F02, F05 and F07 and approved the owner-only local verifier. The owner runs the tooling from an isolated OS session with a trusted checkout, pinned project configuration, Node runtime and PostgreSQL client. The infrastructure administrator, database superuser, migration owner and isolated Auth administrator remain trusted. A named operator has no executor membership or access to the verifier password. The recovery hold remains a containment operation. Independent re-review remains a release acceptance gate.

The final credential scan found zero matches in 64 Git-eligible files. All remediation test projects were removed after confirming the absence of their containers, volumes and networks. The populated upgrade used an eight-second bearer lifetime in its copied disposable configuration. Verification used the disposable projects exclusively.

## Stage 2B.2-R focused closure

The owner approved deferral of full privileged MFA recovery beyond V0.1 and a restricted exception for synthetic identity audit fields in Auth output and `auth.audit_log_entries` on owner-controlled disposable stacks. Preserve initial provisioning, existing OTP/TOTP access, suspension and the recovery hold. Factor loss can permanently lock out a synthetic identity, including the sole administrator. Reconstructing a disposable sandbox creates new identities.

| Closure item | State and evidence |
| --- | --- |
| F06 · database-owner isolation | **Blocked.** Pinned stable CLI 3.5.0 hardcodes the PostgreSQL owner password in its database container specification and in its local bootstrap connection URL. The managed setup uses the published database port before the Core HBA rules install. The prior review confirmed the role can assume Core owners and has `CREATEROLE` and `BYPASSRLS`. A supported owner-exclusive lifecycle remains unresolved. Automatic approval review rejected the proposed launcher patch because it disabled shared workflows and changed disposable volume-deletion behavior. The lifecycle guard was not applied. |
| F04 · SQL credential retention | **Remediated in fixture creation and verified on disposable PostgreSQL.** Both login types use client-side SCRAM through `psql \password`; the session suppresses verifier retention before provisioning. Disposable configuration suppresses SQL error statements and utility tracking, with additional Auth/PostgREST statement tracking restrictions. Retained SQL canaries and PostgreSQL stderr are now checked separately. Full-stack Auth and PostgREST evidence remains pending. |
| F04 · synthetic audit exception | **Content verifier added.** The original privacy assertion and its prior result of 52 identifying Auth rows remain recorded. The amended test checks generated identities, nested Auth fields, ordinary direct table access and prohibited canaries without printing values. Owner-only access, complete amended-policy verification and teardown of a full protected stack remain pending. |

Separate prior review evidence recorded PostgreSQL subject and session IDs and login names, Kong subject and factor IDs, and Kong/PostgREST request metadata. These sinks are outside the exception. The revised verification requires zero generated email and credential material there and prohibits generated identities in SQL statement telemetry. [Threat model](docs/THREAT_MODEL.md#audit-credentials-and-sandbox)

Offline verification passed 84 pytest and six Vitest cases. Ruff lint and formatting, ESLint, TypeScript and the frontend build passed. In pinned PostgreSQL with networking disabled, both correct named SCRAM credentials worked over internal TCP. Four missing or incorrect password attempts and two socket attempts failed. The ordinary operator lacked verifier membership. Four telemetry checks passed before and after a PostgreSQL restart. The restart preserved SCRAM rules and saved normalized statistics with zero matching credential or generated identity canaries. The review containers, attached volumes and pytest scratch directory were removed and verified absent. No test network was created. The published Windows operator endpoint, full trusted provisioning and recovery denials, guarded migration replay and amended Auth audit verification were not rerun in this closure pass. The independent review above supplies their prior evidence and records the privacy failure.

The December 9 bootstrap investigation confirmed the stable CLI's `[db].password` is read on the local command connection path. Stable startup and reset use the primary database builder's stock credential. The Windows binary confirmed version 3.5.0. Its startup and reset help completed. Upstream listed 3.5.0 as the latest stable release. The owner provisionally accepted isolated PostgreSQL credential-retention evidence. No full stack was started in this investigation. F06 remains open. The owner deferred official Compose evaluation and infrastructure closure to Core hardening before release. [Bootstrap options and evidence](docs/IMPLEMENTATION.md#database-bootstrap-options)

## Stage 2B.3 authentication and application shell

The owner authorized local synthetic implementation on 2026-12-09. Implementation and offline verification proceed independently of full-stack security acceptance. Existing infrastructure, operator and database controls remain in place. [Plan](PLAN.md) · [Startup](README.md#exercise-patient-sign-in-without-supabase-or-docker)

| State | Scope |
| --- | --- |
| Implemented and verified with fixtures | Email OTP request and verification, signed JWT and JWKS handling, caller-scoped account initialization and role resolution, patient profile, purpose-specific consent and typed errors. The frontend covers landing, sign-in, OTP entry, onboarding, role navigation, patient profile and consent, shell views, expiry, reload and logout. |
| Implemented, awaiting full-stack evidence | Pinned Auth mail, OTP throttling and replay, JWT and key rotation compatibility, real account/profile/consent RPCs, live-session and cutoff behavior, Auth logout and the amended logging policy. F06 owner isolation, independent security re-review and final security acceptance remain open. |
| Disabled in the application | OTP-only privileged access, privileged MFA step-up and factor management, doctor verification and review, account administration, audit reads, privileged provisioning and recovery completion. Existing owner-operated controls remain outside the request-serving app and subject to their security gates. |
| Deferred | Core hardening before release, including official Compose evaluation and the remaining infrastructure findings. Full privileged MFA recovery stays beyond V0.1. |

Verification passed on Windows with Python 3.13.17 and Node.js 26.14.0. The locked offline backend suite passed 141 pytest cases, including 49 authentication and RPC fixture cases. The frontend passed 20 Vitest cases. Ruff lint and formatting, ESLint, strict TypeScript and the production build passed. Headless Edge exercised the production preview and documented loopback fixture through OTP sign-in, onboarding, consent grant and withdrawal, logout, a returning patient and signed-out reload. The browser check also covered the keyboard skip link, accessible navigation, the sandbox label, no horizontal overflow at 320 and 1280 CSS pixels, and empty browser storage. Cross-browser and manual screen-reader review remain pending. This pass ran without Docker, a real Supabase stack or external model requests.

## Stage 3 Gateway integration

Core uses Gateway package `0.1.0` and Contract `0.1` from the editable sibling. The only registered AI task is a fixed nonclinical structured exercise with mandatory input and output guardrails, no caller context, and zero provider fallback or retries. There is no HTTP endpoint for the exercise. [Local usage](README.md#local-gateway-exercise) · [Contract and wheel procedure](docs/IMPLEMENTATION.md#stage-3-gateway-integration)

| Verification on 2026-12-09 | Result |
| --- | --- |
| Editable sibling on Python 3.13.17 and uv 0.13.13 | **168 pytest passed**, including 27 Gateway integration cases and 141 existing Core cases. The offline exercise, lock check, dependency compatibility, Ruff lint and Ruff format passed. Verified the import resolved to the sibling's source. |
| Exact locally built wheel on Python 3.13.17 | **168 pytest passed** in an isolated Core environment, with the same 27 integration and 141 regression cases. The offline exercise and package compatibility passed. Verified installed Gateway modules byte-for-byte against the wheel and checked its Apache-2.0 metadata. |
| Existing frontend on Node.js 26.14.0 | **20 Vitest passed**. ESLint, TypeScript and the production build passed. |

The wheel `ezcare_gateway-0.1.0-py3-none-any.whl` was built from the clean Gateway revision `b94b3ba2dbfa5a45d1e164106a08323aba944605`. Its SHA-256 is `0de48d604117d716b7510a6bd6a8a77afd8041a3925b0996fd9c7cca24bd19fa`. It is retained under ignored `local-data/gateway-wheel-b94b3ba/`. Verification used mock adapters and mock SDK transport. It made zero live provider requests and exercised zero network attempts for input denials and missing credentials.

The optional Core live Groq smoke is prepared and remains unexecuted. It requires separate owner approval. The official Gateway release channel, exact official distribution artifact and stable Core pin remain pending. F06 and the other infrastructure and authentication acceptance gates remain with Core hardening before release.

## V0.2.1 unified chatbot and supervisor

The patient chat adds authenticated, session-only conversation state and a LangGraph supervisor. The offline classifier uses Gateway with both mandatory guardrails. Independent preliminary emergency screening bypasses Gateway. General application assistance is working. Medical knowledge, medication information, report interpretation, symptom assessment, healthcare discovery, and monitoring report unavailable. Nonmatching input takes the unsupported route. [Current scope](PLAN.md#v021-chatbot-acceptance) · [Startup](README.md#try-the-patient-chatbot)

| Verification on 2026-12-09 | Result |
| --- | --- |
| Python 3.13.17 and uv 0.13.13 | **204 pytest passed** against both the editable sibling and the exact previously verified Gateway wheel, including 36 chat cases and 168 existing cases per run. Dependency compatibility and the existing offline Gateway exercise passed in both environments. Ruff lint and format checks passed. |
| React and Node.js 26.14.0 | **26 Vitest passed**, including six additional chat or route-guard cases. ESLint, strict TypeScript and the production build passed. |
| Headless Edge and signed loopback fixture | Verified OTP and onboarding, opening chat from the patient workspace, application assistance, contextual follow-up, an unavailable specialist, emergency guidance, navigation away and back, reset and sign-out at 320 CSS pixels without horizontal overflow. Checked the persistent sandbox indicator, labeled live transcript, and absence of browser storage. |

Backend cases covered actor and session isolation, message and body limits, duplicate and stale turns, revoked access, disconnect and reset during inference, offline Gateway failures and both guardrails. An emergency match produced zero Gateway attempts. Cross-browser and manual screen-reader review remain pending. This pass used the signed Auth fixture and mock classifier. It made zero live provider calls and started no Supabase stack.

Medical reasoning, clinical actions, live model use, persistent conversations, and real patient context remain outside V0.2.1. F06 and the reviewed infrastructure, authentication and release acceptance gates remain open.

## V0.2.2-A medical source acquisition

The registry contains 11 dataset entries covering 10 source groups. MedlinePlus Health Topics is the only enabled and verified network adapter. Genetics, Medical Tests, the two ICMR collections, MoHFW, WHO, CDC, PMC Open Access Subset, NCVBDC and NHM remain disabled. Generic XML, JSON, HTML and text PDF normalization is verified with synthetic fixtures. [Registry](data/registry/sources.json) · [Publisher rules and readiness](docs/knowledge/SOURCES.md)

| Official MedlinePlus snapshot | Result |
| --- | --- |
| Release and archive | 2026-12-09, acquired 22:13 IST. One original ZIP, 4,805,656 bytes. The XML member is 30,160,175 bytes and remains inside the ZIP on disk. |
| Topic coverage | 2,033 records in the feed. 1,017 English records and 1,016 excluded by language. |
| Processed and rejected | 1,016 documents normalized into 3,741,532 bytes. One English topic was rejected and quarantined because it had no publisher summary. Zero exact duplicates. |
| Integrity and status | Archive and processed validation passed. No version is approved for retrieval. An initial DTD-declaration rejection was resolved by confirming and stripping the exact publisher declaration. The local inventory shows one logged archive rejection and zero outstanding archive failures. |

The tracked snapshot record contains the exact URL, archive and normalized SHA-256 values, timestamps and counts. The generated central inventory lists the current local state of every dataset. The active dataset directory contains `raw/`, `processed/`, `manifests/`, `quarantine/` and its README. Generated per-version metrics are under `data/reports/medlineplus_health_topics/`. [Snapshot record](data/registry/snapshots.json) · [Local inventory](data/registry/inventory.json) · [Dataset layout](docs/knowledge/DATASET_STRUCTURE.md)

The catalog recheck found the local archive current. A cached download and repeat processing reused the existing version without downloading the ZIP or renormalizing records. The offline CLI exercise created one synthetic document, excluded one record by language and quarantined one record in its separate evaluation tree. Tests exercised distinct-version deltas, safe paths, license filtering, all four parsers, failures, tampering and interrupted processing.

On Windows with Python 3.13.17 and uv 0.13.13, **238 pytest cases passed** including 34 knowledge tests and 204 existing cases. The lock and dependency checks, current Gateway offline exercise, Ruff lint and formatting passed. On Node.js 26.14.0, **26 Vitest cases passed** and ESLint, strict TypeScript and the production build passed. Git ignore checks covered all nine generated dataset, inventory, report and fixture paths inspected. Linux execution and production-grade isolation for untrusted PDFs remain unverified.

The normalized summaries retain NLM attribution. Third-party materials and linked documents were excluded from normalization. Every candidate remains pending clinical review. F06, authentication security acceptance and release gates remain open. This milestone stops at acquisition and normalization. [Reproduction and security limits](docs/knowledge/INGESTION.md)

## V0.2.2-A2 corpus expansion

The owner accepted V0.2.2-A for local synthetic development. The expanded corpus preserves the verified Health Topics release and adds NLM Genetics, Medical Tests, individually reviewed publisher items and scholarly JATS acquisition. The local journal records checkpoints, source versions and exclusions. [Verified source counts and checkpoints](docs/knowledge/CORPUS_RESULTS.md)

The 50,000-document acquisition target remains open. Every eligible record is pending clinical review. V0.2.2-B awaits owner review. Runtime retrieval, embeddings, model calls and clinical publication remain outside the delivered milestone. F06, authentication acceptance and release gates remain open. [Resume commands](docs/knowledge/INGESTION.md)

The owner accepted the implementation and 5,000-document checkpoint for continued local development. Continuation preserves the 5,050-record starting corpus. The 422 legacy PMC quarantines were rechecked with specific dispositions. Current queue, coverage, verification and checkpoint figures are in the continuation report. [Continuation results](docs/knowledge/CORPUS_RESULTS.md#continuation-toward-50000)

The 10,000 checkpoint passed at 10,098 eligible records. The subsequent A2 acquisition reached 31,970 publications, including 27,704 PMC records, before source diversification began. The 50,000 target remains open. [Corpus reports](docs/knowledge/CORPUS_RESULTS.md)

## V0.2.2-A3 accepted for local synthetic development

- Preserved the A2 baseline and paused general research acquisition. Added 28 eligible publications, including two Open RN textbooks, 22 NIH institute education items, two WHO guidance publications and two NHM publications. The current 31,998 publications and 20 textbook chapters account for 32,018 normalized records. Two Orphadata releases contain 11,645 terms and 529 classification relationships.
- Delivered offline title, publisher and domain inspection, a canonical CSV inventory, permission-gated text export and a preliminary quality audit. Default fixture regressions passed with 291 pytest cases and 26 Vitest cases. Ruff, uv lock, ESLint, TypeScript and the frontend build passed.
- Validated the original Health Topics snapshot and 86,896 expansion artifacts across full and incremental integrity checks. The canonical expansion artifacts, journal and original snapshot occupy 6,305,651,573 bytes.
- F06, authentication security acceptance and release gates remain open. All documents await clinical review. V0.2.2-B, chat retrieval, embeddings and runtime use remain gated. [Acquisition and verification results](docs/knowledge/SOURCE_DIVERSIFICATION.md) · [Preliminary quality findings](docs/knowledge/DATA_QUALITY_AUDIT.md)

## V0.2.2-A4 accepted for local synthetic development

The owner accepted A3 and authorized the A4 local quality milestone. The A4 audit uses a read-only acquisition journal and writes deterministic per-record assessments, versioned deltas, section holds, duplicate candidates and separate terminology metadata. Clinical review stays pending. V0.2.2-B starts after A4 owner review. [Implementation](docs/IMPLEMENTATION.md#v022-a4-medical-corpus-quality) · [Measured results](docs/knowledge/CORPUS_QUALITY_RESULTS.md)

- Audited 32,018 records and validated 4,351 derived corrections. The other 27,667 keep their canonical reference. The preliminary A3 heading, date, visual, privacy, repetition and encoding findings have explicit per-record dispositions or review requirements.
- Offline runner and regressions passed with 314 pytest cases and 26 Vitest cases. The exact Orphadata releases reproduced. Duplicate candidates and clinical suitability remain under review. F06 and the existing release gates stay open.

## V0.2.2-B1 retrieval benchmark

The owner accepted A4 and authorized B1 local embedding inference with bounded official artifact downloads. The measured benchmark and model decision are separate from B2, full-corpus indexing, application retrieval and clinical acceptance. [Measured runs](docs/knowledge/BENCHMARK_RESULTS.md) · [Decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)

- The owner accepted B1 as a completed local benchmark. The offline CPU runs cover all four candidates, five Qwen widths, six chunking strategies, a 100-document pilot and a matched 1,000-document comparison. The verified export contains 43 configurations, including four frozen held-out runs. All measured span checks report zero held-content leakage. The offline regressions passed 346 pytest and 26 Vitest tests.
- BGE-M3 dense at 1,024 dimensions with cosine and a 384-child, 1,000-parent, 10% overlap configuration is the provisional offline validation candidate. Development and held-out winners differed. The judged warning coverage and uncertainty do not support an indexing or clinical selection. F06, authentication security acceptance, and release gates remain open. B2 and the 50,000-publication acquisition target stay gated.

## V0.2.2-B1.1 extended retrieval validation

- The owner accepted the implementation and five frozen evaluations for local development. The B1.1 completion work finished on 2026-12-12 and is ready for owner review. It includes the three-model 200-document comparison, the source-first replay, targeted ranking and terminology trials, four layout comparisons and the failure analysis. [Failure analysis](docs/knowledge/RETRIEVAL_FAILURE_ANALYSIS.md) · [Completion results](docs/knowledge/HYBRID_BENCHMARK_RESULTS.md)
- The export contains 18 runs, 56 rows and 191 paired comparisons. The three reference models used the same 6,662 children and 65 development questions. The original holdout retains its 160 known spans and five frozen evaluations. Matched model and source-first span checks passed with zero held-content or restricted-section leakage. Qwen3 512 led development and BGE-M3 led the smaller source-first test. The results leave permanent selection unsupported. [Method and startup](docs/knowledge/EXTENDED_RETRIEVAL_BENCHMARK.md) · [Model decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)
- The tokenizer-exact count finished all 25,595 metadata-eligible records. It found 21,925 documents with usable evidence, 316,132 eligible sections, 692,787 children and 396,032 parents. SQLite matched the final report and the traversal generated zero embeddings. [Exact count and sizing](docs/knowledge/INFERENCE_OPTIMIZATION.md#completed-exact-corpus-count)
- On the 200-document holdout, BGE-small dense and fused methods retrieved one of four judged warning cases and zero of three contraindications at rank ten. MiniLM added substantial latency and produced no supported held-out gain. BGE-small stays the low-cost research baseline. Retain Qwen3 as a matched comparator after it led BGE-M3 and BGE-small fusion on the smaller holdout. [Model decision](docs/knowledge/EMBEDDING_MODEL_DECISION.md)
- Independent relevance and translation adjudication remain pending. None of the 4,280 existing patient-education records meet the current license rule. The count-only traversal has generated zero embeddings. B2, full-corpus indexing, F06 and the clinical, authentication and release gates remain open. [Judgment review](docs/knowledge/RETRIEVAL_JUDGMENT_REVIEW.md) · [Runtime and sizing](docs/knowledge/INFERENCE_OPTIMIZATION.md)
- Offline completion verification passed 361 pytest tests and 26 Vitest tests. Ruff lint and formatting, frontend lint, TypeScript and the frontend build passed. B1's separate comparison still has 43 rows. [Verification](docs/knowledge/EXTENDED_RETRIEVAL_BENCHMARK.md#verification)

## V0.2.2-B2 medical knowledge database and indexing pilot

- Implemented and executed the authorized offline pilot on the pinned PostgreSQL 17.12 and pgvector 0.8.2 image. Six B2 migrations created 23 private tables and independently executable exact vector, HNSW, lexical and terminology retrieval. The verified database has 200 documents, 3,104 eligible sections, 3,858 parents and 6,678 children with embeddings. It excluded 1,119 sections. All 6,678 child and parent spans passed scope and content checks. [Database design](docs/knowledge/KNOWLEDGE_DATABASE.md) · [Results and reproduction](docs/knowledge/KNOWLEDGE_PILOT_RESULTS.md)
- The fingerprinted BGE-small run produced 6,621 distinct vectors. The earlier benchmark used an incompatible layout. An unchanged resume reused all 6,678 pilot vectors and 200 committed document transactions without duplicating rows. HNSW matched database exact top-ten results in 24 controlled trials with and without a guideline filter. [Index and retrieval measurements](docs/knowledge/KNOWLEDGE_PILOT_RESULTS.md)
- All seven migration checksums, including the existing vector extension migration, verified on fresh installation and repeat initialization. Rollback-only SQL fixtures passed on the fresh and populated databases. Backend verification passed 370 pytest cases. Frontend verification passed 26 Vitest cases, lint, TypeScript and build.
- The owner accepted B2 for continued local synthetic development and authorized C against the same index. The index remains confined to local offline inspection. Retrieval quality, clinical review, independent adjudication, patient-education coverage, the embedding model decision, F06 and all authentication and release gates remain open. Full-corpus indexing and the 50,000-publication target remain gated.

## V0.2.2-C offline hybrid retrieval

- Implemented collection-aware exact and HNSW dense retrieval, PostgreSQL lexical ranking, source-linked terminology, weighted RRF, optional MiniLM and budgeted parent context. The scoped SQL function serves the original 200-document manifest. The application and Supabase request roles remain outside this boundary. [Architecture](docs/knowledge/HYBRID_RETRIEVAL_ARCHITECTURE.md) · [Contract](docs/knowledge/RETRIEVAL_CONTRACT.md)
- The 65 development and 19 fixed queries verified all 6,678 indexed spans with zero held-content leakage. Fixed recall@10 was .6333 for exact dense, .5000 for equal-weight RRF, and .6333 for MiniLM at all three depths. MiniLM 50 recovered both fixed warning spans and increased the hard-negative hit rate against fusion. No profile recovered the Hindi or Tamil judgments at ten. [Results and reproduction](docs/knowledge/HYBRID_RETRIEVAL_RESULTS.md)
- Verified 391 backend tests, 26 frontend tests, Ruff, frontend lint, TypeScript and build. Fresh and populated database fixtures verified grants and eligibility. The measured MiniLM timeouts preserved fused order. The milestone is ready for owner review. [Verification and latency](docs/knowledge/HYBRID_RETRIEVAL_RESULTS.md#performance-and-verification)
- The owner accepted C for continued local synthetic development and authorized D on the existing pilot. Exact dense remains the reference for offline comparisons. Quarter-weight lexical fusion remains experimental, and MiniLM remains opt-in. Clinical review, independent adjudication, model selection, full-corpus indexing, chatbot integration, F06 and release acceptance remain open.

## V0.2.2-D offline adaptive and corrective retrieval

- Implemented and executed the bounded LangGraph workflow on the existing 200-document pilot. It classifies procedural gaps, reuses a request-scoped eligibility snapshot across corrections and revalidates authoritative evidence before delivery. All 6,678 child slices passed scope checks with zero held-content leakage. [Architecture](docs/knowledge/AGENTIC_RAG_ARCHITECTURE.md) · [State](docs/knowledge/AGENTIC_RAG_STATE.md)
- Across 22 fixed requests, recall@10 was .5714 for single-pass exact, .6071 for multi-query and selective MiniLM, and .5000 for the full graph. The full graph gained .0042 recall@10 on the 65 development requests. Keep exact dense as the offline reference. [Paired metrics](docs/knowledge/AGENTIC_RAG_EVALUATION.md)
- Verified 425 backend tests, 26 frontend tests, lint, build, and rollback-only database role checks. The local Gateway exercise used a fixture provider and guarded action identifiers. The graph delivered zero evidence on deadline or stale snapshot failure in the defined checks. [Verification and commands](docs/knowledge/AGENTIC_RAG_EVALUATION.md#verification)
- The owner accepted D for continued local synthetic development and authorized E. Clinical and relevance review, production model selection, F06, authentication and release acceptance remain open. Full-corpus indexing, application integration and generated answers remain gated.

## V0.2.2-E controlled offline knowledge acquisition

- Implemented and exercised a separate LangGraph, a non-identifying gap registry, exact retained-item selection, bounded A4 validation, candidate review and synthetic index-plan rollback. The end-to-end synthetic D-to-E handoff enforced the patient-education rights hold before byte intake. [Architecture](docs/knowledge/KNOWLEDGE_ACQUISITION_AGENT.md) · [Results](docs/knowledge/KNOWLEDGE_ACQUISITION_RESULTS.md)
- Verified two retained Bookshelf versions as canonical duplicates and staged three metadata-only rights holds. The patient-education audit found 4,280 records outside automatic global reuse and zero eligible records. Fixture and retained runs made zero publisher requests and generated zero vectors. [Patient education](docs/knowledge/PATIENT_EDUCATION_COVERAGE.md)
- Backend verification passed 460 pytest cases. Frontend verification passed 26 Vitest cases, ESLint, TypeScript and build. Ruff passed. The 200-document active manifest and all child and vector fingerprints stayed identical. [Verification](docs/knowledge/KNOWLEDGE_ACQUISITION_RESULTS.md#verification-and-index-integrity)
- The owner accepted E and authorized E1 patient-centric rights and coverage work. Additional real indexing, clinical approval, chatbot integration and grounded answers remain gated. F06 and all authentication and release gates remain open.

## V0.2.2-E1 patient-centric rights and coverage

- Audited all 4,280 patient-education records, including 4,258 NLM and 22 NIH institute records. All remain outside current automatic reuse rules. The 100-topic catalogue has 93 exact verified English candidate links, with zero eligible topics and all aspect coverage awaiting review. [Rights matrix](docs/knowledge/DATASET_RIGHTS_MATRIX.md) · [Topic results](docs/knowledge/TOPIC_COVERAGE_RESULTS.md)
- The owner-approved investigation used 26 requests and 1,048,345 response bytes. Three Wayne State item metadata pages linked CC0. NHS RAG usage, international first-party permissions, Open RN edition rights and visual fidelity remain review items. Zero medical publications were acquired, and zero embeddings or real index rows were generated. [Acquisition proposals and results](docs/knowledge/PATIENT_CENTRIC_ACQUISITION_RESULTS.md)
- Verified 475 backend tests, 26 frontend tests, Ruff, frontend lint, TypeScript and build. Active B2 manifest, document, section, parent, child and vector fingerprints matched the prior baseline.
- E1 is ready for owner review at the explicit content-acquisition and permission-policy approval boundary. E2, clinical review, F06 and all authentication and release gates remain open.

## Shared decisions awaiting review

| Decision | Source and impact |
| --- | --- |
| Local database bootstrap | Dedicated Core hardening milestone before release. F06 acceptance requires a supported owner-exclusive lifecycle and the targeted closure checks. [Bootstrap options](docs/IMPLEMENTATION.md#database-bootstrap-options) |
| Gateway live smoke and distribution | Before any live smoke test, confirm the Groq model, schema mode, timeout and token limits, terms, credentials, quotas and no-spend controls. Confirm the package distribution channel before stable release. |
| Licensing and repository setup | Final project licenses, future GitHub organization and remote names remain pending. Stage 1 direct dependency licenses are recorded in the implementation report. Review later dependencies, datasets and models before adoption. |
| Later milestones | Confirm retention, deletion and backup policies, discovery provider terms, clinical evaluation partners, language priorities, and numerical clinical release thresholds before affected features. Model selection, licensing and serving decisions remain on the model track. Evaluated model readiness gates the full V1 release. |
