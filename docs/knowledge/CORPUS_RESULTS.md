# Acquisition and corpus verification

## Current checkpoint and A3 results

The A2 baseline was 31,970 eligible publications with 27,704 PMC articles. A3 kept the baseline and added 28 publications, bringing the local total to **31,998**. Including 20 child chapters, the corpus has **32,018 normalized document records**. Two Orphadata releases contribute 11,645 nomenclature terms and 529 classification relationships to separate structured collections. General research acquisition is paused. The 50,000-publication target remains open. The historical A2 runs below retain their original measurements. [Source breakdown](SOURCE_DIVERSIFICATION.md) · [Quality audit](DATA_QUALITY_AUDIT.md) · [Current commands](INGESTION.md#v022-a3-diversification-commands)

## Historical V0.2.2-A2 verification

## Acceptance boundary

The expansion corpus contains pending-review public reference candidates. The source license gate, successful normalization, publisher authority and clinical evidence approval are independent. Clinical review and publication approval counts are zero. No application runtime reads these records. F06 and the existing release acceptance gates remain open. [Release status](../../STATUS.md)

## Source observations

- Health Topics retains the December 9 snapshot and its original ZIP and JSONL checksums. Genetics contributed 1,307 condition records, 1,508 genes, 24 chromosome records, one mitochondrial DNA record and 99 educational articles. The English Medical Tests index contributed 303 descriptions. These collections retain NLM attribution and snapshots or source receipts. [NLM reuse](https://medlineplus.gov/about/using/usingcontent/) · [Preserved snapshot](../../data/registry/snapshots.json)
- The reviewed ICMR Standard Treatment Workflow editions specify prior permission. Acquire them only after the publisher grants appropriate rights. Review the imprint and any embedded third-party material separately for every clinical guideline. [Volume 4 permissions](https://stw.icmr.org.in/Pdfs/Vol4.pdf#page=4) · [ICMR copyright](https://www.icmr.gov.in/copyright-policy)
- The NHM obstetric guidance and maternal health booklet carry free-distribution terms. The obstetric PDF has malformed bookmark destinations, so the exact file's manifest selects numbered page headings. The resumed acquisition encountered repeated connection timeouts and left both items available for retry. [Obstetric source](https://www.nhm.gov.in/images/pdf/programmes/maternal-health/guidelines/Guidelines_for_Obstetric_HDU_and_ICU.pdf#page=4) · [Maternal health source](https://www.nhm.gov.in/New_Update-2022-23/MH/GUIDELINES-%20MH/CHO_Booklet_%20Maternal_Health-English.pdf#page=4)
- The NCVBDC school-prevention item uses an extractable text scope with an integrity receipt. Visual context and omissions require review. MoHFW expansion through CHEB remains dependent on a locally verifiable exact item and its scope. [NCVBDC copyright](https://ncvbdc.mohfw.gov.in/index4.php?lang=1&level=0&lid=3827&linkid=537) · [CHEB policy](https://www.cheb.mohfw.gov.in/copyright-policy)
- WHO noncommercial share-alike material stays in its own license directory. The Patient Safety Rights Charter's credited cover image is outside the retained text scope. The selected CDC Stacks item is marked public domain by the repository. Respect the HTTP access response from the publisher and review any alternate official item independently. [WHO item rights](https://www.who.int/publications/b/69847) · [CDC item record](https://stacks.cdc.gov/view/cdc/168656)
- Scholarly discovery is scoped by controlled domain, article type and, in subsequent batches, a discovery license filter. Discovery labels are candidate metadata. PMC Cloud JSON and exact JATS permissions govern full-text acceptance. The earlier batch logged some incompatible Cloud licenses as a broader metadata quarantine. The current code records the specific exclusion and permits explicitly bounded quarantine rechecks. [PMC Cloud](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [Europe PMC REST](https://europepmc.org/RestfulWebService)

## Storage and scalability

The journal and artifacts live under the selected data root. Hash-sharded raw and JSONL objects, a single local writer, indexed aliases and paged discovery avoid loading the complete collection into memory. Each run is bounded by item attempts, request count, transfer and artifact storage limits. The NLM bulk adapter parses one bounded XML file. Research retrieves one bounded article at a time within a configured concurrency ceiling. The object-level layout preserves provenance and interrupted-run recovery. Filesystem overhead and full corpus validation time need measurement at 25,000 and 50,000 documents.

The reports include current candidate states, discovered identities, full-content downloads, eligible normalizations, duplicate and quarantine decisions, and storage by category. Coverage uses controlled acquisition cohorts and publisher metadata as available. Cohorts capture topics targeted during discovery. Coverage counts do not establish clinical comprehensiveness or the prevalence of a disease. The legacy Health Topics snapshot lacks mappings to the new specialty labels and remains visible in its own totals.

## Remaining work

Continue licensed acquisition in bounded batches from the same data root. Prioritize domains with small or zero tagged coverage and build additional exact reviewed India, WHO and CDC manifests. Dedicated disease and rare-disease coverage needs reviewed terminology mappings. Complete longitudinal reconciliation of publisher withdrawals and disclosures, and review potential near-duplicate editions. Visual-first material requires human fidelity review. Evidence grading, clinical approval, retrieval evaluation and embeddings belong to their later approval gates. [Resume and reporting commands](INGESTION.md) · [Dataset layout](DATASET_STRUCTURE.md)

## Accepted starting inventory

The final integrity run verified **5,050 unique eligible documents**, including **4,034 expansion records** and the preserved **1,016 Health Topics**. The corpus reached **10.10%** of the 50,000-document target. There were zero clinically reviewed or approved documents.

| Source | Discovered | Downloaded | Normalized | Unique eligible and pending review | Duplicates | Rejected | Quarantined | Failed | Pending acquisition | Raw bytes | Processed bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| medlineplus_health_topics | 2,033 | 2,033 | 1,016 | 1,016 | 0 | 1,016 | 1 | 0 | 0 | 4,805,656 | 3,741,532 |
| medlineplus_genetics | 2,939 | 2,939 | 2,939 | 2,939 | 0 | 0 | 0 | 0 | 0 | 11,560,960 | 8,679,298 |
| medlineplus_medical_tests | 303 | 303 | 303 | 303 | 0 | 0 | 0 | 0 | 0 | 12,365,597 | 3,934,242 |
| icmr_treatment_workflows | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| icmr_clinical_guidelines | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mohfw | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| who | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 34,489 |
| cdc | 1 | 0 | 0 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| pubmed_central | 1,266 | 803 | 784 | 784 | 0 | 29 | 422 | 0 | 31 | 127,560,357 | 52,512,731 |
| ncvbdc | 1 | 1 | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 20,120 |
| nhm | 2 | 1 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| europe_pmc | 50 | 6 | 6 | 6 | 0 | 0 | 0 | 0 | 44 | 929,671 | 343,783 |

Health Topics discovered and downloaded counts refer to records in its official ZIP. Its 1,016 non-English items appear as policy exclusions in the rejected column. Expansion download counts refer to acquired full-text content, including the contents of the Genetics bulk XML. Curated publishers may use a source receipt in place of restricted original bytes. Disabled publishers have no local queued candidates. Their manual rights reviews appear under Source observations.

Final validation checked 6,016 expansion artifacts in 28.201 seconds and revalidated the Health Topics archive and JSONL. Expansion artifacts total 219,118,475 bytes. The journal uses 10,301,440 bytes. The Health Topics originals add 8,547,188 bytes. These are file sizes, excluding filesystem allocation overhead.

### Checkpoints

| Checkpoint | Locally verified evidence |
| ---: | --- |
| 100 | 1,116 eligible in the corpus at checkpoint, 101 expansion artifacts validated |
| 1,000 | 2,016 eligible in the corpus at checkpoint, 1,001 expansion artifacts validated |
| 5,000 | 5,044 eligible in the corpus at checkpoint, 6,004 expansion artifacts validated |
| 10,000 | Pending |
| 25,000 | Pending |
| 50,000 | Pending |

The 100 and 1,000 checkpoints each added that many Genetics documents beyond the preserved Health Topics release. Later checkpoints use the combined corpus total.

The final cross-check found zero exact normalized content hash or canonical URL matches between the preserved Health Topics snapshot and the expansion. Europe PMC supplied six additional accepted articles after the 5,000 checkpoint.

### Coverage and rights

India-focused publication or cohort count is **1**. Audience and type counts below use the registered publisher and discovery classifications.

- **Publication type** — guidelines 118, meta analyses 41, patient education 4,258, public health guidance 2, review articles 2, systematic reviews 629
- **Audience** — clinicians and researchers 790, patients and public 4,258, patients, clinicians and policymakers 1, school administrators and public health staff 1
- **Medical domain** — cardiology 80, dermatology 60, diagnostics and laboratory tests 303, endocrinology 115, gastroenterology 72, general medicine 72, genetics and rare diseases 2,939, internal medicine 49, nephrology 78, neurology 85, ophthalmology 6, public health 2, pulmonology 56, rehabilitation 60, unclassified 1,016, urology 57
- **Domains without a classified record** — emergency medicine, ent, geriatrics, haematology, immunology, indian healthcare, infectious diseases, mental health, nutrition, obstetrics and gynaecology, oncology, orthopaedics, paediatrics, preventive medicine, rheumatology
- **Expansion licenses** — europe_pmc / cc_by_4_0 6, medlineplus_genetics / nlm_us_public_domain_summaries 2,939, medlineplus_medical_tests / nlm_us_public_domain_test_information 303, ncvbdc / india_attributed_faithful 1, pubmed_central / cc_by_2_0 4, pubmed_central / cc_by_4_0 780, who / cc_by_nc_sa_3_0_igo 1
- **Current exclusions** — cdc / publisher_http_403 1, nhm / publisher_transport_error 2, pubmed_central / invalid_research_source_or_content 422, pubmed_central / incompatible_or_unresolved_jats_license 17, pubmed_central / ineligible_jats_publication_type 1, pubmed_central / outside_scholarly_scope 1, pubmed_central / pmc_cloud_full_text_unavailable 2, pubmed_central / unverified_publication_type 8

The verified local tree contains the following collection folders. Child object folders contain hash-prefix shards.

~~~text
data/datasets/europe_pmc/systematic_reviews
data/datasets/medlineplus/genetics/chromosomes
data/datasets/medlineplus/genetics/conditions
data/datasets/medlineplus/genetics/educational_content
data/datasets/medlineplus/genetics/genes
data/datasets/medlineplus/genetics/mitochondrial_dna
data/datasets/medlineplus/health_topics
data/datasets/medlineplus/medical_tests
data/datasets/ncvbdc/prevention
data/datasets/pubmed_central/guidelines
data/datasets/pubmed_central/meta_analyses
data/datasets/pubmed_central/review_articles
data/datasets/pubmed_central/systematic_reviews
data/datasets/who/public_health/cc_by_nc_sa_3_0_igo
data/registry/corpus.sqlite3
data/reports/acquisition
data/reports/coverage
data/reports/licensing
data/reports/validation
~~~

### Measured runs

| Run | Eligible added | Requests | Transferred bytes | Elapsed seconds | Python traced peak bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Genetics cached processing, first 100 | 100 | 0 | 0 | 2.786 | 59,182,926 |
| Genetics cached processing, next 900 | 900 | 0 | 0 | 18.010 | 59,182,628 |
| Genetics educational HTML | 99 | 99 | 2,716,053 | 60.382 | 18,535,479 |
| Medical Tests | 303 | 304 | 12,365,597 | 156.692 | 4,272,098 |
| First PMC cohort | 24 | 85 | 4,521,090 | 16.683 | 7,912,077 |
| nhm | 0 | 3 | 0 | 27.604 | 2,785,748 |
| nhm | 0 | 3 | 0 | 27.659 | 2,792,698 |
| ncvbdc | 1 | 1 | 1,372,141 | 3.349 | 7,030,591 |
| pubmed_central | 60 | 183 | 9,975,563 | 143.727 | 8,751,126 |
| europe_pmc | 6 | 11 | 1,280,872 | 73.584 | 5,980,898 |

The larger PMC batch had persisted 1,175 candidate decisions by the time its process stopped. Its final transfer, wall-time and memory report was unavailable. The resumed run preserved those completed records. Cached Genetics processing delivered about 50 records per second. The first PMC batch delivered about 1.44 eligible articles per second. Publisher delays and license exclusions affect acquisition rate. Python traced allocations exclude native and operating-system overhead.

### Technical verification

- 271 pytest tests passed on Python 3.13. The uv lock check, Ruff lint and format, and offline structured Gateway smoke passed.
- 26 Vitest tests passed. ESLint, TypeScript and the frontend production build passed.
- Core changes cover the existing knowledge CLI, registry and parsers, the new acquisition, corpus journal, curated and research modules, offline tests, and the documentation and reviewed-item manifest. Generated data and reports are ignored by Git.

Use the recorded data root and bounded resume commands for the continuing acquisition. [Ingestion commands](INGESTION.md)

## Continuation toward 50,000

The 5,050-record corpus and the 5,000 checkpoint are the accepted starting point for continued development. Existing artifacts, accepted versions, aliases and the source registry remain in place. The target and clinical approval remain open.

### Interruption and quarantine investigation

The prior PMC run left 1,175 resolved candidates, including the 30-candidate pilot. Its configured batch cap was 1,400 attempts. Several search cursors still had further pages. The journal contains no final run report or exit reason, so the exact interruption cause is unknown. The record is insufficient to attribute it to a time, transfer, or request limit. The continuation runner writes its state and measurements after every committed round.

All 422 vague legacy quarantines occurred before JATS download. The older loader's broad metadata exception handler wrapped specific license and version outcomes as generic failures. The official metadata recheck used 844 requests and 782,995 bytes in 74.964 seconds. It classified 413 as incompatible or unresolved license entries, seven as unsupported versions, and two as identity conflicts. It produced zero eligible full-text records. History retains all 422 original decisions.

The two identity conflicts were DOI conflicts. PMC7966209 and PMC11827405 each had a matching PMID and PMCID, but publisher Cloud metadata returned a different DOI from discovery metadata. Both remain quarantined. New failures use precise codes for metadata presence, JSON syntax, access version, XML path, checksum, JATS identity, parser limits and content policy.

### Official acquisition channels evaluated

| Channel | Measured sample and selection |
| --- | --- |
| PMC ESearch and ESummary | A license-filtered mental-health sample returned 1,552 candidate hits in 0.92 seconds. A five-record ESummary query completed in 0.60 seconds. Selected for primary discovery with persisted date partitions and metadata sufficient for deduplication before download. |
| PMC Cloud HTTPS | Selected for full text because live per-version JSON provides article status, exact XML object identity and checksum. Anonymous GET requests require no AWS account. |
| PMC daily inventory | The December 9 manifest returned in 0.319 seconds. It lists 11 files totaling 260,187,941 compressed bytes, with object keys, dates and ETags. It lacks evidence-type and specialty metadata and can lag active objects. |
| PMC OAI-PMH | A bounded identifiers request returned HTTP 200 with 10,991 bytes. The serial request rule and off-peak limit make it less suitable for this bulk clinical selection. |
| Europe PMC | A bounded REST discovery probe timed out; prior REST full-text acquisition returned six eligible articles. The documented bulk-format page was inaccessible to the local automated client. Retain the official REST supplemental path. |

The live ESearch discovery pass examined 11,259 candidate results across 62 pages and queued 7,630 new unique candidate identities in 218.758 seconds. Another 3,629 result rows overlapped existing identities or did not supply the metadata needed to create a candidate. Metadata-only identities count toward the corpus after the full article passes checks. The offline pagination regression verifies splitting an over-limit query and resuming across 12,000 distinct fixture identifiers. [PMC Cloud and ESearch](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [PMC OAI limits](https://pmc.ncbi.nlm.nih.gov/tools/oai/) · [Europe PMC bulk options](https://dev.europepmc.org/downloads/openaccess)

### Coverage and dates

Exact NLM subject groups now map the frozen Health Topics corpus without rewriting its snapshot. The first mapped publisher group supplies the primary reporting domain. Additional mapped groups and overlapping scholarly discovery cohorts appear as secondary tags. Broad labels such as blood, heart and circulation retain a broad domain; they do not certify a finer specialty. India-focused PMC discovery uses India terms in the article title. The India cohort and curated publications do not substitute for clinical evidence review.

The old coverage report grouped six articles under one displayed year because the SQL omitted the year from its grouping key. Two records actually carried a 2027 date in the version journal. PMC13824734 was published online on December 1, 2026, with a February 2027 print issue. PMC13817329 was published online on November 29, 2026, with a January 2027 collection date. Their original source artifacts remain intact. The report now groups by year. Newly normalized records retain separate online and issue dates where the publisher provides them. [PMC13824734](https://pmc.ncbi.nlm.nih.gov/articles/PMC13824734/) · [PMC13817329](https://pmc.ncbi.nlm.nih.gov/articles/PMC13817329/)

Review of additional Indian government material identified source-specific terms for CHEB and NCDC. CHEB timed out and NCDC name resolution failed from this workstation. Candidate permissions and third-party exclusions remain item-specific. CDC access restrictions, NHM transport failures and ICMR workflow permissions remain in force. [Source decisions](SOURCES.md) · [Local continuation and checkpoint commands](INGESTION.md#continue-toward-50000)

### Regression verification

- 281 pytest tests passed on Python 3.13. uv lock validation, Ruff, and the offline Gateway structured smoke passed.
- 26 Vitest tests passed. ESLint, TypeScript and the frontend production build passed.
- Fixtures cover date-partitioned discovery and queue resume beyond 10,000 candidates, explicit license enforcement, concurrent request bounds, deadline exhaustion, cancellation, duplicate prevention, quarantine rechecks, publication-year grouping and incremental artifact validation.

### Latest verified progress

Full validation verified **10,334 eligible documents**, including **5,284 net additions** since the accepted 5,050-record inventory. This is **20.67%** of the 50,000 target. All records remain pending clinical review.

The integrity check covered **21,868 expansion artifacts** in **92.809 seconds** and revalidated the original Health Topics snapshot.

| Source | Candidate identities | Unique eligible | Pending | Rejected | Quarantined | Failed | Duplicate | Raw bytes | Processed bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| medlineplus_health_topics | 2,033 | 1,016 | 0 | 1,016 | 1 | 0 | 0 | 4,805,656 | 3,741,532 |
| medlineplus_genetics | 2,939 | 2,939 | 0 | 0 | 0 | 0 | 0 | 11,560,960 | 8,679,298 |
| medlineplus_medical_tests | 303 | 303 | 0 | 0 | 0 | 0 | 0 | 12,365,597 | 3,934,242 |
| icmr_treatment_workflows | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| icmr_clinical_guidelines | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mohfw | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| who | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 34,489 |
| cdc | 1 | 0 | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| pubmed_central | 14,342 | 6,068 | 6,904 | 1,359 | 5 | 0 | 6 | 983,137,764 | 384,605,946 |
| ncvbdc | 1 | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 20,120 |
| nhm | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 |
| europe_pmc | 50 | 6 | 44 | 0 | 0 | 0 | 0 | 929,671 | 343,783 |

Acceptance and exclusion rates use resolved candidate identities as the denominator. Pending candidates and abstracts do not count as eligible full text.

- **cdc** accepted 0.00% of resolved candidates. Policy and integrity dispositions accounted for 100.00%.
- **europe_pmc** accepted 100.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.
- **medlineplus_genetics** accepted 100.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.
- **medlineplus_medical_tests** accepted 100.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.
- **ncvbdc** accepted 100.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.
- **nhm** accepted 0.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.
- **pubmed_central** accepted 81.58% of resolved candidates. Policy and integrity dispositions accounted for 18.34%.
- **who** accepted 100.00% of resolved candidates. Policy and integrity dispositions accounted for 0.00%.

Tracked expansion artifacts use 1,414,204,574 bytes and the journal uses 39,563,264 bytes. Research sources account for 984,067,435 raw bytes and 384,949,729 processed bytes. The original Health Topics archive and JSONL add 8,547,188 bytes.

**Medical domain counts** — blood heart and circulation 77, cardiology 80, dermatology 93, diagnostics and laboratory tests 623, emergency medicine 292, endocrinology 137, ent 320, gastroenterology 141, general medicine 72, genetics and rare diseases 3,203, geriatrics 334, haematology 316, immunology 314, indian healthcare 97, infectious diseases 336, internal medicine 49, kidney and urinary health 18, mental health 365, nephrology 78, neurology 151, nutrition 353, obstetrics and gynaecology 341, oncology 381, ophthalmology 158, orthopaedics 379, paediatrics 363, preventive medicine 303, public health 295, pulmonology 80, rehabilitation 91, rheumatology 291, unclassified 146, urology 57

**Health Topics primary domains** — blood heart and circulation 77, dermatology 33, diagnostics and laboratory tests 11, endocrinology 22, ent 12, gastroenterology 69, genetics and rare diseases 19, geriatrics 37, immunology 18, infectious diseases 97, kidney and urinary health 18, mental health 56, neurology 66, nutrition 33, obstetrics and gynaecology 48, oncology 66, ophthalmology 20, orthopaedics 72, paediatrics 72, pulmonology 24, unclassified 146

**Secondary topic tags** — blood heart and circulation 16, dermatology 30, diagnostics and laboratory tests 40, emergency medicine 10, endocrinology 30, ent 28, gastroenterology 10, genetics and rare diseases 45, geriatrics 29, haematology 43, immunology 59, indian healthcare 2, infectious diseases 31, internal medicine 16, kidney and urinary health 7, mental health 108, neurology 36, nutrition 109, obstetrics and gynaecology 54, oncology 8, ophthalmology 22, orthopaedics 31, paediatrics 33, preventive medicine 12, public health 21, pulmonology 61, rheumatology 30

**Publication types** — guidelines 130, meta analyses 1,334, patient education 4,258, public health guidance 2, review articles 661, systematic reviews 3,949

**Domains without a primary classification** — 

**India-focused evidence candidates** — 100 documents, including the preserved NCVBDC publication and matching scholarly cohorts. These counts reflect publication scope and discovery terms.

**Publication year** — 2003 1, 2006 1, 2007 3, 2008 1, 2009 1, 2010 6, 2011 6, 2012 11, 2013 8, 2014 6, 2015 4, 2016 10, 2017 21, 2018 18, 2019 42, 2020 1,157, 2021 244, 2022 403, 2023 956, 2024 795, 2025 1,469, 2026 3,713, 2027 2, unknown 1,456

**Research exclusions** — pubmed_central / existing_or_conflicting_publication_identifier 6, pubmed_central / pmc_cloud_identity_mismatch 5, pubmed_central / incompatible_or_unresolved_cloud_license 413, pubmed_central / incompatible_or_unresolved_jats_license 449, pubmed_central / ineligible_jats_publication_type 71, pubmed_central / jats_full_text_missing 93, pubmed_central / missing_jats_item_license 2, pubmed_central / outside_scholarly_scope 263, pubmed_central / pmc_cloud_full_text_unavailable 2, pubmed_central / pmc_cloud_item_not_version_of_record 34, pubmed_central / publisher_object_too_large 1, pubmed_central / retraction_withdrawal_or_expression_of_concern 22, pubmed_central / unsupported_jats_article_or_language 1, pubmed_central / unverified_publication_type 8

### Throughput and resource estimate

| Run | Eligible added | Requests | Transferred bytes | Seconds | Eligible per second | Stop state |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Bounded continuation from 5,150 | 4,108 | 13,876 | 732,348,661 | 1441.469 | 2.850 | budget_exhausted |
| Bounded continuation from 9,258 | 1,076 | 3,810 | 198,779,613 | 541.157 | 1.988 | budget_exhausted |

Continuation-run prefetch and queue replenishment examined 8,559 additional metadata results and queued 5,020 new identities. These figures are separate from the initial 62-page live discovery pass.

The journal currently tracks 14,392 scholarly candidate identities, with 6,948 pending. Further discovery is needed to build a candidate pool large enough for the remaining 39,666 eligible records. The earlier 100-document startup run took 305 requests over 62.297 seconds. The two longer sessions continued through a verified 10,000 checkpoint and added 236 documents beyond that checkpoint before the second time budget expired.

At 2.850 eligible articles per second, the largest measured run projects about 3.9 more acquisition hours for the remaining 39,666 documents. The observed raw and processed byte rate projects about 8.3 GiB of additional article artifacts. Journal, filesystem allocation, other artifacts and full checkpoint verification add overhead. Publisher availability and license eligibility can change both estimates.

### Remaining checkpoints

| Checkpoint | State |
| ---: | --- |
| 10,000 | Verified at 10,098 eligible records |
| 25,000 | Pending |
| 50,000 | Pending |

Use the same journal and data root for the next run. The remaining Indian publisher rights reviews, Europe PMC bulk availability, and the two conflicting DOI identities remain open. No corpus data has been connected to runtime retrieval. [Continuation command](INGESTION.md#continue-toward-50000)
