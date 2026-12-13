# V0.2.2-E1.2 existing corpus recovery results

The owner-authorized offline recovery is implemented and verified from committed baseline `f1016fd`. **124 selected documents provide 396 actual source-span candidates across 20 engineering-priority views.** The selection contains **65 professional-reference documents and 59 biomedical review articles, with zero patient-education documents**. No independently reviewed aspect or Indian clinical applicability was established. The patient-education rights problem remains open.

## Complete-pool audit

| Measure | Actual result |
| --- | ---: |
| Current A4 records checked as authority | 32,018 |
| Prior metadata-eligible pool rechecked | 25,595 |
| Current-source and secondary metadata gates passed | 25,595 |
| Body-eligible records after existing privacy/narrative/section gates | 21,925 |
| Individual narrative or quotation exclusions | 3,666 |
| Records with no permitted passages | 4 |
| Permitted sections examined | 316,132 |
| Held sections excluded from eligible records | 101,571 |
| Permitted characters examined | 620,747,967 |
| Distinct permitted raw-object bytes checksum-verified | 3,417,602,228 |

No held publication was opened to repair coverage. The primary A4 holds were inspected as metadata only. The eligible normalized payloads were checked against their current versions/content hashes, their A4 deltas reproduced, and raw objects verified only after the body gate passed. Existing narrative and suspicious-content filters remain conservative heuristics; this is not an anonymization certificate or clinical validation.

| Current primary A4 exclusion | Records |
| --- | ---: |
| `license_restricted` | 4,285 |
| `privacy_review_required` | 253 |
| `requires_source_currency_review` | 1,221 |
| `requires_structural_review` | 3 |
| `requires_visual_fidelity_review` | 661 |

These primary counts total 6,423 records outside the initial eligible pool; secondary reasons can overlap. All 4,258 NLM and 22 NIH patient-education holds, Indian/WHO restrictions, the three SA item-rights conflicts, NZ crawler restriction and Wayne 403 remain effective. E1.2 retried none of those publishers.

## Selected composition

| Publication type | Body-eligible pool | Selected documents |
| --- | ---: | ---: |
| `guidelines` | 126 | 60 |
| `meta_analyses` | 5,859 | 0 |
| `nursing_textbook` | 12 | 5 |
| `review_articles` | 7,470 | 59 |
| `systematic_reviews` | 8,458 | 0 |

The bounded first cohort ranks guidelines and textbooks ahead of disease-overview reviews. Systematic reviews and meta-analyses remain in the permitted pool but were not selected by the current quota/ranking. This is an explicit composition limitation, not a claim that these evidence types are unavailable. The selected sources are 119 PubMed Central records and five Bookshelf records. All 124 retain source jurisdiction `international`; none receives inferred IN applicability. Licences are CC BY 4.0 for 120 documents and CC BY 3.0 for four, with original attribution and exact source links preserved.

The proposed selective-indexing manifest has SHA-256 `91caa70cc0b234ac79aea1ea39f08a7e34c90d838ec04b51f0cce56d74efd8f3`. It binds A4 authority, exact document/source versions, payload hashes and source classifications. It is **not activated or approved for indexing**. Exact duplicate candidate merging found zero duplicates in the retained selection; repeated mappings to the same span already share one identity. Synthetic regressions verify duplicate provenance handling and context/jurisdiction separation.

## Topic-wise selected evidence

Eligible matching documents count actual term matches in permitted source text. They are not independently reviewed relevance judgments. Topic views with broader/narrower catalogue links are recorded explicitly in `recovery-focus.json`; the original 100-topic catalogue is unchanged.

| Focus | Matching permitted docs | Selected docs | Professional docs | Research docs | Source spans |
| --- | ---: | ---: | ---: | ---: | ---: |
| fever | 1,045 | 10 | 10 | 0 | 18 |
| common-cold | 81 | 10 | 1 | 9 | 18 |
| influenza | 424 | 10 | 5 | 5 | 20 |
| cough | 885 | 10 | 10 | 0 | 17 |
| headache | 1,033 | 10 | 10 | 0 | 22 |
| migraine | 324 | 10 | 2 | 8 | 22 |
| diarrhoea | 1,227 | 10 | 10 | 0 | 17 |
| vomiting | 950 | 10 | 10 | 0 | 21 |
| dehydration | 354 | 10 | 9 | 1 | 17 |
| dengue | 121 | 10 | 0 | 10 | 21 |
| malaria | 360 | 10 | 1 | 9 | 15 |
| asthma | 1,508 | 9 | 9 | 0 | 24 |
| diabetes | 7,199 | 10 | 10 | 0 | 36 |
| hypertension | 4,885 | 10 | 10 | 0 | 39 |
| anaemia | 1,420 | 10 | 10 | 0 | 18 |
| allergies | 833 | 10 | 10 | 0 | 21 |
| constipation | 567 | 10 | 6 | 4 | 18 |
| urinary-tract-infections | 521 | 10 | 7 | 3 | 21 |
| heat-illness | 35 | 10 | 0 | 10 | 35 |
| skin-infections | 211 | 10 | 6 | 4 | 14 |

Documents and spans can support several focus views, so topic row sums exceed the unique cohort totals. Dengue and heat-illness candidates currently come entirely from biomedical reviews; common-cold, migraine and malaria candidates also rely heavily on research reviews. These are priority gaps for stronger professional/Indian references and patient-oriented evidence.

## Automated aspect-candidate matrix

D = definition; C = causes; S = symptoms; Dx = diagnostic information; M = general management; P = prevention; W = warning signs; Pr = precautions; Pop = population. Values are source-span candidate counts, capped at six per aspect/focus.

| Focus | D | C | S | Dx | M | P | W | Pr | Pop |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fever | 6 | 6 | 6 | 5 | 6 | 2 | 3 | 2 | 5 |
| common-cold | 6 | 6 | 6 | 1 | 4 | 4 | 2 | 3 | 5 |
| influenza | 3 | 6 | 2 | 4 | 4 | 6 | 1 | 3 | 4 |
| cough | 6 | 6 | 6 | 5 | 6 | 1 | 5 | 2 | 2 |
| headache | 3 | 5 | 6 | 4 | 6 | 2 | 4 | 3 | 5 |
| migraine | 4 | 4 | 3 | 2 | 6 | 6 | 1 | 3 | 6 |
| diarrhoea | 5 | 6 | 5 | 3 | 6 | 1 | 2 | 4 | 6 |
| vomiting | 4 | 6 | 6 | 4 | 6 | 2 | 3 | 3 | 6 |
| dehydration | 6 | 4 | 5 | 4 | 6 | 3 | 1 | 4 | 5 |
| dengue | 6 | 6 | 2 | 6 | 3 | 4 | 1 | 2 | 2 |
| malaria | 5 | 4 | 2 | 3 | 6 | 6 | 3 | 2 | 5 |
| asthma | 6 | 3 | 6 | 6 | 6 | 2 | 3 | 5 | 6 |
| diabetes | 6 | 6 | 5 | 6 | 6 | 6 | 3 | 6 | 6 |
| hypertension | 6 | 6 | 6 | 6 | 6 | 5 | 3 | 6 | 6 |
| anaemia | 6 | 6 | 6 | 4 | 6 | 2 | 1 | 3 | 6 |
| allergies | 6 | 4 | 6 | 6 | 6 | 6 | 3 | 6 | 6 |
| constipation | 5 | 6 | 4 | 5 | 6 | 4 | 1 | 6 | 5 |
| urinary-tract-infections | 4 | 5 | 5 | 6 | 6 | 4 | 1 | 2 | 5 |
| heat-illness | 6 | 6 | 6 | 6 | 6 | 5 | 6 | 6 | 6 |
| skin-infections | 6 | 5 | 4 | 5 | 6 | 1 | 4 | 2 | 3 |

**180/180 cells have an automated candidate; independently reviewed coverage is 0/180.** There are **43 distinct warning-sign candidates and 68 distinct precaution candidates**. Keyword/cue co-occurrence does not establish medical adequacy, correct attribution to a condition, patient readability or clinical applicability. Qualifying populations, uncertainty, negations, numbers and units remain verbatim. Full-section/ancestor context is required before future use, including qualification cues outside each excerpt. No medical claim or missing evidence was generated.

The wider 100-topic report found exact catalogue-name term candidates for 99 topics in permitted body text. `topic-058` (Bell palsy) has no exact-name match in that limited search; this does not establish absence under alternate terminology. Only the focused 20 views have selected evidence-span records. Patient-education eligible coverage remains zero; the earlier 93/100 held source-URL associations are a separate historical measure.

The ignored `evidence.jsonl` contains full exact excerpts, source/version/section identities, Unicode character start/end offsets in the A4-cleaned section, content hashes, licence, attribution, jurisdiction, original type and pending review. Original raw/normalized artifact pins and A4 payload hashes reconstruct the source and its derived edits. `verify-recovery` reproduced all 396 excerpts and qualification ranges against 124 current source versions.

| Example source identity | Section | Exact cleaned-section range |
| --- | ---: | --- |
| `pubmed_central:pmc11349803` | 26 | `[495, 1847)` |
| `ncbi_bookshelf:nbk594492:ch3bloodproducts` | 27 | `[623, 1515)` |
| `pubmed_central:pmc12932221` | 29 | `[1898, 2835)` |

## India and multilingual inventory

| Independent inventory dimension | Automated candidate documents |
| --- | ---: |
| Indian author affiliation in publisher front matter | 924 |
| Explicit Indian study-population wording | 358 |
| Explicit study-location wording | 315 |
| Indian guideline-jurisdiction wording | 2 |
| Stored IN jurisdiction | 0 |
| Independently reviewed Indian clinical applicability | 0 |

The inventory contains **3,086 documents**, including **1,803 with only a generic India mention and no qualifying dimension signal**. Dimensions overlap and are not summed. Affiliation entries carry exact raw front-matter byte ranges and hashes; population/location/guideline cues carry exact section offsets and hashes. A review discussing an Indian study is not thereby an Indian guideline. Every signal remains unreviewed and verifies no patient applicability.

Existing candidate metadata supplied **zero Hindi/Tamil signals** and zero verified translation/licensing provenance. Five source-specific proposals cover ICMR, Clinical Establishments/MoHFW, NHM, NCVBDC and NCDC. Their metadata/rights access requires separate owner authorization; no publication download is approved. Existing retained Indian artifacts must be reused after rights clearance before proposing another download. [Exact endpoints and proposed limits](INDIA_SOURCE_PROPOSALS.md)

Three prior NLM drafts are superseded by [one consolidated unsent request](NLM_PERMISSION_REQUEST.md). It prioritizes local processing in India, local embeddings, internal research retrieval/evaluation, attributed excerpts and future grounded educational responses. Redistribution, commercial use and model training remain separate questions. No correspondence, permission grant or policy relaxation occurred.

## Acquisition review remediation

| Finding | Implemented and offline-verified behavior |
| --- | --- |
| Permissive licence substrings | Finite exact licence names/URLs; unknown compounds hold; conflicting repeated metadata and explicit licence links cannot be overwritten. |
| Separate storage caps | One aggregate staging/canonical/report guard; canonical raw/processed writes use the existing Corpus hook; both copies count while staged and canonical objects coexist. Shared-journal growth and durable write reservations are accounted for. |
| Transfer interruptions | Full response envelope is persisted before DNS/request execution; complete validated storage alone permits refund. Partial, unread, cancelled or failed responses retain conservative charges. Observed bytes are separately marked as a lower bound. |
| DNS/socket/read cancellation | A supervised worker imposes a 30-second wall deadline including DNS/startup, polls cancellation at 100 ms and kills/reaps stalled workers. Synthetic tests stall DNS, socket, headers and body phases with zero network connections. |
| Manifest authorization inheritance | Exact complete-manifest digest binds new receipts; changed limits/URLs/approval metadata or in-memory mutation fail closed. Legacy receipts are offline-only and need separately authorized new receipts before traffic. |

TLS verification, public DNS/actual-peer checking, exact destinations, redirect holds, publisher restrictions and default-deny operations remain. These changes were not tested with live publishers because E1.2 authorized no live access. Historical E1 byte observations remain historical; they are not retroactively asserted to have stronger accounting. Explicit UTF-8 readers preserve international source titles during Windows finalization. [Implementation details](CORPUS_RECOVERY.md)

## Measured verification and storage

- Complete scan/selection: **1,596.559 seconds** (26 minutes 36.559 seconds), excluding interpreter startup and final export writes.
- Successful resumable finalization, including its source checks: **17.844 seconds** wall time.
- Separate exact-span verification: **3.508 seconds**.
- Pinned generated data artifacts: **12,404,773 bytes**. Complete generated directory, including proposals, results and verification receipt: **12,414,134 bytes**. Original medical artifacts were referenced, not duplicated; no new downloads occurred.
- Backend: **575 pytest cases passed**, including **56 new E1.2 cases**. Frontend: **26 Vitest cases passed**. Ruff lint/format, ESLint, TypeScript and Vite build passed.
- Publisher requests and transferred publisher bytes: **0 / 0**. Live Groq/provider calls, new embeddings and new real index rows: **0**.

The active B2 manifest remains `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`; authority remains `446cc482a5e3ce0298dda34af2f6717adb5ddfd0ae0216a860e144168d4859c4`. Read-only before/after checks matched **200 documents, 3,104 sections, 3,858 parents, 6,678 children and every vector fingerprint**. The A4 authority remains `ebf7b6e5d8e40cde50c7df209d611fcf8ed83dd24be06e28fbac860135ef6a86`. Exact fingerprints are in `verification.json`.

## Reproduction and owner review

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge acquisition verify-recovery
& $knowledge acquisition recovery-proposals
Get-Content -Raw -Encoding UTF8 'data\corpus\recovery-e1.2\results.json' | ConvertFrom-Json
# Repeat the complete measured scan when desired:
& $knowledge acquisition recover-corpus
# Resume finalization after an interrupted completed scan:
& $knowledge acquisition finalize-recovery
```

Generated files are `audit.jsonl`, `evidence.jsonl`, `selected-corpus.json`, `topics.json`, `catalogue.json`, `india.json`, `india-source-proposals.json`, `results.json` and `verification.json` under ignored `data/corpus/recovery-e1.2/`. Running `recover-corpus` now performs both scan and finalization; finalization can also resume without repeating the full scan. Output pins bind the reproducible selected cohort and evidence; timing receipts vary between runs.

Owner review remains required before E2, selective indexing or application integration. Missing work includes independently reviewed relevance/clinical qualifications, condition/aspect adequacy, professional evidence for research-only views, official Indian guideline applicability, patient-oriented rights clearance, Hindi/Tamil provenance and publisher access. F06, authentication and every security/release acceptance gate remain open. No commits or pushes were made.
