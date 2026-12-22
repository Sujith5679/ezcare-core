# Phase E — integrated local application

Functional integration implemented in the existing React/FastAPI/LangGraph app.
Actual role and appointment browser journeys passed. Ready for owner review as a
private synthetic functional foundation. Continued Core
`aac1acaa85a7d3ccb47662d5fc2f918cb18e5873`; Gateway is clean at
`2b909dd4770042a90118054a1908a1ede1f1d14b`, contract 0.1 unchanged. Model's
untracked preparation scaffold is untouched. Constitution v1.1.0 and historical
sources, indexes, vectors and permissions are preserved. INR 0; no downloads,
training, external notifications, bookings, real-patient use, commit or push.

## Setup and launch

Use Core's existing `.venv`, frontend `node_modules`, Docker Desktop and cached
images pinned in `supabase/images.lock.json`. Scripts never download packages or
images. Start Docker Desktop if stopped; do not reset Docker or delete volumes.
From `ezcare core` in PowerShell:

```powershell
.venv\Scripts\python.exe scripts/prepare_phase_e.py
.venv\Scripts\python.exe scripts/prepare_conversations.py
.venv\Scripts\python.exe scripts/run_application.py --environment development --frontend
```

Open **http://127.0.0.1:5173**. Read-only fictional OTP inbox:
**http://127.0.0.1:55324**; refresh for new messages. Use only `.test` addresses.
Mail never leaves the isolated stack. This launch uses **offline inference**.
`run_application.py --check` checks imports, not complete service readiness.
Ctrl+C stops owned API/frontend/inbox processes and preserves database volumes.
The original labelled `scripts/run_demo.py` fixtures remain available.

Patient/caregiver registration verifies a genuine local inbox OTP and creates
Auth/application rows. Existing patients recover access through another OTP.
Doctor/admin accounts also require actual TOTP enrollment/verification and the
reviewed owner-operated role provisioning path:

```powershell
.venv\Scripts\python.exe scripts/operate_phase_e.py doctor
# Use admin only for the deliberately selected fictional administrator.
```

Supply the current signed MFA proof through its hidden prompt, never command-line
arguments or Git. Sign in again after provisioning; old sessions are cut off.
Choosing Doctor in registration never grants that role. A separate administrator
performs simulated directory verification; it is not a medical registry check.
Privileged MFA replacement/recovery retains its original restricted operator
boundary; complete self-service privileged recovery is not implemented.

## Functional application and API integration

- Original warm-white/deep-teal design, responsive landing/navigation, shared
  controls, role workspaces, collapsible clinical/context panels and mobile chat
  history. Caregivers have an explicit empty state when no profile is authorized.
- Unified chat keeps the existing supervisor, Gateway, evidence, medication,
  report, intake, discovery, appointment and care interfaces. Labels distinguish
  offline fixtures, actual live inference, extracted wording and uncertainty.
- Actual patient collection-only intake and owned clinical facts use current
  family/record consent. Corrections append revisions. Patient triage, clinical
  answering and private drafts remain closed; approved simulated output has a
  separate patient-safe projection.
- Actual temporary PDF/image processing, preview, Tesseract, tables, values,
  units, ranges, original locations/confidence and explicit corrections. Confirming
  wording never marks it clinically verified. Raw upload retention stays temporary.
- Manual PostgreSQL conversation save/search/reopen/rename/delete. Successive saved
  windows merge by server-owned turn ID, up to 32 exchanges/80 kB; overflow is
  rejected atomically. This is an opt-in archive, not unlimited automatic logging.
  Clinical source/draft/approval bodies and model reasoning are excluded. Reopening
  history restores no action capability. User-reported fictional narratives may
  be retained under archive consent; default conversations remain temporary.
- Exact, explicitly consented intake/medical-context/confirmed-transcription packets
  are shared with one chosen eligible fictional doctor for at most 24 hours.
  Doctor generation reuses the existing draft agent and ReviewTarget. Patients
  receive packet metadata and released output, never private draft bodies.
- Care, approval, delivery and acknowledgement remain backend/SQL controlled.
  Fresh login can retrieve a current retained draft, but patient reconfirmation
  creates a fresh assignment revision and requires fresh approval/release.
- Appointment management adds exact-snapshot preview and explicit restoration in
  a fresh authorized session. Old proposals and monitoring targets become stale;
  unknown/executing outcomes block restoration. Slot conflicts remain enforced.
- Monitoring retains jobs, observations and patient-safe check-in history. Worker
  recovery prevents duplicates; lost or expired authorization pauses execution.
  Historical observations are readable under current consent without resurrecting
  schedules, delegated grants or old clinical approvals.
- Admin operations expose allowed account/verification metadata and original RPCs,
  without clinical records. Caregiver scopes remain explicit, revocable and bound
  to exact live identities/profiles; no impersonation or blanket record access.

The frontend uses existing `/api/v1` contracts. Additions are `/auth/local/*`,
`/conversations/*`, `/care/sources/*`, `/appointments/resume`, `/monitoring/history`,
`/admin/operations` and authorized document transcription. No browser database
credentials or direct SQL access. Same-profile genuine patient requests have a
cancellable RAM-only queue (at most eight waiting requests); emergency latches
bypass it. Hidden family details are not repeatedly fetched. Backend checks and
locks remain authoritative; failed writes require current-state reconciliation,
never an automatic retry or a claim that nothing happened.

## Architecture, privacy and persistence

`local_auth.application()` composes the original domain stores and real
`LocalSupabase`. JWT/JWKS, current account/session, role, MFA, consent and selected
profile are rechecked. A bounded server-RAM bridge uses session-only HttpOnly,
SameSite=Strict opaque cookies. Tokens and records never enter localStorage or
sessionStorage. Backend loss requires fresh OTP/MFA; no stored bearer is revived.
Loopback HTTP cookies and the host Docker boundary are local-development
configurations, not public deployment security claims.

The dedicated `ezcare-e-local` Docker network remains **internal-only**. Automatic
approval review rejected enabling container egress; it was not enabled. Fixed
Auth/REST/mail services use bounded HTTP over Docker stdin/stdout instead. Keeping
stdin open until a full response prevents the observed GoTrue transaction
cancellation. Per-service serialization, deadlines and no blind retries remain.
Cached pinned containers use disabled Docker logs before first boot. Ignored
`local-data/phase-e` contains credentials and fictional MFA fixtures. Existing
socket-only clinical storage, volumes and stopped historical stacks are preserved.
Request logs contain only request ID, registered route template, status, duration
and fixed error code; no raw URL identifiers, payloads, keys or hidden reasoning.

| Additive development SQL | Persistence and boundaries |
| --- | --- |
| `accounts_e.sql` | Dedicated Auth DB only; fixed-role caregiver initialization and original current-session RPC boundaries. |
| `conversations_e.sql`, `conversations_e_merge.sql` | Forced RLS, owner/profile archive-consent epochs, revisioned merge, 30-day expiry and deletion/revocation. |
| `patient_memory_e.sql` | Existing fact/revision store plus owned family binding, restrictive RLS and parent lock. Parent withdrawal advances child consent epochs; regrant does not revive old facts. |
| `appointments_e.sql` | Explicit current-owner snapshot restoration, atomic revision rebinding, idempotent receipt and retained slot constraints. |
| `care_sources_e.sql`, `_lifecycle.sql`, `_offer.sql`, `_bounds.sql` | Exact retained source/draft packets, restricted metadata/content roles, source-current predicates on existing care/review/delivery RLS, bounded listings and assignment reauthorization. |
| `care_sources_e_expiry.sql` | Count-only expiry worker, up to 16 bodies per batch; request role cannot read snapshots directly. |
| `monitoring_history_e.sql` | Current-consent patient-safe observations across sessions, without execution authority or private assessments. |

`prepare_conversations.py` applies these additive changes only in the original
isolated synthetic DB. Receipt hashes fail on drift; existing rows are not reset.
Retained packets are capped at eight active per profile; listings return at most
16. Source corrections, deletion, consent revocation, suspension and expiry block
subsequent access. Access expiry is strict; body cleanup runs on the next available
60-second maintenance tick, startup or access. This is not a guarantee of removal
from PostgreSQL WAL/backups. Physical raw uploads are never part of these packets.

The PWA caches **only** public `offline.html` and `icon.svg`. APIs, private content,
records, tokens and authenticated application state are not cached. Emergency
help works locally with the API stopped and from the public offline page.

## Frontend structure

```text
frontend/src/
  App.tsx, Workspace.tsx, PatientChat.tsx     original routing/workflows
  api/                                      validated contracts, bounded transport
  features/
    admin/Operations.tsx                    account operations only
    auth/LocalAuth.tsx                       genuine OTP/MFA
    care/SourcePackets.tsx                  exact consented handoff
    chat/ConversationHistory.tsx            PostgreSQL archive
    documents/Transcription.tsx             literal extraction/review
    layout/system.css                       shared design tokens/layouts
    safety/EmergencyHelp.tsx                 deterministic local help
  ClinicalMemory.tsx, Family.tsx             selected context and scoped access
  CarePanel.tsx, CaseReviewView.tsx           assignment/review/delivery
  Appointments.tsx, Monitoring.tsx            existing patient/doctor controls
frontend/public/                             public-only PWA fallback
```

## Demonstration workflows

Use distinct browser profiles/private windows for patient and doctor sessions.

1. Register a fictional patient, select a family profile and explicitly consent.
   Save personal details. In Chat, enable archive consent only if desired, send
   an application question and save; search, reopen, rename or delete it.
2. Create/select a synthetic medical record and grant its separate consent. Start
   synthetic intake and supply the original blue-marker fixture: symptoms
   `SYNTHETIC blue marker pain`; onset yesterday; duration two days; mild; left knee;
   unchanged; associated symptoms none reported; history/allergies/medications/risk
   factors none reported. Unknown information causes abstention, not invention.
3. Upload the generated `local-data/document-fixtures/synthetic-report.txt`, review
   DemoMarkerA and confirm its transcription. In “Share intake with a doctor”,
   choose a currently verified fictional doctor and explicitly share exact sources.
4. The chosen doctor signs in with OTP/TOTP, generates the retained draft and
   inspects its evidence/uncertainty. Patient selects the offered case, finds eligible
   doctors and explicitly confirms the exact assignment. Doctor opens that assigned
   case, confirms review, simulates approval, prepares a preview, then separately
   confirms the exact fictional artifact for release. Patient sees and acknowledges
   only “SIMULATED — NOT VALID FOR MEDICAL USE.” content.
5. In Chat's discovery controls, leave live discovery off, choose a public location,
   search/select a fictional option, then open My appointments. Consent, propose and
   confirm a booking; propose/confirm rescheduling and cancellation separately.
   After a fresh login, use “Find saved appointments” and confirm the exact snapshot.
6. Doctor defines a fictional monitoring plan from a current delivery target.
   Patient explicitly consents, receives in-app reminders and submits a synthetic
   check-in. Recovery/history views retain provenance. Restart recovery does not
   automatically restore expired source/session capabilities.
7. Register a distinct caregiver. Owner grants only selected scopes for one profile
   while both sessions are current. Select that profile, inspect permitted information,
   then revoke as owner and verify denial. Optional emergency contact notifications
   are fictional, in-app only. Admin MFA permits simulated verification/operations,
   never patient histories or private clinical drafts.

## Genuine inference and verification

The owner-approved `docs/phase-e-live-001.json`, SHA-256
`5a53184571c88d6b6c2314fbd39f2d591beb2908477b4f9fa384b77a0cb849d8`,
was executed against the owner's reconfirmed free-only account. **Eight genuine
GPT-OSS 20B responses**, 5,092 input tokens, 547 output tokens; median observed
latency **2,643.84 ms including pacing**. No catalogue calls, retries or fallback.
One initial provider response was rejected by a frontend capability validator;
that contract defect was fixed and the browser journey passed. Counts include
that original response. No raw patient/profile/memory/report records or real
corpus went to Groq: only approved original fictional utterances/CC0 evidence.

Functional live checks passed grounded answers, medication/report explanations,
clinician-only fictional draft assembly and exact model binding. The actual
browser passed live conversation/adaptive intake, archive, OCR, refresh, simulated
provider outage with no additional call, API-stopped emergency and public-only PWA
outage. The receipt was voluntarily **sealed after eight of sixteen allowed
calls**; counters/expiry remain unchanged. C/D permits remain unchanged. Launch
stays offline. Existing Gateway model configuration (`EZCARE_AI_MODEL_ID`) retains
20B as baseline; a changed model or new live execution needs a new bounded approval
and pinned runtime scope. Do not delete/reset receipts to reopen this batch.

Focused checks, not clinical validation:

- 94 frontend checks, production build/typecheck and lint.
- Nine final focused backend checks, including four actual PostgreSQL checks
  covering history, expiry and exact-version release;
  earlier focused memory/draft/history suite with PostgreSQL enabled: 35 passed.
  Separate retained-source continuity and appointment-restoration checks also
  passed. Two additional checks verified private log exclusion and closed-permit
  rejection. Runs overlap; counts are not additive coverage or a comprehensive
  regression campaign.
- Genuine OTP/TOTP API journeys: archives/facts/corrections/profile isolation,
  staff/admin boundaries, caregiver grant/revocation and simulated emergency contact.
- Actual new Python process plus non-destructive database/Auth/REST restart:
  saved archive/medical facts/source hash/draft and check-in history persisted;
  old release was denied; fresh patient assignment and doctor approval/release
  succeeded; packet deletion blocked later draft access. Worker restart did not
  duplicate check-ins; lost source authority pauses execution.
- Genuine appointment discovery/booking/rescheduling/fresh-session restoration/
  cancellation passed. Actual two-identity browser care journey passed through
  source sharing, generation, exact assignment/review/release and acknowledgement.
- Actual doctor/admin/caregiver desktop/mobile workspace checks and appointment
  browser discovery/confirmation/booking/rescheduling/cancellation passed.

Repeatable local checks use the existing infrastructure, not a new evaluator:

```powershell
.venv\Scripts\python.exe scripts/phase_e_smoke.py
.venv\Scripts\python.exe scripts/phase_e_staff_smoke.py
.venv\Scripts\python.exe scripts/phase_e_family_smoke.py
.venv\Scripts\python.exe scripts/phase_e_appointments_smoke.py
.venv\Scripts\python.exe scripts/phase_e_journey.py
.venv\Scripts\python.exe scripts/phase_e_browser.py --care-only
.venv\Scripts\python.exe scripts/phase_e_browser.py --roles-only
.venv\Scripts\python.exe scripts/phase_e_browser.py --appointments-only
```

The journey script restarts only the owned synthetic containers and creates a new
process; do not run it during an active demo. Scripts create original fictional
records; live scripts require their own permit and the completed batch cannot run
again. Ignored receipts are in `local-data/phase-e/*-results.json` and
`local-data/phase-e-live-001`; failed attempts are retained, not hidden.

Actual public desktop/mobile captures:

![Desktop landing](images/phase-e-landing-desktop.png)
![Mobile landing](images/phase-e-landing-mobile.png)

Private synthetic screenshots stay under ignored `local-data/phase-e`.

## Completion and remaining limits

Phase E implementation is complete for owner review as a local synthetic
reference application; it is not a production or clinical release. Preserved security/release gates and human review remain open. Privileged
recovery, production deployment/session continuity and durable cross-session
caregiver delegation remain restricted. Raw reports stay temporary; consented
source packets expire in 24 hours. Automatic transcript saving is not enabled.
Deep genuine-Auth workflows can take tens of seconds; bounded patient scheduling
addresses the observed polling/lock contention without weakening authorization.
Docker was restored and restarted non-destructively; its recurring host-level
shutdown cause is not established. No actual OS-level PWA install is claimed.

Keep the complete PLAN backlog: independent medical/semantic accuracy validation,
RAG coverage/rights and separately permitted retrieval/embeddings, OCR/Paddle,
handwriting/multilingual/complex-layout confidence, discovery/source availability,
model integration, broader accessibility/device coverage and security hardening.
No clinical accuracy claim. Actual prescriptions, external notifications/payments/
bookings, real patient use and unrestricted model tools remain disabled. Phase F,
model training and real clinical deployment have not begun. No commit or push.
