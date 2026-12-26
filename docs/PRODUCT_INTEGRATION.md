# Unified local EzCare

Core baseline `830c5275ae87d7ccbf335a03bcddd050ff36a4b0`. The Gateway
remains on its existing contract and its working tree was left alone. The
Model workspace remains a preparation scaffold. This release uses Supabase
password sign-in and PostgreSQL. Choose the database profile at launch. Both
profiles use the same React pages and Uvicorn entry point. Use the isolated
sample profile to explore simulated clinical workflows.

## Start the application

Run database preparation once or after a schema upgrade. Use `clean` for the
unseeded installation or `test` for sample records. Both retain their existing
volumes. Run the sample provisioner only for the test installation.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment test
& '.\.venv\Scripts\python.exe' scripts/setup_demo_accounts.py --case --show-private
```

The last command displays the passwords and doctor's TOTP setup key in your
interactive terminal. Keep those values private. Start the API and frontend
in separate PowerShell terminals. Open **http://127.0.0.1:5173** and use the
ordinary sign-in page. Stop an existing EzCare server bound to your chosen
port before launching another instance there.

```powershell
$env:EZCARE_LOCAL_ENVIRONMENT = 'test'
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

```powershell
Set-Location frontend
npm.cmd run dev
```

For the clean installation, prepare and start with `clean` and omit the sample
provisioner. Registration, profile settings, consent, conversation storage and
doctor credential review use the clean stores. Doctor and administrator access
requires MFA and approval. Credential review uses the registry and independent
identity evidence. Official documentation located a public search interface.
No documented permitted verification API was identified, and this run made no
registry lookups for individual practitioners. [NMR search](https://nmr.nmc.org.in/search-doctor)
· [Indian Medical Register](https://nmc.org.in/information-desk/indian-medical-register)
· [Setup and operator review](CLEAN_APPLICATION_SETUP.md)

Use `Invoke-RestMethod http://127.0.0.1:8000/api/v1/readiness` to check whether
local Auth responds and which education and document resources are loaded.
`/api/v1/health` checks only that the API process is reachable.

## Prepare or verify the approved knowledge generation

Run the preparation command from Core using the already installed, locked CPU
embedding environment. The authorization below identifies the scoped product
batch. It permits only the named pharmacology generation. A broader source,
model, embedding strategy or activation needs its own approval. The worker
validates the staging index and original source hashes, checkpoints complete
batches in SQLite, checks storage and integrity, then writes an active pointer.
Re-executing against the intact generation reuses all committed vectors.

```powershell
& '.\tools\embedding-benchmark\.venv\Scripts\python.exe' -u -I -B scripts/prepare_product_knowledge.py --authorization 8c1be3dd1f0c6ee01543e2e1a0a8bd8f4337ee74e5cf0607dd48f0f757e85d1b --activate
```

The build generated **924 distinct passage vectors** from **70 chapters** of
*Fundamentals of Nursing Pharmacology, 1st Canadian Edition*. It took **80.6 s**
and created a **4,337,664-byte** dense index. The existing Phase A FTS generation
remains the lexical base. The versioned product generation is
`06e80813463ccc103ff49e67001cbf404ba17cac397ea0845c6e3fe5b2868083`.
Relevance-ranked lexical, heading and optional dense candidates flow into the
existing LangGraph grounding and citation checks. At startup the API loads the
active index metadata. Ingestion and passage embedding have their own command.
Query encoding uses the isolated E5 worker. Local request and dense-query
reservations persist in the execution receipt. This scope allows 80 lexical
operations and 40 dense query embeddings, so one question can consume multiple
lexical operations. The provider quota is separate.
The reuse check completed with **zero** new vectors.

Try **What is drug absorption?** or **What is drug metabolism?** in Chat.
Educational retrieval is authenticated and uses fixed topics. Personal text,
stored chat, patient context, reports and identifiers do not reach Groq. The
offline path shows exact cited source wording when supported and abstains when
evidence is insufficient. Public education is separate from patient clinical
answering and simulated doctor review.

The Gateway reads `GROQ_API_KEY` from the ignored Gateway `.env` or the backend
process environment. `EZCARE_AI_MODEL_ID` defaults to `openai/gpt-oss-20b`.
The exact permit controls allowed models, requests, pacing and expiry. To use
the live branch during a current approved run, set
`EZCARE_PRODUCT_LIVE_AUTHORIZATION` to that run's implemented permit digest and
`EZCARE_PRODUCT_FREE_ONLY=1` after confirming the project is free-only.
The completed evidence below belongs to `product-integration-001`. Its receipt
expires 30 minutes after creation. Expiration and exhaustion require renewed
approved scope. Clear the two variables for offline operation.

## Verification and limitations

| Area | Observed result |
| --- | --- |
| Browser | Edge opened the isolated patient and doctor workspaces with genuine password login and doctor TOTP. The patient saved a cited answer with consent and reopened its attribution after a reload and backend restart. Edge uploaded an original test report, confirmed the transcription and deleted the temporary source. Deterministic emergency guidance, assignment navigation and logout worked. |
| Live RAG | Drug absorption returned a Gateway-generated explanation with two exact citations in 13.16 seconds as measured in the browser. Four GPT-OSS 20B completions used 5,606 input and 402 output tokens. A drug metabolism generation failed the separate model support check and fell back to source wording. Bioavailability abstained on insufficient evidence. Following the API restart with live inference off, a drug metabolism query returned one exact citation in 7.06 seconds, with dense candidate evidence and 0.49 seconds of worker-side dense processing. Offline retrieval reused the stored vectors. |
| Discovery | Delhi's robots request returned HTTP 403, so its directory body was held. Overpass status returned 200, and the fixed-area interpreter request returned 504. There were zero verified listings. The application surfaced official directory links, with no fictional substitution in public search. Cached map results, when acquired, carry their retrieval date and ODbL attribution. [OSM license](https://www.openstreetmap.org/copyright) |
| OCR | Tesseract completed six generated printed, rotated, noisy, low-contrast, two-column and Hindi inputs in a median 1.46 s, recovering 12 of 12 expected numeric values. Windows OCR was faster at a 0.80 s median and recovered zero of those structured values with the same extraction rules. Tesseract remains the default with Windows as a fallback. The sample covers one Hindi text image, and handwriting, PaddleOCR and real report accuracy remain unverified. |
| Corpus | Both approved acquisitions closed. They added 27 unique research publications, seven community educational items and 21 supplemental structured references. A separate owner-archive import staged 62,138 exact LOINC laboratory code/name pairs for private review. Acquisitions remain separate from the active reference slice. [Verified inventory](knowledge/DATASET_INVENTORY.md) |

The clean API and Vite started independently. The public landing page fit
Edge's 390 px viewport without horizontal scrolling. Focused backend tests,
98 frontend tests, lint and the production build passed. The owner had active
browser connections to the existing test application, so this run restarted
only its own verification backend. PostgreSQL restart recovery was not rerun.

The active edition supports narrow English-language educational pharmacology.
Broader clinical sources, MiniLM promotion, current India-specific guidance,
general live conversation and live intake or doctor draft assistance remain
open. The existing sample workflows handle deterministic intake, case review,
appointments and follow-ups. Their staged workflows and fixtures are kept
separate from clean records. Full sample history across every workflow,
owner-reviewed current source expansion, production security verification and
independent clinical adjudication are outstanding. Patient clinical deployment,
real prescriptions, treatment, real bookings, and model training remain closed.

For clinical review, start with source-faithfulness and abstention on the
three recorded educational questions. Add separately held-out fictional cases
for medication-identity ambiguity, symptom negation, urgent deterioration,
unreadable report values and stale approval. A qualified reviewer should score
exact citation support, population qualifiers, escalation and potential harm.
Keep the adjudications out of training and report critical failures individually.
