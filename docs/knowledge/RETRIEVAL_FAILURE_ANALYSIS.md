# B1.1 frozen holdout retrieval failure analysis

This audit traces the original frozen 200-document run `901a644351b9d838c45af397`. Its 51 queries and 160 known spans retain their original scores and labels. The independently reviewable local receipt is `data/evaluation/retrieval/extended_benchmark/review/b11-completion-queue.json`. It has the original prompt, source identifier, version, section, character offsets, span hash, eligibility-checked excerpt, a label rationale and ranks across BM25, BGE-small dense, fusion and MiniLM. It also carries the top unjudged candidates, labeled distractors and the new source-first suite. A missing rank means the saved top 50 lacks an exact child or parent match. Unjudged hits remain unjudged. No reviewer has independently accepted or amended the relevance or language judgments. [Frozen metrics](HYBRID_BENCHMARK_RESULTS.md#frozen-200-document-holdout)

## Observed failure counts

All 160 labels had an eligible child. Counts below use the original fused ranking and count judged spans. Multilingual language variants repeat the same evidence spans. A parent-only match means the section-local parent in the first ten contains the span while none of the first ten children does.

| Category | Known spans | Child top 10 | Child top 50 | Parent-only top 10 |
| --- | ---: | ---: | ---: | ---: |
| Warning | 5 | 1 | 1 | 0 |
| Contraindication | 3 | 0 | 1 | 0 |
| Negation | 5 | 0 | 0 | 0 |
| Population | 9 | 1 | 3 | 0 |
| Terminology and abbreviation | 34 | 0 | 2 | 2 |
| Patient language | 16 | 1 | 4 | 1 |
| Multilingual equivalence | 48 | 0 | 3 | 1 |
| Conflicting evidence | 3 | 0 | 3 | 0 |
| Multiple evidence requirements | 24 | 1 | 8 | 0 |

## Source-level findings for adjudication

| Finding | Example and interpretation |
| --- | --- |
| Direct warning missed | `PMC13154893`, §21, 4735–4950 restricts how far findings about obesity-related heart failure generalize. It was outside the first 50. A same-topic pediatric asthma and obesity observation from `PMC7658650`, §1, 0–167 ranked ninth under fusion and does not address that qualification. |
| Direct contraindication ranked below ten | `PMC13395392`, §3, 6038–6316 explicitly names the biochemical context for a restriction on vitamin D analogs. The judged child ranked 16th and a same-section child ranked second. An alternative vitamin D terminology discussion from `PMC13607149`, §1, 4335–4698 ranked first. It does not establish the requested restriction. |
| Contraindication label needs scope review | `PMC7578188`, §28, 1190–1384 advises assessing patients for possible contraindications to a particular type of manipulation. The span does not itself name one of the actual contraindications. The query asks for one explicitly, so the ranking miss and label defect should be adjudicated separately. |
| Negation attached to another outcome | `PMC9171102`, §19, 996–1223 reports a null difference in eye outcomes. The later adjacent statement describes increased intraocular pressure risk. The combined span is not sound evidence of a null effect on systemic hypertension. `PMC13337666`, §13, 1770–2124 describes a null association for a specific quality-of-life outcome in children with asthma or pneumonia. Its use depends on the intended population and outcome of a broad asthma query. |
| Population listed versus applicability | `PMC7658650`, §1, 428–630 specifies children and adolescents as eligible for an asthma review and ranked 26th. This supports the requested age group. `PMC10021834`, §24, 325–729 names age among possible factors in future research. It supplies a weaker label for population applicability than a study inclusion criterion or group-specific finding. |
| Genuine terminology mismatch and overbroad aliases | The prompt uses HF, while `PMC13154893`, §1, 0–152 spells out heart failure and uses HFpEF. The child missed the first 50. The CKD label in `PMC13154893`, §20, 670–768 mentions renal impairment without specifying chronic kidney disease. Verify which mappings apply at the entity level. The prompt tagged as a cancer abbreviation contains the expanded phrase and should be moved to another slice when the judgments are revised. |
| Patient phrasing and intent | `PMC12116326`, §2, 2692–2988 contains evidence about iron status. Its judged child ranked 43rd, with parent context at rank three. The source is biomedical and the question asks for a plain explanation. `PMC5942019`, §17, 2849–2953 ranked eighth for an anemia explanation but supplies a passing association in a syncope discussion. Exact term or span recovery alone can overstate explanatory relevance. |
| Language and label quality | The eight English, Hindi, Tamil and mixed-language probes found zero exact child spans at ten. They query English evidence. In the diabetes group, `PMC13154893`, §10, 597–1020 concerns trial heterogeneity and incidental diabetes-related characteristics. Its weak relevance affects each translation. Independent translation review and a deeper pool of genuinely explanatory sources are both needed. |
| Boundary and ordering | The cancer-screening span in `PMC11047044`, §1, 0–289 ranked 19th as a child and first via an eligible parent. Fusion rank and context selection both contributed to the child miss. All warning and contraindication failures here have eligible children, and parent expansion did not add another match at ten for those categories. |

These source checks identify direct matches, contextual matches and plausible label defects. Keep every proposed change in the adjudication queue and preserve the frozen metrics. Reviewers should record whether the source directly answers the question, whether the clinical population, polarity and procedure align, and whether an apparently irrelevant top hit is competing evidence. The competition pool and translations also need independent review. [Judgment process](RETRIEVAL_JUDGMENT_REVIEW.md)

The new source-first test exposes a separate chunk-availability failure. The negative finding in `PMC5415171`, §4, 4969–5194 lies inside the protected table unit spanning 244–5934. An exact count measured 1,466 tokens. All four layouts held that unit intact and neither a child nor a parent can return the judged span. The tests keep this miss distinct from low rank and do not flatten the table to recover the sentence. [Chunk layout comparison](HYBRID_BENCHMARK_RESULTS.md#completion-chunk-layouts)
