# B1.1 local inference optimization

This milestone reuses the locked Windows x64 Python 3.13 benchmark environment and the pinned BGE-small, BGE-M3, Qwen3 and MedCPT artifacts from B1. Stable length sorting reduces padding and restores results to each input's original position. Changing the execution profile, thread count, batch size or bucket setting changes the extended vector cache identity. Numeric output validation, exact input token checks, batch commit integrity and resume behavior continue to apply. Timing experiments bypass the cache, compare against the original four-thread float32 configuration and use the same representative passages and queries within each pair. Process memory is cumulative high-water within each optimization run.

The implementation compares the ONNX Runtime extended graph optimizer for BGE-M3 and dynamic PyTorch INT8 linear layers for Torch encoders. It measures throughput, warm query latency, cold load, numeric deltas, agreement of the top-10 set and ranking metrics on the identical candidates. An optimization remains experimental when ranking, safety slice, or resource evidence is inadequate. The separate OpenVINO runtime uses the existing pinned BGE-M3 graph. Local support depends on the verified package and Intel driver. The pinned CPU environment supplies CPU inference. [ONNX Runtime thread management](https://onnxruntime.ai/docs/performance/tune-performance/threading.html) · [OpenVINO release system requirements](https://docs.openvino.ai/2026/about-openvino/release-notes-openvino/system-requirements.html)

```powershell
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model bge_small --bucket --batch 16 --threads 4 --minutes 8
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model bge_small --bucket --batch 16 --threads 2 --minutes 8
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model bge_m3 --execution ort_extended --bucket --batch 8 --threads 4 --minutes 12
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model qwen3_embedding --execution torch_int8 --bucket --batch 8 --threads 4 --minutes 12
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended plan --full --minutes 24
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended plan --full --minutes 45
```

The count-only command traverses the verified metadata and eligible sections with the actual selected tokenizer, writes per-document counts to an ignored SQLite file and resumes from those counts. It generates zero embeddings. The `complete` value distinguishes a finished corpus traversal from a checkpoint and preserves that denominator when making projections. Elapsed embed time and aggregate CPU time are separate measures. PostgreSQL and search-index sizing are estimates until a separately authorized storage prototype is evaluated. [Runtime measured results](HYBRID_BENCHMARK_RESULTS.md)

## Exact count checkpoint and resource projection

Two timed count-only passes used the pinned BGE-M3 tokenizer, 384-token children, 1,000-token parents and 10% overlap. They scanned **5,859 of 25,595** metadata-eligible records in 4,156.81 elapsed seconds total. After section and individual-narrative checks, 4,966 records retained usable evidence across 69,568 sections, 153,836 children and 88,351 distinct parents. The runs held 1,771 oversized tables and 757 atomic prose units. They computed zero embeddings. The checkpoint reports `complete: false`. Running the same command resumes the remaining metadata records.

Weighting the measured per-record counts by the full A4 publication-type totals gives a provisional sizing scenario of approximately **21,942 eligible records, 305,988 sections, 675,153 children and 386,652 parents**. The source-family mix and length variation can make this projection differ from the eventual exact traversal. The resource figures describe that scenario. Only children carry vectors.

| Resource estimate | 384 dimensions | 1,024 dimensions |
| --- | ---: | ---: |
| Raw float32 payload | .97 GiB | 2.58 GiB |
| PostgreSQL child table planning range | 1.16–1.41 GiB | 2.93–3.43 GiB |
| Separate HNSW storage estimate | 1.24–1.89 GiB | 3.02–3.98 GiB |

The table budget adds 128–256 bytes of locator and row overhead per child and reserves 10–25% for page overhead. The index budget allows 256–768 bytes per vector for graph and node data plus 10–30% overhead. These are budgets, derived from pgvector's documented `4 × dimensions + 8`-byte base type. Actual PostgreSQL and HNSW size depend on layout, parameters, data and page utilization. Parent text, lexical indexes, backups, WAL and construction memory are additional. [pgvector storage and indexing](https://github.com/pgvector/pgvector#vector-type)

The elapsed estimate divides projected children by fresh vectors per second. The CPU-core estimate multiplies elapsed hours by the measured process CPU seconds per elapsed second. Both use the observed passage lengths and are approximate. The 200-document and 16-document samples have different length distributions. The 64-passage probes show the effect of batching on the same passages.

| Measured rate applied to 675,153 vectors | Vectors/s | Elapsed hours | Aggregate CPU-core hours |
| --- | ---: | ---: | ---: |
| BGE-small reference, 64-passage probe | 10.45 | 18.0 | 67 |
| BGE-small bucketed, four threads, same probe | 17.33 | 10.8 | 41 |
| BGE-small bucketed, two threads, same probe | 14.05 | 13.3 | 26 |
| BGE-small bucketed, 200 documents | 16.25 | 11.5 | approximately 49 |
| BGE-M3 unbucketed reference, 64-passage probe | .83 | 225.9 | 832 |
| BGE-M3 ONNX Extended and bucketed, same probe | 1.52 | 123.4 | 445 |
| BGE-M3 OpenVINO CPU and bucketed, 64-passage probe | 1.99 | 94.4 | 320 |
| BGE-M3 OpenVINO Iris Xe and bucketed, 64-passage probe | 2.92 | 64.3 | 99 host CPU-core hours |
| BGE-M3 reference bucketed, 16 documents | 1.44 | 130.2 | approximately 487 |
| Qwen3 reference bucketed, 16 documents | 1.05 | 178.6 | approximately 667 |

The three larger-run CPU figures include evaluation overhead. They conservatively approximate the embedding workload using the measured process CPU time. Index construction, retries and production resource isolation are outside these estimates.

During completion, an exact count-kernel probe ran the same 12 eligible documents through one and three threads. Child locators and count statistics matched for every document. The one-thread pass took 6.44 seconds and the three-thread pass took 7.26 seconds while other benchmarks were active. The corpus traversal kept its existing single-worker implementation and checkpoint.

## Completed exact corpus count

The resumed plan finished all **25,595 metadata-eligible records** using the pinned BGE-M3 tokenizer, 384-token children, 1,000-token section-local parents and 10% overlap. **21,925 documents** retained evidence across **316,132 eligible sections**, yielding **692,787 child chunks** and **396,032 parent spans**. Counted children contain 137,453,300 tokens. The plan held 10,798 oversized table units and 4,236 oversized prose units. It generated **zero embeddings**. The final pass processed the remaining 7,029 records in 4,627.34 elapsed seconds. The SQLite recount matched the report and its integrity check passed. `data/evaluation/retrieval/extended_benchmark/plans/11fe39573b4a5cc122804e4b.json` records `complete: true`. The earlier checkpoint and projection above document the state before the exact count completed.

| Storage derived from 692,787 children | 384 dimensions | 512 dimensions | 1,024 dimensions |
| --- | ---: | ---: | ---: |
| Raw float32 vectors | .99 GiB | 1.32 GiB | 2.64 GiB |
| PostgreSQL child table planning range | 1.19–1.45 GiB | 1.55–1.86 GiB | 3.00–3.52 GiB |
| Separate HNSW storage estimate | 1.28–1.94 GiB | 1.64–2.37 GiB | 3.09–4.09 GiB |

These estimates use the same row and page assumptions as the prior projection. Parent text and locators, lexical indexes, backups, WAL and construction memory are additional. A storage prototype still requires its own authorization. [pgvector vector storage](https://github.com/pgvector/pgvector#vector-type)

| Runtime reference applied to the exact count | Observed fresh vectors/s | Estimated elapsed hours | Estimated aggregate CPU-core hours | Measured 200-document process peak |
| --- | ---: | ---: | ---: | ---: |
| BGE-small bucketed, full-pool fresh pass | 16.25 | 11.8 | 43 | .72 GiB |
| BGE-M3 bucketed, 16-document rate to longer 200-document continuation | 1.44 to .93 | 133.6–207.6 | 500–783 | 2.37 GiB |
| Qwen3 bucketed, 16-document rate to longer 200-document continuation | 1.05 to .42 | 183.3–454.3 | 685–1,767 | 4.55 GiB |

These are two workload scenarios for each larger encoder. The 16-document rates cover a different token-length mix. The resumed 200-document rates emphasize the longer tail and include workstation contention. They differ from an end-to-end full-corpus timing. Aggregate CPU-core hours weight elapsed estimates by the observed process CPU-to-wall ratio. Peak memory figures come from the local sample runs. The bounded BGE-M3 Iris Xe result projects 66 elapsed hours and 102 host CPU-core hours, with GPU compute time excluded from that CPU estimate. Its accuracy check covered 64 passages, so it stays an experimental upper-throughput scenario. Narrower Qwen3 output lowers stored bytes and search arithmetic while retaining the same encoder runtime. [Matched retrieval results](HYBRID_BENCHMARK_RESULTS.md)

## Matched timing probes

Each row compares 64 sampled passages and up to 24 development queries against the unbucketed four-thread reference for that encoder. Throughput uses passage encoding time. Memory values are successive process peaks and include loaded runtime state from the reference. The four-thread BGE-small pass reduced padded positions from 21,368 to 13,216, while the BGE-M3 ONNX pass reduced them from 23,016 to 12,376. Model input token counts stayed fixed. The ONNX row changes both batching and graph optimization, so it measures the gain of the combined configuration.

| Candidate profile | Reference → candidate vectors/s | Warm query p50 ms | Cold passage model load s | Process peak GiB | Top-10 set agreement | Max absolute passage delta |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BGE-small, sorted batch 16, four threads | 10.45 → 17.33 | 16.93 → 17.48 | .35 → .18 | .55 → .59 | 1.000 | 1.53e−7 |
| BGE-small, sorted batch 16, two threads | 10.35 → 14.05 | 17.25 → 20.95 | .31 → .21 | .55 → .59 | 1.000 | 1.53e−7 |
| BGE-M3, ONNX Extended, sorted batch 8, four threads | .83 → 1.52 | 63.33 → 60.80 | 4.13 → 3.75 | 1.99 → 2.00 | 1.000 | 1.53e−6 |
| BGE-M3, OpenVINO CPU FP32 hint, sorted batch 8, four threads | .74 → 1.99 | 85.37 → 49.49 | 3.78 → 4.47 | 1.99 → 4.24 | 1.000 | 1.65e−6 |
| BGE-M3, OpenVINO Iris Xe FP16 hint, sorted batch 8 | .77 → 2.92 | 60.85 → 47.64 | 3.86 → 12.40 | 1.99 → 3.58 | 1.000 | 1.65e−3 |
| Qwen3, PyTorch oneDNN INT8, sorted batch 8 | .57 → 1.30 | 349.08 → 110.54 | 2.03 → 21.83 | 3.67 → 4.38 | .629 | 2.26e−1 |

The BGE-small and BGE-M3 probes preserved recall@10 and nDCG@10. Negation passage recall@10 stayed .8333 and warning recall@10 stayed zero. The equal warning result provides no evidence of adequate warning ranking. The four-thread BGE-small profile provides the highest throughput measured for that encoder in these probes. The two-thread profile uses fewer aggregate CPU-core hours at a longer elapsed time. The Iris Xe result includes padding the sequence width to a multiple of 32, 13,056 padded positions in total. Its peak measures the host process working set only. The projected core hours exclude GPU execution time. The larger numerical difference and limited ranking sample keep this profile experimental.

Windows PyTorch 2.10.0+cpu exposes oneDNN alone. The first Qwen3 INT8 attempt stopped at the unsupported x86 engine. The revised probe records the selected engine in the vector identity and ran through oneDNN. Passage recall@10 fell from .2500 to .2250 and nDCG@10 from .1096 to .1006. Negation recall@10 rose from .6667 to .8333, while warning recall@10 stayed zero. The numerical and top-10 changes are too large to use this profile as an equivalent Qwen3 configuration. Keep Qwen3 on its float32 reference for comparative ranking.

## OpenVINO probe

The owner authorized the separate 128 MiB runtime probe. Two official Windows Python 3.13 wheels totaling 84,989,589 bytes passed the hashes in `tools/embedding-benchmark/openvino-requirements.txt`. The installation uses the existing benchmark NumPy and leaves both existing dependency locks intact. Device discovery detected the i5-1135G7 CPU and the Intel Iris Xe integrated GPU. Both devices compiled the already pinned BGE-M3 ONNX graph and returned repeatable finite synthetic embeddings of shape 2 × 1,024. CPU graph load took 8.47s and GPU graph load took 23.14s. These smoke timings cover loading and very short inputs. The CPU probe uses an FP32 hint and the GPU probe uses an FP16 hint, with float32 normalization on output. GPU shared memory is separate from process working-set reporting. The optional launcher denies Python network operations for these runs.

```powershell
py -3.13 -m uv pip install --python $benchmarkPython --target 'local-data/b11-openvino' --require-hashes --no-deps --only-binary ':all:' -r tools/embedding-benchmark/openvino-requirements.txt
$env:EZCARE_B11_OPENVINO = '1'
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended devices --probe openvino_gpu
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended devices --probe openvino_cpu
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model bge_m3 --execution openvino_gpu --bucket --batch 8 --threads 4 --minutes 12
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark-extended optimize --sample 8 --model bge_m3 --execution openvino_cpu --bucket --batch 8 --threads 4 --minutes 12
```
