# E1.2 offline corpus recovery

The owner authorized recovery from existing eligible local artifacts, starting at `f1016fd`. This workflow reuses A4's current source authority, canonical journal, corrected sections and B1's secondary/body gates. It does not acquire publications, activate sources, create embeddings, index documents or expose evidence through the application.

## Selection and verification

`acquisition recover-corpus` checks the full prior 25,595-record metadata pool. It verifies each A4 payload hash, current canonical source/version and secondary reasons before requesting medical content. Primary rights/privacy/currency/structural/visual holds remain closed. Permitted records pass the existing whole-document individual-narrative screen and section-level suspicious-content, reference and held-duplicate filters. The run verifies normalized content hashes and permitted source raw-object hashes. All artifact/journal reads are local and read-only. Integrity errors fail the run instead of quietly dropping a source.

The unchanged 100-topic catalogue supports metadata reporting. `data/registry/recovery-focus.json` defines 20 focused engineering views, not a validated prevalence ranking. Vomiting has no standalone catalogue ID; dehydration links to the broader hydration topic, and anaemia, allergies and skin infections link to narrower related catalogue concepts. These links are explicitly marked related, rather than equivalent. No new catalogue IDs or clinical synonyms were approved.

Topic terms must occur in the actual permitted source text. Exact source paragraphs and neighbours form bounded candidate windows; oversized paragraphs are skipped rather than truncated. Deterministic cues identify definition, causes, symptoms, diagnostic information, general management, prevention, warning signs, precautions and population candidates. Co-occurrence and heading cues establish **automated candidates**, not clinical relevance, adequacy or independently reviewed coverage. Research remains research. Guideline/textbook sources are prioritized, with a bounded number of distinct documents and spans per focus/aspect.

Every exported excerpt retains exact Unicode character offsets in its A4-cleaned source section, source/version/section, raw and normalized hashes, A4 payload hash, licence/attribution, jurisdiction, original publication type and pending clinical review. A4 transformations remain referenced through the pinned quality payload. Qualification-cue ranges and required full-section/ancestor context are retained. These heuristic cues are not an exhaustive clinical qualification review; future use must revalidate and inspect the required eligible source context. Original numerical values, units, negations and foreign wording are not paraphrased.

Repeated mappings to one source span share one identity. Exact duplicate excerpt/qualified-section candidates retain alternate provenance instead of multiplying evidence counts. Different source versions, jurisdictions or qualified contexts require separate handling. `acquisition verify-recovery` rechecks the output pins and current authority before opening sources, then reproduces each permitted section, excerpt and qualification range. A changed or denied source fails closed. No clinical approval follows from verification.

## India and multilingual boundaries

The inventory separates publisher-front-matter Indian author affiliation, explicit Indian study-population wording, explicit study-location wording, Indian guideline-jurisdiction candidates and stored IN jurisdiction. Each is a metadata or source-text signal requiring review. An Indian affiliation or an India mention does not establish Indian clinical applicability. Independently reviewed applicability remains a separate field; recovery cannot approve it.

`acquisition recovery-proposals` reads existing metadata only and produces five unapproved source-specific rights/catalogue proposals: ICMR, Clinical Establishments/MoHFW, NHM, NCVBDC and NCDC. Exact retained NHM/NCVBDC artifacts are identified for rights review and eventual reuse before considering another download. Hindi/Tamil filename/language signals do not verify translation provenance or licensing. No publisher endpoint was refreshed. [Source proposals](INDIA_SOURCE_PROPOSALS.md) · [Consolidated NLM draft](NLM_PERMISSION_REQUEST.md)

## Acquisition review fixes

The government adapter now uses a finite exact licence alias table. Compound or unknown declarations hold; conflicting repeated metadata and explicit licence links cannot be overwritten by a later permissive declaration. A permissive substring grants nothing. Existing corpus licence decisions and held-source permissions are unchanged.

The existing `BatchFetch` ledger now tracks one aggregate staging/canonical/report budget, canonical write reservations and shared-journal growth. `Corpus.artifact_guard` is optional and defaults to the prior behavior outside this exact acquisition workflow. Raw and processed writes use the same batch budget; copying a staged object into canonical storage is counted while both copies exist. Interrupted write reservations remain conservative. Reports also use the aggregate guard.

Before DNS or a request, the ledger durably charges the entire bounded response envelope against transfer capacity. It refunds unused capacity only after a complete validated body is returned and stored. Unknown, unread, failed or interrupted responses keep the full charge. `observed_bytes` is a lower bound until completion; it is distinct from conservatively charged bytes. A partial `IncompleteRead` preserves known observed bytes and cannot refund unknown transfer. Historical E1 receipts retain their originally reported observations and are not retroactively asserted to have this stronger accounting.

A supervised per-request process bounds DNS, connection, TLS, headers and response reading. The default wall deadline is 30 seconds, including worker startup and DNS. Cancellation is polled at most every 100 ms; cleanup kills the worker and allows up to 750 ms to reap it. Rate-limit waiting is separately cancellable. Socket operations also have finite timeouts. Scheduling/OS delays can add overhead, so these values are engineering bounds, not real-time guarantees. Tests block each network phase inside a synthetic child and verify cancellation/deadline cleanup without making a network connection. TLS and connected-peer checks remain enabled.

New receipts bind the complete exact manifest digest, including routes, roles, limits and approval metadata. Disk or in-memory changes cannot silently inherit an earlier receipt. Legacy receipts lacking an immutable authorization digest are offline-only; `--fetch` fails before DNS and requires a separately reviewed new authorization/receipt. No blocked SA, NZ or Wayne request was retried in E1.2.

## Reproduction

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge acquisition recover-corpus
& $knowledge acquisition verify-recovery
& $knowledge acquisition recovery-proposals
Get-Content -Raw 'data\corpus\recovery-e1.2\results.json' | ConvertFrom-Json
```

The complete scan reads many local artifacts and can take substantial time. Generated files stay under ignored `data/corpus/recovery-e1.2/`. The selected-corpus manifest is a proposal for later selective indexing and grants no indexing authority. Results and measured runtime/storage are recorded in [the recovery report](EXISTING_CORPUS_RECOVERY_RESULTS.md). F06, authentication, clinical review, patient-education rights and release gates remain open. Stop for owner review before E2.
