# Phase F — evaluation, remediation and optimization

Engineering evaluation from Core `42f12a76799815af11b533d60fbb1b2f38bc14c6` and Gateway
`2b909dd4770042a90118054a1908a1ede1f1d14b`; both worktrees were clean at entry.
Model's existing untracked preparation scaffold is preserved. Constitution v1.1.0,
historical data/index/vector generations and consumed receipts remain unchanged.
No training, clinical deployment, commit or push is authorized.

**Engineering evaluation and remediation complete for owner review, 2026-12-22.**
The remaining source access, historical Auth-RAG deadline, OCR comparison and
independent clinical validation limitations are explicit. V0.7 is not training-ready.

## Execution plan

1. Record the existing offline/full-stack baseline and current capabilities.
2. Reproduce and prioritize defects; fix affected implementations and verify them.
3. Reuse E4/E5 metrics, acquisition and Model provenance tooling for bounded
   retrieval/OCR/data/model measurements. Seek one concrete grouped permit for new
   external/download/embedding/corpus executions; continue independent local work.
4. Run one consolidated regression after remediation, genuine local Auth/SQL and
   browser/restart checks, then report passes, failures and unavailable evaluations.

INR 0. No old permit renewal or automatic paid/model fallback. Public records and
provider payloads require their own current permissions. Clinical accuracy needs
qualified independent review; engineering fixtures and same-model checks cannot
establish it.

## Scope disposition

| ID | Priority | Evidence / work | State |
| --- | --- | --- | --- |
| F-01 | High | Baseline and consolidated actual-PostgreSQL regression. | 1357 passed, one fixture failure corrected; complete isolated escalation rerun passed. Intermediate failures retained. |
| F-02 | Medium | Optional explicit autosave and parent-consent archive isolation. | Implemented; real SQL, OTP API and browser checks pass. |
| F-03 | Medium | Auth/history latency, repeated requests and local connection recovery. | Measured; debounced/duplicate requests reduced, bounded GET reconnect, no mutation replay. |
| F-04 | High validation limit | Clinical/RAG judgments are not independently adjudicated; preserve pending decisions and distinguish engineering metrics. | Open; no clinical claim |
| F-05 | Medium | Real source coverage and retrieval. | Bounded local retrieval and 20B/120B comparison executed; permit sealed. Historical Auth RAG timeout and book access remain limited. |
| F-06 | Medium | OCR layout, language, handwriting and confidence. | Rotated/two-column fixtures improved and measured; Paddle metadata only. Handwriting/language/calibration limits remain. |
| F-07 | Medium | Real discovery. | Current adapters/diagnostics implemented; live access still failed, zero usable listings. |
| F-08 | High release limitation | Privileged recovery and cross-session caregiver capabilities. | Preserve fail-closed restrictions; no blanket access or extended session authority. |

## Implemented remediation and measured results

Actual findings, before/after measurements, failed/unavailable evaluations and
V0.7 prerequisites are tracked in [the findings report](evaluation/PHASE_F_FINDINGS.md)
and [sanitized results](evaluation/phase-f-results.json). Genuine Auth/SQL, corrected
offline browser and actual new-process/database restart continuity passed.
Phase F does not establish clinical or training readiness.

From Core, with existing packages, Docker and cached images:

```powershell
.venv\Scripts\python.exe scripts/prepare_phase_e.py
.venv\Scripts\python.exe scripts/prepare_conversations.py
.venv\Scripts\python.exe scripts/run_application.py --environment development --frontend
```

Open `http://127.0.0.1:5173`; fictional `.test` OTP inbox:
`http://127.0.0.1:55324`. Owner-provisioned doctor/admin accounts require TOTP.
Chat history requires storage consent and separate explicit optional autosave.
Both are off by default; temporary/manual modes remain. Family-profile withdrawal
now deletes its archive, disables autosave and prevents revival on re-consent.

Local checks reuse existing infrastructure:

```powershell
$env:EZCARE_TEST_CLINICAL_MEMORY='1'
$env:EZCARE_TEST_APPOINTMENTS='1'
$env:HF_HUB_OFFLINE='1'
$env:TRANSFORMERS_OFFLINE='1'
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider
.venv\Scripts\python.exe scripts/phase_f_fullstack.py
.venv\Scripts\python.exe scripts/phase_f_ocr.py
.venv\Scripts\python.exe scripts/phase_e_journey.py
```

Do not run the restart journey during another demo/test. The existing browser
script's care/roles/appointments/public-only options remain synthetic/offline.
Private screenshots, detailed timings and receipts remain ignored local artifacts.

The [approved manifest](phase-f-evaluation-001.json), canonical SHA-256
`21298c0948973aec939ae90de5f318d8abade7c84cd086f76b5c41df86d99736`,
has one shared 40-minute lease and durable counters. `prepare_phase_f.py` prepares
current read-only runtime/code metadata before execution; the evaluation, clinical
and browser scripts require its exact current approval and free-only confirmation.
Completed/closed permits cannot be rerun or reset. Any further source queries,
provider calls, downloads, embeddings or corpus activation require their applicable
fresh bounded authorization. Offline launch remains available.
