# Phase C - Live LLM integration and functional intelligence

Implementation continues Core `432622f633140c38c87c38d0dfcc699903186d85`, with the existing uncommitted Gateway Phase B refactor preserved. Gateway contract 0.1 and dependency pins remain unchanged. Model's uncommitted preparation scaffold has no initial commit; no training/runtime work is performed there. This is the same private synthetic chatbot and LangGraph application.

## Setup and modes

Run commands from the Core directory. Offline remains the default and needs no provider credentials:

```powershell
.venv\Scripts\python.exe scripts/run_demo.py --frontend
```

For live mode, use a **free-only Groq account/project** and put `GROQ_API_KEY` in the environment or existing ignored `../ezcare gateway/.env`. Core reads only the key from that file, never prints it, and never sends it to the frontend. Do not put keys in `VITE_*` variables. Set the Core model explicitly if desired:

```powershell
$Env:EZCARE_AI_MODEL_ID = 'openai/gpt-oss-20b'
.venv\Scripts\python.exe scripts/run_demo.py --llm-mode live --authorization-sha256 efdfee1dca68813e7df331ef72a69d0392c0f9ceb72003c2e51048c4220e812a --free-tier-confirmed --frontend
```

**The owner approved and this run consumed the pinned [synthetic live permit](phase-c-live-001.json).** Its 24-completion counter remains exhausted; do not delete/reset its receipt. A future live session requires a newly bounded owner-approved permit and matching pin. The commands describe the approved setup; they do not renew authorization. `--free-tier-confirmed` is an owner assertion, not an API billing check: Groq does not expose the account billing state through this integration. Never use a paid/billing-enabled account for this milestone. No paid fallback exists. Environment presence alone cannot enable live mode.

Open `http://127.0.0.1:5173`, choose Private staff sandbox and attach the ephemeral fictional doctor token printed by the launcher. Simulated MFA is clearly labelled; production identities and real patient data are prohibited. Use made-up inputs, for example `SYNTHETIC hello, how can I use this app?`. Live configuration and individual conversation origins are displayed separately from deterministic fallback. The ordinary patient path cannot use live clinical answering.

To use consented memory/doctor drafts, start Docker Desktop, prepare the existing isolated fixture without reset/pull, then add `--feature memory` (or retain `--feature family` for the already implemented complete private workflow):

```powershell
.venv\Scripts\python.exe scripts/prepare_family.py
.venv\Scripts\python.exe scripts/run_demo.py --feature memory --llm-mode live --authorization-sha256 efdfee1dca68813e7df331ef72a69d0392c0f9ceb72003c2e51048c4220e812a --free-tier-confirmed --frontend
```

The source container uses socket-only access with no network or published ports. Docker became unreachable again at final cleanup; its stopped engine prevented a final container-state check. No reset, stop, volume deletion or image change was performed during cleanup; restart Docker and rerun the existing prepare command before a database-backed launch. No data reset, volume removal, image/dependency/model download is needed. Old direct launch commands remain available. `scripts/run_demo.py --check` checks imports only and performs no live call.

## Bounded execution and zero-cost controls

The manifest remains pinned as proposed (including its historical pending-approval text); the owner subsequently approved that exact hash. The immutable permit allows at most **24 20B completions and one model-list GET**, 120,000 conservatively reserved input-token units, 24,576 maximum output tokens, 1,024 output tokens per call, a 20-minute permit, ten-second call deadlines, one concurrent dispatch and seven-second pacing. Gateway/SDK retries are zero. Limits are ceilings, not a target. Existing per-chat/agent/turn limits still apply; the live graph uses a 35-second base deadline while preserving existing longer document/specialist bounds and UI requests remain bounded.

`local-data/phase-c-live-001/receipt.json` is an atomic, locked metadata-only ledger. Reservations happen before dispatch and survive failures, cancellation and restart; the same receipt cannot renew its expiry or reset counters. Unknown outcomes are not silently retried. A 429 starts a cooldown; the application abstains or uses its deterministic fallback rather than switching model/provider. Only a later explicit user request may try again within the remaining permit. Token usage is reported when returned; missing usage is unknown, not zero. Latency includes any permit pacing. A provider response is distinct from successful local semantic validation.

Receipts contain task/model/status/timestamps/latency/token totals, never keys, prompts, patient identifiers, raw source records, model output bodies or hidden reasoning. GPT-OSS requests set `include_reasoning=false`, low reasoning effort, no tools and no streaming. SDK diagnostic suppression is active for both completions and the model catalogue. The optional structured wire format inlines local schema references and leaves unsupported uniqueness/numeric constraints to authoritative local validation. It does not alter the public Gateway request/result contract; original local schema/policy validation remains authoritative and structured replies must identify the requested model.

## Functional integration and boundaries

- The existing supervisor uses live intent recognition for authorized private requests. Deterministic emergency detection runs first and the model cannot suppress known clinical routing cues. Normal greetings/app navigation have a separate bounded nonclinical response task; medical statements use the evidence path.
- Adaptive intake now accepts the explicit live runtime as well as the offline provider. The model proposes literal character spans and an unfilled follow-up field; local validation checks offsets, assertions, correction cues and schema. Deterministic observations survive omissions/failures; extracted facts remain unverified. Follow-up wording stays in the curated question set. This is not validated clinical language understanding.
- Session context remains bounded and isolated. Only recent explicitly synthetic utterances are eligible for conversational reuse. Consented clinical memory stays in Core; its values/identities/raw records are not sent to Groq. Intake uses known/missing field names to avoid repeated questions, with existing consent/profile/source rechecks.
- Grounded explanations, fictional medicine education and report terminology use real Gateway inference to select permitted evidence IDs. Backend output consists of validated exact source extracts and citations, not arbitrary unsourced medical prose. Original Phase C learning-card evidence is CC0 and explicitly fictional. Existing invented medicine/report fixtures remain nonmedical; uploaded report records/images are not forwarded.
- Doctor-only draft assembly uses live selection of the supplied fictional proposal/citation catalogue. Backend case facts, source revisions, missing information, uncertainty and immutable exact review targets are preserved. Draft/source bindings record the configured live model; stale model/source/consent/session changes deny access. No actionable regimen or actual clinical action is generated/executed by the model. Existing simulated doctor approval remains a separate backend-controlled workflow.
- Free generation is confined to nonclinical conversation with output guards. Unsafe/invalid output and provider failures abstain or fall back. These engineering guards are not a clinical accuracy certificate.

## Retrieval readiness

`phase_c/retrieval.py` prepares the existing E5 adapter using `EZCARE_E5_DATA_ROOT`. Configuration alone grants no retrieval. Actual corpus activation still requires separate current index/cohort execution permission, eligible source scope and exact document/version/provider-sharing grants. Unknown, NC/ND/SA/IGO or community source rights never become external-sharing approval automatically. Q&A/discussions are excluded from clinical evidence sharing. The current live app uses only synthetic references and keeps `real_retrieval_authorized=false`; no historical corpus/vector/index is activated or rebuilt and no new embeddings run.

The original source registry and A/A2 holds remain intact. RAG permission, external-provider sharing, fine-tuning, evaluation and redistribution are separate decisions. Changing a model flag cannot waive them.

## 20B baseline and 120B assessment

The [current Groq model catalogue](https://console.groq.com/docs/models) lists both `openai/gpt-oss-20b` and `openai/gpt-oss-120b`. Both support [strict structured outputs](https://console.groq.com/docs/structured-outputs); [GPT-OSS reasoning controls](https://console.groq.com/docs/reasoning) support suppressing reasoning in the response. Public [free-plan limits](https://console.groq.com/docs/rate-limits) currently list 10 requests/minute, 100/day, 8K tokens/minute and 200K/day for both; account-specific limits and prior use can differ. API rate limits are not a billing guarantee.

120B is a technically compatible candidate for the same adapter/schema path, with a larger model and lower advertised generation speed than 20B. Suitability, latency in these workflows and clinical accuracy are not established by parameter count or documentation. The approved inference baseline stays **20B**. The permit's single model-list GET may confirm account-visible 120B availability; it does not authorize 120B inference, model replacement or a comparison benchmark. Setting 120B under this permit fails closed.

## Verification and execution state

Focused mocked integration checks cover permit/free-only/model gates, exact schema/spans/citations, secret/identifier rejection, intake fallback, no emergency model call, rate limits/no retry, durable counters/expiry/restart, cancellation and closed E5 sharing. The 88 focused existing chat/intake/consumer checks, 13 Phase C mocked checks, 90 frontend checks and frontend build/typecheck/lint passed. Gateway verification passed all 91 checks, including both schema-wire checks. A final combined run initially hit Windows default-temp permissions for 19 cases and a new test-fixture shape error; the focused workspace-temp rerun passed all 21 selected cases after correcting the fixture. Across those final runs, all 101 selected Core checks and 91 Gateway checks passed. Docker was restored non-destructively and **ten actual PostgreSQL checks passed** for consent, RLS, memory reuse, exact draft/MFA and family isolation. Twenty additional triage/OCR checks passed and one opt-in case skipped; one legacy image-report ready-window check failed in both the initial run and its narrow permission recheck (still processing after its ten-second polling window). OCR code was unchanged; the final text-report workflow passed. This limitation remains open. Model training and real-patient use remain disabled.

**Actual owner-authorized execution completed on 2026-12-18.** The shared receipt records **24 GPT-OSS 20B completion requests and one model-list GET**, with no automatic retries, fallback or 120B inference. Both model IDs were visible in the account catalogue. Eighteen requests returned provider responses; six returned provider errors during wire-schema integration. Failed calls remain counted and their unavailable token usage is unknown. Some valid source selections abstained when the question did not match the fictional evidence; those were not represented as successful answers.

Known usage across the 18 responses was **11,135 input tokens and 1,002 output tokens**. Conservative reservations were 61,051 input units and 14,848 output tokens. Recorded latency, including permit pacing, ranged **82.91-7,120.31 ms**, median **5,910.12 ms**. These are functional observations, not a throughput benchmark or account billing receipt. INR 0 relies on the owner's explicit free-only account confirmation.

The final demonstrations established:

- Actual conversation/routing, cited original CC0 fictional learning-card answers, medication education and consented memory reuse.
- Headless Edge displayed genuine live conversation origin, the grounded answer/citations and a Gateway-assisted natural-language intake. Missing evidence abstained; application browser storage stayed empty.
- A separate browser continuation closed the local SDK transport deliberately, displayed deterministic provider unavailability and retained emergency guidance with **zero additional API completions**. This was a simulated local outage, not an observed Groq service outage. The initial browser run reached this step before a harness assumption about an active intake was corrected.
- Actual report education and doctor-only draft evidence/selection passed with exact 20B source binding and clinical delivery disabled. The final draft scenario supplied fully labelled intake fields deterministically; genuine natural-language model extraction was demonstrated separately in the browser. A misleading report-check failure in the first harness was caused by correct invalidation of the old report turn after transcription confirmation, not failed final report education.

Metadata remains in ignored `local-data/phase-c-live-001/{receipt,functional-results,clinical-results,browser-results}.json`; the initial functional-results file intentionally retains earlier incomplete checks, while final clinical/browser continuations record their genuine outcomes. The original grounded-answer screenshot is `local-data/phase-c-live-chat-demo.png`. No raw prompts, clinical records, model output bodies or reasoning were retained in these receipts. No claim of medical accuracy follows from this demonstration.

The functional probe uses only newly created fictional profiles and the existing fixture scanner/consent interfaces:

```powershell
.venv\Scripts\python.exe scripts/phase_c_smoke.py --authorization-sha256 efdfee1dca68813e7df331ef72a69d0392c0f9ceb72003c2e51048c4220e812a --free-tier-confirmed
```

`scripts/phase_c_clinical_smoke.py` uses the same arguments for report/draft handoff. The Edge harness `scripts/phase_c_browser.py` (same arguments as the functional probe) exercises the same live app, original evidence, adaptive intake, abstention and emergency guidance, with a dedicated browser profile and empty application storage. It also closes the local SDK transport to demonstrate clearly simulated provider unavailability without a further API request. It must use the same authorized global receipt. `--failure-only` exercises local outage/emergency with no completions. All real-call counters remain consumed. Metadata receipts and synthetic screenshots remain ignored. No raw patient data, key or reasoning is captured.

Remaining limitations: synthetic-only staff sandbox, limited English extraction/negation heuristics, curated follow-up phrasing, extractive medical explanations, fictional catalogue-only draft proposals, no independent clinical evaluation, no current real-corpus provider-sharing clearance, account/free-tier availability and model aliases may change. Broader functional/clinical improvements belong to Phase D and comprehensive evaluation to Phase F. Stop after Phase C; no training, Phase D, commit or push.
