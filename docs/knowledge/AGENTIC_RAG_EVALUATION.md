# V0.2.2-D offline agentic retrieval evaluation

The workflow uses the accepted 200-document B2 manifest and the existing BGE-small model. All relevance judgments are provisional and the evidence remains pending clinical review. The seven D comparisons use the same scoped 22-case fixed suite. Its wording was fixed before scoring, and some span labels originate in C. The current A4 receipt, source version, section, bounds and span hashes control alignment. B1, B1.1 and C report files keep their historical results.

The development comparison uses the existing 65 B1.1 development queries. The development lexical study evaluates the same child spans through plain AND, phrase, weighted OR, focused AND and focused weighted OR. It retains clinical wording and keeps the full original query available to dense search. The PostgreSQL substitutions are new profiles and the archived BM25 is a separate historical comparison. [C results](HYBRID_RETRIEVAL_RESULTS.md) · [B1.1 history](HYBRID_BENCHMARK_RESULTS.md)

## Scope and decision criteria

Compare single-pass exact, adaptive, multi-query, corrective, decomposition, selective MiniLM and the full bounded graph. Report retrieval and evidence aspect coverage independently of graph abstention. A retrieved child counts only when its source and version match a judged span and its coordinates contain that span. Procedures and safety tests exercise ambiguity, emergency scope, untrusted commands, unsupported languages, missing collections, stale manifests, cancellation and time limits separately from rank metrics.

The active manifest and authority are pinned throughout each invocation. Test the eligible ranges against the canonical source pool, then check exact version and offsets for every returned child and parent. Keep outputs pending clinical review and preserve the separate F06 and authorization gates.

## Paired retrieval results

The development pool contained 217 of 219 known spans. The fixed pool contained 16 of 17 known spans across 14 labeled positive requests. The absent fixed span lies inside the protected corneal-abrasion table. Both evaluations verified all **6,678** indexed child slices and found **zero held-content leakage**.

| Fixed profile | Recall@5 | Recall@10 | Recall@50 | nDCG@10 | Aspect coverage@10 | Hard-negative hit@10 | P50 / P95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Single-pass exact | .5357 | .5714 | .7857 | .4155 | .5714 | .1429 | 3.65 / 4.87 s |
| Adaptive | .5357 | .5714 | .7857 | .4155 | .5714 | .1429 | 4.26 / 5.17 s |
| Multi-query alternatives | .5357 | .6071 | .7857 | .4056 | .6071 | .0714 | 4.13 / 6.68 s |
| Corrective search | .5357 | .5714 | .7857 | .3993 | .5714 | .0714 | 4.72 / 5.65 s |
| Independent decomposition | .5000 | .5000 | .7857 | .3561 | .5000 | .0714 | 3.97 / 4.72 s |
| Selective MiniLM 20 | .6071 | .6071 | .7857 | .4705 | .6071 | .1429 | 4.20 / 5.78 s |
| Full bounded graph | .5000 | .5000 | .7857 | .3561 | .5000 | .0714 | 4.08 / 4.70 s |

The fixed multi-query profile ran two corrective alternatives and improved one request at ten. Selective MiniLM reranked nine requests. The full graph ran extra rounds on three requests. Two lost recall at ten and the third tied single-pass exact. Every extra round found new candidates. Candidate growth alone did not indicate relevant progress. All profiles tied at rank 50. The maximum observed full-graph use was three rounds, three formulations and four retrieval invocations. No paired quality run overran its configured deadline.

Each fixed profile returned one of two warning spans, the single contraindication span, and one of two negation spans at ten. The protected table accounts for one unavailable negation span. Multi-query and selective MiniLM recovered .7500 of the required spans on the two multi-evidence questions, compared with .5000 for single-pass exact and .2500 for the full graph. Full-graph rank ten missed the uncertainty span and both multilingual judgments. The mixed-outcomes control uses different studies and populations, so the two span judgments measure coverage and do not establish clinical contradiction.

On development, the full graph raised recall@10 from .0892 to .0933 and nDCG@10 from .0524 to .0540. Recall@50 stayed .2069. The hard-negative hit rate rose from .0333 to .0500. Of the 25 requests with additional rounds, one improved recall@10. Neither profile returned a development warning span at rank ten. Median latency rose from 3.69 s to 4.53 s. Most corrective action was switching to quarter-weight lexical fusion, with one source-linked heading probe.

The fixed full graph reported one retrieved-but-unassessed result, 15 insufficiency outcomes, one clarification for ambiguous PAH, and five unsupported-scope outcomes. The five cover the two non-English requests, patient-specific and emergency scope, and a synthetic instruction override. Patient education and medication scope yielded explicit availability gaps. Thirteen fixed requests exhausted the parent budget at evaluation depth 50, and eleven had an omitted parent with a qualification cue. Peak fixed working sets were 503.2 MiB for the main process and 466.5 MiB for MiniLM.

Retain single-pass exact as the offline reference. Keep the multi-query comparison and selective reranking experimental. The small and provisional gains do not support promoting a model or routing profile. Independent relevance adjudication, clinical review, multilingual coverage, the patient-education evidence gap, F06 and release decisions remain open.

## Lexical failure investigation

| Development lexical path | Empty queries | Recall@10 | Recall@50 | Recall@100 | nDCG@10 | Hard-negative hit@10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Full literal AND | 65 | .0000 | .0000 | .0000 | .0000 | .0000 |
| Full literal phrase | 65 | .0000 | .0000 | .0000 | .0000 | .0000 |
| Original weighted OR | 4 | .0000 | .0183 | .0961 | .0000 | .0000 |
| Focused AND | 63 | .0017 | .0078 | .0078 | .0012 | .0000 |
| Focused weighted OR | 4 | .0861 | .2719 | .4089 | .0541 | .1000 |

The `simple` dictionary preserves original lexemes and common terms. Full-query AND and phrase construction require literal words or positions that the natural-language prompts rarely share with their labeled passages. Weighted OR admitted candidates, but generic question scaffolding received rank contributions alongside clinical terms and could affect header and body score bonuses. Narrowing lexical input to its topic and qualifiers improved this development ranking with the same PostgreSQL parser, title and heading weighting, and verified source spans. Hard-negative hits increased. Keep the focused path targeted and experimental. The archived B1.1 BM25 uses a different ranking formulation and chunk layout, so its metrics are historical context. [PostgreSQL text search](https://www.postgresql.org/docs/17/textsearch-controls.html)

In the current visible corpus, `which` matched 1,278 child bodies and `study` matched 1,439 bodies plus 109 heading assignments. The discriminating terms `Takayasu` and `pulpotomy` each matched one child body. This helps explain the broad weighted-OR competition. It is an aggregate corpus probe and leaves individual relevance judgments unchanged.

## Operational performance and budgets

Two rounds used four synthetic request types per profile and the warmed four-thread BGE-small encoder. The measurements include local socket transport, filesystem verification and concurrent local evaluation load. With eight requests per profile, the nearest-rank P95 is the largest observation.

| Operation | P50 / P95 |
| --- | ---: |
| Single-pass graph end to end | 3.89 / 5.76 s |
| Full bounded graph end to end | 4.91 / 6.84 s |
| Full graph initial authority and inventory | 1.67 / 3.06 s |
| Full graph final authority and snapshot | 1.19 / 1.56 s |
| Full graph retrieval paths | .66 / .83 s |
| Full graph final context | .31 / .44 s |
| Two standalone C requests on the two-part probe | 8.87 / 8.96 s |
| One D invocation with two rounds on that probe | 5.63 / 5.75 s |
| Serial independent SQL reads | 588 / 617 ms |
| Batched independent SQL reads | 448 / 462 ms |
| Two concurrent independent SQL reads | 335 / 348 ms |

The two-request comparison illustrates repeated authority and collection costs. C and D applied their own planning to the two-part probe. For the separate transport comparison, serial, batch and concurrent execution returned identical rankings for the same two reads and snapshot. The active graph reuses an inventory and authority snapshot within a request and retains final revalidation after reconstructing context. It leaves independent search paths sequential by default. A read-only A4 query probe returned identical 200 document hashes, with SQL-only P50 of 6.55 ms for individual lookups and 5.60 ms for a batch. This small isolated difference leaves the existing verification implementation in place.

The narrow, source-filtered HNSW test used three invocations for terminology, HNSW and exact fallback. All used the same filters. The deliberately forced 50 ms overall deadline returned zero passages and recorded a 1,005 ms overrun in synchronous local A4 verification. PostgreSQL statements and their transport use the remaining time, while local verification and embedding observe cancellation at operation boundaries. This preserves fail-closed delivery and makes the deadline a bounded workflow budget with explicit overrun reporting. The separate 50 ms reranking test preserved exact fused order and took 181 ms including worker cleanup. Peak retrieval working set in the performance benchmark was 492.4 MiB.

## Verification

The backend passed 425 tests, including 34 new D cases. The frontend passed 26 Vitest cases, lint, TypeScript and build. Ruff lint and formatting passed. The existing rollback-only SQL fixtures passed against the populated pilot, including actual request-role denials, withdrawals and invalidation. A D fixture changed the snapshot mid-invocation and verified that the graph discarded prior evidence, citations and coverage references. Other fixtures covered graph recursion, restricted-section removal, deadlines, cancellation and zero tracing with tracing enabled in the environment.

The local CLI exercise verified unavailable collections, ambiguous terminology, synthetic prompt injection, budget exhaustion before encoding and a sanitized missing-runtime outcome. The Gateway exercise accepted a registered corrective action and rejected an unregistered one. Unit coverage verified both hooks, no provider retries and zero provider calls for a rejected action identifier. It exercised Contract 0.1 through a fixture provider. All retrieval metrics use deterministic graph planning.

## PowerShell reproduction

Start Docker Desktop and reuse the existing isolated pilot and locked embedding runtime.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
docker start ezcare-b2-pilot
.\.venv\Scripts\ezcare-knowledge.exe pilot graph-gateway-fixture
$env:EZCARE_B1_DLL_DIRECTORY = (Resolve-Path 'local-data/b1-native-runtime').Path
$env:PYTHONIOENCODING = 'utf-8'
$benchmarkPython = '.\tools\embedding-benchmark\.venv\Scripts\python.exe'
& $benchmarkPython scripts/run_embedding_benchmark.py pilot explain-graph 'Find study eligibility in the Takayasu incidence review; also locate randomized design in the adult sotatercept review.' --k 3
& $benchmarkPython scripts/run_embedding_benchmark.py pilot explain-graph 'nursing enteral nutrition' --collection medical_references --source ncbi_bookshelf --hnsw --k 3 --rounds 1
.\.venv\Scripts\ezcare-knowledge.exe pilot adaptive 'Locate references associated with PAH.'
.\.venv\Scripts\ezcare-knowledge.exe pilot corrective 'Find evidence about population constraints.' --invocations 1
& $benchmarkPython scripts/run_embedding_benchmark.py pilot lexical-study
& $benchmarkPython scripts/run_embedding_benchmark.py pilot evaluate-graph --split development --profiles single full
& $benchmarkPython scripts/run_embedding_benchmark.py pilot evaluate-graph --split fixed
& $benchmarkPython scripts/run_embedding_benchmark.py pilot benchmark-graph --rounds 2
```

The run writes `d-development.json`, `d-fixed.json`, `d-lexical.json` and `d-performance.json` under `data/evaluation/retrieval/knowledge_pilot/`. The fixed judgment receipt is `data/evaluation/retrieval/d-fixed-judgments.json`. These files use synthetic prompts and previously eligible medical publications. The rank receipts retain case IDs and scores.

## Implementation files

- `src/ezcare_core/knowledge/agentic/` has the graph, state contracts, planning, request-scoped retrieval, evaluation and fixture-only Gateway adapter.
- `src/ezcare_core/knowledge/pilot_cli.py` registers D commands. `pilot_db.py` adds scoped deadline support to the existing socket SQL transport.
- `tests/test_agentic_retrieval.py` verifies the graph, bounds, fixture Gateway and fail-closed behavior.
- `data/evaluation/retrieval/d-fixed-judgments.json` freezes case text and source spans. `.gitignore` tracks this receipt separately from generated outputs.
- `PLAN.md`, `STATUS.md`, `README.md`, `docs/IMPLEMENTATION.md`, `docs/THREAT_MODEL.md`, `docs/knowledge/INGESTION.md` and the five new D knowledge documents describe the decision, trust boundary and results.
