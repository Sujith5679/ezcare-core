# V0.2.4 — medical report understanding

FR-03/WF-02 now run through the existing private staff chatbot: temporary upload → local extraction → supervisor report node → source-bound fields and conservative arithmetic → F terminology education or the V0.2.3 prescription workflow. The monolith, authorization, Gateway/E5 contracts and unified React chat are retained. Normal startup has no document factory and leaves this feature disabled. The explicit fictional launcher uses simulated staff/MFA, real local document extraction and a mocked provider. No diagnostic imaging, permanent clinical storage, patient/clinical answering or V0.3 functionality is enabled.

## Actual capabilities and limits

| Input | Implemented extraction on this Windows host |
| --- | --- |
| UTF-8 text | Actual local decoding; original lines and character offsets |
| Text PDF | Installed `pypdf==7.3.1`; actual embedded text, page/line/character locations |
| Scanned/mixed PDF | Windows PDF rendering and actual installed English Windows OCR for pages without text |
| PNG/JPEG document | Actual installed English Windows OCR, original recognized lines and word bounding boxes in image/rendered-page pixels |
| Printed prescription PDF/text | The same extraction followed by V0.2.3 literal parsing; no prescription text goes to the provider |

Neither the selected PDF text extractor nor Windows OCR provides numeric confidence for this output. Confidence is **null**, never fabricated as 100%. OCR transcriptions require review and are not numerically compared. OCR prescription identities are left unconfirmed. Original recognized characters, missing/unreadable values and qualifications remain visible; no OCR spelling, medication, dose or abbreviation correction occurs.

Supported report rows use explicit `Test: ...; Value: ...; Unit: ...; Range: ...; Flag: ...` labels or a simple pipe table whose recognized header establishes column order. Arbitrary multi-column layouts, handwriting and broad real-laboratory accuracy are not claimed. Unrecognized layouts show original extraction and limitations instead of invented findings. Report headings, date wording and qualifications are retained with source locations; missing/ambiguous dates are flagged without interpreting them.

Deterministic comparisons use only a single readable value, the report's own explicit unit and an unambiguous interval/one-sided bound. No external “normal” range, unit conversion, demographic assumption or diagnosis is inferred. Conditional/population-dependent ranges, missing/censored values, unit mismatch and OCR are not compared. Report flags are retained independently; contradictions with arithmetic are surfaced. Exact field locations and comparisons are validated again before release. F's explanation concerns an allowlisted general terminology topic, **not the patient's findings**; report text, values, dates and filenames never enter provider requests. The demo evidence remains explicitly fictional and unreviewed.

## Temporary lifecycle and safety

- Verified current doctor/admin synthetic MFA session only; no profile/delegated-record permissions. The user explicitly agrees to temporary synthetic processing. Permanent-storage consent and clinical record writes are not implemented because permanent storage is disabled.
- Maximum **4 MiB**, **3 pages**, **2 documents per session / 16 globally**, **2 concurrent workers**, **30-second extraction deadline**, **1 GiB process-tree memory per worker**, **60,000 extracted characters**. Resource limits use the existing Windows job helper; cancellation/expiry/deletion terminate the worker tree. Dispatch on other operating systems currently fails closed pending a supported containment/OCR adapter.
- Content signatures/UTF-8 are validated. Encrypted, active/annotated PDFs, unsupported types, excessive pages/dimensions/output and malformed files fail closed. Native rendering/OCR runs in the bounded child, not in the API process. This is a resource/isolation boundary for the permitted fictional inputs, not a general-purpose hardened document sandbox.
- A `Scanner` interface gates parsing. **No antivirus engine is installed.** The demonstration accepts only hashes of the locally generated fictional fixtures and labels the result `synthetic_allowlist_only`. It does not claim malware scanning or accept arbitrary patient uploads. Without an approved scanner/allowlist, upload is denied. A future broader adapter needs its own security/data authorization.
- Uploads use raw request bodies and opaque IDs; filenames are not sent to the API. Original bytes live only in a private temporary directory with Windows ACLs scoped to the current host user and SYSTEM. Ownership binds actor, session, role/MFA and expiry; cross-session access fails. TTL is at most ten minutes and never exceeds token expiry.
- Explicit delete, expiry, logout and server shutdown remove source bytes and extraction state. Attachment-derived chat results are redacted too; the browser aborts pending chat delivery and clears expired/deleted views. A brief terminating-renderer sharing violation is retried within a bounded cleanup window; persistent failures remain errors. Crash-resilient secure storage/recovery and general hostile-file hardening remain release work, not guarantees of this synthetic PoC.
- All responses remain buffered until validation; no document streaming, hidden provider forwarding, persistent browser storage or document-content logging is added. Documents are untrusted data; embedded control instructions are blocked. Existing deterministic emergency guidance remains available before document lookup, including when the attachment is unavailable.

## Dependency/license decision

Checked **2026-12-15** before use. No new Python dependency or OCR/model download was installed.

| Candidate | License and decision |
| --- | --- |
| Existing pypdf 7.3.1 | Installed package metadata declares BSD-3-Clause; retained for PDF text/validation. [Project license](https://github.com/py-pdf/pypdf/blob/main/LICENSE). |
| PyMuPDF | [AGPLv3 or commercial](https://pymupdf.io/licensing). Not installed/adopted; distribution/license obligations need a project decision before replacement. |
| PaddleOCR | [Apache-2.0 code](https://github.com/PaddlePaddle/PaddleOCR). Not installed; framework/transitive dependencies and exact model licenses/hashes need review before adoption. No auto-download or cloud API was enabled. |
| Tesseract / tessdata | [Apache-2.0 engine](https://github.com/tesseract-ocr/tesseract) and [trained data](https://github.com/tesseract-ocr/tessdata/blob/main/LICENSE) are future local alternatives; neither is installed here. |
| Windows PDF / OCR | Optional installed Windows OS APIs, **not an open-source OCR engine**, with installed en-US/en-GB recognition support on this host. No OS binaries, fonts or model weights are redistributed. Host Windows licensing applies. [OCR API](https://learn.microsoft.com/en-us/uwp/api/windows.media.ocr.ocrengine), [PDF API](https://learn.microsoft.com/en-us/uwp/api/windows.data.pdf.pdfdocument). Versioned local PowerShell code runs with process-scoped execution policy only; system policy is unchanged. |

An entirely open-source OCR deployment still needs a permitted installed engine/model adapter and platform containment. Actual Windows extraction is demonstrated; other engine/platform support is not advertised as working.

## Launch and demonstrate

From Core, generate the actual fictional documents using installed pypdf and local Windows drawing:

```powershell
.\.venv\Scripts\python.exe scripts/generate_document_fixtures.py
.\.venv\Scripts\python.exe -m ezcare_core.private_chat_demo
```

In another terminal: `cd frontend` then `npm.cmd run dev`. Open `http://127.0.0.1:5173/sign-in`, use **Private staff sandbox** with the launcher's temporary token, and open **Chat**. Check the synthetic temporary-processing box, attach `local-data/document-fixtures/synthetic-report.pdf`, choose **Upload and extract**, wait for readiness, then send `Review synthetic report`.

Inspect the findings table, `?` uncertainty, source text/page, qualifications and terminology citations. Delete the attachment; its report disappears from history. Repeat with `synthetic-scanned-report.pdf` to see actual OCR/word locations and deliberately withheld numeric comparisons. `synthetic-prescription.pdf` exercises the V0.2.3 prescription path and BD uncertainty. PNG/JPEG/TXT fixtures are in the same directory. Unknown files are rejected by the demo allowlist. Cancel/delete/retry controls operate in the same chat. `I cannot breathe` demonstrates emergency interruption.

## Verification and milestone handoff

**125 focused backend checks (26 document) and 45 frontend checks** passed, alongside build/type checking, ESLint, Ruff and whitespace checks. Verification includes actual extraction of all six fixture formats, source fields/comparisons, unknown confidence, malformed/active/encrypted/page limits, session ownership, provider minimization, role/attestation/size gates, expiry/logout cancellation, explicit deletion/history redaction, injection and UI controls. A headless Edge demonstration passed with text PDF, actual scanned-PDF OCR and printed prescription through the full chatbot; delete/redaction, citations, emergency interruption and empty browser storage were confirmed. Screenshot: `local-data/v024-scanned-report-demo.png` (local/ignored). No OCR benchmark or medical accuracy claim is made. The constitution and pinned historical files/checkpoints remain unchanged; temporary upload directories were cleaned.

V0.2's **private synthetic functional PoC** now integrates knowledge, medication and report/document journeys. V0.3 Clinical Intelligence is ready for separately requested synthetic implementation and has not started. Real medicine/reference coverage, verified abbreviation expansions, independent medical accuracy, actual/live-provider demonstrations, broad layouts/languages/accessibility/performance, hostile-file security and existing authentication/privacy/release gates remain open. No real patient records, clinical approvals, corpus operations, commits or pushes are authorized by this milestone.
