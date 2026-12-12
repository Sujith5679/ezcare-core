# V0.2.2-A3 source diversification

A3 started with 31,970 unique eligible publications and retained all 27,704 PMC articles. It added 28 publications from licensed textbook, education and guidance cohorts. The result is **31,998 unique eligible publications** and **32,018 normalized document records**, including 20 chapter records linked to two textbooks. The 50,000-publication target is about 64% complete. All text records remain pending clinical review. The general research queues and previously collected versions remain in the same journal.

## Publications by publisher or acquisition cohort

| Publisher or acquisition cohort | Before | After | New A3 publications |
| --- | ---: | ---: | ---: |
| PMC member journals, via NLM | 27,704 | 27,704 | 0 |
| Europe PMC member journals | 6 | 6 | 0 |
| NLM MedlinePlus Health Topics | 1,016 | 1,016 | 0 |
| NLM MedlinePlus Genetics | 2,939 | 2,939 | 0 |
| NLM MedlinePlus Medical Tests | 303 | 303 | 0 |
| Ministry of Health and Family Welfare, via NCVBDC | 1 | 1 | 0 |
| Ministry of Health and Family Welfare, via NHM | 0 | 2 | 2 |
| WHO and WHO/UNICEF | 1 | 3 | 2 |
| Chippewa Valley Technical College / Open RN, via NCBI Bookshelf | 0 | 2 | 2 |
| NIDDK | 0 | 11 | 11 |
| NCI | 0 | 3 | 3 |
| NHLBI | 0 | 2 | 2 |
| NIMH | 0 | 4 | 4 |
| NEI | 0 | 2 | 2 |
| **Total** | **31,970** | **31,998** | **28** |

PMC alone represents 86.58% of the final count, down from 86.66% before A3. Its absolute count is unchanged. The inventory preserves the publisher on every row for individual journal or publisher grouping.

## Acquired content and coverage

| A3 addition | Number and scope |
| --- | --- |
| Textbooks | Two Open RN titles for nursing learners and educators. `Nursing Management and Professional Concepts`, second edition, has 13 retained child chapters. `Nursing Advanced Skills`, first edition, has seven. Coverage includes professional practice, assessments and diagnostic skills. Canonical raw BITS XML retains structured material for later fidelity review. |
| Patient education | 22 first-party articles. NIDDK contributes diabetes, endocrine, kidney diagnostic testing, GI and nutrition material. NCI contributes cancer reference content, NHLBI contributes heart/lung/blood education, NIMH contributes mental-health education and NEI contributes glaucoma and cataracts. |
| Clinical practice guidelines | Three publications. Two Indian maternal and obstetric care documents from NHM and the scoped WHO infant complementary-feeding executive summary. |
| Public-health guidance | One scoped WHO/UNICEF hand-hygiene executive summary. |
| New scholarly research publications | Zero. The existing PMC and Europe PMC scholarly corpus remains available for offline inspection. |
| Structured rare-disease terminology | 11,645 ORPHA-coded nomenclature records from one official JSON release and 529 rare renal classification parent–child relationships from one official XML release. These are separately counted artifacts. |

The two new NHM publications cover maternal health guidance for community health officers and obstetric high-dependency/intensive-care facility guidance. India-specific official publisher coverage totals three publications including the existing NCVBDC school dengue-prevention reference. The separate coverage report tracks India-related research using topic tags.

These additions broaden preventive care, maternal health, cancers, endocrine and digestive diseases, mental health, and nursing practice. Coverage gaps include a standalone anatomy and physiology textbook, pharmacology and microbiology textbooks, full medical reference and evidence-report collections, India-specific infectious disease and vaccination material, and standalone rare-disease narratives. The Orphadata classification preserves meaningful structure for the renal subset acquired. [Per-source access and rights](SOURCES.md) · [Catalogue and coverage commands](INGESTION.md#v022-a3-diversification-commands)

The corpus has 4,280 items classed as patient education, including consumer-facing condition, genetic and test information. It has 10,580 systematic reviews, 6,885 meta-analyses, 10,024 review articles and 221 research items classified as guidelines. The three standalone practice guidelines and three public-health guidance publications are separate categories. India coverage includes 527 primary and 45 secondary research tags, plus the three official Indian publisher publications. Selected primary domain counts include 1,497 diagnostics and laboratory tests, 1,257 gastroenterology, 1,220 mental health, 1,205 nutrition, 1,191 endocrinology, 1,183 ophthalmology, 885 obstetrics and gynaecology, 728 oncology and 573 preventive medicine records. These counts reflect the assigned primary acquisition domains. Secondary tags are reported separately.

Publication year reporting tracks publisher-provided values. The largest year cohorts are 2026 (11,015), 2025 (5,865), 2024 (3,128) and 2023 (2,823). The report has no publication year for 1,648 publications. Two recorded publication years are 2027 and need date reconciliation. Revision dates may still be available when the publication year is absent. [Quality audit](DATA_QUALITY_AUDIT.md)

## Acquisition and rights gates

Seven sources were newly enabled and exercised against the publisher. NCBI Bookshelf uses bounded, exact BITS archives. NIDDK, NCI, NHLBI, NIMH and NEI use manifest-pinned HTML with first-party extraction. Orphadata uses exact JSON/XML releases with embedded licensing and attribution. WHO and NHM expanded through the existing curated adapter. The BITS adapter supports item-reviewed AHRQ reports when explicitly enabled.

| Class | Scope and handling |
| --- | --- |
| Global CC BY and CC0 | Two A3 books are CC BY 4.0. Their eligible text can be exported with attribution. Structured Orphadata is CC BY 4.0 with attribution and a publisher AI-use disclosure requirement for qualifying future use. Its structured rows have no document export path. Legacy eligible research retains its exact license classification. |
| US agency first-party text | Five independent NIH institute policies govern scoped text. Exact bytes are checked before normalization. General document export is disabled for these classifications. |
| CC BY-NC-SA 3.0 IGO | WHO summaries and the existing charter use a separate directory. Text scopes exclude publisher media and third-party works, retain provenance receipts and remain outside document export. |
| Indian free-distribution and exact-item terms | NHM items require source acknowledgement and respect their exact imprint. NCVBDC retains its reviewed policy and scoped representation. |

The publication-level license report counts 26,479 CC BY 4.0, 790 CC BY 3.0, 410 CC BY 2.0 and 33 CC0 publications. NLM's site-specific terms apply to 3,955 Health Topics/Genetics records and 303 Medical Tests records. The other counts are the institute-specific selections in the table above, three WHO/WHO–UNICEF items and three official India items. The 20 CC BY 4.0 chapters and the two Orphadata release artifacts are outside these publication-level counts.

## Verification and operating results

The full integrity scan verified 86,892 expansion artifacts in 1,197.343 seconds, along with the original Health Topics archive and normalized snapshot. A subsequent incremental validation verified all four artifacts from the two NEI acquisitions in 1.029 seconds. The two passes verified 86,896 expansion artifacts in total. The report checks journal relationships and exact hashes for immutable versions. The offline regression suite passed 291 pytest and 26 Vitest tests. Ruff lint and format, the offline uv lock check, ESLint, strict TypeScript and the frontend production build passed on Python 3.13.17 and Node.js 26.14.0. Source and item checks used fixture-based tests by default and explicit bounded live publisher batches for acquisition.

| Stored component | Measured bytes |
| --- | ---: |
| Journaled expansion artifacts | 6,136,225,793 |
| SQLite acquisition journal | 160,878,592 |
| Validated original Health Topics ZIP and JSONL | 8,547,188 |
| **Total** | **6,305,651,573** |

These file sizes exclude generated reports and filesystem allocation overhead.

The local CLI checks passed for publisher and title search, medical-domain filtering, bounded book preview, attributed Markdown export and denial of restricted WHO export. The CSV indexes 32,018 current document records. [CSV inventory](../../data/reports/inventory/documents.csv) · [Preliminary quality audit](DATA_QUALITY_AUDIT.md)

### Unavailable, held and deferred sources

| Source or collection | Observed gate or blocker |
| --- | --- |
| AHRQ | Two exact Bookshelf candidates, NBK615295 and NBK154598, lacked a compatible global permission in reviewed metadata. The direct Effective Health Care request returned HTTP 202 without the expected content. AHRQ distinguishes US public domain and international permissions. [Copyright guidance](https://www.ahrq.gov/faqs/index.html?page=3) |
| OpenStax | The live first-edition anatomy and physiology preface and index provide conflicting rights signals. The 2e edition displays CC BY-NC-SA and an AI permission condition. Require a consistently licensed official acquisition artifact per edition before activation. Microbiology, biology, nursing and pharmacology editions require their own review. [First-edition preface](https://openstax.org/books/anatomy-and-physiology/pages/preface) · [First-edition index](https://openstax.org/books/anatomy-and-physiology/pages/index) · [2e rights notice](https://openstax.org/books/anatomy-and-physiology-2e/pages/references) |
| Other anatomy/physiology OER | The reviewed Douglas College and Oregon State Pressbooks publisher routes returned HTTP 403 locally. Oregon State's exact 2e lists CC BY-SA 4.0 except where otherwise noted. [Douglas College edition](https://pressbooks.bccampus.ca/apdouglas2017/) · [Oregon State 2e](https://open.oregonstate.education/anatomy2e/) |
| Additional LitArch collections | The Open RN Nursing Health Promotion archive exceeds the 64 MiB container cap. Additional guideline, reference and evidence-report titles await item-level review. [Bookshelf OA documentation](https://www.ncbi.nlm.nih.gov/books/NBK554842/) |
| Remaining NIH specialties | NIA text candidates returned HTTP 405 and NINDS returned HTTP 403. No independent NIAID patient-education scope was activated. NIAMS first-party text was rights-eligible, but both exact candidates changed bytes across consecutive requests and were held. Nine NIDDK responses changed from their reviewed hashes and two NHLBI responses failed extraction or integrity. [NIA reuse policy](https://www.nia.nih.gov/about/policies) · [NINDS copyright](https://www.ninds.nih.gov/publications/publications-help) · [NIAMS disclaimer](https://www.niams.nih.gov/disclaimer) |
| CDC | The selected CDC Stacks asset remains rejected after HTTP 403. Reassess new exact official assets independently. [Item rights](https://stacks.cdc.gov/view/cdc/168656) |
| India | ICMR workflows still require prior permission. The attempted NCDC India and CHEB paths did not yield locally verified eligible items. The existing NCVBDC reference and two NHM guidelines are the verified India cohort. [ICMR imprint](https://stw.icmr.org.in/Pdfs/Vol4.pdf#page=4) · [CHEB policy](https://www.cheb.mohfw.gov.in/copyright-policy) |
| Orphadata narratives and additional relationships | Only the pinned nomenclature and rare renal relationship releases were acquired. A separate exact release review is required for narratives, further classifications or external vocabulary mappings. [Orphadata legal notice](https://www.orphadata.com/legal-notice/) |

The source registry and original data structures stay local. Core hardening, F06 and release acceptance remain open. Stop at A3 owner review. Comprehensive medical data cleaning and quality control belongs to V0.2.2-A4.

