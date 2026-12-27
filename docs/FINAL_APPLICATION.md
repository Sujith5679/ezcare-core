# Final application and pre-training handoff

## Run the existing website

Start Docker Desktop with its Linux engine. From Core, prepare the intended
profile once or after an upgrade. Use `clean` for ordinary accounts and `test`
for the two established practice pairs. The preparation task uses pinned local
images and additive migrations.

```powershell
$env:EZCARE_LOCAL_AUTH_MODE = 'password'
& '.\.venv\Scripts\python.exe' scripts/prepare_application.py --environment clean

$env:EZCARE_LOCAL_ENVIRONMENT = 'clean'
& '.\.venv\Scripts\python.exe' -m uvicorn ezcare_core.local_auth:product_application --factory --host 127.0.0.1 --port 8000 --no-access-log
```

In a second terminal, open Core's `frontend` folder and run `npm.cmd run dev`.
Open <http://127.0.0.1:5173>. For a test launch select `test` in both commands.
View the saved practice credentials privately in PowerShell with
`scripts/setup_demo_accounts.py --show-private` or add `--journey` for the second
pair, using the Core Python interpreter.

## Ordinary inference configuration

The default is `EZCARE_CHAT_PROVIDER=offline`, with local cited retrieval.
To use Groq, configure `EZCARE_CHAT_PROVIDER=groq`, a free-only Groq project key
in `GROQ_API_KEY`, and `EZCARE_GROQ_FREE_ONLY=1` in the backend environment.
The default is `openai/gpt-oss-20b`. An explicitly selected model must also
appear in `EZCARE_CHAT_MODEL_ALLOWLIST`. `EZCARE_CHAT_REQUESTS_PER_MINUTE`,
`EZCARE_CHAT_INPUT_BUDGET`, `EZCARE_CHAT_OUTPUT_TOKENS`, and
`EZCARE_CHAT_TIMEOUT_SECONDS` set the operational bounds. The application
serializes active inference, backs off on rate limits, and uses exact cited
local extracts when a generated claim fails validation. Historical execution
receipts are kept for reproducibility. Ordinary inference uses the configured
provider and rolling rate limits.

The provider receives selected and attributed public reference excerpts and
server-written instructions. Guest and patient wording, reports, identifiers,
saved conversations and clinical memory stay out of Groq payloads. The active
acquired-publication index remains local-only. The public assistant and signed-in
Chat share this routing. The product supports local conversation history and
short contextual follow-ups within the current conversation.

For a separately reviewed and already installed Ollama model, set the following
before starting Uvicorn. Start Ollama with `OLLAMA_NO_CLOUD=1` before enabling
Core's local-only configuration. The Gateway connection accepts only loopback
IP addresses and sends a CPU-only request with one active inference. Start
with 4,096 context tokens on this machine and adjust following local measurement.

```powershell
$env:EZCARE_CHAT_PROVIDER = 'ollama'
$env:EZCARE_OLLAMA_LOCAL_ONLY = '1'
$env:EZCARE_CHAT_MODEL = 'medgemma2:e4b'
$env:EZCARE_CHAT_MODEL_ALLOWLIST = 'medgemma2:e4b'
$env:EZCARE_OLLAMA_CONTEXT = '4096'
```

Ollama's native stream is buffered and schema-validated under Gateway contract
0.1 before the UI receives an answer. Incomplete output and tool calls fail
closed. The MedGemma 2 E4B tag is published, and the current listed artifact is
about 7.5 GB. Actual CPU/RAM fit, licensing review for deployment, inference
quality, and model activation remain separate checks. [Ollama chat API](https://docs.ollama.com/api/chat) · [Ollama local-only setting](https://docs.ollama.com/faq) · [MedGemma 2 E4B listing and terms](https://ollama.com/library/medgemma2%3Ae4b)

## Product boundaries

Clean doctor onboarding collects password, TOTP and professional credentials.
An administrator must check the official register and identity evidence, then
approve a specific revision. A verified, MFA-authenticated doctor can publish
times and withdraw unreserved slots. Signed-in patients on their own profile
can confirm, reschedule or cancel local practice reservations. The verified
doctor's publication is opt-in. Duplicate and overlapping reservations are
checked transactionally. The schedule exposes no clinical record or patient
contact information and performs no external action.

Sample conversations retain the assigned participant and source checks. The
app supports a durable read cursor and explicit sharing of an already confirmed
sample transcription. The shared attachment is a source-bound reference.
The original file is outside the conversation store. In-app notices and
transcripts refresh while visible. Clinical care, prescribing, and external
booking and notifications remain disabled.

The four-city public facility snapshots stay available. Mumbai and Pune city
searches offer local official handoff links. Their policies require permission
for republication, so their listings were left on the official sites. An
operator can mount a separately authorized, digest-pinned ODbL healthcare
extract under `local-data` via `EZCARE_MAP_SNAPSHOT`,
`EZCARE_MAP_SNAPSHOT_SHA256`, and `EZCARE_MAP_RETRIEVED_AT` (Unix seconds).
The current importer accepts bounded Overpass JSON with OSM object attribution.
Mapped distances are straight-line estimates. Clinical specialty and contact
fields use only the source values. Geofabrik PBF conversion and nationwide
coverage remain future work. [Mumbai policy](https://mumbaicity.gov.in/en/website-policies/) · [Pune policy](https://pune.gov.in/en/website-policies/) · [OpenStreetMap attribution](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines)

## Knowledge and training readiness

The live registry audit found 30,982 normalized versions, 48,615 pending
candidates and 6,072 other dispositions. License metadata counts are not a
use decision. The last reconciled research inventory reports 28,088 unique
publications. It counts Wikipedia, institutional guidance, books, terminology
and community material separately. The retained Wikipedia collection contains
55,245 articles and remains supplementary. The audited and closed new batch
screened 18,340 candidates, skipped 437 previously indexed documents,
held 263 records, and found no eligible paragraph in 15,840 records. It staged
2,033 BGE-small vectors from 1,798 additional records. Two accepted passages
exceeded the embedding token cap. Embedding and finalization took 177.6 seconds.
The new index is staged only. The active 517-vector archive and earlier
indexes remain available. [Staging scope](application-knowledge-002.json) · [Dataset inventory](knowledge/DATASET_INVENTORY.md)

Run `scripts/audit_application_knowledge.py` from Core to reconcile current
registry metadata with local receipts. Source-specific training rights remain
unapproved. Model retains the frozen metadata split machinery, now groups
source-URL aliases, including tracking and fragment variants, across splits.
Eight original engineering comparison scenarios and three training-format
examples use distinct source families. No instruction-response material from the
acquired corpus is training-cleared. Independent clinical test material,
source-level rights review, stronger near-duplicate adjudication and a
nonempty approved train/validation/test split are still required.

## Verification notes

Edge verified a new clean patient account with empty bookings and a local
cited reply. A separate new doctor account completed password registration,
TOTP and submission of a clearly marked QA application. The application
remained pending and the doctor workspace denied access. In a rolled-back
PostgreSQL transaction using genuine test Auth sessions, credential matching,
independent identity evidence, duplicate rejection, recheck and suspension
passed. A second rollback test verified publishing, replay protection,
exclusive booking, rescheduling, cancellation and another patient's isolation.
The unapproved clean QA accounts remain identifiable by their QA labels.

Two Edge sessions using the existing sample accounts exchanged messages,
recorded a read cursor, and shared and opened a source-bound sample
transcription. The final run took 50 seconds including doctor sign-in and the
report interaction. The earlier capture required a backend restart before
reauthorization. The final fixtures remained isolated from ordinary accounts.

The free-only Groq verification returned an answer with two validated source
pointers through the ordinary runtime. Its generation and support-check calls
used 3,488 input and 177 output tokens in total, and took 646 and 565 ms at the
Gateway. Other attempts used cited local fallback, including policy-guard
rejections. The evaluation used original questions and permitted attributed
pharmacology passages. Expenditure was INR 0.

The local report UI exposes word-derived field confidence, source page and line,
correction controls and explicit transcription confirmation. Tesseract recovered
the 12 expected numeric fields across five synthetic English documents. The
Windows OCR fallback recovered none of those 12 fields under the same parser.
A sixth Hindi fixture checked text recognition. Descriptive median times for
the six inputs were 1.17 seconds and 0.59 seconds respectively. Clinical
correctness, handwriting and broad multilingual performance remain unverified.
PaddleOCR was considered as an alternative and requires a separate install and
evaluation.

The local clean Uvicorn and Vite processes showed working sets of approximately
37 MiB and 123 MiB in one idle snapshot. These values exclude Docker, model and
retrieval workers. The frontend lint and production build passed along with
99 frontend, 141 focused Core, 98 Gateway and eight Model tests. Eight Core
tests were skipped. Keyboard and screen-reader acceptance and full clinical
validation remain open. MedGemma execution and paid fallback stay disabled.
