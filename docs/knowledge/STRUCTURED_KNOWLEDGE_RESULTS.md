# E2 structured knowledge results

The owner accepted E1.2 at `a5a3f9d`. E2 is implemented for owner-operated offline synthetic development. **396 versioned source-pointer records from the recovered 124-document cohort now support 808 focus/aspect associations.** The registry preserves 100 catalogue topics and populates the 20 accepted focus views. It generates no medical facts or answers.

## Actual registry and review state

| Measure | Result |
| --- | ---: |
| Source-pointer records / source documents | 396 / 124 |
| Focus/aspect associations | 808 |
| Catalogue topics / populated focus views | 100 / 20 |
| Automated candidate aspect cells | 180 |
| Owner technical decisions applied | 0 |
| Independently reviewed clinical aspects | 0 |
| Verified publisher synonyms | 0 |
| Eligible patient-education records | 0 |
| English / Hindi / Tamil evidence records | 396 / 0 / 0 |
| Priority warning/precaution associations | 124 |
| Distinct safety-priority spans | 106 |
| Warning / precaution source candidates | 43 / 68 |

All 808 associations remain pending. The queue exposes evidence revisions, triage flags and matching unapproved source-inspection proposals. Integrity/context validation does not mark semantic relevance or medical applicability as verified. Technical accept/reject/uncertain/context-required decisions are supported with revision-bound receipts and explicit owner confirmation; qualified clinical approval is not implemented or authorized.

Import triage flagged 675 associations whose source-title scope requires relevance review, 723 with population/negation/uncertainty cues, and 203 with a related, non-equivalent catalogue link. These flags overlap and are neither rejection decisions nor validated medical judgments. Idempotent re-import returned `created: false` and preserved the pending review state.

Fifteen engineering-equivalent focus views route from exact canonical catalogue topics. The other five retain related scope (vomiting, dehydration, anaemia, allergies, skin infections); they do not silently populate narrower/broader canonical concepts. Use explicit `focus:` selectors for those views. No engineering search-term alias was promoted to a verified publisher synonym.

## Source-linked quality investigation

The separately prepared [source-linked proposal suite](../../data/evaluation/structured/e2-proposed-judgments.json) contains one inspected safety association for each focus view. Its labels are **agent-authored proposals requiring owner and qualified clinical review**, not independent ground truth. They were written from source inspection rather than relabeled outputs of the automated candidate rules. All 20 evidence revisions and required contexts were revalidated.

| Focus | Proposed technical disposition | Source-context issue |
| --- | --- | --- |
| allergies | context-required | Specific bronchiectasis/ABPA context; cannot generalize to all allergies. |
| anaemia | reject | The precaution concerns dialysis dose and body surface area; anaemia appears as a monitoring parameter. |
| asthma | reject | The warnings concern bronchiectasis deterioration, not an asthma warning-sign statement. |
| common-cold | reject | Emergency refers to physician setting in cohort results, not patient warning signs. |
| constipation | reject | Contraindications belong to obesity medicines; constipation is listed as an adverse effect. |
| cough | context-required | Adult bronchiectasis guideline context must qualify the cough-related source material. |
| dehydration | reject | The precaution concerns a malabsorption test and false positives, not dehydration precautions. |
| dengue | reject | The limitation concerns predictive model uncertainty, not clinical dengue precautions. |
| diabetes | context-required | Diabetes-distress intervention, adult type-2 scope and low-certainty qualification are essential. |
| diarrhoea | reject | Drug-specific contraindication/side-effect table is not a general diarrhoea precaution. |
| fever | context-required | Mucormycosis forms and at-risk populations qualify the adjacent fever and warning statements. |
| headache | context-required | Acute severe blood-pressure context, evidence limitations and foreign guideline scope are essential. |
| heat-illness | reject | Institutional emergency-management and workforce resilience text gives no clinical warning signs. |
| hypertension | context-required | Acute stroke-specific setting and unresolved evidence cannot be generalized to ordinary hypertension. |
| influenza | context-required | IBD, immunosuppression, population and Canadian/US schedule context are essential. |
| malaria | reject | Malaria is an incidental comparison in a diabetes guideline; no malaria precaution is stated. |
| migraine | context-required | Distinguish migraine from secondary-headache warning features and retain examination context. |
| skin-infections | context-required | Invasive/orbital mucormycosis scope cannot be generalized to common skin infections. |
| urinary-tract-infections | context-required | Paediatric imaging and modality-specific cautions, table context and specialist scope are required. |
| vomiting | reject | Obesity-drug contraindications with vomiting in side-effect rows do not establish general vomiting precautions. |

**Ten proposed rejections and ten context-required proposals were recorded; zero actual owner rejection/acceptance decisions were applied.** The problems include incidental topic mentions, irrelevant aspect cues, study-setting words mistaken for warnings, drug-specific adverse-effect tables, narrow populations/disease contexts, foreign guidance and uncertain evidence. They demonstrate why source integrity is insufficient for medical relevance. No semantic precision/recall, clinical adequacy or correctness score is reported without independent adjudication.

## Context and deterministic lookup evaluation

All **396 source references and required section/ancestor contexts** passed current A4/source validation. Required context sizes ranged from **66 to 37,277 characters**, median **3,194**. Lookup never reconstructs a denied section from cached recovery excerpts: the registry stores no excerpt body. It verifies raw/normalized bytes, current versions/permissions, source metadata, exact cleaned-section offsets, qualification hashes and hierarchy, then performs fresh final authority/source validation.

With one candidate per aspect and a 32,000-character aggregate request budget, all 20 focus queries returned candidate evidence. **179/180 requested aspect cells returned complete permitted context**; the constipation warning cell reported `insufficient_context_budget`. That is an explicit insufficiency outcome, not a truncated medical statement. The underlying 180 automated cells remain candidates, with zero independently reviewed cells.

| Focus | Aspects returned at default evaluation budget | Missing/withheld aspects |
| --- | ---: | --- |
| allergies | 9/9 | none |
| anaemia | 9/9 | none |
| asthma | 9/9 | none |
| common-cold | 9/9 | none |
| constipation | 8/9 | warning_signs: insufficient_context_budget |
| cough | 9/9 | none |
| dehydration | 9/9 | none |
| dengue | 9/9 | none |
| diabetes | 9/9 | none |
| diarrhoea | 9/9 | none |
| fever | 9/9 | none |
| headache | 9/9 | none |
| heat-illness | 9/9 | none |
| hypertension | 9/9 | none |
| influenza | 9/9 | none |
| malaria | 9/9 | none |
| migraine | 9/9 | none |
| skin-infections | 9/9 | none |
| urinary-tract-infections | 9/9 | none |
| vomiting | 9/9 | none |

Twelve real-data boundary probes returned zero source rows for unverified terminology, an unpopulated topic, non-equivalent catalogue scope, missing patient education, zero/one-character safety context budgets, unreviewed IN/population applicability, Hindi/Tamil, accepted-only review and invalid source versions. Synthetic fixtures separately exercised ambiguous verified synonyms, withdrawal, supersession, permission changes, held ancestors, invalid hashes/offsets, final-authority changes, independent possibly conflicting sources and technical decisions. No active corpus or pilot record was withdrawn to demonstrate these tests.

The 124 source documents retain their previous professional-reference/research classifications and international jurisdiction metadata. An affiliation or keyword mentioning India grants no IN applicability. Foreign material is preserved with its original context and no rewritten emergency numbers, schedules or clinical instructions. The five Indian-source proposals and consolidated NLM draft are unchanged and unsent. Multilingual schema/filter support establishes no translation coverage.

## Measured performance

Forty complete lookups covered all 20 views twice on the existing Windows/Python 3.13.17 workstation. Latencies below are milliseconds. Memory was measured separately so tracing did not distort the latency sample.

| Component | P50 ms | P95 ms |
| --- | ---: | ---: |
| Exact topic/focus index lookup | 0.160 | 0.195 |
| Aspect association lookup | 0.377 | 0.554 |
| Source/context resolution | 104.675 | 190.387 |
| Fresh initial/final authority verification | 1105.009 | 1219.887 |
| Complete lookup | 1318.270 | 1497.905 |

- Registry SQLite storage: **3,149,824 bytes**. Complete generated E2 directory including metadata receipts: **3,194,563 bytes**.
- Peak traced Python allocation in a separate lookup probe: **93,007,868 bytes**.
- Peak process RSS: **272,400,384 bytes**. This is the whole measurement process high-water mark, not persistent per-record storage.
- Registry rows store hashes, metadata and source/context pointers. No new medical document copy, graph database, embedding or vector index was created.

Fresh authority checks dominate the observed complete lookup. E2 deliberately implements no cross-request authority cache. The future E5 boundary is a separately reviewed generation-bound, revocable authority lease with source/permission/lifecycle dependencies, proven invalidation and final freshness checks. No optimization or weaker authority path was enabled here.

### Existing dense-retrieval comparison

No new dense query/passage embeddings were permitted or generated. The existing pilot CLI encodes query vectors on demand; its stored cache is used for passage encoding. E2 therefore compared the existing C performance receipt rather than running a new paired dense query benchmark.

The historical dense stage reported P50 **263.574 ms**, P95 **434.789 ms**; its full hybrid path reported P50 **2677.412 ms**, P95 **3363.227 ms**. B2 has 200 documents, E2 has 124, and 19 overlap. Queries, cohorts and retrieval tasks differ. These are historical/component observations; **no paired speedup, quality equivalence or clinical benefit is established**. The consumed receipt SHA-256 is `e6cd4245f75ffba0bf35f3c15673eb097fd983ff948dff29333c6433dbcc7dc5`.

## Verification and preserved boundaries

- **642 backend pytest cases passed**, including **67 new E2 cases**. **26 frontend Vitest cases passed**. Ruff lint/format, ESLint, TypeScript and Vite build passed.
- Exact pointer schemas, current source integrity, topic/synonym/aspect/source/version/collection lookup, unavailable evidence, whole required context, negations/uncertainty, technical decisions, corrupt review receipts, lifecycle invalidation and permission/stale-manifest denial were tested.
- Source-linked real-data checks covered all 20 focus views and all 396 required contexts. Safety relevance proposals are unadjudicated, and clinical/semantic review remains pending.
- Publisher requests, correspondence, provider/Groq calls, generated medical answers/facts, new embeddings, new real vector indexing and chatbot integration: **zero**. No commits or pushes.

Before/after read-only B2 checks matched the active manifest `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`, 200 documents, 3,104 sections, 3,858 parents, 6,678 children and all vector values. B2 authority remains `446cc482a5e3ce0298dda34af2f6717adb5ddfd0ae0216a860e144168d4859c4`; A4 authority remains `ebf7b6e5d8e40cde50c7df209d611fcf8ed83dd24be06e28fbac860135ef6a86`. Exact fingerprints and receipt hashes are in ignored `data/corpus/structured-e2/verification.json`.

## Reproduction

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge structured build
& $knowledge structured stats
& $knowledge structured lookup fever --aspect warning_signs --limit 2
& $knowledge structured lookup topic-003 --aspect definition --aspect prevention
& $knowledge structured lookup "focus:vomiting" --aspect precautions
& $knowledge structured lookup fever --collection clinical_guidelines
& $knowledge structured queue --limit 12
& $knowledge structured evaluate
& $knowledge structured benchmark
```

Use `--context` only for currently permitted original source context, or `inspect <evidence-id> --context` for provenance/context inspection and the current evidence revision. Owner technical review requires an association ID, decision, finite reason, exact revision and `--owner-confirmed`. The CLI provides no clinical-approval or source-restriction bypass. Detailed examples and contracts: [engine workflow](STRUCTURED_MEDICAL_KNOWLEDGE.md), [evidence contract](MEDICAL_EVIDENCE_CONTRACT.md), [lookup architecture](TOPIC_LOOKUP_ARCHITECTURE.md).

Remaining limitations: semantic false positives and specialty/population mismatch; no owner technical decisions, independently reviewed medical aspects or verified real synonyms; no authoritative patient education, Hindi/Tamil or verified Indian applicability; coarse global authority cost; and no authorized live source verification. F06, authentication and every release/clinical gate remain open. E2 stops for owner review; E3 has not begun.
