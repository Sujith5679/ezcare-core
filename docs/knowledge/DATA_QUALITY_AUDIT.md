# V0.2.2-A3 preliminary data quality audit

The audit scans the current normalized publications and book chapters locally. Stable document identifiers, record paths, license evidence and source dates are indexed in `data/reports/inventory/documents.csv`. Aggregate flags and held acquisition reasons are written to `data/reports/quality/latest.json`. The report preserves the original corpus and produces no medical summaries. It does not run publisher or model requests.

## Measured findings on 2026-12-10

The scan covered 32,018 normalized records. These were 1,016 original schema-1 Health Topics records, 30,980 schema-2 publications other than book parents, two book parents and 20 child chapters. The CSV occupies 19,201,017 bytes. The 11,645 nomenclature entries and 529 classification relationships received separate structured-format and integrity checks.

| Observation | Records |
| --- | ---: |
| Empty text or fewer than 80 extracted characters | 0 |
| Missing headings | 679 |
| Missing both publication and revision date | 242 |
| Missing title, publisher, source URL or license | 0 |
| Last recorded publication or revision year older than a decade | 1,871 |
| Replacement characters or disallowed control characters | 3 |
| Visual or table fidelity flag | 26,925 |
| Suspected repeated boilerplate | 15 |
| Duplicate stable IDs or repeated exact normalized content hashes | 0 |
| Repeated normalized-title candidates | 66 |
| Explicit patient identifier markers | 0 |
| Retraction or withdrawal markers in current normalized records | 0 |

Thirty candidates are held in the main journal. Nine NIDDK responses failed the exact hash check and two NHLBI items failed the curated extraction or integrity check. The 19 earlier PMC quarantines consist of three schema failures and 16 cloud identity mismatches. Two NIAMS items failed exact-hash checks in a separate isolated run. Two publications carry a publisher year of 2027 and need release-date reconciliation. The 26,925 visual flags indicate that a table, figure or other visual element warrants fidelity review. The zero explicit privacy and retraction markers describe the scope of the heuristic and the current journal.

## How the checks work

| Area | Preliminary method and boundary |
| --- | --- |
| Empty and incomplete extraction | Count records with no substantive extracted lines and those with fewer than 80 extracted characters. Parent book rows are tables of contents. Original-versus-normalized completeness needs separate judgement. |
| Duplicates | Count duplicate stable IDs, repeated exact normalized content hashes and normalized titles that repeat. Title matches are near-duplicate candidates. The audit does not establish semantic equivalence or duplicate editions. |
| Boilerplate and structure | Count obvious navigation strings, excessive repeated lines, missing headings and schema/record shape totals. Some repetition is intentional in guidelines, lists, tables and book references. |
| Metadata and age | Report missing core source metadata, missing publication or revision dates and documents whose last recorded year is older than a decade. Age is a triage signal. Verify currency with the publisher. |
| Encoding and visual fidelity | Count replacement characters and disallowed control characters. Flag records marked for complex visual, table or non-text review. |
| Privacy | Check explicit patient identifier markers in titles, headings and body text. New acquisitions with matching supported probes are held. Older matching sections and related metadata are withheld from CLI preview and export. The heuristic reports aggregate counts and cannot detect every indirect identifier. |
| Corrections and failures | Count observed retraction/withdrawal flags and summarize failed, withdrawn and quarantined acquisition decisions separately from active records. Historical corrections require reconciliation with current publisher notices. |

## V0.2.2-A4 review scope

The A4 audit builds on the A3 counts above with per-record source checks, explicit eligibility and section holds, measured duplicate candidates, and stratified fidelity sampling. [A4 results](CORPUS_QUALITY_RESULTS.md) · [A4 data and rules](CLEANING_PIPELINE.md)

Use publisher-aware comparisons between original and normalized artifacts. In PDF, review reading order, page headers, extracted characters, figure references and table structure. In BITS and JATS, preserve section nesting, references, labels, footnotes and safety callouts. Confirm currency, potential duplicate editions, status corrections and exposures to identifying details through isolated local review.

Preserve clinical negations, units, scientific symbols, laboratory values, dosage ranges, contraindications, and warnings. Keep originals immutable and record approved corrections as new versions. Screens and heuristics establish candidates for manual work. Clinical approval, complete privacy review and retrieval evaluation remain separate gates.

