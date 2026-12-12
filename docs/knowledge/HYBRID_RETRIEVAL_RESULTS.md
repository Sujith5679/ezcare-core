# V0.2.2-C hybrid retrieval results

The offline service ran on the existing **200-document, 6,678-child B2 index** with BGE-small. It calculated only synthetic query vectors. The schema retains 23 private tables. C adds scoped read-only functions to the isolated PostgreSQL instance. The active manifest is `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`. [Database and model boundary](HYBRID_RETRIEVAL_ARCHITECTURE.md)

## Evaluation protocol

C paired every profile within each split using the same query text, active manifest and source content. The 65 B1.1 development queries were reused for exploratory comparisons. Historical B1 and B1.1 held-out results were preserved. Nineteen new source-aligned synthetic questions were fixed separately, with fifteen labeled positive questions. Some fixed queries revisit eligible source families and span topics from prior source-first research. Windows PowerShell damaged two multilingual strings during the initial receipt write. The original Hindi and Tamil wording was restored and the corrected receipt was hashed before the complete fixed evaluation. Independent relevance, translation and clinical review remain outstanding.

The B2 layout differs from B1.1. Before scoring, the runner aligned labels by source document, version, section ordinal and character bounds, checked the frozen C span hashes, and verified all 6,678 child slices and their enclosing parent bounds against current eligible A4 sections. It found zero held-content leakage. On development, 217 of 219 known spans were available as child chunks. The runner keeps unavailable evidence in the known-span denominator. Precision and hard-negative metrics refer to the provided judgments and do not classify every unjudged candidate.

## Development comparison

| Profile | Recall@5 | Recall@10 | Recall@20 | Recall@50 | Recall@100 | Precision@10 | nDCG@10 | MRR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact dense | .0642 | .0892 | .1475 | .2097 | .3494 | .0167 | .0524 | .0658 |
| HNSW dense | .0642 | .0892 | .1475 | .2014 | .3394 | .0167 | .0585 | .0737 |
| PostgreSQL weighted FTS | .0000 | .0000 | .0000 | .0183 | .0961 | .0000 | .0000 | .0037 |
| RRF 60, equal weights, depth 100 | .0350 | .0683 | .1156 | .1828 | .2472 | .0133 | .0365 | .0708 |
| RRF 60, lexical weight 0.25, depth 100 | .0475 | .0919 | .1364 | .2181 | .3394 | .0183 | .0515 | .0725 |
| Parent-span coverage ceiling, equal-weight RRF | .0350 | .0753 | .1239 | .2008 | .2597 | .0167 | .0403 | .0751 |

Literal AND and phrase recovered zero known development spans through rank 100 on these natural-language prompts. Phrase and prefix paths still returned results on targeted lexical smoke queries. The broad weighted lexical profile yielded few judged positives, and equal-weight RRF ranked below dense. Development RRF constants 20 and 100 reached recall@10 of .0503 and .0725, versus .0683 at 60. Depths 20 and 50 with constant 60 reached .0642 and .0475. The smaller lexical weight recovered some dense performance. Exact dense had the highest recall@100.

Equal-weight RRF missed all judged warnings, negations and multilingual spans at rank ten on development. It recovered .2000 of contraindication spans, .0333 of patient-language spans and .3333 on the three provisional conflict questions. Those conflict queries had no query with both required source documents in the top ten. The hard-negative hit rate was .0500 for equal-weight RRF and .0333 for exact dense. The parent upper bound deduplicated identical parents, lowered section redundancy at ten from .1067 to .0483, and did not recover the missed warnings. This ceiling does not include the operational token budget.

## Fixed comparison

Fifteen of 16 known spans were available in children and parents. The missed span is inside the oversized held table from the corneal-abrasion review. Its absence reflects the protected layout. Retrieval never expanded across the held unit.

| Profile | Recall@5 | Recall@10 | Recall@20 | Recall@50 | Recall@100 | Precision@10 | nDCG@10 | MRR |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Exact dense | .5667 | .6333 | .7667 | .8000 | .8000 | .0667 | .4368 | .4072 |
| HNSW dense | .5667 | .6333 | .7667 | .8000 | .8000 | .0667 | .4368 | .4072 |
| PostgreSQL weighted FTS | .0000 | .0000 | .0000 | .0000 | .0667 | .0000 | .0000 | .0010 |
| Equal-weight RRF | .4333 | .5000 | .6333 | .7667 | .8000 | .0533 | .2779 | .2468 |
| With terminology expansion | .4333 | .5000 | .6333 | .7667 | .8000 | .0533 | .2779 | .2468 |
| Collection-aware RRF | .3667 | .4333 | .6333 | .7667 | .8000 | .0467 | .2684 | .2580 |
| RRF with quarter lexical weight | .5000 | .6333 | .7667 | .8000 | .8000 | .0667 | .4318 | .4007 |
| MiniLM 20 | .4333 | .6333 | .6333 | .7667 | .8000 | .0667 | .4833 | .4672 |
| MiniLM 50 | .5000 | .6333 | .7000 | .7667 | .8000 | .0667 | .5031 | .4932 |
| MiniLM 100 | .5000 | .6333 | .7333 | .8000 | .8000 | .0667 | .5031 | .4924 |
| Parent-span coverage ceiling | .4333 | .5000 | .7000 | .7667 | .8000 | .0533 | .2787 | .2498 |

All 1,900 fixed MiniLM query–child pairs fit the complete-pair token limit and received scores. Depths 50 and 100 recovered both fixed warning spans at rank ten. Exact dense, equal-weight RRF and MiniLM 20 recovered one of two. Every dense or fused profile preserved the single known contraindication and found one of two negation spans. MiniLM and dense recovered both uncertainty spans. Equal-weight RRF recovered one. No evaluated profile recovered the English, Hindi or Tamil variant of the multilingual question at ten. No profile recovered both required documents for the paired-evidence question at ten. The fixed suite has no independently adjudicated contradiction pair. The three provisional conflict cases are reported only on development.

An ORPHA lookup and two meanings of PAH produced dictionary results, with zero expansions linked to eligible evidence in the fixed set. No eligible document-level MeSH or publisher synonym association was available in this cohort. The synthetic SQL fixture verified that an eligible exact source identifier can affect lexical ranking and disappears when held. Collection selection returned zero evidence for patient education, medication knowledge and the dictionary-only query. The fictional marker could still receive unjudged dense hits. Returned evidence keeps the `unassessed` adequacy state unless a procedural insufficiency is detected.

Collection availability remained 160 research documents, 36 guidelines and four medical references, with six documents also classified under Indian healthcare. The separate terminology store retained 11,645 Orphadata records and 529 source-provided relationships. Evidence scope is independent of dictionary availability.

Parent expansion added no fixed top-ten recall. It recovered child boundary misses by rank 20 and reduced section redundancy at ten from .1867 to .0933 for equal-weight fusion. Its top-ten hard-negative hit rate rose from .0000 to .0667. MiniLM also raised that rate to .0667. Parent context preserves source qualifications where they fit and can also introduce distracting material.

## Performance and verification

Mean raw HNSW agreement at 100 was 96.55% on the 65 applicable development queries and 96.38% on 16 applicable fixed queries with exact references. This measures neighbor agreement. A targeted nursing query filtered to medical references and NCBI Bookshelf returned 16 HNSW candidates against 100 from exact search. In the latency benchmark, four of eight hybrid requests per execution mode recorded HNSW underfill and invoked exact search with the original filters.

Operational latency used two rounds on the local four-thread BGE-small runtime. The sequential and concurrent columns cover four queries per round, including two narrow scopes and an unavailable collection. The measured component timings include local socket transport and authority checking.

| Component | Sequential P50 / P95, ms | Concurrent P50 / P95, ms |
| --- | ---: | ---: |
| Preprocessing | 0.07 / 0.09 | 0.05 / 0.08 |
| Initial eligibility and collection inventory | 1,054.44 / 1,410.69 | 1,022.33 / 1,107.72 |
| Terminology lookup | 231.97 / 684.15 | 264.92 / 599.53 |
| Query embedding | 16.26 / 18.88 | 17.62 / 18.41 |
| Dense search and any exact fallback | 263.57 / 434.79 | 284.06 / 410.38 |
| Lexical search | 181.17 / 234.25 | 206.24 / 244.82 |
| Fusion | 0.25 / 0.38 | 0.27 / 0.44 |
| Parent context assembly | 157.24 / 277.18 | 161.63 / 240.64 |
| Final eligibility | 761.43 / 1,031.39 | 726.89 / 775.67 |
| **End to end** | **2,677.41 / 3,363.23** | **2,467.58 / 2,638.47** |

Independent dense and lexical execution preserved ranking with two local workers. Eligibility checks dominated this small sample. Exact run timings depend on workstation load, and the nearest-rank P95 is the largest observation at these sample sizes.

| Reranker operation, two calls each | Reranking P50 / P95 | End-to-end P50 / P95 |
| --- | ---: | ---: |
| MiniLM 20, includes one cold worker start | 4.33 / 7.23 s | 7.29 / 10.13 s |
| MiniLM 50, warm worker | 3.61 / 3.66 s | 6.36 / 6.42 s |
| MiniLM 100, warm worker | 7.07 / 7.34 s | 9.92 / 10.25 s |
| Forced 50 ms deadline | .189 / .210 s | 2.76 / 2.79 s |

Both forced timeouts emitted the timeout diagnostic and exactly preserved the fused ordering. Worker dispatch and bounded process cleanup account for elapsed time beyond the configured wait. Peak Windows working sets were 460.6 MiB for the retrieval process and 452.3 MiB for the worker during the performance run. The separate fixed evaluation reached 503.9 MiB in the reranker worker.

Offline regressions passed **391 backend pytest cases**, including 21 C cases, and **26 frontend Vitest cases**. Ruff lint and formatting, frontend lint, TypeScript and build passed. SQL fixtures passed against a fresh replay of all eight migration checksums and the populated pilot. They exercised the actual request-role denials, current-scope metadata, version supersession, privacy holds, withdrawals, invalidated manifests and stale snapshots. CLI smoke verification covered phrase, prefix, multiple collections, ambiguous PAH, unavailable patient education and exact parent reconstruction.

Use exact dense as the offline comparison baseline. Keep quarter-weight lexical fusion as an experimental comparator and MiniLM opt-in. The results leave model selection, independent relevance review, patient-education coverage, clinical suitability and all release gates open.

## PowerShell reproduction

With Docker Desktop running, use the existing local pilot and the locked B1 embedding runtime.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
docker start ezcare-b2-pilot
.\.venv\Scripts\ezcare-knowledge.exe pilot init
$env:EZCARE_B1_DLL_DIRECTORY = (Resolve-Path 'local-data/b1-native-runtime').Path
$env:PYTHONIOENCODING = 'utf-8'
$benchmarkPython = '.\tools\embedding-benchmark\.venv\Scripts\python.exe'
& $benchmarkPython scripts/run_embedding_benchmark.py pilot explain 'pulmonary hypertension without improvement' --k 3 --concurrent
& $benchmarkPython scripts/run_embedding_benchmark.py pilot explain 'nursing enteral nutrition' --collection medical_references --source ncbi_bookshelf --k 3
.\.venv\Scripts\ezcare-knowledge.exe pilot hybrid 'pulmonary arterial hypertension' --dense off --lexical phrase --k 3
.\.venv\Scripts\ezcare-knowledge.exe pilot hybrid 'clinical guideline' --dense off --collection clinical_guidelines --collection indian_healthcare --k 3
.\.venv\Scripts\ezcare-knowledge.exe pilot hybrid 'PAH' --dense off --expand-terms --k 3
.\.venv\Scripts\ezcare-knowledge.exe pilot hybrid 'pulmon*' --dense off --lexical prefix --k 3
& $benchmarkPython scripts/run_embedding_benchmark.py pilot evaluate-hybrid --split development
& $benchmarkPython scripts/run_embedding_benchmark.py pilot evaluate-hybrid --split fixed --with-reranking
& $benchmarkPython scripts/run_embedding_benchmark.py pilot benchmark-hybrid --rounds 2
```

Use `pilot inspect --chunk <child-id>` with a returned child identifier to inspect its parent. Generated `c-development.json`, `c-fixed.json` and `c-performance.json` receipts live under `data/evaluation/retrieval/knowledge_pilot/`. The fixed source-span labels are in `data/evaluation/retrieval/c-fixed-judgments.json`.

## Implementation files

- `src/ezcare_core/knowledge/retrieval/` contains configuration and result contracts, query processing, RRF, the optional reranking worker, orchestration, evaluation and CLI flags.
- `src/ezcare_core/knowledge/pilot_cli.py` and `pilot_db.py` register the new commands and scoped SQL operation. `benchmark_extended.py` shares the complete-pair token check with MiniLM.
- `supabase/migrations/20261212000700_knowledge_hybrid_retrieval.sql` adds the read-only database operation. `supabase/tests/knowledge_pilot.sql` verifies grants and lifecycle boundaries.
- `tests/test_hybrid_retrieval.py` contains offline C regressions. `.gitignore` allows the fixed judgment receipt to be tracked.
- `PLAN.md`, `STATUS.md`, `README.md`, `docs/IMPLEMENTATION.md`, `docs/THREAT_MODEL.md` and `docs/knowledge/INGESTION.md` record the milestone. The architecture, contract and reranking documents describe the local interfaces and restrictions.
