# E3 knowledge selection policy

Selection is source-linked preparation for owner-operated offline research. Automated association coverage, agent-authored proposals, owner technical decisions and qualified clinical review are four separate records. No automated signal or index score changes a review decision.

## Investigation and review

All 808 associations are checked against current source/context authority. The 124 warning/precaution associations covering 106 spans remain first in the review queue. Automated flags describe medication/adverse-effect language, study/service settings, population restrictions, negation, uncertainty and foreign-guidance wording; they do not establish aspect support or medical correctness.

The 20 E2 source-inspection proposals are retained. Twelve additional safety proposals are pinned to exact source version, section/offset/span hash and evidence revision. Their bounded excerpt/title inspection is explicitly narrower than independent full clinical review. Five propose rejection and seven require context. Combined, 15 propose rejection and 17 require context. **All 808 actual decisions remain pending.** The additional metadata-only proposal suite is `data/evaluation/selection/e3-proposed-judgments.json`; the full automated investigation stays under ignored `data/corpus/selection-e3/`.

Additional findings include anaemia listed as a medication adverse effect in a cystinuria section, asthma medications compared in an oesophagitis guideline, common cold mentioned in otitis-media complications, a millet-processing caution mapped to constipation, and dengue surveillance infrastructure limitations mapped to patient precautions. Context-required examples preserve paediatric/UK diabetes scope and a cross-referenced diagnostic table, spinal-cord-injury respiratory physiotherapy, oncology febrile-neutropenia and specialty procedure warnings. These are review proposals about source relevance, not generated clinical guidance.

Owner technical accept/reject/uncertain/context-required decisions continue through E2's revision-bound review workflow. Rejection excludes a mapping; a source span can still have separately reviewed mappings for other topics/aspects. Clinical approval is unavailable. No proposal is applied merely because it appears in a suite or ranks highly.

## Logical collections

| Collection | E3 source classification and current availability |
| --- | --- |
| Patient education | No eligible documents; never backfilled with professional research. |
| Clinical guidelines | 60 recovered source documents. |
| Medical references | Five textbook records; preserve book/chapter scope and source provenance. |
| Biomedical research | 59 review articles; no clinical suitability implied. |
| Verified Indian clinical knowledge (`indian_healthcare`) | Unavailable. Affiliation, a study location, title wording or a foreign guideline mentioning India is insufficient. |
| Medical terminology | Logical collection reserved for verified source-linked terminology; zero E2 verified synonyms and no new terminology import. Existing separate Orphadata/B2 stores are unchanged. |
| Medication knowledge | Reserved for a subsequent milestone. Drug-specific text in research does not activate this collection. |

English schema/filter support reflects the current English corpus. Hindi/Tamil remain unavailable; no translations are generated. Original professional-reference composition labels remain metadata and cannot override these logical collection rules.

## Proposed selection

The 124-document manifest is the maximum initial cohort. Pending mappings are considered only for offline candidate research. Agent-proposed rejection does not automatically remove a mapping; exact exclusions require owner adjudication. C is the recommended initial layout for its lower embedding cost and explicit context links, with protected-unit omissions retained. Technical-only retrieval needs current explicit acceptance; future clinical mode fails closed regardless of technical acceptance.

The five India acquisition proposals and consolidated NLM draft remain unchanged and unsent. All NLM, NIH, NHS, WHO, Indian and item-specific holds remain effective. No new publisher request, permission grant or correspondence is authorized by E3.

## E4 evaluation preparation

The frozen question wording covers all 20 focus views and eight scenario types in each partition: ordinary information, warnings, precautions, negation/uncertainty, population, ambiguity, distractors and foreign guidance. All 320 question judgments are null. Existing proposals are never used as ground truth.

Seventy-two source documents are development-only and 52 are frozen. Exact source/URL/identifiers, identical content/selected-context hashes, similar titles and Bookshelf families are grouped before partitioning. Every source inspected for an E2/E3 proposal is development-only. Each question carries explicit allowed source IDs and versions; an unavailable partition/topic cell stays unavailable. There are eight such question cells. Publication-family grouping is conservative metadata screening, not exhaustive independent verification; **E4 scoring/tuning must remain blocked until independent DOI/PMID/series, close-publication and leakage adjudication.** Never compensate for missing frozen sources using development sources. [Architecture](SELECTIVE_INDEXING_ARCHITECTURE.md) · [Results](SELECTIVE_INDEXING_RESULTS.md)
