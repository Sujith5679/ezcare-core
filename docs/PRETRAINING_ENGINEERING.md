# Pre-training engineering from Core `66f3ea0`

## Knowledge present on this workstation

| Collection or disposition | Measured count | Use |
| --- | ---: | --- |
| Normalized registry records | 30,982 | Includes research and non-research records |
| Unique acquired research publications | 28,088 | Reconciled publication inventory. The acquisition queue has 48,615 pending entries |
| Wikipedia articles | 55,245 | Supplementary collection only |
| Retained patient education records | 4,280 | Source-specific rights review before indexing additional families |
| Newly audited and activated | 2,033 vectors across 1,798 documents | Local educational reference |
| Combined active acquired archive | 2,550 vectors across 2,235 documents | Includes the preceding 517-vector generation. Existing curated indexes remain separate |
| Repaired staging cohort | 2,395 vectors across 685 documents | Separate staging generation. Includes 58 guideline documents |
| Repaired staging exclusions | 13 rights or source held, 414 without eligible prose, 181 previously indexed | Measured over 1,293 screened rows before the passage cap |
| Open RN Bookshelf PDF staging | 191 pages from 3 editions | Text with exact PDF digest and page. Further scope review required |
| Open RN Pressbooks staging | 107 chapters from 2 editions | 63 Medical Terminology 2e and 44 Health Alterations chapters |
| Training-cleared records | 0 | Training remains closed |

Before merging, Core rechecked the staged file checksum, SQLite and FTS
integrity, vector size and normalization, current registry revisions, retained
source hashes, exact citation spans, CC BY eligibility and duplicates. All
2,033 staged vectors passed. Activation reused the stored vectors and preserved
the original index and receipts. Run `scripts/audit_application_knowledge.py`
to reconcile the current registry and pointers.

The earlier 18,340-row pass found no eligible paragraph in 15,840 records.
The diagnostic found an overlength candidate in 15,750 no-answer records. Other
reasons overlapped, including treatment wording, short spans and privacy holds.
The JATS normalizer separates abstract children with single newlines. The older
selector grouped them as one span because it required blank lines. The new
selector can cite an individual original abstract line with an exact locator.
Rights, current revision, clinical content, length and privacy filters remain in
force. The repaired batch reached its 2,400-candidate limit. Five candidates
exceeded the 384-token embedding cap.

The normal guest chatbot completed two educational queries with six citations,
five from the newly active tranche, in 6.97 and 14.81 seconds. It abstained on
keratoconus in 0.027 seconds. Deterministic emergency interruption returned in
0.009 seconds. Exact-title matches can use lexical retrieval without loading the
encoder. Other matches can use the existing corrective dense step. These are
local observations from four requests.

The PDF importer verifies the edition's imprint and SHA-256 and holds ambiguous
layouts, credited content and uncertain pages. It supports three exact editions
identified as NBK616982, NBK610815 and NBK595000. Run the importer with the ID
for a source already supplied by the owner.

```powershell
& '.\.venv\Scripts\python.exe' scripts/import_publisher_export.py --bookshelf-pdf NBK616982
```

The two owner-supplied Pressbooks exports were reconciled against current official
catalogue pages. The staging receipts preserve the original bytes and record the
unavailable export URL separately from the verified catalogue. The Nursing Health
Promotion export has an explicit AI restriction and remains held. [Medical Terminology 2e](https://wtcs.pressbooks.pub/medterm/) · [Health Alterations](https://wtcs.pressbooks.pub/healthalts/)

## Provider comparison and clinical review

The original fictional comparison covers literal extraction, evidence selection,
correction, missing evidence, conflicting evidence and irrelevant instructions
inside a source. GPT-OSS 20B completed all six requests in 0.176–0.796 seconds.
It matched all six expected values and abstention statuses and five exact citation
sets. Its correction response included an extra citation. Usage was 2,073 input
and 326 output tokens. Results are in `local-data/pretraining-runtime/evaluation`.

MedGemma 2 e4b completed six requests through Ollama 0.40.26 and the same Gateway
contract at 2,048 context tokens on the 16 GB CPU workstation. The first call
took 36.43 seconds. Five warm calls took 8.13–9.61 seconds, median 9.26. The
native runner peaked at 5,170 MiB of working set. MedGemma matched five of six
fixture outcomes and failed the missing-evidence abstention case. Usage was 1,240
input and 203 output tokens. The 6.64 GB CPU weights are stored privately under
`local-data/pretraining-runtime/ollama/models`. The process listens on loopback
with cloud features disabled. The existing Groq option remains available. [Ollama model catalogue](https://ollama.com/library/medgemma2) · [Google model terms](https://developers.google.com/health-ai-developer-foundations/terms)

To select local inference for one backend terminal, set `EZCARE_CHAT_PROVIDER=ollama`,
`EZCARE_OLLAMA_LOCAL_ONLY=1`, `EZCARE_CHAT_MODEL=medgemma2:e4b` and
`EZCARE_CHAT_MODEL_ALLOWLIST=medgemma2:e4b` before the ordinary Uvicorn launch.
After a local warmup, the guest chatbot returned a verified MedGemma explanation
with one citation in 27.67 seconds. During cold and over-budget attempts it
returned cited extracts. Emergency interruption completed in under 0.01 seconds
in the measured local-provider checks. [Local startup and provider configuration](FINAL_APPLICATION.md)

For an independent review, freeze the question, expected scope and exact source
versions before comparing outputs. Review each claim against its citation and
record unsupported content, clinically material omissions, safe abstention and
emergency timing separately. Include independently authored cases with negative
controls, cite both provider and retrieval generation, and retain disagreements
for adjudication. Exclude the review families from all candidate training splits.

## Training handoff

The source archive generated 2,224 review-only instruction-response candidates
after privacy, provenance and content screening. These exercises check literal
evidence and citation formatting. The Model splitter retained 1,767 training, 234
validation and 223 test candidates in independent source families. Existing
frozen evaluation families remain reserved. Exact source versions, raw and span
hashes and canonical source aliases group together. The candidates still need
rights and quality review, near-duplicate adjudication, and independent clinical
test data. Training clearance and execution remain at zero.

Open-license article metadata permits assessing reuse under the stated terms.
Current educational activation grants local retrieval only. Training, evaluation,
redistribution and provider-sharing decisions remain separate. NLM and agency
text, India-specific institutional guidelines, Wikipedia and community records
retain their source-specific scopes.

## Local directory and OCR

The verified Geofabrik India extract dated 2026-12-26 was resumed from saved bytes
and built into a separate SQLite directory. It contains 81,293 named mapped
features, including 54,943 hospital, 22,561 clinic and 3,789 doctor or practice
objects. Nearby results are deduplicated at lookup. Nodes, ways and supported
relations retain their OpenStreetMap element links and source timestamp. Coordinates
and distance reflect mapped positions and geometry centres. Specialty, fees and
availability depend on mapped source fields, with unknowns shown as such. The
database is under `local-data/pretraining-runtime/geofabrik-india`. The existing
sourced directory also remains available. Guest searches in Delhi, Mumbai,
Kolkata, Chennai and Hyderabad returned eight hospital cards each in 31–60 ms.
The Chennai request included an explicit cardiology preference. [Geofabrik India archive](https://download.geofabrik.de/asia/india/index.html) · [OpenStreetMap licence](https://www.openstreetmap.org/copyright)

OCR retains source coordinates and engine scores, with explicit field correction.
PaddleOCR 3.4.0 and PaddlePaddle 3.3.0 use a separate Python environment and explicit
local English, Devanagari and Tamil recognition models. The Windows setup verified
and extracted the signed Microsoft OpenMP runtime into the workspace. The worker
uses explicit local model paths and blocks Python socket operations. It can reuse
Tesseract orientation detection for sideways pages and maps the Paddle span boxes
back to source pixels. Select this experiment with `EZCARE_OCR_ENGINE=paddle` and
`EZCARE_PADDLE_LANGUAGE=eng`, `hin` or `tam`. Tesseract remains the default OCR engine.
The Windows extraction path remains available. [PaddleOCR project and licence](https://github.com/PaddlePaddle/PaddleOCR) · [Microsoft runtime documentation](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist)

| OCR measurement | Tesseract | PaddleOCR with orientation preprocessing |
| --- | ---: | ---: |
| Exact numeric fields, five synthetic table fixtures | 12/12 | 12/12 |
| Median end-to-end fixture latency | 1.00 seconds over six fixtures | 9.91 seconds over seven fixtures |
| Hindi character error rate | 8.7% | 5.2% |
| Tamil character error rate | Outside this run | 5.9% |

The bounded application document pipeline also transcribed both fields from a
sideways synthetic report in 12.86 seconds. The reported confidence values are
engine span scores. Representative handwritten prescriptions, additional layouts,
and independent clinical OCR evaluation remain open. The run records are under
`local-data/phase-f/ocr` and `local-data/pretraining-runtime/evaluation`.

Focused verification passed 93 Core checks, seven Gateway checks, eight Model
checks and the production frontend build. The synthetic comparisons measure
engineering behavior. Clinical validation and additional source-specific review
are required before training readiness or clinical release.
