# V0.2.2-B1 benchmark results

B1 measures local medical retrieval over A4-approved references on the Windows CPU host described in the [model and runtime specification](EMBEDDING_BENCHMARK.md). Every source stays pending clinical review. The rankings estimate performance against model-independent, source-linked heuristic judgments.

The owner accepted this local benchmark. The follow-up records its experiments, query sets and outcomes separately. [B1.1 extended benchmark](EXTENDED_RETRIEVAL_BENCHMARK.md)

A spot check found incidental individual case descriptions and attributed quotations in otherwise eligible public review material. B1 now rejects records with those signals in the candidate evidence before sampling. The initial exploratory runs were isolated from the active results and their generated vector caches were discarded. This boundary preserves the original material and A4 classifications. The new filter is heuristic and does not prove anonymization.

## Runtime and 100-document pilot

All four candidates loaded the exact verified publisher artifacts and performed offline CPU inference. The supported model artifacts total 4,509,417,424 bytes. The BGE-small package uses 134,410,442 bytes, the two MedCPT encoders together use 877,771,952 bytes, BGE-M3 uses 2,289,765,790 bytes, and Qwen3 uses 1,207,469,240 bytes. The short synthetic repeated-inference probes all had zero observed absolute replay error. [Artifact revisions and runtime](EMBEDDING_BENCHMARK.md)

BGE-M3 also encoded a 1,226-token nonclinical fixture twice in 8.76 seconds. Qwen3 encoded the same fixture at 793 tokenizer-specific tokens twice in 9.27 seconds. Both returned finite 1,024-dimensional unit vectors with zero observed replay error. These runs verify longer inputs on the local CPU within the tested ranges.

Sample `dc05ac5697f5b82802df5b32` contains 100 documents and 1,911 eligible sections. The shared pilot ranks 128 passages across all 100 documents with a 128-token proxy budget, 10% overlap, 24 development queries and 16 known-positive queries. The matching inputs passed all actual tokenizer limits. Dense rows use four CPU threads and batches of eight. Search p95 measures ranking over precomputed vectors. Warm query p50 and p95 include encoding in eight direct measurements. Passage rate includes cold load and checkpoint work. One duplicate input in each dense run reused a batch or cache vector.

| Model | Dimensions | Passage recall@10 | Document recall@10 | nDCG@10 | MRR | Hard-negative hit@10 | Passage vectors/s | Query p50/p95, ms | Search p95, ms | Peak working set, GiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25 | — | .1287 | .3142 | .1348 | .2083 | .2500 | — | — | .164 | .145 |
| BGE-small with cosine | 384 | .1235 | .3583 | .1292 | .2775 | .3125 | 23.84 | 20.3 / 23.2 | .086 | .745 |
| MedCPT with inner product | 768 | .0974 | .3866 | .0885 | .1314 | .2500 | 7.97 | 40.1 / 57.5 | .096 | 1.021 |
| BGE-M3 dense with cosine | 1,024 | .1599 | .4832 | .1982 | .3854 | .3750 | 1.50 | 62.6 / 94.3 | .105 | 1.950 |
| Qwen3 with cosine | 1,024 | .1443 | .5001 | .1710 | .3354 | .2500 | 1.00 | 379.0 / 577.9 | .060 | 3.933 |

The three English patient-language probes gave passage nDCG@10 of .2079 for BGE-small, .0864 for MedCPT, .2370 for BGE-M3 and .2612 for native Qwen3. For the three biomedical probes, these values were .1162, .1022, .3345 and .2591. BGE-M3 and Qwen3 ranked known evidence for Hindi questions with nDCG@10 of .1995 and .1280, based on two known-positive queries. The English-focused encoders scored zero on those Hindi queries. All four models scored zero on the pilot's single warning query, single population query and two negation or uncertainty queries. Each run passed the selected chunk and parent integrity checks, with zero observed held-section leakage. The small subsets and heuristic labels give these differences substantial uncertainty.

### Qwen3 pilot dimension comparison

Each row reuses the same 1,024-dimensional native embeddings, keeps the configured prefix and re-normalizes it before exact cosine ranking. The vector payload is float32 for 128 passages. The measured SQLite passage cache was 610,304 bytes and stored the native vectors once. Search measurements are sub-millisecond at this scale and variable across runs.

| Dimensions | Passage recall@10 | nDCG@10 | Search p95, ms | Vector payload, KiB |
| ---: | ---: | ---: | ---: | ---: |
| 256 | .1339 | .1644 | .071 | 128 |
| 384 | .1339 | .1619 | .060 | 192 |
| 512 | .1339 | .1729 | .065 | 256 |
| 768 | .1443 | .1691 | .071 | 384 |
| 1,024 | .1443 | .1710 | .060 | 512 |

## 1,000-document sample

Seed `20261211` selected sample `7cc89c9834fff684fb78d5e1`, with 14,805 eligible sections and 28,205,728 source characters. The sample spans 191 publishers and 31 medical domains, with 29 India-tagged records, 534 records with tables, and 663 partially restricted records. Among the 25,595 records passing the A4 metadata gates, the selector screened as many as needed to fill the sample. It excluded 192 detected individual narratives or quotations and one record that had no other usable payload.

| Coverage axis | Records |
| --- | --- |
| Source | 984 PMC, 6 Europe PMC, 10 Bookshelf |
| Evidence type | 402 reviews, 286 systematic reviews, 222 meta-analyses, 80 guidelines, 10 nursing textbook records |
| Intended audience | 990 clinicians and researchers, 10 nursing learners and educators |
| Source format | 990 JATS XML, 8 BITS chapters, 2 book-level archive receipts |
| Eligible structure length | 139 short, 552 medium, 309 long |
| Date band | 220 from 2016–2022, 755 from 2023 onward, 25 unknown |

No consumer education qualified, so the patient-language probes retrieve mostly material written for clinicians, researchers and students. The 272 synthetic queries include 190 development cases with 175 known positives, 7 unjudged and 8 fictional controls. The 82 held-out cases have 68 known positives, 10 unjudged and 4 fictional controls. There are 420 judged development document IDs and 125 judged held-out IDs, with no overlap. Both query splits search the same eligible corpus. [Judgment design](RETRIEVAL_EVALUATION.md)

## Lexical chunking comparison

Independent BM25 tested all six strategies over every eligible section of the 1,000 selected documents. Child and parent capacities use the Unicode token proxy. The 12 development configurations all scored the same 190 queries. Metrics award credit once per source span, even when multiple overlapping chunks contain it.

| Strategy | Child | Overlap | Parent | Chunks | Passage recall@10 | nDCG@10 | Parent aspect@10 | Chunking, s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed | 256 | 10% | — | 31,638 | .0554 | .0475 | .2171 | 5.45 |
| Recursive | 256 | 10% | — | 31,638 | .0554 | .0475 | .2171 | 5.47 |
| Semantic | 256 | 10% | — | 36,012 | .0454 | .0412 | .1857 | 6.91 |
| Structure | 256 | 10% | — | 31,638 | .0554 | .0475 | .2171 | 5.29 |
| Parent-child | 256 | 10% | 1,000 | 31,638 | .0554 | .0475 | .2714 | 5.57 |
| Adaptive | 256 | 10% | up to 1,000 | 31,638 | .0554 | .0475 | .2714 | 5.59 |
| Parent-child | 128 | 10% | 1,000 | 50,939 | .0423 | .0358 | .2486 | 5.79 |
| Parent-child | 384 | 10% | 1,000 | 30,118 | .0594 | .0511 | .2629 | 5.31 |
| Parent-child | 256 | 0% | 1,000 | 27,867 | .0535 | .0454 | .2657 | 5.48 |
| Parent-child | 256 | 20% | 1,000 | 42,538 | .0473 | .0411 | .2314 | 5.58 |
| Parent-child | 256 | 10% | 800 | 31,638 | .0554 | .0475 | .2714 | 5.60 |
| Parent-child | 256 | 10% | 1,200 | 31,638 | .0554 | .0475 | .2714 | 5.34 |

The 384-child lexical run `65ae4efcb6b78c468e59a19c` had the strongest development passage nDCG@10. It reached .1737 document recall@10, .0720 section recall@10, .0887 MRR and .3543 hit@20. Parent expansion raised its aspect coverage@10 from .2086 to .2629 and added a mean 11,863 characters at top 10. The 256-child parent configuration had slightly higher parent aspect coverage. Search p50 was 43.32 ms and p95 was 60.63 ms for the 384-child run. Its 30,118 chunks averaged 171.69 proxy tokens, with 1,551,774 overlapping characters. It held 77 oversized non-table units and 260 oversized table groups intact, and emitted 158 table chunks. Every ranked chunk and parent passed the span checks, with zero observed held-content leakage in all 12 runs. These data describe lexical ranking over source sections. They are separate from model-specific token budgets and dense comparisons.

At a 256-token child target, parents of 800, 1,000 and 1,200 achieved the same .2714 aspect coverage. They added means of 14,567, 17,053 and 19,240 characters at top 10. The larger parent caps add context without increasing these known aspects in the measured lexical run. The 20% overlap setting also increased the child count to 42,538 while reducing passage recall relative to 10% overlap.

The full 384-child lexical candidate pool contained at least one known span for all 175 judged development queries and supported a mean attainable passage recall of .9715. The bounded dense scale pool uses one child per document. It contained at least one known span for 30 of its 40 judged queries and had an attainable recall of .1732 before ranking. It contained a known warning span for only one of five warning probes and a negation or uncertainty span for two of five. These are pool coverage limits, so low capped-run recall can reflect missing eligible chunks as well as ranking errors. Separate full-pool and matched capped baselines are essential for interpretation.

## Four-way dense comparison on the 1,000-document sample

All four official candidates used the same 1,000 eligible structure-aware child spans and 48 development queries, including 40 known-positive queries and eight fictional controls. All four run reports have input digest `5474bcf567ab8e2082814f33c42afd0c50c14aa4b95c74e5fa2f2386299602ff`. The 128-token proxy target produced maximum formatted subword lengths of 211 for BGE-small, 186 for MedCPT, 216 for BGE-M3 and 196 for Qwen. No candidate exceeded its tokenizer limits. BM25 ranked the same spans for the matched comparison. The four CPU runs each reused 101 passage vectors and encoded 899 fresh ones in batches of 16 with four threads.

| Model and scoring | Passage recall@10 | Section recall@10 | Document recall@10 | nDCG@10 | MRR | Hard-negative hit@10 | Aspect coverage@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched BM25 | .0537 | .0621 | .1251 | .0777 | .2015 | .2500 | .3750 |
| BGE-small 384 cosine | .0589 | .0685 | .1582 | .0825 | .2033 | .0500 | .3250 |
| MedCPT 768 inner product | .0492 | .0555 | .1181 | .0608 | .1562 | .0750 | .3875 |
| BGE-M3 1,024 dense cosine | .0785 | .0908 | .1666 | .1108 | .2576 | .1500 | .4625 |
| Qwen3 1,024 cosine | .0785 | .0879 | .1898 | .1012 | .2366 | .1500 | .4625 |

| Model | Cold model load, s | Fresh passages/s | Warm query p50/p95, ms | Search p50/p95, ms | Peak process working set, GiB | Passage cache, bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched BM25 | — | — | — | .753 / 1.142 | .203 | — |
| BGE-small | .324 | 19.80 | 15.08 / 19.55 | .118 / .156 | .916 | 2,252,800 |
| MedCPT | .614 article, .533 query | 6.80 | 35.91 / 64.59 | .191 / .274 | 1.266 | 4,407,296 |
| BGE-M3 | 3.949 | 1.34 | 66.66 / 97.79 | .239 / .314 | 2.219 | 4,935,680 |
| Qwen3 native | 1.989 | 1.14 | 348.61 / 453.12 | .263 / .396 | 4.024 | 4,935,680 |

Passage throughput uses fresh vectors divided by the total passage stage, including model load and checkpoint work. Search latency covers exact ranking after embeddings exist. Cold load includes pinned-weight verification. The native dense runs used about 3.16, 3.61, 3.78 and 3.84 logical cores' worth of process CPU time on average, in table order. The peak working set is per process. Search p95 on the tiny exact index is sensitive to timing noise and says little about a future corpus-scale search index.

### Medical, patient-language and safety observations

Each category below has five known-positive development queries. All values are nDCG@10 against the same 1,000 spans.

| Category | BM25 | BGE-small | MedCPT | BGE-M3 | Qwen3 1,024 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Biomedical | .0613 | .0817 | .0977 | .1713 | .1086 |
| English patient-language | .0660 | .0600 | .0753 | .0869 | .0909 |
| Hindi patient-language | .0000 | .0000 | .0000 | .0806 | .0817 |
| India | .1816 | .1578 | .1394 | .1907 | .2129 |
| Multi-evidence | .2060 | .1953 | .0509 | .2390 | .1304 |
| Negation or uncertainty | .0278 | .0587 | .0800 | .0847 | .0440 |
| Population | .0509 | .0000 | .0147 | .0000 | .0139 |
| Warning | .0283 | .1061 | .0283 | .0334 | .1273 |

For the 34 queries with known guideline spans, macro passage recall@10 was .0964 for BGE-small, .0564 for MedCPT, .0539 for BGE-M3 and .0980 for native Qwen. BGE-M3 led on the 33 queries with known meta-analysis spans at .1697. None recovered a judged textbook span in the four relevant queries. Wider all-section evaluation and source-level judgment review are needed to establish whether these patterns transfer.

On the same inputs, MedCPT's published inner product scored .0608 nDCG@10, compared with .0477 for cosine and .0474 for raw Euclidean distance. Passage recall@10 was .0492, .0305 and .0305, respectively. Both alternatives reused all 1,000 passage vectors. The three normalized model families use cosine. Inner product and Euclidean distance yield equivalent rankings on ideal unit vectors, apart from ties and numerical rounding, so redundant model runs were avoided.

The synthetic controls received ranked passages from every model. BGE-small control top scores of .6115–.6290 overlap its .5585–.7688 positive-query range. Qwen control scores of .4382–.4657 overlap its .4229–.6780 positive range. Similarity alone cannot determine evidence adequacy or justify a shared abstention cutoff. The measured risks include incidental term matches, incomplete warning and population coverage and ranking of hard negatives. Every checked shared span had zero observed held-content leakage.

### Qwen3 dimensions on the 1,000-document sample

These values reuse the native vectors, with a separate exact cosine search per re-normalized width. Reducing dimensions cuts raw vector payload. It leaves the measured model inference work the same. The native passage cache stayed at 4,935,680 bytes.

| Dimensions | Passage recall@10 | nDCG@10 | Hard-negative hit@10 | Exact search p50/p95, ms | Float32 payload, bytes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 256 | .0626 | .0752 | .1000 | .120 / .153 | 1,024,000 |
| 384 | .0743 | .0956 | .1000 | .140 / .188 | 1,536,000 |
| 512 | .0701 | .0957 | .1000 | .220 / .264 | 2,048,000 |
| 768 | .0701 | .0945 | .1250 | .311 / .619 | 3,072,000 |
| 1,024 | .0785 | .1012 | .1500 | .263 / .396 | 4,096,000 |

The development finalists are BGE-M3 and Qwen3 by native-width ranking. The development nDCG@10 difference of .0096 in BGE-M3's favor has an exploratory paired 95% interval of −.0270 to .0443 over 40 known-positive queries. The held-out comparison includes Qwen at 384 dimensions because it cuts vector payload by 62.5% with a .0056 lower development nDCG@10. This shortlist treats the small differences as uncertain and keeps the rare safety slices visible.

## Finalist chunk experiments

Both finalists ranked one child each from the same 48 documents in the 100-document pilot. They used the same 24 development queries with 16 known positives, native 1,024-dimensional vectors, batches of six and 10% overlap. The structure-aware 128-child reference uses the shared token proxy. Parent-child runs apply the selected model's exact tokenizer to children and parents. These are small development experiments. The matched large held-out comparison retains the independently frozen shared-span configuration.

| Model | Child and parent strategy | Mean counted child tokens | Largest formatted child | Passage recall@10 | nDCG@10 | Child / parent aspect@10 | Chunk preparation, s | Fresh passage stage, s / vectors |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BGE-M3 | Structure 128 | 107.40 | 173 | .0990 | .1341 | .3750 / .3750 | 6.33 | cache hit |
| BGE-M3 | Parent-child 256 / 800 | 220.31 | 256 | .1115 | .1373 | .4375 / .5313 | 39.18 | 37.62 / 44 |
| BGE-M3 | Parent-child 384 / 1,000 | 306.27 | 382 | .1333 | .1804 | .5313 / .5313 | 37.83 | 53.43 / 38 |
| BGE-M3 | Parent-child 512 / 1,000 | 374.81 | 511 | .1333 | .1929 | .5313 / .5313 | 36.10 | 50.84 / 28 |
| Qwen3 | Structure 128 | 107.40 | 153 | .1042 | .1365 | .3750 / .3750 | 6.53 | cache hit |
| Qwen3 | Parent-child 256 / 800 | 211.65 | 256 | .1104 | .1559 | .4063 / .4688 | 126.04 | 41.68 / 29 |
| Qwen3 | Parent-child 384 / 1,000 | 284.52 | 382 | .1281 | .1793 | .4688 / .4688 | 101.01 | 81.14 / 44 |

BGE-M3's 512 setting improved nDCG@10 over 384 in this subset, with equal passage recall and known evidence aspect coverage. It used more tokens per child and took about 1.82 seconds per fresh vector against 1.41 seconds at 384. Cache reuse differed between rows. BGE-M3 parent expansion raised aspect coverage from .4375 to .5313 for the 256 children. The same metric did not increase with parent expansion at 384 and 512 for these 16 queries. The full lexical data showed a parent-expansion benefit at 384, so the observed value of expansion depends on what the child index already captures.

The Qwen 256-child run hit its time budget after the workstation suspended. Replaying the same development command completed with 19 cache hits and 29 fresh vectors. The recorded passage-stage time covers the resumed run. This replay did not change the already frozen held-out choices.

## Frozen held-out results

The full lexical holdout ran on 30,118 children and all 82 held-out queries, with 68 known positives. It achieved .0427 passage recall@10, .1184 document recall@10 and .0339 nDCG@10. Parent expansion raised aspect coverage from .1544 to .1985. The lexical candidate pool and query count differ from the dense holdout.

The dense finalists used the same 1,000 passages and 48 held-out queries, with 41 known positives, three unjudged cases and four fictional controls. The shared query and passage digest was `1fbc6d4cbf251e06af8980c0253f36cb86c78c7d1f7cd8239ffd26de93681a47`. Both models reused all 1,000 passage embeddings. Only 26 of 41 positive queries had a known span in the bounded candidate pool. The attainable mean passage recall before ranking was .1490.

| Frozen dense result | Passage recall@10 | Section recall@10 | Document recall@10 | nDCG@10 | MRR | Aspect coverage@10 | Hard-negative hit@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BGE-M3 1,024 cosine | .0660 | .0769 | .2411 | .0700 | .1684 | .3780 | .1951 |
| Qwen3 1,024 cosine | .0744 | .0922 | .2506 | .0792 | .1751 | .4146 | .1951 |
| Qwen3 384 cosine | .0679 | .0786 | .2289 | .0751 | .1927 | .3537 | .1707 |

| Held-out category | Known positives | BGE-M3 nDCG@10 | Qwen3 1,024 nDCG@10 | Qwen3 384 nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| Biomedical | 8 | .0786 | .1057 | .0858 |
| English patient-language | 8 | .1129 | .1209 | .1335 |
| Hindi patient-language | 3 | .0537 | .0284 | .0506 |
| Multi-evidence | 3 | .1416 | .2163 | .1416 |
| Negation or uncertainty | 6 | .0588 | .0621 | .0705 |
| Population | 7 | .0572 | .0466 | .0466 |
| Warning | 6 | .0000 | .0000 | .0000 |

The small Hindi and multi-evidence subsets and the absence of a dedicated India category in this held-out split limit those comparisons. The dense candidate pool contained no known warning span for any of the six warning queries, and the models retrieved known hard negatives for five warnings with BGE-M3 and four with each Qwen width. The full lexical pool did contain warning spans and reached .1200 warning passage recall@10. The dense failure combines insufficient candidate coverage and hard-negative ranking. Its numbers cannot distinguish a clinically safer model.

The held-out paired bootstrap used 2,000 query-level resamples with seed `20261211`. Native Qwen's nDCG@10 advantage over BGE-M3 was .0091, with a 95% interval from −.0103 to .0304. Native Qwen's advantage over Qwen 384 was .0040, with an interval from −.0122 to .0189. Both include zero. These exploratory intervals reflect the judged queries and do not account for incompleteness or related templates.

## Reproduction and local outputs

The runner emits configuration JSON, source offsets, judgment and integrity reports, exact ranked-result JSON, and `data/evaluation/retrieval/embedding_benchmark/reports/comparison.csv`. Model artifacts live under `data/models/embeddings/`. The generated files are ignored by Git. Model weights, evidence bodies and vectors are unnecessary for reviewing the tracked methods or running the fixture tests. [Startup, execution and resume commands](INGESTION.md#v022-b1-local-retrieval-benchmark)

The final export contains 43 verified result rows, with 15 BM25 and 28 dense configurations. Each JSON record has a matching CSV row, a recomputed configuration ID and a corresponding span record. Every run passed document and section checks, with zero reported held-content leakage across the measured spans. The four real model smoke reports are separate. The default regression checks passed 346 pytest cases and 26 Vitest cases. Ruff, the isolated uv lock check, ESLint, TypeScript and the frontend build also passed. Larger 768- and 1,024-token child experiments, sparse or multi-vector BGE-M3, quantization, and full-corpus indexing remain outside these measurements. [Embedding decision](EMBEDDING_MODEL_DECISION.md)
