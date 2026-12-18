# Phase A - Medical datasets and knowledge expansion

Implemented from Core `c343f2ccdf24e1f914fc1b49c1225b4b3e34fc6b` on 2026-12-18. The owner accepted the V0.1-V0.6 synthetic application foundation. This phase adds working publisher acquisition, permission-aware normalization and private staging using the existing knowledge CLI. INR 0. No model training, new embeddings, redistribution or application activation. Real-patient use and clinical execution remain disabled.

## Existing corpus recovered without another full audit

Read the actual canonical SQLite journal, source/book/snapshot registries, active quality manifest and retained E3/E3.1/E4 authority receipts. Reused the completed [corpus recovery](EXISTING_CORPUS_RECOVERY_RESULTS.md), [A4 quality findings](CORPUS_QUALITY_RESULTS.md) and [rights matrix](DATASET_RIGHTS_MATRIX.md); no full corpus body rescan or vector rebuild.

- Accepted historical accounting: **31,998 publications plus 20 separate chapter records = 32,018 normalized records**. The original canonical journal remains unchanged. Its 30,982 version rows exclude 1,016 legacy Health Topics records and the 20 separately managed chapters. Legacy `inventory.json` is not the expansion authority.
- Historical metadata/body-eligible pools remain 25,595/21,925, as previously audited. Primary holds remain 4,285 license, 253 privacy, 1,221 currency, 3 structure and 661 visual fidelity. The 4,280 NLM/NIH patient-education rights holds and prior SA, NZ, Wayne, WHO and India restrictions are not cleared.
- Reused the earlier 181 duplicate candidates and 560 exact repeated sections across 411 records. No destructive merge. A narrow current SQL metadata check finds 632 null publication dates; the earlier A4 missing-date count of 242 measures a different derived metadata layer, not a newly established regression.
- Verified the processed-byte hashes and retained raw-object existence of the two already-permitted Bookshelf book parents (`NBK610445`, `NBK594492`) after checking their A4 authority. No redundant download, full raw rehash or new clinical review.
- **76 small historical authority/manifest/index-receipt pins** remained unchanged, including the Constitution and retained vector/model fingerprint receipts. Historical vector databases were not reopened or rewritten; this is not a new full vector audit.

Metadata indicates a research-heavy corpus. Guideline, patient education, investigation, current Indian practice and Hindi coverage remain weak or rights-constrained. Source-domain counts and the prior India tag count do not establish clinically reviewed relevance or Indian applicability.

## Approved acquisition executed

Both grouped manifests were explicitly approved. Their proposal wording stays immutable; issued authorization and network receipts are separate ignored local artifacts.

| Batch | Exact manifest SHA-256 | Actual requests | Accepted body bytes | Conservatively charged transfer bytes |
| --- | --- | ---: | ---: | ---: |
| [OER-001](phase-a-oer-001.json) | `701c6c4a563e73f725b3c2d46b1586464bf525a5fecf20fd4c1f17f0519bb8a5` | 18 | 1,398,627 | 13,981,539 |
| [OER-002 continuation](phase-a-oer-002.json) | `726cecb927772c68853077905bc659347dd1a0856f257a655bf3dc879d45d89f` | 3 | 4,620,307 | 4,620,307 |

Batch 001 retained two robots files, three publisher catalogue/license pages and ten chapter pages. Its three export routes returned `text/xml` and were held unread by the initial HTML-only transport. The separately approved continuation retained all three complete publisher XHTML exports, with no redirects or further retries. No new publisher, paid fallback, browser automation, model or dependency download was introduced. Limits were respected: batch 001 -24 requests/40 MiB transfer/80 MiB storage/12 minutes; batch 002 -3 requests/24 MiB transfer/64 MiB storage/5 minutes.

| Complete publisher export retained | Source rights / disposition |
| --- | --- |
| [Clinical Procedures for Safer Patient Care](https://opentextbc.ca/clinicalskills/) | CC BY 4.0 book, with item exceptions; 2015 currency hold. Not admitted to retrieval. |
| [Fundamentals of Nursing Pharmacology, 1st Canadian Edition](https://opentextbc.ca/nursingpharmacology/) | CC BY 4.0 parent; inspect each component. The [absorption chapter](https://opentextbc.ca/nursingpharmacology/chapter/1-3-absorption/) declares CC BY-NC-SA 4.0 and stays held. Eligible first-party text is staged privately with attribution. |
| [Vital Sign Measurement Across the Lifespan, 2nd Canadian edition](https://pressbooks.library.torontomu.ca/vitalsign2nd/) | CC BY 4.0 book; publisher directs readers to a newer resource. Superseded/currency hold. Not admitted to retrieval. |

These are **three newly retained complete exports**, not three wholly qualified clinical books. They remain separate from the historical publication ledger. Gross retained acquisition accounting would be 32,001 publications and 17,999 short of 50,000, before any final publication-level qualification or edition reconciliation. Neither 212 normalized chapter records nor 957 chunks count as additional publications. The 50,000 target is not complete.

## Permissions and source discovery

The [21-entry publisher catalogue](phase-a-source-catalogue.json) tracks URLs, observed licenses, reasons, freshness and **separate RAG, fine-tuning, evaluation and redistribution decisions**. Availability is not permission. Future candidate metadata is not acquisition authorization; conditional license suitability is not authorization to train or publish.

Prioritize additional current CC BY Open RN books from the [official Bookshelf collection](https://www.ncbi.nlm.nih.gov/books/NBK590025/), preserving exact edition and credited component review. Reuse the two existing retained Open RN parents first. Further bodies need a new exact bounded acquisition manifest; no open-ended crawl is enabled.

Restricted candidates stay metadata-only: [eCampusOntario medical terminology](https://ecampusontario.pressbooks.pub/medicalterminology/) states additional AI restrictions despite CC BY labeling; [the current OpenStax Medical-Surgical Nursing web edition](https://openstax.org/books/medical-surgical-nursing/pages/index) has restrictive license/AI terms that cannot be cleared by an older PDF's permissive label. NC/SA educational resources in nutrition, pathology, surgery, ENT and the newer TMU assessment book need separate rights decisions. No mirror is used to bypass publisher terms.

The search also recorded [Gutenberg historical medical books](https://www.gutenberg.org/browse/loccs/rd) and the existing [Wayne CC0 education lead](https://digitalcommons.wayne.edu/pat_edu_proj/34/). Old clinical content, jurisdictional rights, the earlier Wayne 403 and media fidelity remain holds. No current unrestricted multi-specialty public-domain/CC0 clinical textbook cohort was established. DrugCentral terms remain unverified; ChEMBL has release/share-alike questions and is not a clinical formulary. India-specific permission proposals and retained WHO/India restrictions remain unchanged. No publisher correspondence was sent.

## Normalization and isolated retrieval

The adapter handles both explicit HTML chapter sections and the publishers' XHTML `div.chapter` structure, without resolving XML external entities. It preserves headings, simple table rows, numbers, decimals, units and negations. No paraphrasing or clinical fact extraction. Media, complex tables, uncertain rights and individual narrative signals are held conservatively. Privacy-held objects receive only quarantine metadata, with no new normalized prose; downloaded raw books remain private untrusted acquisition artifacts, not training data.

The existing Corpus journal/artifact interface, A4 rules and protected parent/child chunker are reused inside a separate staging data root. Whole-book exports are split into exact anchored source slices; source URLs, retrieved timestamps, hashes, edition/year precision, authors when available, attribution, DOM locations, normalized character offsets, transformations and source-group lineage are retained. Missing publication dates/authors remain explicit. No date is fabricated from a year-only declaration.

Final generation: `4975a4fe5cd94a2b06191cd7cd24936ae776c14b17fde5d115bd8fb70dbe29b5`.

| Outcome over 294 export sections plus ten chapter pages | Count |
| --- | ---: |
| Normalized chapter records | 212 |
| Normalized records held for currency/supersession | 141 |
| Eligible or section-restricted records contributing to staging | 71 |
| Privacy/narrative quarantine objects, no new normalized prose | 17 |
| Rights-held objects | 75 |
| Exact qualified-section repetitions deduplicated, alternate provenance retained | 3 |
| Exact historical content-hash duplicate candidates | 0 |
| Staged lexical chunks | **957** |

The private index uses existing SQLite FTS5/BM25 and native reciprocal-rank fusion; it is **lexical**, with no new vector store or memory framework. Scope filters run before ranking. An optional explicitly injected offline reranker and the existing `ezcare.retrieval.e5.1` evidence contract provide reuse points. Dense/hybrid/agentic application activation and reranker model execution were not performed. Query delivery rechecks generation/code/index pins, source hashes, rights/quality state and exact spans. No generated answer or clinical approval follows.

Raw, processed, quarantine and versioned index artifacts stay under ignored `data/corpus/phase-a-oer-{001,002}/`; the original corpus and historical indexes are preserved. `training-foundations.jsonl` is provenance/permission metadata only, with `training_execution_authorized=false`; it is not a fine-tuning dataset. Re-running staging reuses an identical completed generation. Interrupted unfinished generations are not queryable; any future recovery must preserve their evidence and budget.

## Focused verification and local commands

**59 focused tests passed**: 15 Phase A cases and 44 existing acquisition/network cases, including rights inheritance/overrides/AI clauses, exact export slices, numeric/table preservation, scoped XML MIME acceptance, exclusion from retrieval, empty/unknown scope rejection, source mutation and existing evidence-contract compatibility. Ruff and whitespace checks passed.

Twelve bounded real lexical probes completed; eleven returned source-linked candidates, and the synthetic absent canary returned none. Every hit came from the permitted pharmacology subset, excluding the held absorption chapter and both currency-held books. The E5 handoff returned five validated evidence objects with complete section contexts, zero generated answers and no model calls. Index integrity and all 76 historical pins passed. These are functional/integrity probes, **not an accuracy benchmark or clinical validation**. The metadata-only receipt is `data/corpus/phase-a-oer-001/retrieval-smoke.json`.

From the Core directory, using the existing environment:

```powershell
.\.venv\Scripts\ezcare-knowledge.exe acquisition phase-a inventory
.\.venv\Scripts\ezcare-knowledge.exe acquisition phase-a stage
.\.venv\Scripts\ezcare-knowledge.exe acquisition phase-a verify
.\.venv\Scripts\ezcare-knowledge.exe acquisition phase-a query --query "pharmacology"
```

These commands are offline. Do not rerun `acquire` expecting a renewed permit: issued permits expire and consumed routes are not retried. Any further network acquisition requires a new approved manifest/receipt under the [existing acquisition rules](CORPUS_RECOVERY.md#acquisition-review-fixes). No chatbot route is added and the existing application launch remains unchanged.

## Remaining work and stop boundary

Current independent clinical relevance, currency and Indian applicability review is absent. License recognition, privacy/narrative detection and layout extraction are conservative heuristics, not legal clearance, anonymization or clinical validation. Text variants and semantic duplicates remain; exact qualified-section deduplication does not resolve all edition/page/export duplication. Interactive material, images, complex tables, multilingual resources, current India guidance, paediatrics, obstetrics, oncology, dermatology, ophthalmology, emergency medicine and dentistry need further source-specific expansion. Permitted clinical case-study acquisition remains unfilled because narrative privacy/synthetic provenance is unresolved.

Continue quality-led acquisition only with new grouped exact approvals; preserve restricted candidates rather than silently clearing them. Comprehensive accuracy benchmarks are deferred to Phase F. The revised [pre-training roadmap](../ROADMAP.md) preserves V0.7 numbering and requires separate future training authorization. All prior OCR, model, clinical, discovery, security and release backlogs remain in PLAN.md. **Stop after this Phase A implementation and approved acquisition batch. No training, commit or push.**
