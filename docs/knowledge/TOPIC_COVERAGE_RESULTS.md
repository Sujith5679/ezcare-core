# E1 topic coverage results

## Approved batch delta — 2026-12-12

Three new restricted SA candidates link to existing topics `topic-001` (common cold), `topic-002` (influenza) and `topic-021` (gastroenteritis). These topics already had source-linked candidates, so total topics with a verified source association remain **93/100**. Normalized patient-education records remain **4,280**, eligible patient topics **0/100**, and independently reviewed evidence aspects **zero**. No automatic medical aspect extraction was run past the three item-rights holds. Warning, precaution, population and India-applicability evidence therefore remains unassessed, rather than absent or verified. Hindi and Tamil verified aspects remain zero.

The new `data/corpus/e1-government-batch/coverage.json` records all 100 topics × three language requirements with separate new-candidate and unassessed-aspect fields. Synthetic adapter tests verify that future potential heading/phrase mappings carry exact section IDs, section character bounds and original source HTML character ranges when alignment is unambiguous. Such matches have `independently_reviewed: false`; missing alignment stays explicit. No clinical coverage is inferred. No actual aspect is marked not applicable without review. [Batch results](PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

The metadata audit matched **93 of 100 topics** to exact retained English patient-education source URLs. This establishes a candidate source identity for review. All linked records remain restricted under the current automatic reuse policy, so no topic currently has eligible patient-education evidence in this matrix.

| Measure | Before E1 | After E1 |
| --- | ---: | ---: |
| Existing patient-education records | 4,280 | 4,280 |
| Eligible patient-education records | 0 | 0 |
| Catalogue topics | 100 | 100 |
| Topics with exact verified English candidate links | 93 | 93 |
| Topics with eligible patient-education sources | 0 | 0 |
| Independently verified warning or precaution aspects | 0 | 0 |
| Verified India-specific patient-education aspects | 0 | 0 |
| Verified Hindi or Tamil aspects | 0 | 0 |
| Topics ready for E2 without further review | 0 | 0 |

Zero verified aspects means that no eligible source-aligned aspect annotation has been completed in E1. It does not establish that the source text lacks a warning, explanation or qualification. E1 leaves all nine aspects per topic and language missing or unassessed. The 93 linked topics are candidates for source review after rights decisions. Seven topics need further exact source matching.

The before and after columns apply the same newly defined catalogue to the retained snapshot. The 93 associations reference 91 distinct retained publications because two topic pairs share a source identity. Unmatched exact targets were dizziness, COVID-19, typhoid fever, sunburn, hand hygiene, cancer screening and liver function tests. This reflects the selected exact-URL targets and does not establish absence across the wider corpus.

The 4,280-record audit found 4,279 primary license restrictions and one primary privacy hold. All records have a restricted license classification. Currency flags affect 949 records, 14 have unknown dates, and 3,317 have date metadata whose freshness remains unverified. The earlier E audit recorded 59 visual-fidelity reviews. Source diversity comprises eight registry sources across NLM and five NIH institute publishers. Exact URL links, document versions, audience, rights and quality findings are in the generated record-level matrix.

The public patient-education foundations still need rights clearance, warning and precaution annotation, independent relevance review, India-specific source review and professionally reviewed multilingual material. Ordinary biomedical research remains in Tier 3. Its volume does not fill these education needs.

Run `acquisition patient-centric-audit` to regenerate the report at `data/corpus/patient-centric-e1/coverage.json`. It includes 4,280 record-level rights entries, the 100 topic rows, separate language cells, publisher-provenanced synonyms and the A4 manifest digest.
