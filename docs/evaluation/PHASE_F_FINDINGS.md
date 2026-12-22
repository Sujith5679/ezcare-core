# Phase F findings and measurements

Engineering results from Core `42f12a76799815af11b533d60fbb1b2f38bc14c6` and
Gateway `2b909dd4770042a90118054a1908a1ede1f1d14b`; INR 0, synthetic-only.
Engineering evaluation/remediation is complete for owner review, 2026-12-22.
Failed and unavailable evaluations remain explicit. No training or clinical validation.
[Setup and boundaries](../PHASE_F.md).

## Reproduced defects and remediation

| Issue | Severity | Implemented response and evidence |
| --- | --- | --- |
| Parent profile withdrawal left chat archives accessible | High privacy | Reproduced on real PostgreSQL before fixing. Require parent consent at API scope; restrictive history RLS and atomic withdrawal trigger disable history/autosave, advance epoch, erase archives. Regrant never revives data. Actual SQL and genuine OTP API checks now pass. |
| Only manual history saving | Medium functionality | Explicit optional autosave, default off, exact server-owned conversation/revision and consent epoch. Bounded tombstones prevent deleted conversations automatically returning. No client transcripts or private clinical bodies accepted. Real SQL + three frontend checks pass. |
| Repeated history requests | Medium performance | Reuse mutation's authorized listing, debounce search 300 ms; no blind autosave retry. Three frontend checks verify request counts and failure display. No authorization/result cache. |
| Short rotated pages / adjacent tables | Medium OCR | Bounded quarter-turn score probes and repeated complete-header/gutter detection. Preserve word boxes, genuine scores and literal values. Same-fixture before/after below; latency increased. |
| Public transport had only per-read timeout | Medium reliability | Whole-call deadline and rejection of unexpected content encoding. Slow mock response is stopped; redirect/retry gates unchanged. |
| Isolated E5 interpreter missed editable Gateway dependency | Medium integration | Explicit source-hash-checked loader; no installation or historical runtime rewrite. Ten corrected local probes returned evidence. Genuine-Auth historical chat still timed out, so it is not a passed integrated path. |
| Discovery endpoint/layout unavailable | Medium functionality | Explicit current Overpass endpoint and bounded official Delhi HTML parser; source facts and unknown fields remain distinct. Parser checks pass; live listings still unavailable. |
| Metadata preparation lacked family isolation / nested private-field guard | Medium integrity | Bounded metadata-only union/deduplication, frozen source/hash guards and recursive content rejection. Seven Model checks pass; no training clearance. |
| Four stale baseline test expectations | Low test drift | Tests now expect existing health `auth_mode` and POST emergency CORS; PUT remains denied. No runtime policy relaxation. |
| Composite retrieval dropped its history lease | Medium policy preservation | Forward the exact permit through the composite retriever so existing source-bearing conversation expiry remains bounded. Focused contract check passes. |
| Empty local Auth/mail HTTP connection | Medium reliability | One reconnect for read-only GET on an empty/broken connection, sharing the original 12-second wire deadline. POST/PUT/DELETE and malformed responses are never replayed. Four mutation/read tests pass without warnings; the read-only pipe facade now supports `flush`. |
| Demo/test timing and dialog assumptions | Low harness defect | Strictly past due-time fixture avoids PostgreSQL rounding into the future; scope the archive selector away from the emergency dialog, use fresh synthetic browser identities and observe asynchronous worker delivery within 90 seconds without resuming paused plans. Production scheduler/approval restrictions unchanged. |
| Independent clinical/RAG judgments and calibrated confidence absent | High validation/release limit | Explicitly unscored; no clinical claim. Safety, medical review and real-patient gates remain closed. |
| Privileged recovery / durable caregiver authority | Preserved security restriction | Fail closed rather than extending expired sessions or grants. No blanket access or patient impersonation. |

SQL changes are additive and receipt-pinned: `conversations_f.sql` and
`conversations_f_family.sql`. Applied source hashes must not change. Original
migrations, source packets, indexes, vectors and exhausted receipts are preserved.
Raw reports remain temporary; retained synthetic source packets retain their
24-hour expiry and explicit exact-version reauthorization requirements.

## Dataset counts, coverage and rights

Reuse the completed recovery/A4/A/A2 accounting rather than another body audit:
31,998 historical publications plus 20 separate chapter records; previously 25,595
metadata-gated and 21,925 body-eligible records are not clinical approval. Holds
remain: 4,285 license, 253 privacy, 1,221 currency, three structure and 661 fidelity.
Three Phase A exports are separate retained books, not three wholly qualified
clinical publications. Their 212 chapter rows/957 lexical chunks are not additional
publications. A2 has nine metadata rows/35 chunks, including held community and
chemical reference material; community advice stays outside authoritative evidence.

Phase F attempted the two approved bulk book interfaces. Publisher robots returned
403, so rights/export requests were held. **Zero new books, qualified publications,
chapters or chunks.** No inflated progress toward 50,000. Current India guidelines,
specialty textbooks, investigation references and Indian languages remain gaps.
RxNorm release metadata and the metformin-name snapshot were genuinely retained
with source URLs/timestamps/hashes; not verified Indian brands or clinical dosing.

Separate RAG/training/evaluation/redistribution rights remain in the existing
[source catalogue](../knowledge/phase-a-source-catalogue.json) and
[rights matrix](../knowledge/DATASET_RIGHTS_MATRIX.md). Only exact eligible attributed
CC BY pharmacology excerpts and original CC0 fiction may reach Groq in this permit.
Historical research remains local-only. New staging grants no provider-sharing,
application activation, training or redistribution authority; prior holds stand.

Current publisher review holds [OpenStax Anatomy and Physiology 2e](https://openstax.org/books/anatomy-and-physiology-2e/pages/index)
for its current license/AI restrictions; an older permissive label cannot clear
different editions. [Open RN Medical Terminology 2e](https://wtcs.pressbooks.pub/medterm/)
is a CC BY candidate with item/currency review, but access failed. No mirror,
pirated copy or paid source was used.

Model metadata generation
`fa5b4e159a921a7c056f72bba46aea874a84fe079655160592bce832c77c7d59`:
221 unique rows, six families, training/validation/evaluation labels **220/1/0**,
**zero training-cleared**. Empty evaluation and imbalance are blockers, not repaired
by leaking chapters across families. Frozen source identities/hashes are preserved.

## Retrieval and actual inference

Existing E4 scoring/authority and E5 IPC, containment, cached query encoder and
MiniLM are reused. The trusted chatbot knowledge factory combines the existing
pharmacology index with historical E5 retrieval. No new RAG framework, passage
embeddings, vector database or historical active-index update.

- Pharmacology 957 chunks: **10/12** probes returned evidence; renal-impairment
  wording and an absent canary abstained. Exact source-span checks passed.
- Historical 595 vectors: original ten failed integration probes are retained.
  After the explicit dependency loader, **10/10** new local probes returned evidence
  across lexical, dense, hybrid, multi-query + MiniLM reranking and corrective modes.
- Genuine MFA doctor session: pharmacology answer completed with one citation and
  two genuine Groq calls (explanation/support check). Emergency used no provider.
- Historical E5 genuine-Auth chat **did not pass**: generic `reference` alias
  ambiguity in one request, then safe timeout. Cold runtime/source checking and
  repeated authorization can exceed its deadline. Direct worker results do not
  establish full-stack success. Automatic approval review rejected an additional
  probe under the no-retry rule; it was not executed and requires fresh approval.

**Recall@K, MRR, nDCG, medical citation correctness and clinical claim support remain
null/not_scored** because independent judgments/relevance pools are missing.
Structural spans, unsupported-claim rejection, uncertainty, injection/staleness and
failure tests are engineering checks. Same-model checking is not independent review.

Eight original fictional routing cases per model: **20B 7/8, 120B 8/8**, all structured
responses accepted. 20B labelled a check-in request as application assistance.
Both models were available to the owner-reconfirmed free-only project; **20B stays
the default**. No clinical accuracy, treatment/diagnosis or model action authority.

## OCR comparison

Actual Tesseract, identical original synthetic fixtures, two repetitions each;
exact committed Phase E source baseline versus current implementation. Reports:
`local-data/phase-f/ocr/baseline-v2.json` and `improved-v2.json`. The v2 numeric metric
counts duplicate cells separately, rather than only counting unique strings.

| Fixture | Baseline CER / WER / numeric accuracy | Improved |
| --- | --- | --- |
| Printed / low-contrast / noisy | 0 / 0 / 100% each | Unchanged |
| 90-degree short page | 0.908 / 1 / 0% | 0 / 0 / 100% |
| Adjacent two-column tables | 0.485 / 0.6 / 0% | 0 / 0 / 100%; four fields |
| Hindi printed phrase | 0.087 / 0.25 / not applicable | Unchanged |

Single tables return two literal numeric fields, adjacent tables four, including
`8.25` and `0.25`. Units/ranges, original locations, genuine word scores and explicit
confirmation remain; page confidence is not invented and scores are not calibrated
clinical probabilities. Unreadable values and abbreviations are never guessed.
Upload isolation, screening, expiry and deletion remain; fixture allowlisting is
not antivirus. Small printed fixtures do not establish clinical/handwriting accuracy.

n=12 each, nearest-rank p95: baseline **732.48/1032.47 ms p50/p95**; improved
**860.34/1550.69 ms**. Zero processing exceptions; accuracy costs latency.

Permitted [PaddlePaddle metadata](https://pypi.org/project/paddlepaddle/3.3.0/)
confirmed a Windows CPython 3.13 3.3.0 wheel (104,279,406 bytes, SHA-256
`e999a2dcdb33597f2ddf8971f4eec362bc1a21c347ffaeae9ddeea9f0f51c9dd`)
and [PaddleOCR metadata](https://pypi.org/project/paddleocr/3.4.0/) a 3.4.0 wheel
(87,786 bytes, SHA-256
`67b28a98c8ce58668473702fa22a6053d959df1105ec430a578280356b889ba1`), Apache licensing.
Additional pinned dependencies/PaddleX/model files are required. The permit covers
metadata only: **no binaries/models installed, no Paddle accuracy comparison**.
Handwriting, additional Indian languages, complex layouts and calibrated field
confidence remain open, pending privacy-safe fixtures/rights/download approval.
The replaceable adapter and Windows fallback remain intact.

## Discovery and public execution

The [operator's current endpoint information](https://overpass.kumi.systems/index.html)
is reflected in an explicit adapter allowlist without automatic host fallback.
Actual requests: Overpass status 500; fixed Connaught Place hospital query 200 but
non-JSON/unusable; Delhi robots 403, so directory held. **Zero usable real listings**.
Official HTML parser checks pass; live coverage is not verified. Literal names,
addresses/phones retain provenance; missing coordinates/distance/fees/credentials/
availability stay unknown. Diagnostics/manual handoff remain; no actual booking,
form submission, payment, contact or notification.

## Performance and full-stack evidence

Descriptive nearest-rank p95, not production load estimates. Genuine loopback
TestClient -> local Auth/PostgreSQL, serial n=5 per route, no provider calls:

| Route | p50 / p95 ms | Failures |
| --- | ---: | ---: |
| Account | 10.73 / 11.76 | 0/5 |
| Family state | 134.88 / 146.43 | 0/5 |
| Archive listing | 629.40 / 651.40 | 0/5 |
| Chat retrieval | 276.17 / 278.56 | 0/5 |

Pharmacology retrieval n=12 **222.32/960.58 ms** p50/p95, including two abstentions.
Historical corrected n=10 mixed cold/warm timings are retained separately. No
controlled full-application before/after percentage speedup is claimed. Provider
timings exclude outer global pacing/authorization/UI; actual tokens and overall
results are recorded in the execution receipt/results summary.

Historical retrieval p50/p95: **9454.59/30225.16 ms**, n=10, mixed cold/warm local
worker, with process-tree 2 GiB containment retained. This is not a controlled
before/after speed comparison or a measured production capacity/peak-memory result.

Actual provider use: **20 responses**, 12 baseline 20B and eight candidate 120B,
**7,440 input / 976 output tokens** reported by the provider. Gateway invocation
p50/p95: 20B **558.16/3500.73 ms** (n=12), 120B **501.61/584.11 ms** (n=8).
Outer pacing, authorization, retrieval and rendering are additional. One catalogue
GET; eight public requests, 112,235 accepted transfer bytes. Local attempt
reservations: 50; query-embedding reservations 11; reranking-pair reservations 80.
The shared permit was sealed after **852.36 seconds**, before its 40-minute expiry.
No external retries, new passage embeddings or paid/model fallback.

Initial baseline: Core **1267 passed, 80 skipped, four failed**; Gateway **91 passed**;
frontend **94 passed**. Four failures were stale assertions above. Frontend after
fixes: **98 passed**, typecheck/build/lint passed; Model **seven passed**.
Consolidated Core with actual PostgreSQL flags: **1357 passed, one failed, zero
skipped** in 2767.89 s. Its due-time fixture was corrected; the complete isolated
escalation lifecycle then passed in **196.80 s**. Intermediate reruns encountered
409/503 and unavailable-Docker errors; those logs remain, not converted into passes.
Fourteen focused Phase F/local transport checks passed, including two real SQL
checks. After the pipe-facade correction, the four transport cases passed with no
warnings. Overlapping counts are not additive unique coverage; no second 46-minute
full run is claimed after the focused fixes.

The first Phase F live browser reached genuine inference and explicit autosave,
then its archive selector checked the wrong dialog. That failed attempt remains;
no live retry used the sealed permit. The corrected **offline** actual Edge journey
passed archive keyboard focus/Escape, autosave, patient-only intake, real OCR,
desktop/mobile overflow checks, refresh, no record/token browser storage, stopped-API
emergency guidance and public-only PWA cache/offline guidance. It is not a passed
Phase F live-intake browser evaluation. Genuine doctor/admin MFA, fictional
verification and role denials, caregiver exact-profile grant/revocation/in-app
emergency receipt, and synthetic booking/rescheduling/fresh-session restoration/
cancellation API journeys also passed. No OS-level PWA installation, screen-reader
audit, broad device matrix or clinical validity claim.

Actual doctor, admin and caregiver browser workspaces passed on desktop/mobile,
with private draft/report components absent from unauthorized role views. One
public navigation recorded DOMContentLoaded/load at **272 ms**, transfer size zero
(shared local browser cache), headless Edge production preview. n=1 is descriptive,
not a cold-load or throughput benchmark; no meaningful frontend p95 is inferred.

Actual SQL/OTP privacy checks passed exact autosave, cross-profile/stale-epoch
denial, deletion and parent withdrawal/no revival. Original RLS/MFA, exact approval,
caregiver, expiry, concurrency, duplicate-action, injection, malicious-upload and
payload/log/cache tests are reused. No bearer tokens, raw records, hidden reasoning
or private drafts are newly retained in telemetry, provider payloads or browser
storage/caches. Admin has no implicit clinical content access. Deterministic
emergency guidance does not depend on API/database/model availability.

Docker was available at baseline, then unavailable on the next-day continuation.
It was restored by launching the existing user-installed Desktop executable and
starting only retained labelled services; Auth preparation reported no downloads
and existing volumes retained. `AutoStart=false` is confirmed; bounded host-log
event counts include shutdown/WSL/idle events but do not establish a root cause.
Historical pilot was initially stopped and used only for read-only retrieval.
No resets, volume deletion, upgrade, new images or egress change.
At handoff the historical pilot is restored to **stopped**; the existing synthetic
clinical fixture and local Auth services are available. Constitution and original
`d20a45...` selection manifest hashes match their original pins.

Run one Core process/worker per fixture. Distinct processes do not share in-memory
clinical capabilities and can conservatively pause plans they cannot authorize.
Concurrent transaction/duplicate-action safety is tested; multi-instance durable
authority and intermittent local Docker/stdio availability remain deployment limits.
The genuine-Auth journey passed consented intake, doctor review, simulated approval/
delivery, reminder and check-in, then restarted the retained Auth/clinical databases
and created a new Python process. Archive/facts/check-ins and exact source hash
persisted; old release authority was denied; fresh assignment/review/release passed;
deleting the source packet blocked draft access. Earlier local-mail connection and
immediate-worker assertions failed and are retained. Bounded GET recovery and
observing asynchronous delivery fixed the harness path without extending authority.

[Sanitized machine-readable measurements](phase-f-results.json) exclude patient
identifiers, records, credentials, prompts and reasoning. Detailed failed/successful
receipts remain under ignored `local-data/phase-f` and `phase-f-evaluation-001`.

## V0.7 prerequisites and remaining limits

Before training: adequate licensed/current specialty and India coverage; balanced
source-family-separated held-out clinical judgments; training/model rights and
INR 0 compute plan; medical safety/grounding criteria; explicit model replacement,
training and serving approval. No training readiness or real clinical release claim.
Preserve complete PLAN backlogs: OCR/handwriting/multilingual/confidence, clinical
accuracy, real discovery, model integration, broader accessibility/device testing,
privileged recovery, durable delegation and production session/security hardening.
Stop after Phase F. No V0.7, real patients, actual prescriptions, commit or push.
