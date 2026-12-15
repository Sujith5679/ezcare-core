# V0.2.3 — medication and prescription understanding

FR-02 is integrated into the existing private staff chatbot. `MedicationAgent.answer(caller, text)` resolves identity against a read-only `MedicationReference.lookup` adapter, extracts explicitly synthetic prescription text or invokes the existing F agent for general education. The same supervisor, chat API, bounded session history, Gateway Contract 0.1, E5 evidence contract and citation renderer are reused. No new index, microservice, provider SDK or database table is introduced.

Normal application startup leaves the specialist disabled. Trusted hosts may supply `create_app(medication_factory=...)`; the existing private demo explicitly supplies the fictional adapter. Current doctor/admin MFA and synthetic identity are rechecked before reference dispatch and final delivery. Patients, profile access, clinical use, prescription generation, personalized dosage, treatment changes and inferred prescriber intent remain blocked. Emergency guidance interrupts all workflows. Source controls/injections and known auth identifiers are blocked; prescription text never goes to the provider. General education uses only the server's resolved canonical identity, and F validates complete source wording, qualifications and citation scope.

## Functional behavior

- Brand/generic/composition lookup intersects supplied identity details, strength and form. Case/punctuation variations are normalized without changing units or converting strengths. Multiple formulations, conflicting attributes and modified-release mismatches require clarification. A spelling suggestion is never automatically selected. Candidate buttons copy a complete label for the user to confirm/send. Short clarification and general side-effect follow-ups use only the last trusted identity, which is looked up again.
- Reference labels have bound source hashes, attribution, license/jurisdiction, version and expiry. Metadata/candidate counts are bounded. Nonfictional identity requires verified reference metadata and separate real-reference authorization. Expired, malformed or out-of-scope data fail closed. The included three **DEMO-Luma / fictionalin** formulations and their display-marker properties are wholly invented CC0 fixtures, not real medicines or clinical evidence.
- General composition terminology, purpose, side effects, precautions/warnings, contraindications and interactions are rendered as F source extracts. The fictional adapter supplies E5-compatible evidence through the existing F/Gateway path with a mocked provider. Missing evidence does not become an assertion of safety. Pair-specific interaction assessment is unavailable; general excerpts do not establish coadministration safety.
- Only text beginning `SYNTHETIC RX:` or `SYNTHETIC PRESCRIPTION:` is accepted for extraction. At most six lines / 500 characters per line, within the existing 1,000-character chat limit. Names, strengths/forms, written dose quantity, dispensing quantity, frequency, duration and recognized abbreviations retain literal source offsets and original wording. No supply arithmetic, dose calculation, unit conversion, correction or schedule expansion occurs. Original lines and unparsed qualifications remain visible. Multiple/missing instructions, fractions/ranges, numeric schedule notation and abbreviations require confirmation. **BD/OD/etc. are copied and flagged, not expanded without a permitted verified glossary.** Extracted text is explicitly separate from general education and is never a valid prescription or instruction to follow.

## Demonstrate in the existing chatbot

From Core, use the already installed dependencies:

```powershell
.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo
```

In another terminal: `cd frontend` then `npm.cmd run dev`. Open `http://127.0.0.1:5173/sign-in`, expand **Private staff sandbox**, paste the launcher's ephemeral token and open **Chat**. Authentication/MFA is explicitly simulated in this loopback-only fictional demo; the token expires after ten minutes. No database, model download or live provider is needed.

Try `Explain DEMO-Luma`, select **Use label DEMO-Luma 10 mg tablet**, and send it. Review identity provenance, the cited fictional education and qualifications. `Explain medicine DEMO-Lumma 10 mg tablet` demonstrates spelling clarification. Then paste:

```text
SYNTHETIC RX:
Tab DEMO-Luma 10 mg 1 tablet BD for 3 days Qty: 6 tablets
```

Inspect the original line, separate quantities and the abbreviation warning. Replacing `BD` with `twice daily` demonstrates literal frequency extraction; it is an edited synthetic fixture, never an automatic prescription correction. `I cannot breathe` demonstrates the unchanged emergency interruption.

## Reference options and licensing limits

Primary source pages checked **2026-12-15**, for reference selection only. No drug corpus, monograph, paid publication or API dataset was acquired. Public visibility is not dataset ingestion/redistribution permission.

| Reference | Appropriate potential role | Limitation and next step |
| --- | --- | --- |
| [NPPA Pharma Sahi Daam](https://www.nppa.gov.in/en/pharma_sahi_daam) | India-relevant brand/formulation and price corroboration; not a clinical contraindication/interaction authority | [NPPA copyright policy](https://nppa.gov.in/en/copyrightpolicy) allows accurate, attributed reuse of covered site material, excluding identified third-party copyright. Verify the specific portal/records' rights, current authoritative documents and permitted access before acquisition; do not assume a public bulk API or complete brand coverage. |
| [IPC National Formulary of India](https://ipc.gov.in/mandates/nfi/about-nfi.html) | India-relevant professional formulary candidate for generic medicine information | [NFI release/publication terms](https://www.ipc.gov.in/mandates/nfi/release-of-national-formulary-of-india-2026.html) describe paid print/digital editions. Purchase is outside INR 0; no machine-ingestion or open redistribution grant was established. Do not copy the formulary without applicable permission. |
| [CDSCO](https://cdsco.gov.in/) | Regulatory approvals and safety notices, with dates and jurisdiction | Its [copyright policy](https://cdsco.gov.in/opencms/opencms/en/Copyright-Policy/) requires permission for reproduction. Do not treat the site as an open drug-label/brand dictionary. |
| [NLM RxNorm](https://www.nlm.nih.gov/research/umls/rxnorm/docs/termsofservice.html) | Optional normalized ingredient/strength/form terminology | NLM-created normalized names/codes are public domain, while full releases include proprietary terminology and require a free UMLS license with source restrictions. [NLM's FAQ](https://www.nlm.nih.gov/research/umls/rxnorm/faq.html) identifies U.S.-centric coverage: this cannot establish Indian brand identity or Indian indications by itself. |

Real reference adapters/data, verified abbreviation expansions and clinically applicable drug facts remain blocked on source-specific permission, authoritative/versioned coverage, freshness and owner execution authorization. Any real E5 retrieval or live Gateway provider operation also requires its own appropriate scope/budget. No commercial pharmacy scraping, model-memory drug identities or inferred interactions are enabled.

## Handoff

The private fictional medication flow is functional. **138 focused backend checks (38 medication) and 41 frontend checks**, build/type checking, ESLint, Ruff and whitespace checks passed. These cover ambiguity/typos, conflicting strength/form, source binding, literal quantities/abbreviations, unsafe requests, session revocation, role/MFA, timeouts, shared knowledge/medication context, HTTP integration and UI validation. A headless Edge smoke demonstrated clarification → confirmed label → F/Gateway education → literal prescription/warnings in the same chatbot, plus emergency interruption and empty browser storage. Local screenshot: `local-data/v023-medication-demo.png` (ignored). The constitution and pinned historical data/code/checkpoints remain unchanged.

No real medicine accuracy, clinical review, live provider performance, broad multilingual/complex handwritten notation or complete interaction coverage is claimed. Image/PDF extraction and report understanding remain **V0.2.4**, not started. Existing authentication/privacy/release gates and the deferred full-release regression remain open. Stop after V0.2.3 implementation; no patient or clinical enablement.
