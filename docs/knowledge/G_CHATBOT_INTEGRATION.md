# G — private chatbot knowledge integration

The existing `/api/v1/chat` API and React chatbot now support the F medical agent through the LangGraph supervisor. An enabled, trusted `create_app(knowledge_factory=...)` composition permits current doctor/admin sessions with MFA. Default startup has no medical agent. Patient chat remains application help only; staff acquire no patient-profile, record or clinical-action permissions. Client-supplied profiles, source lists and authorization state are rejected.

The supervisor retains eight session-owned turns and uses at most three recent turns. A narrow follow-up can carry the last successful answer's trusted topic; topic changes, failed answers and emergencies end that carryover. F receives the current question plus that topic, never a replay of source text or patient history. Session expiry, logout, reset and privilege changes isolate/discard history. Responses are buffered, source/citation validated and reauthorized before release; no medical streaming exists. Disconnect cancellation reaches F/E5, and provider/retrieval failures and insufficient evidence remain distinct. Application shutdown closes the owned retrieval adapter.

The unified UI shows extractive statements, clickable inline source anchors, source/version/license provenance, complete required context, uncertainty, limitations, abstention, loading/stop/retry controls and private experimental labels. It uses escaped text, safe HTTPS source links and in-memory sessions; no token or conversation persistence is added.

## Launch the fictional offline demonstration

Use the existing installed dependencies. From the Core directory, in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo
```

In a second terminal:

```powershell
cd frontend
npm.cmd run dev
```

Open `http://127.0.0.1:5173/sign-in`. Expand **Private staff sandbox**, paste the ephemeral token printed by the launcher, open the staff workspace, then **Chat**. The session expires after ten minutes; restart the launcher for a fresh one. Signing out revokes that demo session. This launcher uses **simulated authentication/MFA**, fictional asthma/blue-marker evidence and a mocked Groq provider through the actual Gateway contract. It cannot authenticate real staff or patients, contact Supabase, load models or retrieve the real corpus. Keep it on loopback. Patient OTP sign-in is unavailable in this demo.

Try `What is asthma?`, then `What about precautions?`. Open **Source [1]** and the required context. The external `example.test` source URL is deliberately fictional; inline citation anchors work locally. `What is asthma? missing evidence` demonstrates abstention. `I cannot breathe` demonstrates the deterministic emergency interruption. Personalized treatment/prescription questions are blocked. Stop waiting/retry/new conversation use the existing chat controls.

## Real local sandbox execution boundary

A real demonstration requires **separate owner authorization** for the corpus/query/model operations and any live provider calls, with an explicit scope, budget and deadlines. No current E4 receipt grants these operations. Compose the existing `MedicalKnowledgeAgent`, `ApplicationAuthorization(supabase)`, `E5Adapter(root)` and a trusted topic/source catalog using `create_app(knowledge_factory=...)`; open F's real-retrieval/live-provider flags only for the authorized operations. Groq remains behind `GatewayAnswers`/Gateway Contract 0.1, using local secret configuration and an approved model. The default and fictional launcher never open those flags.

Prerequisites: a functioning loopback Supabase stack with a current provisioned `.test` doctor/admin MFA session, permitted/licensed source versions and the isolated E5 candidate index, existing pinned local embedding/reranker models, E5's supported Windows containment/resources, and a bounded authorized provider configuration. `/api/v1/auth/session` attaches an already verified MFA staff bearer; it neither provisions staff nor performs/bypasses MFA. The UI keeps this bearer only in memory. Staff onboarding/MFA enrollment/recovery and unresolved authentication/privacy/release gates remain outside G.

## Verification and limits

**149 backend checks (16 G) and 34 frontend checks** passed, alongside frontend build/type checking/ESLint and changed-file Ruff checks. They cover the HTTP/graph/Gateway flow, grounding display, follow-up/replay, role/MFA isolation, revocation, cancellation, fabricated citations, provider failures and abstention. A headless Edge smoke passed against the actual local frontend/API with synthetic retrieval and a mocked provider: answer/citations, missing-evidence abstention and emergency interruption; browser storage stayed empty. One synthetic answer displayed in approximately **0.12 seconds**, including browser interaction/polling; this is neither a benchmark nor real E5/Groq latency. The screenshot is local, ignored: `local-data/g-chat-demo.png`.

Real-corpus/provider execution, clinical accuracy/applicability, free medical paraphrasing, broad load/accessibility/multilingual validation and the full release regression matrix remain unmeasured/deferred. Candidate evidence stays unreviewed. G completes the private functional PoC integration, with no patient-facing or clinical capability, clinical approval or release certification.
