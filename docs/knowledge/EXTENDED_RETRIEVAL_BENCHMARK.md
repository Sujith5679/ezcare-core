# V0.2.2-B1.1 extended local retrieval benchmark

B1 remains an accepted and preserved local experiment. This extension reads the same verified A4 snapshot and applies the same document, section, privacy, license and narrative exclusions. It writes under `data/evaluation/retrieval/extended_benchmark/`. The B1 query set, frozen choices, cache and comparison artifacts remain in their original workspace.

The main layout uses the pinned BGE-M3 tokenizer for a 384-token child, 1,000-token section-local parent and 10% overlap. Passage sizes include tokenizer special tokens. Each candidate retokenizes the entire layout before encoding. A model that would exceed its sequence limit rejects the run. It does not truncate or drop chunks to make a result. Oversize atomic units and tables are counted and held intact. Run-specific counts report eligible and represented sections, child and distinct parent counts, and held units. Recursive, structure-aware, parent-child and adaptive layouts use separate configuration IDs. The shared model comparison uses identical spans. Actual upper bounds and alternate tokenizer comparisons are reported separately.

The separate judgment set uses source-family splits and reserves scarce warning, contraindication, conflict and jurisdiction evidence at the source-alignment stage before ranking. One source family cannot provide judgments in both splits. The search pool remains the whole eligible sample, including all unrelated and ambiguous material. [Judgment review](RETRIEVAL_JUDGMENT_REVIEW.md)

Before ranking, verify exact source versions, sections, span offsets and candidate availability. The reports distinguish absent and eligibility-held synthetic controls, available source spans omitted by chunk boundaries, available spans missing at the evaluated ranks, and spans ranked below top 10. A recorded source-aligned label awaits independent review. Its retrieval score cannot establish clinical correctness or evidence sufficiency.

Selection first requires zero held-content leakage and checks evidence availability, warning and contraindication retrieval, negation, conflicting evidence, population and language slices. Paired recall and nDCG are descriptive when judgments are incomplete. Cost breaks close comparisons only after the measured evidence supports similar retrieval. A provisional result cannot authorize a permanent index. F06 and the clinical, authentication and release gates remain open.

## PowerShell reproduction

From the EzCare workspace, enter the Core directory. Use the pinned B1 artifacts and locked Windows CPU environment already documented in the [B1 setup](INGESTION.md#v022-b1-local-retrieval-benchmark). The following commands use the existing model files.

```powershell
Set-Location '.\ezcare core'
$benchmarkPython = '.\tools\embedding-benchmark\.venv\Scripts\python.exe'
$env:EZCARE_B1_DLL_DIRECTORY = (Resolve-Path 'local-data/b1-native-runtime').Path
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended audit
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 200 --model bge_small --bucket --batch 16 --minutes 40 --rerank 10
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 200 --model lexical --strategy parent_child --size 512 --parent 1000
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 16 --model bge_small --bucket --batch 12 --minutes 35 --rerank 10
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 16 --model bge_m3 --bucket --batch 12 --minutes 35
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 16 --model qwen3_embedding --bucket --batch 12 --minutes 35
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended compare
```

The five development IDs below were frozen before ranking the new holdout. Run the freeze only in a reproduction workspace that has those development reports and lacks `freeze.json`. The frozen file binds the eligibility and judgment hashes, runtime identity and selection policy.

```powershell
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended freeze 1cdd3825c8f0bb1682ed43ad 331fae98a695ad4740343c4a 99e04989aee10ec0ec592e82 9f41c14f7c4abeb2e1a98645 8a96ad1bacff9d8159050040
```

For the held-out replay, add `--split held_out` to the five `run` commands above and run `compare` again. Use the same threads, batch, bucketing and execution settings to resume a dense run. The time budget may change without invalidating committed vectors. The completed freeze permits those five exact configurations. A new configuration requires a fresh recorded evaluation split and freeze. [Experiments and measured results](HYBRID_BENCHMARK_RESULTS.md)

### Larger development continuation

The 200-document BGE-M3 and Qwen3 development trials use the same 6,662 children. The following invocations use the checkpoint configurations tested here. A two-minute budget exercises batch commits. Increase `--minutes` to continue development against the same cache. Based on the matched reference rates, allow roughly 80 minutes for BGE-M3 and 110 minutes for Qwen3 from an empty cache, with variation from passage lengths and other workstation load. The count-only plan uses a separate checkpoint.

The initial two-minute embedding budgets ended with **1,286 new committed BGE-M3 vectors** and **1,110 new committed Qwen3 vectors** and the expected resumable exits. Both caches passed SQLite integrity, vector byte-size and SHA-256 checks. The total command times were 211 and 199 seconds, including corpus verification, layout generation and scoring setup. Length sorting processes shorter passages first. The initial checkpoint rates describe the beginning of each run.

```powershell
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 200 --model bge_m3 --bucket --batch 12 --minutes 2
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended run --sample 200 --model qwen3_embedding --bucket --batch 12 --minutes 2
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended plan --full --minutes 45
```

The completion pass used `--minutes 210` on the two dense runs and `--minutes 355` on the count, with all other settings held constant. Repeat those commands after a timed exit to continue the committed cache. Completion produced both reference results and a count report with `complete: true`. [Exact corpus count](INFERENCE_OPTIMIZATION.md#completed-exact-corpus-count)

## Verification

The offline suite passed **357 pytest tests**, including 11 new extended benchmark cases, and **26 Vitest tests**. Ruff lint and formatting passed across 61 files. Frontend lint and the TypeScript and Vite build passed. Backend tests used fresh Core-local fixture directories because the default Windows temporary path denied access. The benchmark rejected a holdout request for a configuration outside the freeze. The final comparison reports 16 runs, 46 rows and 139 paired comparisons in the extended workspace. The B1 comparison still contains 43 rows.

Completion verification passed **361 pytest tests**, including 15 extended benchmark tests, and **26 Vitest tests**. Ruff lint and formatting passed across 66 files. Frontend lint and the TypeScript and Vite build passed. The added cases cover deep reranking promotion, source abbreviation ambiguity, source-family separation and filtering obsolete or ambiguous licensed aliases. The final export contains 18 runs, 56 rows and 191 paired comparisons. The completed SQLite count and all-model source-first cache reuse were verified separately.

## B1.1 completion protocol

Zero held-content leakage, exact source versions and validated offsets are prerequisites. The three 200-document reference configurations use the same development queries, tokenizer-exact 384 / 1,000 layout and exact local candidate pool. Qwen3 at 512 dimensions leads the experimental shortlist. Compare it with 384 and 1,024 dimensions, BGE-small and BGE-M3 using recall at 10 and 50, nDCG at 10, evidence aspects, warning and contraindication coverage, language slices, hard negatives, latency and resource costs. The five prior frozen evaluations remain the historical holdout. The new experiment must use separately prepared questions and judged source families that were unused by the original development and holdout judgments in this cohort. Prepare and hash their source labels before scoring. Report any human adjudication independently of source-based authoring.

For development comparisons, fix the original 384 / 1,000 layout and measure BM25 against exact licensed term expansion, publisher-defined abbreviations, exact-entity boosts, heading-only weighting, title and heading field weights, lexical decomposition into two bounded evidence requests and lexical warning and contraindication signals. Compare standard RRF rank constant 60 with 20 and 100. Test MiniLM over candidate pools of 10, 20 and 50, measuring recall at 10, warning coverage, skipped overlength pairs, and latency. The final chunk comparison uses the tokenizer-exact Cartesian product of 384 and 512 children with 800 and 1,000 parents. Keep 10% overlap. Evaluate parent coverage and added context separately from rank selection.

A research configuration may advance only when paired results improve passage recall at 10 or nDCG at 10 without reducing recall at 50, judged warning or contraindication coverage, or materially worsening hard-negative ranking. Treat missing safety cases or a paired interval that spans zero as insufficient evidence for promotion. Use cost to choose among comparably supported options. A short independent test can identify regressions. Clinical review, independent relevance verification and meaningful coverage of warning, contraindication, population and language cases are required before recommending full-corpus indexing. Permanent indexing, runtime adoption and B2 require separate owner approval.

The first vocabulary profile emitted zero additional licensed synonyms on development. Before inspecting independent outcomes, the completion protocol registered a separate coverage probe. It allows a verified uppercase acronym from the same pinned Orphadata identifier as an alternate spelling for an unambiguous full-name match. It excludes obsolete records and ambiguous names. Compare the same BM25 and exact-entity methods on both splits and record how many questions actually gain aliases. Treat sparse activation as limited coverage.

The source audit reads the original result and checks exact excerpts against the eligible sample. The ranking and layout commands write separate completion files. They preserve the original holdout and require the source-first cases to reproduce their freeze. After finishing the original development runs, the reference replay loads all three complete vector caches and embeds only the new test queries. Run these commands from Core with the existing benchmark Python and local DLL setup shown above.

```powershell
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete review
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete layouts --split development
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete ranking --split development
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete layouts --split independent
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete ranking --split independent
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete terminology --split development
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete terminology --split independent
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended complete reference --split independent
```

The source-first test is authored from eligible passages in source families absent from the original judgments for this cohort. It has fixed questions and exact offsets in `data/evaluation/retrieval/b11-source-review.json`. The work produced no independent human or clinical adjudication. Reports are under `data/evaluation/retrieval/extended_benchmark/completion/`. [Failure analysis and review queue](RETRIEVAL_FAILURE_ANALYSIS.md)
