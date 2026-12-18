# Phase A2 - Dataset diversification

Implemented from Core `9b5714bf175b2e0edf295bd2d7731e9e0c99146c`, 2026-12-18. **The diversification pipeline and approved acquisition attempts are complete; broader clinical dataset expansion is still limited by source access, privacy and rights.** INR 0. No new publication was acquired. Eight new community/structured records were retained, and one already-owned review was reused. No embeddings, training, external provider call, application retrieval activation, commit or push.

## Actual local reconciliation

Read the current canonical acquisition journal and active A4 quality index as read-only SQL metadata; queried the actual Phase A lexical index. Reused the completed body/duplicate/currency audits rather than rescanning the corpus. Baseline and final receipts stay under ignored `data/corpus/phase-a2-diversification-001/`.

| Layer | Actual accounting |
| --- | --- |
| Historical publication ledger | 31,998 publications: 30,982 canonical normalized items/version rows plus 1,016 separately managed legacy Health Topics records. |
| Historical chapter rows | 20 separately managed chapters; 32,018 historical normalized records overall. |
| Current canonical queue states | 48,615 pending; 6,032 rejected; 30 quarantined; 6 duplicates; 3 item-rights-review records; 1 publisher-access-held. These are not additional acquired publications. |
| Current active A4 states, 32,018 total | 1,268 offline candidate records; 24,327 with restricted sections; 4,285 license-restricted; 253 privacy-held; 1,221 currency-held; 3 structural and 661 visual-fidelity holds. Thus 25,595 pass the primary metadata gate; that is not body eligibility or clinical approval. |
| Prior body audit, reused | 21,925 body-eligible records. No new full body audit or independent clinical validation. |
| Actual Phase A index | 212 normalized chapter records: 52 offline candidates, 19 section-restricted, 141 currency-held. Exactly 957 lexical chunks remain unchanged. Earlier acquisition holds of 17 privacy/narrative and 75 rights-held objects remain. |
| Phase A complete exports | 3 retained separately. Gross retained publication accounting remains 32,001; 17,999 short of 50,000 before publication-level qualification/edition reconciliation. |
| Phase A2 new data | 5 community items plus 3 compound-name records. **Zero new publications, book chapters, Wikipedia articles, guidelines or clinical cases.** |
| Phase A2 reused data | 1 already-retained review, 22 eligible source sections. Not a new publication. A second selected retained review remains body/narrative-held. |
| Final A2 staging | 9 normalized records: 5 curation-held community records, 3 chemical-only candidate records and 1 reused research candidate; **35 lexical chunks: 32 research + 3 chemical**. |

Counts describe different layers and overlap; never sum chapters, community items, compounds, chunks, old vectors or repeated indexes into publication totals. The 50,000-publication objective remains incomplete. Historical PostgreSQL vector stores were not reopened/recounted because Docker was stopped; retained index/fingerprint authority remains pinned. No vector artifact was rewritten.

## Approved network execution and failures

| Exact approved manifest | Requests / accepted body bytes / conservative transfer charge |
| --- | --- |
| [A2-001](phase-a2-diversification-001.json), SHA-256 `f847325a20e4884950d20d7a523c1757d03f8694c9f23fb1d205b55eb74785c0` | 12 requests, 85,251 accepted bytes, 42,028,291 charged bytes. Within 17 exact URLs, 64 MiB transfer, 128 MiB storage, 15 minutes. |
| [A2-002 corrected XML continuation](phase-a2-diversification-002.json), SHA-256 `ec0cd13ac9ed6dd23a4ce7c0e5b41f9b2eadb1c6a40f6546fd82ec27377075be` | 3 requests, zero accepted body bytes, 6,291,456 charged bytes. Within 3 requests, 6 MiB transfer, 16 MiB storage, 3 minutes. |

Fifteen total requests; no redirects, unapproved retries, paid fallback or publisher contact. Unknown/unread/failed envelopes retain their conservative full transfer charge rather than pretending zero network transfer. Receipts record exact statuses/reasons and wire hashes. Consumed/expired permits grant no further traffic.

- Open RN's Pressbooks robots route returned **403**, so its two catalogue pages and two exports were not requested. No mirror was used to bypass that hold. The existing [Open RN catalogue](https://www.ncbi.nlm.nih.gov/books/NBK590025/) and [Health Promotion publisher page](https://wtcs.pressbooks.pub/healthpromo/) remain legitimate future exact-item leads, not new retained books.
- Wikipedia robots rules disallowed the selected API path; no article snapshot was requested. This is not an API outage success or Wikipedia corpus expansion. Official bulk/API access needs a future separately permitted route and policy review; do not route around robots restrictions. [Wikimedia terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use).
- The first Europe PMC calls returned **406** because the transport Accept header lacked XML. The separately approved corrected continuation had two bounded timeout holds and one **503**, retaining no article bodies. No further attempt was made. [Official service](https://europepmc.org/RestfulWebService).
- Two selected articles were already normalized locally. That identity check originally happened too late, after the network attempts. Preflight now checks current local identities before outbound research requests; no retrospective receipt was rewritten. Existing A4/B1 secondary and body gates admitted only the postpartum meta-analysis (`PMC13051705`) for private section reuse; the dermatology review (`PMC12256482`) produced no admissible body passages and stays held. All source/raw/quality hashes and original section numbers remain linked. Neither counts as newly acquired.

## Collection and permission boundaries

The [logical collection map](phase-a2-collections.json) separates authoritative clinical evidence, textbooks, research, supplementary Wikipedia, medication references, patient education, Q&A/discussions, clinical cases, evaluation and future training. Some collections are intentionally empty or metadata-only. The existing [publisher catalogue](phase-a-source-catalogue.json) and all earlier rights/source holds remain.

**Biology Stack Exchange:** one general-biology question, three answers and one comment retained through the official API, each reporting CC BY-SA 3.0. Preserve public author attribution, source/permalink, creation/edit timestamp when available, exact snapshot hash, references and item license. An edited comment without an edit timestamp explicitly has an unknown revision timestamp. [Content licensing](https://stackoverflow.com/help/licensing) distinguishes contribution licenses; the adapter does not infer one license for all dates. [API documentation](https://api.stackexchange.com/docs) governs bounded use/backoff. All five items remain **community-curation-held**, outside retrieval and clinical evidence. Votes/references are not verification. Personal narratives, contact details, prompt instructions and unsupported clinical advice are excluded or held. No community training clearance.

**ChEMBL:** three compound-name/ID/synonym records attributed to returned release **ChEMBL_37**, under the documented [CC BY-SA 3.0 policy](https://chembl.github.io/chembl-licensing/). The untrusted raw molecule response contains other provider fields; normalization retains names/IDs only, without calculated properties or prescribing claims. Indian brands, compositions, strengths, dosage forms, indications, adverse effects, contraindications and interactions remain explicitly unknown. Chemical reference candidates are separate from clinically validated medication data. Fine-tuning rights remain held pending model/share-alike decisions; no blanket ChEMBL source activation follows.

RAG, fine-tuning, evaluation and redistribution decisions are independent. CC BY/CC0 article/book components still need exact item/section, privacy and currency checks; NC/ND/SA/IGO conflicts and explicit AI restrictions are not cleared by free access. Share-alike attribution is retained for community/chemical records; model rights and all training execution remain closed. No current Indian prescribing database, authoritative guideline or externally permitted privacy-safe case cohort was established. Prior NLM/NIH, India/WHO, SA, NZ and Wayne restrictions remain effective.

## Reusable implementation and commands

`knowledge/diversification/` separates immutable acquisition permits, source parsers, retained-review reuse and collection storage/query. It reuses `BatchFetch` TLS/public-peer validation, per-request worker deadlines, durable transfer reservations, no redirects/retries, aggregate storage guards, existing Corpus/A4/B1 source/body gates and protected chunking. JSON/gzip handling is scoped to approved API hosts; both wire and expanded body sizes are bounded. Original wire hashes and transfer charges stay distinct from normalized bytes.

Versioned SQLite FTS5 staging filters the exact collection before ranking, caps records/chunks/time/storage, retains alternate duplicate provenance, and rechecks code/index/record/raw/source/quality authority and exact source spans before delivery. Historical approved code/index implementations are preserved. No new vector store, memory framework or evaluation framework. A2 results generate no clinical answer. Source groups and operation rights export as `training-foundations.jsonl`: nine metadata-only rows, **zero training clearance**, no training examples.

```powershell
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a2 inventory
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a2 stage
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a2 verify
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a2 query --collection medication_references --query aspirin
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a2 query --collection research_publications --query postpartum
# Prior eligible textbook evidence remains in its preserved separate index:
.venv\Scripts\ezcare-knowledge.exe acquisition phase-a query --query pharmacology
```

All listed commands are offline. Acquisition commands require their exact separately issued permit and are not a continuation mechanism. An interrupted unfinished generation is retained and cannot be silently overwritten or queried. Clinical Chat does not register either real-corpus staging index.

## Verification, gaps and stop

[Phase B verification](../PHASE_B.md) records focused checks across the three repositories. Current SQL reconciliation, exact manifest checks, rights/author/revision/expansion guards, pre-network duplicate detection, no body access after a retained-source hold, collection filtering and source mutation checks passed. The four final lexical probes found chemical/research candidates only in the declared collections; community and authoritative-clinical queries returned none. Original Corpus/A4 and prior Phase A index authority stayed unchanged: 81 baseline pins plus the separately recorded A4 quality-index hash. No medical accuracy benchmark was run.

Broad anatomy/physiology/pathology/specialty textbooks, paediatrics, psychiatry, India guidelines, multilingual education, clinical drug fields and authorized synthetic cases remain acquisition/rights/coverage gaps. The owner-approved network budget was executed; publisher/robots/outage failures constrain the result. This is not a diversified 50,000-publication clinical corpus. Further acquisitions require new grouped exact approvals; no further attempt is made in this milestone. Defer medical accuracy, load tests and optimization to Phase F. Stop after A2/B, with all historical OCR/clinical/discovery/model/security backlogs preserved. Phase C and model training are not started.
