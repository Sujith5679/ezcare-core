# V0.2.2-A4 corpus quality results

A4 uses the accepted local A3 snapshot of 31,998 publications, 20 separately indexed chapters, 11,645 Orphadata terms and 529 classification relationships. Source files and normalized records retain their acquisition versions. Quality findings and derived changes are local and pending clinical review.

## Complete run

| Measurement | Observed result |
| --- | ---: |
| Documents audited and processed through the cleaning rules | 32,018 |
| Derived corrections | 4,351 |
| Unchanged documents | 27,667 |
| Documents with text deltas | 4,350 |
| Sections with boundary or trailing whitespace edits | 5,911 |
| Documents with metadata deltas | 2 |
| Projected UTF-8 text size reduction | 50,139 bytes |
| Documents with one or more held sections | 25,723 |
| Held sections | 87,503 |
| Processing time, bounded startup plus resume | 1,044.388 seconds |
| End-to-end record processing throughput, excluding later report and replay work | 30.66 records/s |

The complete run read retained original objects or their rights receipts and validated each normalized artifact against its pinned hash. The canonical corpus, acquisition journal and original Health Topics snapshot total 6,305,651,573 bytes. The separate A4 directory, including its assessment database and generated reports, uses 286,506,505 bytes. Its 3,110,947-byte delta manifest describes changes and canonical references without copying the original text. These measures are logical file sizes and exclude filesystem allocation overhead.

All 679 A3 heading candidates were classified. In 611 MedlinePlus XML and two JATS records, no eligible source section-heading markup was identified. Another 65 retained HTML cases had no aligned publisher headings, and one receipt-only case lacked original markup for comparison. The audit made no automatic heading repairs. The three encoding defects are U+FFFD replacement characters in the retained JATS originals and remain held for source-aligned repair. The independently reproduced 15 boilerplate flags were repeated-line signals. No known navigation line matched the removal rule. There were 560 exact section repetitions across 411 records, retained for review. Thirty prior acquisition quarantines remain excluded and have separate dispositions.

The 242 missing-date records remain labeled, including 201 JATS publications and both book parents and their 20 chapters. Two JATS records carried 2027 issue dates and earlier explicit publisher online dates. `pubmed_central:pmc13817329` now has a derived publication date of 2026-11-29 and `pubmed_central:pmc13824734` has 2026-12-01. Both retain their original issue metadata. The 1,871 age flags include 949 patient-education records, 266 meta-analyses, 376 systematic reviews, 263 reviews and 17 guideline records. There were 404 existing correction signals. No live status checks were executed.

## Visual fidelity and eligibility

All 26,925 A3 visual flags were assigned a primary visual classification. Some unflagged A3 records also acquired an A4 visual or table finding. An explicit reference to a figure or analogous material identifies a section that needs review before use. The signal cannot establish whether the missing visual is essential to the clinical claim.

| A4 classification of the A3-flagged records | Records |
| --- | ---: |
| Visual-dependent sections requiring review | 25,680 |
| Extractable structured tables | 596 |
| Table formatting reconstruction required | 490 |
| Figure captions available without figures | 20 |
| Supplementary visuals | 55 |
| PDF sections with visual or reading-order signals | 2 |
| Uncertain or incomplete | 82 |

| Primary offline eligibility | Documents |
| --- | ---: |
| Suitable for offline synthetic evaluation | 1,268 |
| Suitable with restricted sections | 24,327 |
| Requires source currency review | 1,221 |
| Requires visual fidelity review | 661 |
| Requires structural review | 3 |
| License restricted | 4,285 |
| Privacy review required | 253 |

The 253 privacy holds include overlapping indicators. There were 215 context/contact candidates, four documents matching explicit identifier labels and 37 with potential identifiable case context. They are withheld from preview and export. This is a review queue. Heuristic screening does not establish anonymization. The audit surfaced no prompt-injection or suspicious-markup holds in this corpus. Offline fixture tests exercise both classes.

The terminology index recorded 20,536 per-document alias entries and 14,134 explicit identifier entries. These counts include repetitions across documents. Preserved Orphadata releases hold 11,645 ORPHA-coded nomenclature entries and 529 source-provided classification relationships. No medical relationship was inferred.

## Duplicate review

The original 66 repeated-title candidates were revisited. The complete indexed search tested 720 pairs and reported 181 unique candidates, including 41 cross-source pairs. The 71 title-evidence pairs and 113 shingle-evidence pairs overlap. The primary candidate labels were 111 near-duplicate text candidates, 47 same-title pairs with different recorded dates, 22 unresolved title relationships and one possible correction relationship. These observations do not establish publication or medical equivalence. No automatic merges occurred. [Pair report](../../data/corpus/duplicate_reports/candidates.json) · [A3 title review](../../data/corpus/duplicate_reports/a3_title_review.json)

## Source-fidelity sample

The reproducible structural sample selects the lowest stable ID digest from each source, native format and evidence-type group. A separate spot review inspected 18 strata as the audit progressed, covering controlled data from MedlinePlus, PMC/Europe PMC, NIH institutes, Bookshelf and Indian guidance. It compared pinned originals or receipts, headings, page structure, native table layouts and before/after tokens where text changed. This is inspection of sampled material, separate from the automated per-record pass and from clinical review.

| Selected record | Observed source and normalized relationship |
| --- | --- |
| `europe_pmc:pmc13707156` | All 35 detected publisher heading labels matched normalized labels. Six source tables had structured grids. Two normalized sections carried visual holds. The layout edit preserved tokens. |
| `ncbi_bookshelf:nbk610445:ch12` | All 13 detected source headings matched. The chapter has a retained BITS parent relationship and one structured table. Six sections carried visual holds. |
| `pubmed_central:pmc10954607` | Forty of 47 unique detected source headings appeared in the normalized labels. Eight tables included structured and complex layouts. Source online and issue dates were both available. |
| `pubmed_central:pmc13574646` | Twenty-one of 29 detected source headings matched normalized labels. One table required formatting review. Six sections carried visual holds. |
| `pubmed_central:pmc13353531` | Twenty-four of 27 detected source headings matched. Four source tables had mixed layout complexity. Online publication preceded the recorded issue month. |
| `pubmed_central:pmc13017700` | Twenty-two of 28 detected source headings matched. Three source tables and two visually dependent sections warranted targeted review. The layout edit preserved tokens. |
| `nhm:maternal-health-cho-guidance-2022` | The retained PDF had 19 normalized sections and two reading-order signals. The source parser emitted a nonfatal cross-reference warning. |
| MedlinePlus and text-only receipts | The sample covered a Health Topics XML topic, a Genetics XML record, two retained NLM HTML records, six text-only publisher receipts and one book parent receipt. The XML topic preserved its source date. The receipts verified allowed scope and identity. Native layout fidelity remains unverified for those receipt-only records. |

All 18 spot-reviewed records preserved tokens across the derived layout operation. Unmatched source headings and the PDF signals need review for omitted material and layout. Highlighted sample observations identify gaps in normalized representation, without establishing medical interpretation or systematic completeness. [Cleaning rules](CLEANING_PIPELINE.md) · [Eligibility gates](RETRIEVAL_ELIGIBILITY.md)

## Reproduction and acceptance

The derived validation passed for all 32,018 records and replayed all 4,350 text corrections. The acquisition journal still records 86,896 immutable expansion artifacts and 27,704 PMC publications. Automated sampling covered 20 strata. The real CLI checks included a native 17-row, 11-column JATS table with headers, caption and footnotes, and verified that an A4 privacy hold blocks both legacy preview and export. The backend passed **314 pytest cases** and the frontend passed **26 Vitest cases**. Ruff lint and formatting, the offline uv lock check, ESLint, strict TypeScript and the frontend build passed.

Use the [tested PowerShell workflow](INGESTION.md#v022-a4-quality-and-cleaning) for the per-source and whole-corpus paths, progress recovery, structured findings, exact code lookup and validation. The [generated local output directory](../../data/corpus/) contains the current findings and manifests. A4 stops for owner review before V0.2.2-B. F06, authentication hardening and release acceptance remain open.

