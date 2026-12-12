# B1.1 hybrid and reranking experiment

Exact dense search and BM25 rank the same source spans. Reciprocal Rank Fusion combines the two top-100 candidate lists using rank constant 60. Results record passage, section and document recall, precision and nDCG at 5, 10, 20, 50 and 100, plus MRR, hard negatives, known evidence aspects, parent-context coverage and query timing. Scores on fictional controls cannot establish a universal abstention cutoff.

MiniLM cross-encodes only BGE-small's bounded fused prefix. It uses the official Apache-2.0 `cross-encoder/ms-marco-MiniLM-L6-v2` artifact at `233902d25c440f23af6f7d6e94d2946bac0bee0a` and the isolated CPU runtime. The owner authorized a 128 MiB transfer. Six pinned files totaling **91,815,758 bytes** transferred and passed checksums. Any candidate whose complete query-passage pair exceeds 512 tokens retains its original slot. The remainder of the fused ranking remains in order. This English-first reranker is a passage-ranking experiment. [MiniLM model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)

The MIT BGE Base model offers English and Chinese cross-encoding. Apache-2.0 BGE reranker v2 M3 adds multilingual support with a materially larger multilingual backbone. The MedCPT cross-encoder carries NCBI's public-domain notice and uses a 512-token published query-article format. These Transformer candidates merit later paired hardware and retrieval checks. The authorized transfer covered MiniLM. [BGE Base](https://huggingface.co/BAAI/bge-reranker-base) · [BGE v2 M3](https://huggingface.co/BAAI/bge-reranker-v2-m3) · [MedCPT model card](https://huggingface.co/ncbi/MedCPT-Cross-Encoder) · [MedCPT public-domain notice](https://huggingface.co/ncbi/MedCPT-Cross-Encoder/blob/main/LICENSE)

The completion review checked the publishers' artifact lists. MedCPT's 438 MB PyTorch weight appears as a pickle-format artifact and its example scores query-article pairs with a 512-token cap. A future comparison needs an authorized artifact and a defensible safe-loading route. BGE v2 M3 publishes a 2.27 GB Safetensors weight and a multilingual use case. Its CPU memory and latency need measurement on this workstation before selection. These two candidates remain metadata investigations. [MedCPT files](https://huggingface.co/ncbi/MedCPT-Cross-Encoder/tree/main) · [MedCPT pair format](https://huggingface.co/ncbi/MedCPT-Cross-Encoder#usage-ranking-articles-for-a-given-query) · [BGE v2 M3 files](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/main)

Run JSON reports, source locators, separate optimization reports, the comparison CSV and paired uncertainty data are in `data/evaluation/retrieval/extended_benchmark/`. [Setup and usage](EXTENDED_RETRIEVAL_BENCHMARK.md)

## 200-document development run

The shared layout produced **6,662 children and 3,873 distinct parent spans** from 3,104 eligible sections. The children represented 3,099 sections and all 200 documents. The chunker held 52 oversized table units and 26 other oversized atomic units. BGE-small's largest actual formatted passage was 430 tokens, within its 512-token limit. The benchmark replayed all 6,662 committed passage vectors after updating and freezing the source-alignment rules for development. The original fresh-vector pass produced 6,605 unique new vectors in 406.54 elapsed seconds, about 16.25 per second, with 1,736 aggregate process CPU seconds for the full run including retrieval and reranking. The committed layout is unchanged between the two BGE-small passes.

The sample has 194 PubMed Central, four NCBI Bookshelf and two Europe PMC documents. It includes 66 systematic reviews, 49 narrative reviews, 45 meta-analyses, 36 guidelines and four nursing textbooks. Six documents have India-specific metadata, 79 contain tables and 82 have restricted sections. The sample represents the eligible research-heavy corpus and leaves the consumer education gap unresolved.

The 65 development questions include 60 source-aligned positives and five controls. The candidate index contained 217 of 219 judged spans, with .9944 macro attainable passage recall before ranking. Document and section integrity checks reported zero held-content leakage. The judgments remain provisional.

| 200-document development method | Passage recall@10 | Passage recall@50 | nDCG@10 | Hard-negative hit@10 | Median ranking ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| BM25 | .1139 | .3017 | .0710 | .0667 | 9.50 |
| BGE-small dense | .0892 | .2097 | .0522 | .0333 | 10.28 |
| BGE-small + BM25 RRF | .1683 | .3403 | .1011 | .1167 | 10.48 |
| BGE-small + BM25 RRF, MiniLM top 10 | .1683 | .3403 | .1149 | .1167 | 726.59 |

The same top-10 candidates underlie the two fused rows, so prefix reranking changes their order and nDCG while retaining top-10 recall. MiniLM scored all 650 complete pairs in this replay. Both fused methods achieved .4000 development contraindication passage recall@10 and .4000 on negation, while warning recall@10 was zero for every method. Hybrid ranking improved coverage but also surfaced more provisionally labeled hard negatives. These measurements separate retrieval quality, candidate coverage and latency from clinical safety.

The paired development nDCG@10 difference from adding MiniLM was +.0139, with a 95% bootstrap interval of −.0096 to +.0468 across 54 query or translation clusters. The observed median reranking cost therefore comes with uncertain ranking benefit.

### Tokenizer-exact chunking comparison on the 200-document development pool

All layouts use the pinned BGE-M3 tokenizer, 10% overlap and the same source eligibility and question set. The comparison below uses BM25 to isolate layout behavior. An em dash marks a layout without parent expansion.

| Strategy | Child / parent tokens | Children | Held table / prose units | Passage recall@10 | nDCG@10 | Child / parent aspect@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Recursive | 256 / — | 7,352 | 71 / 73 | .1014 | .0708 | .1417 / .1417 |
| Structure-aware | 384 / — | 6,662 | 52 / 26 | .1139 | .0710 | .2083 / .2083 |
| Parent-child | 256 / 800 | 7,352 | 71 / 73 | .1014 | .0708 | .1417 / .2083 |
| Parent-child | 384 / 800 | 6,662 | 52 / 26 | .1139 | .0710 | .2083 / .2250 |
| Parent-child | 384 / 1,000 | 6,662 | 52 / 26 | .1139 | .0710 | .2083 / .2250 |
| Parent-child | 512 / 1,000 | 6,790 | 40 / 16 | .1547 | .0940 | .2667 / .2667 |
| Adaptive | 384 / up to 1,000 | 6,662 | 52 / 26 | .1139 | .0710 | .2083 / .2250 |

At 384, the two parent caps provided the same known aspect coverage. They added 8,826 mean characters at top 10 for the 800-token cap and 10,872 for the 1,000-token cap. At 512, lexical nDCG and recall improved and fewer units were held. The larger target modified child segmentation and preserved more atomic units. Dense rankings, device costs and paired held-out results are evaluated separately. An earlier whitespace fixture exposed an omitted final paragraph. The corrected chunk splitter preserves that paragraph within the existing eligibility gates.

The paired lexical nDCG@10 difference between the 512- and 384-token children at the 1,000-token parent cap was +.0230, with a provisional 95% interval of +.0031 to +.0485 on these development queries. It does not establish the same effect for dense ranking or independent relevance judgments.

## Matched 16-document dense cohort

All three reference encoders used the same 617 children from 316 eligible sections at 384/1,000 with 10% overlap. All 40 known development spans were present, with zero observed held-content leakage. These 38 development queries contain 33 source-aligned positives and five controls. This full-section cohort supports paired model comparison at a smaller scale than the 200-document run.

| Ranking method | Passage recall@10 | Passage recall@50 | nDCG@10 | Hard-negative hit@10 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | .2172 | .5152 | .1322 | .0303 |
| BGE-small dense 384 | .2626 | .4899 | .1158 | .0303 |
| BGE-small RRF 384 | .3081 | .6414 | .2002 | .0303 |
| BGE-small RRF 384 + MiniLM | .3081 | .6414 | .2170 | .0303 |
| BGE-M3 dense 1,024 | .2020 | .5202 | .1399 | .0000 |
| BGE-M3 RRF 1,024 | .3384 | .5657 | .2013 | .0303 |
| Qwen3 dense 1,024 | .2778 | .6414 | .1650 | .0303 |
| Qwen3 dense 384 | .2475 | .5808 | .1286 | .0000 |
| Qwen3 dense 512 | .2929 | .5505 | .1592 | .0000 |
| Qwen3 RRF 1,024 | .3535 | .6515 | .2090 | .0303 |
| Qwen3 RRF 384 | .3384 | .6364 | .1764 | .0303 |
| Qwen3 RRF 512 | .3535 | .6717 | .1971 | .0303 |

Paired intervals include zero for native Qwen3 RRF versus BGE-M3 RRF, and for reranked BGE-small versus BGE-M3 RRF. The estimated differences are +.0077 and +.0158, respectively. The large 200-document BGE-small run showed a harder ranking problem despite strong candidate availability. These 16-document rates and ranks should be compared only within their shared cohort. On that cohort, measured reference fresh-vector rates were 16.95/s for BGE-small, 1.44/s for BGE-M3 and 1.05/s for Qwen3. Warm median query encoding took 22.16, 77.53 and 395.02 ms, respectively.

### Bounded MedCPT repeat

The independent eight-document repeat used a 256-token child target, 316 children and 25 development questions. The two pinned MedCPT encoders kept their published inner-product score. Known candidate coverage was 22 of 22 spans. BM25, MedCPT dense and MedCPT-plus-BM25 nDCG@10 were .0687, .0522 and .1782. MedCPT generated 311 fresh article vectors in 53.83 seconds, or 5.78 per second. This repeat uses a different cohort and layout. B1's original MedCPT run remains available. [B1 results](BENCHMARK_RESULTS.md)

## Frozen 200-document holdout

Run `901a644351b9d838c45af397` scored 51 questions against 6,662 children. All **160 known spans** for the 46 source-aligned positives were available, including all five judged warning spans and all three contraindication spans. Integrity checked every indexed child and its parent span with zero held-content or restricted-section leakage. This closes the candidate-availability gap for this holdout. Ranking remains weak.

| Method at 384 / 1,000 | Recall@5 | Recall@10 | Recall@20 | Recall@50 | Recall@100 | nDCG@10 | Median rank time ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .0290 | .0669 | .1347 | .2887 | .3744 | .0336 | 8.41 |
| BGE-small dense, 384 dimensions | .0435 | .0587 | .0722 | .1539 | .2601 | .0455 | 8.39 |
| BGE-small + BM25 RRF | .0393 | .0538 | .1610 | .2529 | .3903 | .0323 | 9.74 |
| BGE-small + BM25 RRF, MiniLM top 10 | .0362 | .0538 | .1610 | .2529 | .3903 | .0304 | 588.04 |

The RRF row reached .3149 document recall@10, .1167 section recall@10, .0130 passage precision@10 and .0507 MRR. It ranked one or more judged passages in the first ten for six positive queries. For 12 more positives the first judged passage appeared between ranks 11 and 50. The other 28 had no judged support in the first 50. Mean child aspect coverage of .1196 rose to .2065 with section-local parent context, adding a mean 10,501 characters across ten results. The two rank times omit embedding. Median BGE-small query encoding was 20.11 ms. MiniLM scored all 510 pairs, preserved recall at ten and reduced holdout nDCG@10 slightly.

Dense and both fused methods returned a judged warning in the first ten for one of four warning queries. None of the four rows returned a judged contraindication or negation in the first ten. BM25 returned judged support for two of the three conflict queries in the first ten. Fusion reached all three by rank 50. Fusion's top-ten hard-negative hit rate was .0435. Its mean patient-language recall@10 was .0417, versus .1667 for dense, and all eight English, Hindi, Tamil and mixed-language equivalence queries missed at rank 10 under fusion. BM25 had one partial hit in the mixed-language slice. The four methods returned unjudged matches for every fictional no-evidence control. Production abstention and clinical adequacy remain unverified.

At 512 / 1,000, BM25 used 6,790 children with 3,646 parents and retained all 160 known spans. It reached .1140 passage recall@10, .3021 recall@50 and .0605 nDCG@10. The paired nDCG difference against 384 / 1,000 was +.0268 with a 95% interval of −.0013 to +.0609. The larger layout remains a lexical comparator. It missed all judged warning and contraindication spans at rank ten. In the 384 / 1,000 runs, the paired nDCG difference for fusion versus dense was −.0132 [−.0561, +.0184]. The MiniLM difference against fusion was −.0019 [−.0132, +.0074]. These intervals include zero and resample the 40 query or translation groups.

## Frozen matched 16-document holdout

The BGE-small, BGE-M3 and Qwen3 reports are `b6a311ff2b565d07dbbcf807`, `98a7312a8551035ecb340fea` and `7ce15428edb4dea0229fb1ff`. The shared pool of 617 children had 36 of 37 known spans and .9844 macro attainable recall. One span crossed child boundaries. The 37 questions include 32 source-aligned positives and five controls. All three reference runs reported zero held-content or restricted-section leakage.

| Method | Passage recall@10 | Passage recall@50 | nDCG@10 | Hard-negative hit@10 |
| --- | ---: | ---: | ---: | ---: |
| BM25 | .1406 | .4844 | .1096 | .0000 |
| BGE-small dense 384 | .3750 | .5938 | .1963 | .0312 |
| BGE-small RRF 384 | .3281 | .6719 | .1809 | .0000 |
| BGE-small RRF 384 + MiniLM | .3281 | .6719 | .1651 | .0000 |
| BGE-M3 dense 1,024 | .0625 | .3750 | .0229 | .0000 |
| BGE-M3 RRF 1,024 | .2188 | .5000 | .1069 | .0000 |
| Qwen3 dense 1,024 | .3594 | .7344 | .1955 | .0000 |
| Qwen3 dense 384 | .4062 | .7344 | .2216 | .0000 |
| Qwen3 dense 512 | .4219 | .6875 | .2309 | .0000 |
| Qwen3 RRF 1,024 | .4688 | .7344 | .3088 | .0312 |
| Qwen3 RRF 384 | .4688 | .7344 | .2812 | .0312 |
| Qwen3 RRF 512 | .4688 | .7188 | .3094 | .0000 |

Native Qwen3 RRF led both BGE-M3 RRF by +.2019 nDCG@10 [+.1259, +.2741] and BGE-small RRF by +.1279 [+.0603, +.1995] on 26 resampled query or translation groups. The Qwen3 512- and 1,024-dimensional hybrid scores differ by .0006. The study provides a reason to retain Qwen3 in later matched trials. It cannot establish the effect at 200 documents. In the matched cohort, there was one warning case. BGE-small dense and Qwen3 dense and fused variants found its judged span at ten. BGE-M3 variants and BM25 missed it. The best multilingual recall@10 in this cohort was .5000 across Qwen3 fused widths. BGE-small dense led the small patient-language slice at .6250. Benchmark performance over English sources still requires independent language and evidence review.

## Completion chunk layouts

All four section-local layouts use the pinned BGE-M3 tokenizer, the same eligible sections and 10% overlap. BM25 isolates the effect of chunk selection. The exact BGE-small input check retokenizes complete formatted passages with its pinned tokenizer. The 512-token layouts exceed that encoder's limit on nine passages, with a maximum of 580 input tokens. These comparisons used lexical ranking for those layouts and kept every eligible chunk within its original model-independent layout.

| Children / parent tokens | Children | Parents | Held table / prose units | Development recall at 10 / 50 | Dev nDCG at 10 | Parent aspect coverage at 10 | Extra context characters at 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 384 / 800 | 6,662 | 4,019 | 52 / 26 | .1139 / .3017 | .0710 | .2250 | 8,826 |
| 384 / 1,000 | 6,662 | 3,873 | 52 / 26 | .1139 / .3017 | .0710 | .2250 | 10,872 |
| 512 / 800 | 6,790 | 3,972 | 40 / 16 | .1547 / .3139 | .0940 | .2667 | 5,613 |
| 512 / 1,000 | 6,790 | 3,646 | 40 / 16 | .1547 / .3139 | .0940 | .2667 | 7,126 |

At each child size, expanding to 1,000 tokens added context without changing the development rank, parent aspect coverage or stored vector count. It used fewer distinct parent spans. Both child widths contained 217 of 219 known development spans and passed the held-content checks. The 512-token layout held fewer atomic units and improved BM25 nDCG by +.0230, with a paired 95% interval of +.0031 to +.0485 against 384 / 1,000. The larger layout adds 128 child vectors on this pool, an increase of 1.9%. At 512 dimensions those are 13.26 MiB versus 13.01 MiB of raw float32 vectors. Storage for parent metadata or text is additional. [Sizing and runtime](INFERENCE_OPTIMIZATION.md)

On the new source-first test, each layout contains 14 of 15 known spans. The 384-token layouts scored .6071 recall at ten, .7500 at 50 and .5227 nDCG at ten. The 512-token layouts scored .6071, .7857 and .5320. The paired nDCG difference is +.0094 [0, +.0218] over 12 query or translation groups. Parent aspect coverage at ten was .6071 in all four layouts. The mean extra context at ten was 7,409 versus 8,686 characters at the smaller child size and 5,274 versus 6,637 at the larger child size, in each case comparing 800 with 1,000-token parents. The missing corneal-abrasion negation span in `PMC5415171`, §4, 4969–5194 falls in a gap between eligible chunks and is a candidate-coverage miss. The two warning questions and one contraindication question were found by BM25 at rank ten on every layout. The size of that slice limits the conclusion.

## Targeted development ranking

The 65 original development questions use the shared 6,662-child layout. The experiments vary one lexical factor at a time and include a combined profile that weights headings and titles, applies verified term lookups and exact-entity and safety signals, and decomposes the registered two-evidence wording. They read the question text and eligible source metadata. Relevance labels enter the evaluation only. Heading BM25 contributes .25 of its own score and title BM25 contributes .10. The lexical safety and exact phrase multipliers are 1.40 and 1.35. The signals depend on explicit text patterns and carry no clinical assessment.

| Development profile | Recall at 10 | Recall at 50 | nDCG at 10 | Warning recall at 10 | Contraindication recall at 10 | Hard-negative hit at 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | .1139 | .3017 | .0710 | .0000 | .0000 | .0667 |
| Verified synonym lookup | .1139 | .3017 | .0710 | .0000 | .0000 | .0667 |
| Source abbreviation expansion | .1222 | .3128 | .0792 | .0000 | .0000 | .0667 |
| Exact entity | .1139 | .3017 | .0748 | .0000 | .0000 | .0667 |
| Heading weighting | .1306 | .3017 | .0771 | .0000 | .0000 | .0500 |
| Title and heading weighting | .1306 | .3025 | .0772 | .0000 | .0000 | .0667 |
| Two-request decomposition | .1097 | .3131 | .0706 | .0000 | .0000 | .0667 |
| Safety signal | .1639 | .2850 | .0884 | .2000 | .4000 | .0167 |
| Combined lexical | .1847 | .3075 | .1036 | .2000 | .4000 | .0333 |
| RRF 20 | .1600 | .3444 | .0944 | .0000 | .4000 | .0833 |
| RRF 60 | .1683 | .3403 | .1011 | .0000 | .4000 | .1167 |
| RRF 100 | .1683 | .3403 | .1003 | .0000 | .4000 | .1000 |

The combined profile improved nDCG against BM25 by +.0326 [+.0060, +.0631]. It also lowered two-evidence passage recall at ten from .1042 to .0417. Decomposition alone lowered that slice to .0417 as well. The safety signal traded broader recall at 50 for some additional warning and contraindication hits at ten. RRF constants 20 and 100 showed no reliable nDCG gains over 60. The initial Orphadata profile emitted zero new aliases on these development prompts. The source abbreviation profile activated on two prompts. One HF receipt retained a leading connector from the publisher sentence, illustrating lexical noise in automatically extracted definitions. Expansion coverage and context remain limitations.

Allowing verified acronym aliases still produced zero distinct additions across both sets. The pinned Orphadata release records PAH under both pulmonary arterial hypertension (ORPHA:182090) and pulmonary artery hypoplasia (ORPHA:99083). The probe excludes that ambiguous alias. It also excludes obsolete records and avoids propagating classifications as synonyms. The narrower experiment documents limited active vocabulary coverage and leaves the ranking identical to BM25. Orphanet nomenclature is credited under CC BY 4.0. [Terminology provenance](MEDICAL_TERMINOLOGY.md)

### MiniLM candidate depth

| Development profile | Recall at 10 | Recall at 50 | nDCG at 10 | Warning recall at 10 | Hard-negative hit at 10 | Median ranking ms | Pairs scored |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RRF 60 | .1683 | .3403 | .1011 | .0000 | .1167 | 37.52 | 0 |
| MiniLM 10 | .1683 | .3403 | .1149 | .0000 | .1167 | 1,499.67 | 650 |
| MiniLM 20 | .1717 | .3403 | .1107 | .0000 | .1500 | 3,045.00 | 1,300 |
| MiniLM 50 | .2050 | .3403 | .1487 | .0000 | .1500 | 7,228.75 | 3,250 |

All complete query-passage pairs fit the tokenizer limit on this run. Rank times include MiniLM and candidate retrieval, with query embeddings prepared before timing. These wall-clock measurements include contention from the concurrent model and count runs. Depth 50 could move relevant passages into the final ten. The nDCG improvement over the fused baseline was +.0476 [−.0032, +.1150]. It retrieved no judged warning at ten and increased the hard-negative hit rate. These results do not meet the research promotion criteria.

## Source-first test of the modified rankings

The separately fixed set has 15 questions, 14 labeled positives, 12 distinct judged documents, and 14 of 15 known spans available in the 384-token layout. It includes two warning questions and one contraindication question. The experimental profiles were frozen before scoring these questions. Source-specific wording and the smaller set make the scores different in meaning from the original 51-query holdout. This set has no independently adjudicated hard-negative pool. A reported zero hard-negative hit rate here reflects the label coverage.

| Source-first profile | Recall at 10 | Recall at 50 | nDCG at 10 | Median ranking ms |
| --- | ---: | ---: | ---: | ---: |
| BM25 | .6071 | .7500 | .5227 | 26.19 |
| Verified synonym lookup | .6071 | .7500 | .5227 | 25.49 |
| Source abbreviation expansion | .6786 | .7500 | .5584 | 26.70 |
| Exact entity | .6786 | .7500 | .5584 | 33.77 |
| Heading weighting | .6071 | .7500 | .5227 | 33.94 |
| Title and heading weighting | .6071 | .7500 | .5227 | 38.00 |
| Two-request decomposition | .6429 | .7857 | .5359 | 25.83 |
| Safety signal | .6071 | .7500 | .5370 | 24.59 |
| Combined lexical | .7143 | .7857 | .6216 | 37.62 |
| RRF 20 | .7857 | .7857 | .5505 | 58.94 |
| RRF 60 | .7857 | .7857 | .5503 | 52.23 |
| RRF 100 | .7857 | .7857 | .5503 | 44.35 |
| MiniLM 10 | .7857 | .7857 | .6264 | 1,603.81 |
| MiniLM 20 | .7857 | .7857 | .6247 | 3,134.92 |
| MiniLM 50 | .7857 | .7857 | .6247 | 7,710.80 |

Every profile found the two warning spans and the single contraindication span at ten. The English form of the dermatology question found its judged span at ten. The Hindi and Tamil forms missed it. Inspection of the queued judgments remains necessary. Source abbreviation and exact-entity scoring helped the single POAG expansion. Decomposition returned both required spans for the two-evidence question, up from one for BM25. Combined lexical gained +.0989 nDCG [.0000, +.2517] over BM25 across 12 resampled groups. The lower bound included zero. MiniLM scored 150, 300 and 750 pairs at depths ten, twenty and fifty. All depths tied the fused baseline on recall at ten and fifty. MiniLM 50's nDCG difference against fusion was +.0744 [−.0785, +.2092]. No added method met the research promotion criteria on both sets. [Adjudication status](RETRIEVAL_JUDGMENT_REVIEW.md)

## Completion reference comparison on all 200 documents

The reference runs share the original development evaluation digest and the original 6,662-child layout. All 65 questions are identical across those runs. The original five held-out results remain the separate historical freeze. The shared development pool contained 217 of 219 known spans, and the completed reference integrity checks found zero held-content leakage.

| Development reference | Recall at 10 | Recall at 50 | nDCG at 10 | Warning recall at 10 | Contraindication recall at 10 | Patient recall at 10 | Multilingual recall at 10 | Hard-negative hit at 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BGE-small dense 384 | .0892 | .2097 | .0522 | .0000 | .4000 | .1000 | .0000 | .0333 |
| BGE-small RRF 384 | .1683 | .3403 | .1011 | .0000 | .4000 | .1000 | .0000 | .1167 |
| BGE-M3 dense 1,024 | .0961 | .2267 | .0491 | .0000 | .4000 | .2000 | .0000 | .0500 |
| BGE-M3 RRF 1,024 | .1778 | .3575 | .1100 | .0000 | .4000 | .1000 | .0000 | .0833 |
| Qwen3 dense 384 | .1603 | .3192 | .0919 | .0000 | .4000 | .0333 | .0208 | .1333 |
| Qwen3 dense 512 | .1672 | .3611 | .0926 | .0000 | .4000 | .0333 | .0000 | .1000 |
| Qwen3 dense 1,024 | .1589 | .4022 | .0900 | .0000 | .4000 | .0333 | .0000 | .1333 |
| Qwen3 RRF 384 | .1978 | .3714 | .1251 | .0000 | .4000 | .0000 | .0000 | .1500 |
| Qwen3 RRF 512 | .2228 | .4011 | .1378 | .0000 | .4000 | .0000 | .0000 | .1833 |
| Qwen3 RRF 1,024 | .2089 | .4019 | .1071 | .0000 | .4000 | .0000 | .0000 | .1500 |

BGE-M3 RRF's paired nDCG difference against BGE-small RRF was +.0089 [−.0269, +.0482] across 54 resampled groups. BGE-M3 offers no demonstrated advantage on warning evidence in this matched development set. It completed with 4,707 newly encoded unique vectors and 1,954 passage cache hits. The resumed vector work took 5,077.32 elapsed seconds, or .93 new vectors/s, with concurrent benchmark work. Median warm query encoding was 71.05 ms and process peak was 2.37 GiB. [Inference measurements](INFERENCE_OPTIMIZATION.md)

Qwen3 RRF at 512 dimensions led the embedding reference profiles on recall and nDCG at ten. Its paired nDCG advantage over Qwen3 at 1,024 dimensions was +.0307 [+.0055, +.0642] and over 384 dimensions was +.0127 [−.0034, +.0323]. The differences against BGE-small and BGE-M3 fusion were +.0367 [−.0037, +.0807] and +.0278 [−.0062, +.0684]. Native Qwen3 had the highest recall at 50 among the fused profiles by .0008. At 512 dimensions, Qwen3 had the highest measured hard-negative hit rate among the reference rows. No reference profile recovered a warning span at ten, and the Qwen3 fused profiles missed every patient-language and multilingual judged span at ten on development. Those limits keep the smaller 512-dimensional representation experimental. The encoder calculates native vectors once, then narrows and renormalizes for cosine. Width reductions save storage and exact ranking work while retaining native encoder inference.

The Qwen3 reference report is `c084928e98c7f6606908ac83`. It resumed from 4,912 passage hits and generated the remaining 1,750 unique vectors in 4,130.82 elapsed seconds, or .42 vectors/s for the longer tail. Median warm query encoding was 763.30 ms, median exact fused ranking was 17.32 ms at 512 dimensions and process peak was 4.55 GiB. The new comparisons bring the core B1.1 export to 18 runs, 56 rows and 191 paired comparisons. [Inference measurements](INFERENCE_OPTIMIZATION.md)

## All-model replay on source-first questions

All three reference models reused 6,662 passage positions from their completed caches, with zero fresh passage vectors, and evaluated the same 15 separate source-first questions. The shared layout indexes 14 of 15 judged spans. Span checks found zero held-content and restricted-section leakage.

| Source-first reference | Recall at 10 | Recall at 50 | nDCG at 10 |
| --- | ---: | ---: | ---: |
| BM25 | .6071 | .7500 | .5227 |
| BGE-small dense 384 | .7143 | .7857 | .5087 |
| BGE-small RRF 384 | .7857 | .7857 | .5503 |
| BGE-M3 dense 1,024 | .8571 | .8571 | .5823 |
| BGE-M3 RRF 1,024 | .9286 | .9286 | .6119 |
| Qwen3 dense 384 | .6071 | .7857 | .3949 |
| Qwen3 dense 512 | .7143 | .7857 | .4312 |
| Qwen3 dense 1,024 | .7143 | .7857 | .4562 |
| Qwen3 RRF 384 | .7143 | .8571 | .4931 |
| Qwen3 RRF 512 | .7143 | .8571 | .4941 |
| Qwen3 RRF 1,024 | .7143 | .8571 | .5171 |

BGE-M3 RRF led this replay. Its paired nDCG difference versus BGE-small RRF was +.0615 [−.1757, +.2718]. Qwen3 512's difference versus BGE-small RRF was −.0562 [−.1614, +.0434]. Every reference method returned the two warning spans and the one contraindication span at ten. BGE-M3 dense and RRF returned the judged English-language source for all three equivalent query forms. The BGE-small and Qwen3 methods found it for one form. BGE-M3 RRF and BGE-small RRF found the single patient-language case, while the Qwen3 profiles missed it. This design has one translation group, one patient-language case and no adjudicated hard-negative pool. The development and source-first rankings favor different references. [Model decision](EMBEDDING_MODEL_DECISION.md)
