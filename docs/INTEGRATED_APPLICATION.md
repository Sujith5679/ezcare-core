# Integrated local application

## Reference screen mapping

The 33 images under `UI/` define the layout and controls. Patient and doctor
overview layouts use the two previously supplied references. Uploaded images
remain design references. Account records and public listings come from their
own stores and APIs.

| Reference | Route | Data owner and primary actions |
| --- | --- | --- |
| Guest home | `/` | Public entry points and shared education, tools and discovery routes |
| Personal health dashboard | `/guest` | Consented browser ledger for summaries and recent activity |
| Guest AI Health Assistant | `/guest/chat` | Shared supervisor, eligible public evidence and opt-in device history |
| Guest medical report analyzer | `/guest/reports` | Temporary local API processing, visible preview and correction |
| Medication explorer | `/guest/medications` | Eligible terminology and cited education API |
| Health measurement tracker | `/guest/measurements` | Browser ledger, dated readings, filters, trends and export |
| Symptom and wellbeing journal | `/guest/journal` | Browser ledger for observations, sleep, activity and mood |
| Personal medication reminders | `/guest/reminders` | Browser ledger for user-entered schedules and dated adherence |
| Health tools and calculators | `/guest/tools` | Deterministic browser calculations and unit conversion |
| Health knowledge library | `/guest/library` | Eligible index catalogue and educational retrieval |
| Health article and condition explorer | `/guest/article` | Selected eligible source and exact cited evidence |
| Public doctor and hospital discovery | `/guest/discovery` | Same read-only discovery service as the patient directory |
| Guest privacy and data management | `/guest/privacy` | Inspect, export and delete browser ledger entries |
| Guest-to-registered-user transition | `/guest/transfer` | Explicit selected import under an authenticated patient session |
| Login | `/sign-in` | Supabase password sign-in, role routing and doctor/admin TOTP |
| Patient creation | `/register`, `/profile` | Supabase registration and patient profile API |
| Doctor registration | `/register/doctor`, `/professional-profile` | Supabase registration and credential review |
| Type selection | `/account-type` | Patient and doctor registration links |
| Security workflow | `/sign-in`, `/security`, `/privacy` | TOTP, password changes and privacy; recovery depends on configured delivery |
| Patient overview | `/workspace` | Authorized appointment, monitoring, memory and case views |
| Patient AI health assistant | `/chat` | Shared supervisor, existing Chat API and consented conversation history |
| Appointments | `/appointments` | Consented appointment API and simulated state transitions |
| Care plan and follow-up | `/care-plans` | Monitoring API, care plans, reminders and check-ins |
| Doctor profile | `/assigned-doctor` | Authorized physician selection and assignment; official directory handoff |
| Family health management | `/family` | Profile switching, scope and consent APIs |
| Find doctors | `/discovery` | Source-backed directory search and manual handoff |
| Health tracking | `/health-tracker` | Authorized measurements and check-ins |
| Medical records | `/reports` | Active profile records and temporary OCR upload |
| Medication management | `/medications` | Consented medication facts and permitted reminders |
| Notification center | `/notifications` | Authorized reminder and notification views |
| Patient-doctor chat | `/consultations` | Case review, consultation and participant-authorized message events |
| Patient profile and settings | `/profile` | Supabase-backed patient profile and links to consent and security |
| Personal health history | `/medical-history` | Active profile’s stored clinical facts and source provenance |
| Report viewer | `/report-viewer` | Temporary source and OCR transcription confirmation |
| Doctor overview and workflow pages | `/workspace`, `/assignments`, `/review`, `/consultations`, `/patient-records`, `/alerts`, `/appointments`, `/professional-profile` | Exact assigned-case, RLS, monitoring and credential APIs |

The mapping records the intended destinations. Verification and any remaining
route or service limitations are tracked separately from this design inventory.

## Start on Windows

Start Docker Desktop and wait for the Linux engine. The preparer checks the
locked image cache and applies additive migrations using the existing volumes.
Core does not pull images automatically. Run the preparation command for the
profile you intend to serve when setting up, upgrading, or restarting stopped
containers. `clean` opens an unseeded application and credential review.
`test` enables the isolated fictional care workflows with the same frontend.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment test
```

For the test profile, `patient@ezcare.test` and `doctor@ezcare.test` remain the
ordinary exploration accounts. View their saved credentials privately in your
terminal. The second pair uses independently generated passwords and its own
stored credentials. Doctor accounts use their enrolled authenticator.

```powershell
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --show-private
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --journey
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --journey --show-private
```

Then start the backend and frontend in separate terminals. Use `clean` instead
of `test` for the unseeded profile and skip the sample setup.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'test'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core\frontend'
npm.cmd run dev
```

Open <http://127.0.0.1:5173>. Check
<http://127.0.0.1:8000/api/v1/readiness> when an account operation fails.
Guest measurements, journal entries, personal reminders and opted-in chat
history use IndexedDB on the current browser origin. Export or delete entries
in Guest Privacy. A signed-in patient can opt in to copying selected entries
to the patient-owned archive and see them under Medical History. Case sharing
and clinical review have their own consent and authorization.

## Separate data preparation

[The approved local scope](integrated-execution-001.json) reads the existing
registry in read-only mode. Separate checkpoints and receipts live under
`local-data/integrated-execution-001/`. Restarting Uvicorn loads prepared assets.
These commands reuse an intact completed generation. Use a fresh authorization
for new source scopes or external operations.

```powershell
$scope = 'd42fc36250668eafc1bb51867d2907e7b2f920986b95063ba7d242f495d24d9a'
& '.\tools\embedding-benchmark\.venv\Scripts\python.exe' -u -I -B scripts/prepare_product_knowledge.py --integrated --activate --authorization $scope
& '.\.venv\Scripts\python.exe' scripts/prepare_integrated_terms.py --authorization $scope
& '.\.venv\Scripts\python.exe' scripts/prepare_regional_directory.py --authorization $scope
```

The 3,383,296-byte educational index contains 517 paragraphs and 517 local
BGE-small vectors from 437 documents. The selection inspected 3,600 registry
entries. It kept 50 guidelines, 109 meta-analyses, 159 reviews and 119
systematic reviews. It held 43 records and found no eligible paragraph in
another 3,120. Existing pharmacology, prior 20-topic vectors, textbooks,
research, Wikipedia and supplementary archives were preserved. No article or
Wikipedia archive was downloaded. The new sources stay local, with separate
distributed and training rights decisions. Clinical review is pending.

The terminology index contains 62,138 retained LOINC 2.83 names and 723
distinct retained RxNorm concept IDs from three permitted search responses.
It supplies exact names and candidate IDs. It does not map drugs to a patient's
prescription or interpret laboratory values. [LOINC license](https://loinc.org/kb/license)
· [RxNorm API](https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html)

Public search returned four sourced Delhi listings, three Bengaluru listings,
two Chennai listings and two Vellore listings. The adapter supports names and
locality or PIN filters over the snapshots. Availability, credential status,
coordinates and distance remain unknown when the source lacks them. The full
India OSM extract, real appointment booking, and an opt-in searchable registry
of verified local professionals remain outside this snapshot.
[Delhi Health](https://www.aangdaan.delhi.gov.in/site/hospitals/heart)
· [Bengaluru Urban District](https://bengaluruurban.nic.in/en/public-utility-category/hospitals/)
· [Madras Medical College](https://mmc.tn.gov.in/en/aboutus/citizen-charter/)
· [Vellore District](https://vellore.nic.in/public-utility/government-hospital-vellore/)

Groq uses the existing Gateway and approved free-only GPT-OSS 20B scope.
Broader source text, personal logs, uploaded report contents and arbitrary
user utterances stay off the provider. Expired live receipts fall back to local
cited evidence where available. A new live batch requires a fresh approved
scope. Unavailable or insufficient evidence is shown in the conversation.

## Local safety and review

The guest archive migration adds one forced-RLS patient-owned table and a
validated RPC. Import is explicit, duplicate entries are idempotent within the
account, and imported records are separate from case and clinician access.
The isolated consultation migration adds a human-written sample note path
through the existing case, assignment, consent and emergency gates. The
messages view refreshes through authorized polling of persisted case events.

The sample workflow must be reauthorized when the patient starts a fresh
session or a source version changes. The consultation page exposes explicit
reconfirmation for a still-current assignment. It preserves the transcript and
assignment revision while binding access to the current patient session. A
session change invalidates a previous simulated approval. Historical check-ins
remain available while future scheduling pauses without current authorization.
For the second-pair walkthrough, sign in as the doctor in one browser profile
and open Review and Approvals so it can check the shared packet. Sign in as the
patient in another profile, open Messages, choose the case, and reconfirm
sharing. Keep both pages visible to exercise the transcript refresh. Resume
the saved appointment explicitly on the patient Appointments page.
Clinical actions, billing, deliveries to external contacts and real bookings
remain disabled. Ordinary accounts and guest storage start empty.

## Verification and remaining work

Edge captured the public entry and registration screens, guest tools and mobile
layout, and the patient workspace, Chat and mobile layout. Captures are in
`local-data/integrated-execution-001/screenshots/`. Use
`scripts/verify_integrated_browser.py` for the public, guest, patient, focused
transfer and second-pair paths. Keep captures and execution receipts in ignored
local data. The public and patient layouts follow the references' information
hierarchy and use actual account data, so empty cards are expected.

- The original asthma symptom question reached educational retrieval. A short
  follow-up retained its subject. A broader-index probe returned three exact
  citations for pulmonary embolism and one for rheumatoid arthritis. The
  recorded cold pulmonary embolism request took about 9.8 seconds and the warm
  rheumatoid arthritis request took about 0.1 seconds. These are probe timings.
- The bounded provider receipt records a verified GPT-OSS 20B paraphrase and a
  later generation rejected by the source-word guard, which displayed the
  cited extract. Three provider requests used 3,282 input and 387 output
  tokens in total at INR 0. For the verified reply, generation took 0.78 seconds
  and used 1,181 input and 158 output tokens. The verifier took 6.81 seconds
  and used 920 input and 142 output tokens. General source coverage is local;
  external generation is limited to separately permitted evidence and topics.
- Edge uploaded a permitted lab-table PNG, rendered extracted fields, confirmed
  the transcription, and removed the displayed report. The second sample case
  also uses a retained confirmed transcription. The three fixture rows kept
  both readable decimals, all three printed ranges and the unreadable value's
  `?` marker. OCR showed an 84% engine score with page and line locations.
  Accuracy for skewed scans, handwriting, multilingual prescriptions and
  complex multi-page reports remains unverified.
- Edge saved and reopened guest readings, exported JSON, and removed a journal
  entry after confirming. A new patient account imported one selected guest
  measurement, repeated the import without a duplicate, and read it in Medical History. The
  sample provisioner recorded a delivered in-app reminder and completed
  check-in and opened the assigned doctor's progress review. A later run
  found the retained observation and avoided generating a duplicate.
- After a Uvicorn restart, the patient reconfirmed sharing and both Edge
  sessions reopened the original sample transcript. Each participant sent a
  new note and the other saw it without manually reloading. The elapsed
  final check was 32 seconds including doctor sign-in and MFA. The note path
  requires an authorized assignment in the isolated test profile.
- Frontend lint, all 99 frontend checks and the production build passed. The
  focused backend run had 140 passes and eight skipped cases. A targeted rerun
  after the consultation change had 53 passes and the same eight skips.
- Live provider use retains a bounded authorization lease. Token streaming,
  broader eligible source processing, national facility coverage and public
  discovery of verified EzCare doctors remain open. Consultations poll the
  server. Push delivery, durable unread counters and message attachments remain
  open. Real documents, clinical release and external appointments stay closed.
  Independent clinician review, a broader accessibility review and a full
  clean doctor credential submission were outside the completed checks.

For independent review, check each source's population, currency, jurisdiction
and exact paragraph against the returned statement. Use the retained synthetic
report cases to review extraction, uncertainty and emergency interruption.
Measure access revocation and race failures separately from answer quality.
These engineering checks cannot establish clinical validity.
