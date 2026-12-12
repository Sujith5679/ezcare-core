# V0.2.2-B1 chunking benchmark

Each chunk references text offsets in one eligible A4-derived section. Each parent stays inside that same section. B1 omits titles and headings from partially restricted documents before ranking or input formatting. It excludes whole documents with any secondary document-level hold or detected published individual narrative, then blocks held sections and descendants within the remaining documents. It checks the original A4 and source-version lineage before materializing any evidence. Table reconstruction stays inside the eligible input snapshot.

| Strategy | Boundary rule |
| --- | --- |
| Fixed | Fill a token budget with adjacent atomic source units. Advance by complete units within the requested overlap. |
| Recursive | Prefer paragraph boundaries and fall back to complete sentence units. |
| Semantic | Compare adjacent source units with a fixed local token-count vector and cosine distance. Split at low-similarity transitions once a minimum chunk size is reached. The boundary rule uses no candidate encoder. |
| Structure | Respect A4 section boundaries, prefer paragraph boundaries, and protect normalized table runs with their local headers and surrounding context. |
| Parent-child | Retrieve a structure-aware child, then add contiguous eligible atomic units inside the section up to the parent budget. |
| Adaptive | Use the source evidence type to choose behavior. Textbooks use structured chunks, short consumer material uses recursive sections, and guideline and research passages prefer parent-child. |

An atomic unit with excessive length is counted and held. The same rule applies to normalized table groups that do not fit intact. Chunking preserves source wording and whitespace within the selected offsets. Protected sentence grouping avoids known abbreviations and preserves adjacent warning qualifiers where detected. Complex tables and source figure holds remain outside automatic reconstruction. Late chunking and production fusion are deferred.

The lexical matrix uses a Unicode token proxy for the 128, 256 and 384 child settings, 0%, 10% and 20% overlaps and 800, 1,000 and 1,200 parent caps. The shared dense comparison uses the same initial source spans for each model and rejects any passage or query that exceeds any actual encoder budget after formatting. Model-specific runs use that model's tokenizer. Long chunks and a 512 setting require explicit model-specific runs. The results record proxy versus verified model token contract, oversize holds, overlap character duplication and maximum lengths. [Measured experiments](BENCHMARK_RESULTS.md)

## Reproduce the finalist chunk tests

Use the isolated `$benchmarkPython` environment from the [startup guide](INGESTION.md#v022-b1-local-retrieval-benchmark). The 256-token Qwen3 command also resumes an interrupted run with the same encoder cache.

```powershell
foreach ($model in @('bge_m3', 'qwen3_embedding')) {
    & $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model $model --sample 100 --shared --max-chunks 48 --max-queries 24 --batch 6 --threads 4 --minutes 15
    & $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model $model --sample 100 --strategy parent_child --size 256 --overlap 10 --parent 800 --max-chunks 48 --max-queries 24 --batch 6 --threads 4 --minutes 15
    & $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model $model --sample 100 --strategy parent_child --size 384 --overlap 10 --parent 1000 --max-chunks 48 --max-queries 24 --batch 6 --threads 4 --minutes 15
}
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model bge_m3 --sample 100 --strategy parent_child --size 512 --overlap 10 --parent 1000 --max-chunks 48 --max-queries 24 --batch 6 --threads 4 --minutes 15
```

