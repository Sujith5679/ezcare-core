# E4 medical retrieval benchmark protocol

This protocol evaluates evidence retrieval, not medical answers or clinical safety. No E4 medical query or real embedding execution is authorized by framework preparation. Independent relevance and clinical validity remain distinct from structural source checks.

## Baseline and prior evidence

The preserved experimental index contains 595 BGE-small 384-dimensional passage vectors, 124 stored / 118 searchable documents, 500 sections, 391 parents, 1,422 association bindings and 2,720 context rows. All 808 canonical technical decisions remain pending and independent clinical approvals remain zero. Layout C retains 33 unrepresented / 20 partial source spans, including six unrepresented / eleven partial safety spans. Complete recorded context is not an independent medical sufficiency assessment.

Historical B1/B1.1, C and D reports remain unchanged. Their known-span metrics rely on provisional, non-independent labels; they do not become E4 ground truth. Different model winners on development and source-first subsets, missed warning/precaution evidence, lexical prompt sensitivity and absent multilingual recovery justify the present baseline-first approach. [B1](BENCHMARK_RESULTS.md), [B1.1](HYBRID_BENCHMARK_RESULTS.md), [failure analysis](RETRIEVAL_FAILURE_ANALYSIS.md), [C](HYBRID_RETRIEVAL_RESULTS.md), [D](AGENTIC_RAG_EVALUATION.md), [judgment limits](RETRIEVAL_JUDGMENT_REVIEW.md).

## Review of the 320-question suite

The inherited suite remains byte-for-byte frozen: 20 topics × eight intents × two partitions. Development has 160 questions over 72 source documents; frozen has 160 over 52 documents. The existing grouping creates 63 source families. There are only **16 wording templates**, not 320 independent naturalistic question formulations. All judgments are null. Eight frozen cells have no source in their partition. They establish partition availability only, not independently confirmed absence of relevant evidence.

Intent categories cover information, warnings, precautions, negation/uncertainty, population, ambiguous terminology, irrelevant distractors and foreign guidance. Repeated MS/PAH questions across unrelated topics are weak realism tests. Category names do not establish expected evidence aspects or hard-negative labels. The suite lacks independently adjudicated missing-evidence cases, direct versus incidental relevance, population applicability and jurisdiction suitability. Uniform evidence-location phrasing can favor lexical rules and underrepresent ordinary search requests, mixed intent and negative wording.

[Machine-readable audit](../../data/evaluation/e4/dataset-audit.json) records exact counts, unavailable IDs and publication-pair proposals. Existing title/content/section/URL/identifier/Bookshelf grouping is reused; additional DOI comparisons normalize DOI URL prefixes and preserve identifier namespaces. Conservative pair flags are proposals. No source is automatically repartitioned. Independent reviewers must check DOI/PMID/edition/series, shared underlying studies, near duplicates, related guidelines, translations and uncatalogued publication relations, including pairs not flagged by heuristics. Any accepted cross-partition relation requires a new reviewed dataset/version and fresh authorization.

[Forty supplemental wording proposals](../../data/evaluation/e4/query-candidates.json) retain separate development/frozen source versions and null labels. They cover realistic evidence-search wording, explicit negation, uncertainty, narrow populations, incidental mentions, foreign guidance, patient-education availability and combined warning/precaution intent. They contain no medical answers or facts. They are excluded from the first execution proposal and need independent realism, language and medical-source review. The original suite is never overwritten with these candidates.

## Independent adjudication

The local `independent-adjudication.json` contains 808 blinded association forms, all 124 safety forms first, exact evidence revisions, raw/normalized source locators/hashes, cleaned-section offsets, span/section/context hashes and permitted context pointers. The separate 320 question forms leave expected aspects, relevant spans and hard negatives blank. Existing agent proposals are excluded from the blinded forms. Reviewer sessions must expose one partition only; frozen judgments and outcomes cannot be used for development tuning.

Reviewers first clear publication families and scope. Two independent reviewers then label direct topic/aspect relevance, relevance grade 0–3, supporting versus contradictory evidence, incidental mentions, population/jurisdiction, negation/uncertainty, required source spans/context and hard negatives. Resolve disagreement with a documented independent adjudicator and record reviewer/receipt provenance. Do not manufacture a negative when an item is unreviewed. Qualified clinical review is a separate gate and is not created by the relevance workflow.

Recall and missing-evidence evaluation require review of the complete permitted evidence pool, including alternative relevant sources outside inherited associations. Reviewers may mark the existing association catalogue insufficient; new judgment spans can identify missed evidence without automatically changing the index or technical decisions. Record both full-pool evidence availability and representation under Layout C. A frozen source absent from the development partition must never be substituted into a development request.

## Controlled comparison conditions

Initial proposal: 20 development warning questions, one per topic, BGE-small, existing Layout C. Compare five profiles on the same pre-ranking permitted evidence pool, exact versions, offline candidate mode, depth 20, top 20 and 32,000-character full-context budget. Every method explicitly selects the same `clinical_guidelines`, `biomedical_research`, `medical_references` collections; wording-based collection hints cannot alter only one path's scope:

| Profile | Frozen configuration |
| --- | --- |
| Structured | Existing E2 topic/aspect ranking, restricted to evidence represented in C bindings |
| Dense exact | Existing C cosine exact ranking, lexical off |
| Lexical | Existing PostgreSQL weighted lexical query, dense off |
| Weighted hybrid | Min/max-normalized per-query scores; dense weight .75, lexical .25; absent-path contribution zero |
| RRF | Existing C reciprocal-rank fusion, constant 60, equal path weights |

Weighted fusion maps a constant positive path score to 1 and a constant zero/non-positive score to 0. Tie order is stable evidence/child identity. RRF is rank fusion; weighted hybrid is score fusion. Unknown or nonfinite scores fail closed. Source families and judgments cannot determine score scaling. Structured results use declared aspect order and deduplicated evidence-unit order. Report child-level layout availability and context expansion separately from the common evidence-unit ranking.

Only after reviewing this baseline should larger development/frozen runs or targeted model/method ablations be considered. Proposed optional ablations use at most 20 development questions: existing MiniLM over at most 20 candidates (400 pairs), one extra D lexical-form variant for multi-query, a selective second retrieval only for procedural insufficiency, and explicit two-intent decomposition (original plus at most two subqueries). D preserves negation/population/numerical qualifiers and refuses unsafe detached clauses. These deterministic proposals generate no model-authored medical text. Clinical or semantic adequacy must not be inferred from a procedural corrective trigger. Real optional executors and model-specific indexes remain separately gated.

No 3-model × 3-layout × 9-method Cartesian benchmark is proposed. Layout C stays fixed. M3 and Qwen are targeted exact-dense comparators only, using their own 595 newly authorized passage vectors; a BGE query must never be compared with M3/Qwen passage vectors. No existing benchmark vector cache is assumed geometrically compatible.

## Natural-language encoding profiles

All profiles reuse local pinned artifacts and `DenseEncoder` in the existing locked reference CPU environment. Float32, four model threads, fast local tokenizer, special tokens, attention mask, dynamic batch padding, **no truncation**, no remote code or downloads. Passage prefix is empty. Query prefixes are applied by the encoder, never by substituting a passage vector.

| Model | Revision | Query prefix | Pool / normalization / native dimensions | Query / passage token limit |
| --- | --- | --- | --- | --- |
| BGE-small-en-v1.5 | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` | `Represent this sentence for searching relevant passages: ` | CLS / L2 / 384 | 512 / 512 |
| BGE-M3 | `5617a9f61b028005a4858fdac845db406aefb181` | empty | ONNX dense CLS / L2 / 1,024 | 8,192 / 8,192 |
| Qwen3-Embedding-0.6B | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | `Instruct: Given a medical information query, retrieve relevant evidence passages\nQuery:` | last unmasked token / L2 / 1,024 | 32,768 / 32,768 |

The Qwen prefix contains an actual newline before `Query:` and no inserted trailing space. No new dimensional reduction, quantization, accelerator or pooling policy is introduced. BGE-M3 uses the existing CPU ONNX Runtime BASIC optimization profile with one inter-op and four intra-op threads; the other two use existing CPU torch. Full artifact pins and exact tokenizer-only counts are in the proposal. Tokenization is preparation, not embedding generation.

## Metric definitions and missing judgments

Metrics operate on independently judged evidence units, deduplicating multiple retrieved chunks of the same unit. Precision@k uses denominator k even for short results. Recall@5/10/20 uses **all relevant independently judged units**, including index omissions. MRR uses the first positive unit in the returned top 20. nDCG@10 uses gain `2^grade-1`, discount `log2(rank+1)` and ideal ordering over the complete judged pool. Zero-positive recall/nDCG denominators produce null.

Evidence-span recall is the macro mean of covered-character fraction per relevant source span. Coverage unions overlapping hit intervals and requires exact document/version/section; adjacent context is not silently counted as a retrieved child. Warning, precaution and population qualification coverage use their independently labeled span subsets at the returned depth 20. No applicable subset yields null. Context completeness is the fraction of retrieved units whose entire independently required context-hash set was supplied **for that unit**. It establishes recorded context delivery, not clinical sufficiency.

Hard-negative retrieval rate@10 is judged hard-negative units divided by returned unique units through rank ten; empty output gives zero. Correct missing-evidence outcome is evaluated only where an independent exhaustive pool review labels evidence absent; integrity failure, timeouts and partition unavailability are failures, not successful abstention. No confidence threshold is invented. Report relevant-presence failures separately.

Null, proposed, incomplete or generation-mismatched judgments never produce relevance metrics. An unjudged returned unit blocks that question's semantic scoring rather than silently becoming a negative. Each question reports its actual denominators and exclusion reason. Structural counts, hash/scope checks and clinical validity remain separate; clinical validity is always unassessed here. Future paired estimates must resample source-family/query-intent groups, report category counts and uncertainty, and avoid treating paraphrases/translations as independent samples.

## Multilingual requirements

The current BGE-small baseline and cohort are English-only. Historical Hindi/Tamil failures and mixed-language provisional labels provide no multilingual medical coverage. M3/Qwen model capability is not independent language or medical validation.

| Separate future suite | Required review |
| --- | --- |
| Hindi | Native Devanagari wording, spelling/inflection, transliteration and English-evidence alignment |
| Tamil | Native script/morphology, Unicode normalization and source-meaning equivalence |
| Hinglish | Hindi/English mixing, Roman spelling variability, script switches and preserved polarity |
| Tanglish | Tamil/English mixing, Roman spelling variability, scope and population qualifiers |

Each language needs independently authored search requests, native-speaker and qualified medical evidence review, exact source spans, independently reviewed semantic equivalence, hard negatives, absence, warning/precaution and population/jurisdiction cases. Keep related translation/paraphrase/source families in one partition. Distinguish cross-language search over English evidence from a medically reviewed native-language knowledge base. No authoritative medical translations are generated. No language execution budget is approved until exact independently reviewed questions and source identities exist.
