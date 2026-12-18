# Phase D - Functional and intelligence improvements

Continued clean Core `1e8b3196b79f4ce2b94a033e11b7ecc3208febd4`. Gateway's accepted uncommitted Phase B/C work and contract 0.1 are preserved; Model remains a preparation scaffold without an initial commit. No dependency/model download, embedding run, training, Phase E, commit or push.

## Run the existing application

From the Core directory, the original synthetic offline application remains available:

```powershell
.venv\Scripts\python.exe scripts/run_demo.py --frontend
```

Phase D uses the same PWA/API/supervisor, with a separately scoped real-reference mode. **The demonstrated Phase D lease has now expired.** The commands below describe its setup; renewed real-source/provider execution requires a fresh bounded permit and pin. The offline command above remains available:

```powershell
# Requires the current, unexpired exact owner permit; these commands do not renew it.
.venv\Scripts\python.exe scripts/run_demo.py --phase-d --authorization-sha256 8891a3aad1f7dc95127e72f1068b79041bafdd2c1e668fe179583c2aa52fd77d --frontend
# Optional genuine inference AND separately permitted source sharing:
.venv\Scripts\python.exe scripts/run_demo.py --phase-d --llm-mode live --share-source-evidence --free-tier-confirmed --authorization-sha256 8891a3aad1f7dc95127e72f1068b79041bafdd2c1e668fe179583c2aa52fd77d --frontend
```

Use the existing ignored Gateway key or `GROQ_API_KEY`; never put secrets in frontend variables. `EZCARE_AI_MODEL_ID` remains `openai/gpt-oss-20b`. The owner confirmed the existing account is free-only; this integration cannot independently inspect billing. No paid/model fallback exists. Source retrieval works without a provider; omitting `--share-source-evidence` keeps real source content local even when conversation inference is enabled.

The owner approved [the exact Phase D manifest](phase-d-functional-001.json). Its global 30-minute lease starts on first execution and is shared across public requests, local retrieval and Groq, including restart and final-delivery checks. Limits: 80 local queries, 20 completions, 160,000 conservative input units, 20,480 reserved output tokens, eight exact public HTTPS requests, 8 MiB public source bodies and 16 MiB public storage. Calls are serial and paced; retries, redirects and paid fallback are disabled. Counters and expiry must not be deleted/reset. Later execution requires a newly bounded approval and matching manifest/pin. The exhausted Phase C permit is untouched.

For synthetic database workflows, launch Docker Desktop independently, then:

```powershell
.venv\Scripts\python.exe scripts/doctor_local.py
.venv\Scripts\python.exe scripts/prepare_family.py
# Add --feature family (or memory/care) to the existing launcher.
```

The fixture retains its labelled container, named volume, forced RLS and socket-only access. No image pull, reset, schema replacement or volume deletion was needed.

## D1 - Real knowledge and explanations

Registered the existing Phase A-to-E5 evidence adapter in the finite knowledge graph. The authorized immutable generation is `4975a4fe5cd94a2b06191cd7cd24936ae776c14b17fde5d115bd8fb70dbe29b5`: **957 eligible CC BY 4.0 chunks from 71 nursing-pharmacology records**, not a broad multispecialty clinical library. Original articles, vectors, fingerprints and held/restricted sources are untouched.

The source path reuses existing FTS queries, source-byte checks, E5 request/response contracts, reciprocal rank fusion and authorization hooks. Added bounded terminology rewrites, lexical/structured-heading hybrid ranking, deterministic relevance reranking, contextual qualifications and corrective compact queries. At most three source queries run per request. This is not dense hybrid retrieval: no new vectors/query embeddings or neural-reranker execution were authorized. The existing E5 configuration now treats local retrieval authority independently from external-provider sharing; older dense cohorts remain separately gated.

Local selection returns actual source wording with exact document/version/section/character/hash citations. Optional explanation generation selects a closed catalogue of backend-located source quotes, rather than inventing quotations. Every generated claim needs an exact source pointer, conservative vocabulary/quantity/negation guards and a separate support-check call through Gateway. The second call uses the same 20B model; it is not independent clinical validation. Unsupported generation falls back explicitly to source wording. Required qualifications, attribution, jurisdiction and uncertainty remain visible. Community discussions are excluded from this source scope.

Questions such as `Reference: what is drug absorption?` and `Reference: explain the meaning of drug metabolism` use the real reference path. Explicit reference questions interrupt questionnaire routing without becoming intake facts. Patient-facing clinical answering stays closed. The book is Canadian educational material; currency and Indian applicability remain unassessed.

## D2 - OCR and document intelligence

The earlier ten-second readiness test could fail while the contained worker was legitimately within its 30-second budget. The API also allowed queued work to wait separately without an end-to-end processing deadline. These were concrete readiness-contract defects; the historical failing run lacks stage telemetry, so a single retrospective cause cannot be proved.

Added one 35-second queue/processing bound, an explicit processing deadline in status, bounded UI polling and a test that follows that contract. Retained the worker's 30-second containment limit and cancellation cleanup. Python pixel loops in deskew scoring now use native Pillow reductions, reducing contention. Small images upscale before filtering, with boxes mapped back to source coordinates. OCR pages expose actual stage timings; individual fields expose genuine engine scores, never calibrated medical correctness. Table-header variants and scientific notation improved; ambiguous decimal commas remain unparsed. Unverified OCR values still cannot drive automatic range comparisons. Corrections retain their originals and never become clinician verification automatically.

The same exact bytes may reuse an existing extraction only within the same actor/session and authorization snapshot; corrections and confirmation state are not reused. No global document cache was introduced. Windows job containment/fallback remain; POSIX process groups and worker rlimits prepare portable execution. Linux/macOS were not available for an actual portability run.

Functional warm observations on the same synthetic PNG: direct OCR **2.691 s before / 1.636 s after**; contained worker **4.919 s before / 4.027 s after**. These are observations with uncontrolled cache/load, not a benchmark or guaranteed speedup. The former failing readiness/correction/deletion check now passes, as do rotated-page, Hindi, numeric/layout and uncertainty checks. Handwriting remains unreliable; unreadable fields require explicit source verification.

### PaddleOCR assessment

The installed Tesseract stack is working with English/Hindi/orientation models. [PaddleOCR](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/OCR.html) and [PP-StructureV3](https://www.paddleocr.ai/main/en/version3.x/pipeline_usage/PP-StructureV3.html) are candidates for richer layout/table and multilingual/handwriting assessment. Its [code license is Apache-2.0](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE); [installation](https://www.paddleocr.ai/main/en/version3.x/installation.html) requires a compatible inference engine and separately reviewed model artifacts. The approved permit explicitly excludes those downloads. No Paddle runtime comparison or accuracy claim is made. A future pinned local installation/model permit is needed; the replaceable OCR boundary is retained.

## D3 - Medical workflows

Improved literal symptom variants, negation lists, hypothetical wording, contextual follow-ups and corrections. Negated severity is kept unknown rather than promoted into a positive severity fact. Invalid model fields are quarantined individually; validated literal fields can survive an invalid follow-up choice. Labelled inputs and explicit literal corrections avoid unnecessary model calls. Previously consented relevant history remains local and avoids repeated questions. Triage still interrupts deterministically and the model cannot clear escalation.

Acquired four actual [RxNorm public API](https://lhncbc.nlm.nih.gov/RxNav/APIs/RxNormAPIs.html) responses: version and three name searches. Version **07-Dec-2026**, API **3.1.358**. Cached source-backed product-name candidates are available in Chat, with exact URL/version/hash/time and the required NLM disclaimer. This is US nomenclature, not Indian brand availability, composition verification, prescribing or drug-interaction clearance. No current chat/record is sent to RxNorm. [API terms](https://lhncbc.nlm.nih.gov/RxNav/TermsofService.html) and the [name endpoint](https://lhncbc.nlm.nih.gov/RxNav/APIs/api-RxNorm.getDrugs.html) govern this non-proprietary scope; proprietary endpoints were excluded. RAG/name-reference permission is distinct from training and redistribution review.

Reports now show a readable local source-field summary, field confidence and separately sourced general monitoring education; raw reports never enter Groq. Doctor-only fictional drafts can attach **separate real educational background**, explicitly not support for fictional differentials or care. Its exact source generation is content-bound, revalidated and expiry-capped; approval targets bind the actual configured model. Conditional serialization preserves older draft hashes when new optional content is absent. Existing patient, assigned-doctor, consent, MFA and case boundaries remain.

Recovery reporting now uses the latest bounded observations, flags truncated history and recognizes explicitly unresolved improvement concerns. A separate algorithm revision refreshes stale cached summaries without changing the PostgreSQL/RLS contract. Missed responses still never imply recovery and existing unresolved alerts are not silently resolved.

## D4 - Discovery and acquisition outcomes

Fixed an Overpass output defect: `out tags` can omit node coordinates; the adapter requests `out body center` for usable positions. Existing source-aware deduplication, explicit ranking, unknown fields and manual handoff remain. New durable diagnostics retain finite HTTP/timeout/status/byte/latency fields, never provider bodies or private queries. Official PDF access requires successful robots permission at both adapter and transport layers.

The authorized live batch made **seven requests**, retaining **361,824 public source-body bytes**. RxNorm's four requests succeeded. Overpass status timed out, its hospital query returned **HTTP 502**, and DGHS robots returned **HTTP 403**. The conditional PDF was not attempted. **Zero usable hospital listings** were returned; no alternate host, retry, contact or booking was attempted. The earlier discovery run did not preserve enough status information to prove the same historical cause. Current failures are now diagnosable. Official manual links remain available; broader provider coverage requires future bounded execution.

This acquisition adds real medication-name snapshots, not publications or medical guidelines. The historical **31,998-publication** count and 50,000-publication target are unchanged. Parallel quality-led acquisition continues as a backlog under new grouped permissions; it does not block the implemented workflows.

## D5 - Verification, metrics and remaining limits

The real API journey passed local reference retrieval **without Groq**, eight medication-name candidates, consented memory reuse, zero-model-call correction, clinician-only draft/background, exact live model binding, consent revocation and emergency interruption. A separate real response passed the generated-explanation contract and support check. Some model explanations were rejected and fell back conservatively; the initial intake fallback was retained in the receipt. Final browser journeys passed real citations, actual Groq conversation/intake, missing-evidence abstention, a deliberately closed local transport, deterministic emergency guidance and empty application storage. The natural-explanation API result and browser reference/fallback outcomes are recorded separately, not presented as universal success.

Execution recorded **17 genuine 20B provider responses**, **17,735 input / 2,431 output tokens** reported, and 69,145 conservative input / 14,848 output reservations. Latency including pacing: **525.05-6,982.24 ms**, median **6,381.91 ms**. There was one accepted explanation and five guarded generation fallbacks in this small functional demonstration; this is not a clinical evaluation. **25 local source queries** ran. No further external calls were made after these observations. Metadata-only receipts and screenshots remain under ignored `local-data/phase-d-functional-001/` and `local-data/phase-d-reference-chat.png`.

Focused checks passed: 133 affected evidence/medication/document checks, 62 intake/OCR/Phase D checks with one opt-in skip, the existing runtime/discovery checks, 90 frontend checks/build/typecheck/lint, and three actual PostgreSQL consent/exact-draft/recovery/RLS workflows. Counts overlap; they are not summed as independent coverage. Changed-file Ruff/compilation/whitespace checks passed. The prior A2 index generation and all 81 protected authority pins remained unchanged; the Phase A index and 76 historical pins also verified. No comprehensive evaluation framework or accuracy benchmark was added.

Docker and its existing fixture were restored without reset/download. `doctor_local.py` observes a running fixture and `AutoStart=false`; bounded log event counts include shutdown, WSL-error and idle mentions. Counts do not establish a causal shutdown diagnosis. Persistent availability across task-shell teardown/restart remains unverified; launch Docker independently and inspect diagnostics if it disappears. No Docker settings were silently changed.

Remaining work: broad authoritative/specialty/India knowledge and medication identity coverage, separately permitted dense/query embeddings and neural reranking, independently validated claim entailment/clinical rules, larger contextual language coverage, Paddle/handwriting/complex layout evaluation, field-score calibration, actual non-Windows execution and successful live discovery/provider coverage. Preserve all historical security, OCR, clinical, discovery, model and data-governance backlogs. These limitations do not open real-patient or clinical execution gates. Stop after Phase D; Phase E and training are not started.
