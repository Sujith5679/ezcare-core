# EzCare workspace integration

The reference screenshots guided the compact sidebar, top bar, two-column
overviews and dense clinical review queue. Both roles use the existing product
frontend. The navigation separates Chat, appointments, records, medication,
family, monitoring and consultation routes. The overview reads authorized
backend responses for its cards and distinguishes unavailable, empty and failed
requests. Search covers navigation and permitted case or appointment entries.
Routine appointments, records or vitals appear only when the service returns them.

## Start on Windows

From the Core repository, prepare the chosen existing database only on first
use or when a migration is needed. Select `clean` for unseeded accounts or
`test` to exercise simulated care. Use separate terminals for Uvicorn and Vite.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment test
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --case --overview --show-private
```

The demo command uses Supabase Auth and the isolated test volumes. `--case`
reuses a current fictional assignment or follows the test case setup.
`--overview` adds consented fictional vital readings, a medication placeholder
and a report reference to a separate record set. In Medical Records → View
saved history, select **SYNTHETIC Dashboard walkthrough** before returning to
Overview. The owner-only terminal shows credentials and the doctor's TOTP setup
key. Keep these private. For `clean`, omit the demo command.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'test'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location frontend
npm.cmd run dev
```

Open <http://127.0.0.1:5173>. Check `http://127.0.0.1:8000/api/v1/readiness`
when sign-in fails even though `/api/v1/health` returns `ok`. The authenticated
browser capture helper is `scripts/capture_workspace_browser.py`. Run it with
the `test` API and Vite listening on the ports above. Follow **Overview → AI
Health Assistant → Medical Records → Find Doctors & Hospitals** as the patient.
For the doctor, use **Clinical Overview → Clinical Review Queue**. Real clinical
decisions remain disabled. Test approvals and releases stay visibly simulated.

## Knowledge and hospital directory

Both preparations run separately from startup using the authorized manifest.
The embedding command uses the already installed CPU environment. It validates
the dataset checksum and exact source permissions, checkpoints passage batches,
and switches the application pointer only after SQLite integrity checks pass.

```powershell
$workspacePermit = '0aa49b5e5f8b0421ac947ab355c1ee45e4712c1e63a82350b3c2a04df0bd68dc'
& '.\tools\embedding-benchmark\.venv\Scripts\python.exe' -u -I -B scripts/prepare_product_knowledge.py --expanded --activate --authorization $workspacePermit
& '.\.venv\Scripts\python.exe' scripts/prepare_workspace_directory.py --authorization $workspacePermit
```

The new generation `d6387019ed325711304839b73ec5d84ef7d5ef8fd6a0f5215fdd56825d5639df`
contains 189 passages from 85 sources and 20 topics. BGE produced 111 vectors
and reused 78 matching historical vectors. Build time was 20.3 seconds and
storage was 1,585,152 bytes. The E5 worker fuses lexical, exact heading and
dense signals with source-level scope and exact context validation. Its bounded
receipt permits 80 searches and at most 40 query embeddings. The prior
pharmacology index remains active, with 924 passage vectors. The new index uses
SQLite FTS5 and local dense scoring. Full-corpus or pgvector deployment remains
deferred. Try `What is hypertension?` and `What is drug metabolism?` in Chat.
Answers for the new cohort use cited quotations from the reviewed local scope.
The broader cohort is outside the approved external sharing scope.

The directory contains four real Delhi hospitals from official pages. Search
Delhi or Connaught Place, with a facility name, a locality such as Ansari Nagar,
or a PIN such as `110001` to narrow results. The source timestamps and links
travel with every listing. Addresses support a manual directions handoff.
Distance, fees, availability and medical specialty stay unknown when the
official sources lack those fields. Coverage beyond the snapshot and live radius
sorting require a reviewed source with coordinates. [New Delhi District](https://dmnewdelhi.delhi.gov.in/public-utility/ram-manohar-lohia-hospital/)
· [Delhi Health and Family Welfare](https://www.aangdaan.delhi.gov.in/site/hospitals/heart)
· [Safdarjung Hospital](https://www.vmmc-sjh.mohfw.gov.in/contact-us)

## Verification and limits

- Five authorized E5 probes produced 14 candidate citations across four
  queries. Dengue symptoms returned `missing_evidence` for that exact query.
  The unified supervisor's hypertension answer returned three validated
  citations in a standalone operator check. The Delhi query returned four
  sourced hospitals and the `110001` filter one.
- The operator probe used a local fictional identity in the existing supervisor
  and received a genuine Groq GPT-OSS 20B response in 832 ms with 1,181 input
  and 129 output tokens. The generated wording failed the source-word check,
  and the supervisor returned one exact citation as its offline fallback.
  An emergency utterance interrupted without a second provider call. The
  browser run did not exercise Groq. The live permit expires 30 minutes after
  its receipt opens. Obtain a fresh scoped approval for future live use.
- The OCR deskew change uses a native row projection. The six original
  fixtures cover printed, rotated, noisy, low-contrast, two-column and Hindi
  inputs. Tesseract found the 12 expected values in the five numeric fixtures.
  Median time was 779 ms and the rotated input took 1,315 ms, down from
  2,044 ms on the same test image. Windows fallback completed six runs in a
  449 ms median and recovered zero structured values.
  This small check leaves handwritten prescriptions, long or complex reports,
  calibrated confidence, PaddleOCR and broader multilingual testing open.
- Edge captured public patient registration, doctor registration and mobile
  sign-in under `local-data/workspace-redesign/screenshots/`. Docker Desktop
  failed to start its Linux engine after a data-preserving recovery attempt.
  Clean Uvicorn and Vite started and readiness reported the educational index
  loaded and Auth unavailable. Authenticated dashboard screenshots, test data
  setup, new-account persistence, OCR upload and clinical walkthrough remain
  pending.
- Frontend lint, 98 frontend tests, the production frontend build, and 79
  focused backend checks passed. Vite warned that the main bundle exceeds
  500 kB before gzip.

Local run evidence and receipts remain in ignored `local-data`. Independent
clinical adjudication, real patient use, real bookings and clinical execution
are gated. This work used existing installations and the approved free Groq
project. Training and acquisition jobs were outside this run.
