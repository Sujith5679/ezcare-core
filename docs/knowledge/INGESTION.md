# Medical dataset ingestion

## E1.2 offline recovery

From Core, run `acquisition recover-corpus` to recheck the complete prior metadata-eligible pool and select actual permitted source spans. `finalize-recovery` resumes a completed pinned scan; `verify-recovery` checks output pins, current authority and exact excerpts/qualification ranges before use. `recovery-proposals` reads metadata only. None acquires publications or activates an index. [PowerShell runbook](CORPUS_RECOVERY.md#reproduction) · [Actual counts and runtime/storage](EXISTING_CORPUS_RECOVERY_RESULTS.md)

New intake uses exact licence identities, one aggregate staging/canonical/report budget, durable conservative transfer reservations and a cancellable request process covering DNS through body reads. Complete manifest digests bind authorization. Historical E1 receipts are now offline-only; their old observations do not prove the stronger new accounting. E1.2 does not retry blocked SA, NZ or Wayne requests. No source/rights policy or clinical gate was relaxed.

## E1 authorized exact-source acquisition — 2026-12-12

Run `acquisition patient-centric-batch` from Core for offline resume. The optional `--fetch` uses the cumulative remaining initial manifest budget, respects source rights/access holds and does not follow redirects automatically. Offline mode refuses uncached publisher requests. Exact government and separately approved Wayne routes are in `data/registry/patient-government-batch.json` and `patient-wayne-batch.json`. Do not remove local receipts to reset budgets. [Actual results and tested PowerShell commands](PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

The adapter checks publisher/canonical identity and item terms before normalization, retains one canonical raw object, and stages candidates in the existing journal and E ledger. Permitted HTML parsing/A4 runs in E's existing read-only worker with networking denied. A4 privacy failures prevent derived-record persistence. Candidate findings do not update the global A4 authority snapshot or active B2 index. Original language, dates, hierarchy, warning wording, negations, units and foreign emergency information remain attributed; uncertain visuals stay held. There is no PDF parser extension because Wayne returned no PDF. Actual intake retained three SA raw publications and stopped at rights conflicts; normalized/eligible counts are zero. Expansion, new indexing and E2 remain deferred.

The B2 pilot reads the existing verified 200-document cohort and terminology releases. B2 operations are separate from acquisition. [Pilot commands](KNOWLEDGE_PILOT_RESULTS.md#powershell-reproduction)

Use Python 3.13 and Core's locked uv environment. Run these commands from the `ezcare core` directory. uv's `--offline` affects package resolution. Publisher requests are made by the explicit ingestion commands listed below.

```powershell
py -3.13 -m uv sync --locked
py -3.13 -m uv run --locked --offline ezcare-knowledge list-sources
py -3.13 -m uv run --locked --offline ezcare-knowledge list-datasets
py -3.13 -m uv run --locked --offline ezcare-knowledge fixture
```

Acquire and validate the current approved release. On Linux, use `uv` or `python3.13 -m uv` in place of `py -3.13 -m uv`.

```powershell
py -3.13 -m uv run --locked --offline ezcare-knowledge check-updates medlineplus_health_topics
py -3.13 -m uv run --locked --offline ezcare-knowledge download medlineplus_health_topics
py -3.13 -m uv run --locked --offline ezcare-knowledge process medlineplus_health_topics
py -3.13 -m uv run --locked --offline ezcare-knowledge validate medlineplus_health_topics
py -3.13 -m uv run --locked --offline ezcare-knowledge stats medlineplus_health_topics
```

Specify `--data-root PATH` before the subcommand to use a different workspace. Keep custom roots outside Git or inside an already ignored directory. For example, use `--data-root local-data/knowledge` for an alternate Core-local workspace. The registered policy stays in Core's tracked `data/registry/sources.json`.

To reproduce the verified publisher snapshot while it remains listed, append `--release 2026-12-09` to the download command. Previously downloaded dates can be used after they age off the catalog. Use the full version from `stats` with `process --version VERSION` or `validate --version VERSION`. Compare archive and document SHA-256 values with the acquisition and processing manifests. These hashes verify locally recorded bytes. The pipeline does not claim a publisher-supplied signature. [Verified snapshot](../../STATUS.md#v022-a-medical-source-acquisition)

The downloader retrieves the official catalog and one exact dated ZIP. It rejects off-scope URLs and redirects, disables environment proxies, and applies connection, read and overall deadlines. The catalog, compressed archive and decoded XML are limited to 512 KiB, 12 MiB and 50 MiB respectively. ZIP processing reads the expected single member in memory and checks type, path, size, ratio and CRC. XML accepts UTF-8. The adapter strips the exact inert publisher DTD declaration and prohibits internal or alternate declarations and entities. It never resolves a DTD or fetches links from the content.

An already acquired Health Topics date reuses the verified archive. The archive command detects new dated releases. Processing compares allowlisted source-field fingerprints to the earlier snapshot and reuses unchanged records. It records added, changed, withdrawn and withheld records and tracks exact content duplicates.

The CLI commits snapshots by writing a validated manifest last. A portable lock serializes writes within the data root. Interrupted writes can leave temporary or uncommitted artifacts. Existing manifests continue to refer to their original version and retry finishes the uncommitted operation. The inventory can be rebuilt from the manifests. Never edit generated manifests to approve a candidate.

The normalized document schema preserves title, sections, source and record hashes, stable identifiers, publisher URL, rights policy, attribution, audience, jurisdiction and available dates. HTML extraction uses known content boundaries. XML and JSON accept a scoped `document` shape for generic local parsing. Text PDF extraction uses the pinned parser with page and size limits. The curated path requires a reviewed file hash and excludes executable actions and attachments. Complex tables, diagrams, OCR and fully isolated hostile-file parsing remain pending.

Quarantine stores rejection reasons and identities or checksums. The pipeline does not copy rejected content into a second location. The official raw archive retains the publisher's original feed for integrity checks and is never a retrieval input. The separate synthetic exercise verifies the same pipeline under `evaluation/ingestion_fixture/` without network access.

## Expanded corpus

Run PowerShell from the Core repository. Choose the data root before the command when using a separate workspace. `uv run --offline` still permits the explicitly requested publisher acquisition.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
py -3.13 -m uv sync --locked
py -3.13 -m uv run --locked --offline ezcare-knowledge list-sources
py -3.13 -m uv run --locked --offline ezcare-knowledge corpus-stats
py -3.13 -m uv run --locked --offline ezcare-knowledge plan pubmed_central --category systematic_reviews --domain cardiology --limit 100
py -3.13 -m uv run --locked --offline ezcare-knowledge acquire medlineplus_genetics --limit 4000 --max-requests 240 --max-transfer-mib 128
py -3.13 -m uv run --locked --offline ezcare-knowledge acquire medlineplus_medical_tests --limit 1000 --max-requests 500 --max-transfer-mib 128
py -3.13 -m uv run --locked --offline ezcare-knowledge acquire who --limit 1 --max-requests 8
py -3.13 -m uv run --locked --offline ezcare-knowledge acquire-all --limit 100 --max-requests 300 --max-transfer-mib 64 --storage-mib 4096
py -3.13 -m uv run --locked --offline ezcare-knowledge resume pubmed_central --limit 1400 --batch-size 32 --max-requests 4500 --max-transfer-mib 400 --storage-mib 8192 --concurrency 8 --measure-memory
py -3.13 -m uv run --locked --offline ezcare-knowledge retry pubmed_central --limit 100 --max-requests 400
py -3.13 -m uv run --locked --offline ezcare-knowledge retry pubmed_central --include-quarantine --limit 100 --max-requests 400
py -3.13 -m uv run --locked --offline ezcare-knowledge update-corpus medlineplus_medical_tests --limit 100 --max-requests 125
py -3.13 -m uv run --locked --offline ezcare-knowledge validate-corpus
py -3.13 -m uv run --locked --offline ezcare-knowledge coverage
py -3.13 -m uv run --locked --offline ezcare-knowledge licensing
py -3.13 -m uv run --locked --offline ezcare-knowledge checkpoint 5000
```

Use `resume` in the same data root after interruption. Completed records and cached NLM catalogs are skipped. A request interrupted before item completion may be reissued. `retry` selects transient failures, with `--include-quarantine` for a bounded recheck after addressing an exclusion's cause. `update-corpus` refreshes a bounded portion of an existing or publisher-indexed collection, reconciles complete NLM indexes, and compares raw byte hashes for same-date NLM and manifest updates. A changed curated file requires a new rights review and manifest update. Research rechecks use bounded windows, and full historical withdrawal reconciliation remains future work.

`--limit` bounds item attempts, and `--batch-size` and `--concurrency` bound queued and concurrent requests. `--max-requests` counts retries, while `--max-transfer-mib` limits accepted streamed bodies. One read chunk can cross the limit before the client discards it and stops. `--storage-mib` caps tracked expansion object bytes and the pipeline reserves 64 MiB of free disk. The legacy archive, journal and reports have separate overhead recorded in the inventory. `--measure-memory` reports Python traced allocations and adds processing overhead. Individual file, parser and HTTPS time limits also apply. Retry-After governs transient service retries, with long delays returned to the operator.

Proceed by cumulative checkpoints of 100, 1,000, 5,000, 10,000, 25,000 and 50,000 once the local inventory reaches each threshold. Keep the same data root to carry forward cursors and aliases. The report captures source, audience, type and per-year distribution. Normalized records carry jurisdiction where known. Discovery prioritizes guidelines, systematic reviews and meta-analyses. Use explicit categories and domain filters for gaps. [Latest measured results](CORPUS_RESULTS.md)

## Continue toward 50,000

The untargeted research examples in this section are historical A2 commands. A3 blocks unscoped PMC and Europe PMC acquisitions, including the broad research runner. The overall target remains open. Run the diversification commands below for current work.

Run from Core with the existing Python 3.13 environment. The command below uses the default `data` root and the existing journal. Repeat the same command to continue after the 24-minute session budget. Increase `--session-minutes` and the request or transfer budget for a longer owner-run session when local resources allow. Allow space for the raw XML, normalized artifacts and journal. The 24 GiB argument caps tracked expansion artifacts. [Measured storage](CORPUS_RESULTS.md#continuation-toward-50000)

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
py -3.13 -m uv sync --locked
.\.venv\Scripts\ezcare-knowledge.exe continue-research --target 50000 --sources pubmed_central --limit 250 --batch-size 32 --concurrency 16 --max-requests 22000 --max-transfer-mib 4096 --storage-mib 24576 --session-minutes 24
```

Add `europe_pmc` to `--sources` to alternate bounded supplemental runs. Use one writer per data root. Discovery alone can populate the journal without fetching full text. Select a clinical domain and publication type when targeting a specific gap.

Use `--prefetch-pages 8` to grow the PMC queue during acquisition. It retrieves up to eight metadata pages per round through NCBI on the existing request, transfer and time budgets, while article objects come from PMC Cloud.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe discover-research pubmed_central --pages 62 --page-size 250 --max-requests 220 --max-transfer-mib 512 --storage-mib 24576 --session-minutes 6
.\.venv\Scripts\ezcare-knowledge.exe discover-research pubmed_central --domain indian_healthcare --category systematic_reviews --pages 10 --page-size 100 --max-requests 40
.\.venv\Scripts\ezcare-knowledge.exe retry pubmed_central --legacy-quarantine-only --limit 422 --max-requests 1300 --max-transfer-mib 192 --storage-mib 8192
Get-Content -Raw data/reports/acquisition/research-run.json | ConvertFrom-Json | Select-Object state,current_count,target,eligible_per_second,requests,stop_reason
```

The runner prints round-level throughput and records cumulative progress in `data/reports/acquisition/research-run.json` and a timestamped run file. The time budget limits new network requests. Artifact validation and report writes can continue after it expires. Ctrl+C preserves the last committed journal batch. Resume against the same data root. An interruption before a batch commits can repeat requests for its unfinished records. Review `state` and `stop_reason` when the writer exits. The target has been reached only when the report confirms it and the checkpoint passes.

After the writer exits, run a full integrity check and refresh the reports as needed.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe validate-corpus
.\.venv\Scripts\ezcare-knowledge.exe corpus-stats
.\.venv\Scripts\ezcare-knowledge.exe coverage
.\.venv\Scripts\ezcare-knowledge.exe licensing
```

PMC search partitions exceeding the ESearch limit split into disjoint publication date ranges. The SQLite journal retains each offset and each completed record. The publisher ID, latest cloud version, required cloud checksum, explicit body rights and JATS content checks control full-text acceptance. Research discovery and coverage do not establish clinical approval. [NCBI ESearch guidance](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/)

## V0.2.2-A3 diversification commands

Run these from the Core directory and use the same `data` root so versions, per-item decisions and deduplication survive across runs. The acquisition commands below make bounded publisher requests. `resume` processes pending items. `retry` processes transport failures and takes `--include-quarantine` for a deliberate recheck after a fresh rights and scope review. The controls require exact source permits and hashes on every attempt.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
py -3.13 -m uv sync --locked
.\.venv\Scripts\ezcare-knowledge.exe plan
.\.venv\Scripts\ezcare-knowledge.exe resume ncbi_bookshelf --limit 2 --max-requests 8 --max-transfer-mib 128 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume niddk --limit 12 --max-requests 18 --max-transfer-mib 16 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume nci --limit 4 --max-requests 12 --max-transfer-mib 16 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume nhlbi --limit 4 --max-requests 12 --max-transfer-mib 16 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume nimh --limit 4 --max-requests 12 --max-transfer-mib 16 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume nei --limit 2 --max-requests 4 --max-transfer-mib 4 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe resume who --limit 3 --max-requests 8 --max-transfer-mib 16 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe retry nhm --limit 2 --max-requests 8 --max-transfer-mib 32 --storage-mib 24576
.\.venv\Scripts\ezcare-knowledge.exe acquire orphadata --limit 2 --max-requests 8 --max-transfer-mib 16 --storage-mib 24576
```

An empty pending queue is expected after a successful run. Use `acquire nhm` for a fresh journal; `retry nhm` reproduced the recovery of the two already-failed items. Journal commits preserve completed records. If a publisher changes bytes or blocks access, keep the held record and verify the new exact scope independently before updating the manifest.

These commands are offline. The first catalogue generation reads every current normalized record. The cache is invalidated when the source snapshot or journal changes. Use `--refresh` to rebuild explicitly.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe validate-corpus
.\.venv\Scripts\ezcare-knowledge.exe corpus-stats
.\.venv\Scripts\ezcare-knowledge.exe coverage
.\.venv\Scripts\ezcare-knowledge.exe licensing
.\.venv\Scripts\ezcare-knowledge.exe document-inventory
.\.venv\Scripts\ezcare-knowledge.exe list-documents --publisher 'Open RN' --title Nursing --limit 6
.\.venv\Scripts\ezcare-knowledge.exe list-documents --source niddk --domain nutrition --limit 10
.\.venv\Scripts\ezcare-knowledge.exe show-document ncbi_bookshelf:nbk610445 --preview 300
.\.venv\Scripts\ezcare-knowledge.exe export-document ncbi_bookshelf:nbk610445 --format markdown
.\.venv\Scripts\ezcare-knowledge.exe quality-audit --refresh
```

The inspection preview is local and limited to 4,000 characters. Markdown and plain-text export require explicit CC BY or CC0 and a clear privacy heuristic. Restricted agency, WHO and free-distribution material is held from export. Chapter identifiers are available through `list-documents` and the [inventory layout](DATASET_STRUCTURE.md#a3-collections-and-local-inspection).

## V0.2.2-A4 quality and cleaning

Run from the Core directory with the locked Python environment. The A4 work below runs locally. It writes only to the ignored quality layer. Use `--limit` to bound the number of pending records per invocation, and repeat `resume-cleaning` to process later batches. Each completed batch survives interruption. Existing records in the same source and pipeline version are skipped.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
.\.venv\Scripts\ezcare-knowledge.exe clean-document ncbi_bookshelf:nbk610445
.\.venv\Scripts\ezcare-knowledge.exe clean-source niddk --batch-size 8 --limit 12
.\.venv\Scripts\ezcare-knowledge.exe clean-corpus --batch-size 64 --workers 8 --limit 1024
.\.venv\Scripts\ezcare-knowledge.exe resume-cleaning --batch-size 64 --workers 8
.\.venv\Scripts\ezcare-knowledge.exe audit-corpus
.\.venv\Scripts\ezcare-knowledge.exe validate-cleaned-corpus
.\.venv\Scripts\ezcare-knowledge.exe duplicate-candidates --limit 10
.\.venv\Scripts\ezcare-knowledge.exe show-quality ncbi_bookshelf:nbk610445
.\.venv\Scripts\ezcare-knowledge.exe visual-fidelity ncbi_bookshelf:nbk610445
.\.venv\Scripts\ezcare-knowledge.exe clean-diff ncbi_bookshelf:nbk610445
.\.venv\Scripts\ezcare-knowledge.exe terminology-mappings
.\.venv\Scripts\ezcare-knowledge.exe terminology-mappings --orpha ORPHA:58
.\.venv\Scripts\ezcare-knowledge.exe investigate-findings --scan-boilerplate
.\.venv\Scripts\ezcare-knowledge.exe fidelity-sample --limit 60
```

The full cleaning audit hashes the selected original and normalized inputs. `validate-cleaned-corpus` checks coverage, quality index integrity and derived text replay. Add `--rehash` to recheck the active source bytes during validation. `visual-fidelity --table N` gives a bounded native table from a selected, appropriately licensed JATS/BITS record. `clean-diff --include-text` requires export-compatible rights and clears privacy and untrusted-content holds.

Publisher status reconciliation is the only A4 network command. It supports one to eight exact `pubmed_central:PMC…` document IDs already in the journal. It checks official metadata and produces advisory observations. Example command syntax for an expressly invoked check follows. The default fixtures mock the publisher and the corpus audit stays offline.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe reconcile-publisher-status pubmed_central:PMC90000001
```

Replace the example ID with an actual accepted local ID when invoking a publisher check. [Cleaning and visual fidelity](CLEANING_PIPELINE.md) · [Eligibility reasons](RETRIEVAL_ELIGIBILITY.md)

## V0.2.2-B1 local retrieval benchmark

Run from the Core directory after A4 validation. If PowerShell opened at the workspace root, first enter `Set-Location '.\ezcare core'`. Prepare and compare lexical runs without downloading model artifacts. Create Core's locked environment first if needed.

```powershell
py -3.13 -m uv sync --locked
.\.venv\Scripts\ezcare-knowledge.exe benchmark prepare --sample 1000
.\.venv\Scripts\ezcare-knowledge.exe benchmark lexical --sample 1000 --matrix
.\.venv\Scripts\ezcare-knowledge.exe benchmark compare
```

For separately approved official model downloads and the locked Windows CPU runtime, use the commands below. Only the installation and model download commands require publisher access.

```powershell
$env:UV_CACHE_DIR = Join-Path (Get-Location) 'local-data/b1-uv-cache'
py -3.13 -m uv sync --project tools/embedding-benchmark --locked --no-build
.\.venv\Scripts\ezcare-knowledge.exe benchmark download --model all --approve-download --max-transfer-mib 5120
$benchmarkPython = '.\tools\embedding-benchmark\.venv\Scripts\python.exe'
$env:EZCARE_B1_DLL_DIRECTORY = (Resolve-Path 'local-data/b1-native-runtime').Path
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark smoke --model bge_small --threads 4
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --sample 100 --model bge_small --shared --max-chunks 128 --max-queries 24 --batch 8 --threads 4 --minutes 16
```

The same dense command resumes previously committed vectors. Use `--model medcpt`, `--model bge_m3`, or `--model qwen3_embedding` to compare candidates on the shared input. For Qwen, `--dimensions 256 384 512 768 1024` tests all registered reductions using the same native vectors. The filters always check complete encoder formatting. Use `benchmark freeze <development-run-id>` before an exact held-out comparison with `--split held_out`. See measured runs for the sample, query, and chunk caps actually exercised. [Measured runs](BENCHMARK_RESULTS.md)

The 1,000-document dense comparison limits the exact index to one child per sample document. The four CPU runs use batch size 16, 48 development queries and a 35-minute inference limit per model. Run the following from the same PowerShell session once the model files and runtime are available. The same commands resume a time-limited run.

```powershell
foreach ($candidate in @('bge_small', 'medcpt', 'bge_m3')) {
    & $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --sample 1000 --model $candidate --shared --max-chunks 1000 --max-queries 48 --batch 16 --threads 4 --minutes 35
    if ($LASTEXITCODE -ne 0) { break }
}
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --sample 1000 --model qwen3_embedding --shared --max-chunks 1000 --max-queries 48 --batch 16 --threads 4 --minutes 35 --dimensions 256 384 512 768 1024
.\.venv\Scripts\ezcare-knowledge.exe benchmark compare
```

The inference timer starts after sample preparation. SQLite commits completed batches and enforces the configured cache size. If a model stops on time or cache limits, leave its artifacts in place and adjust `--minutes` or `--cache-mib` before rerunning within the approved local resource budget.

After recreating the development artifacts, the frozen B1 holdout uses these same inputs and models. The development IDs are derived from the corpus, configuration and encoder identity. If those change, select the corresponding development IDs before running held-out evaluation.

```powershell
.\.venv\Scripts\ezcare-knowledge.exe benchmark freeze 65ae4efcb6b78c468e59a19c f17c783473ea952aaf118447 941a8e69bcb1aceaffdaed2f bcd6d5a860ce7389711afa5f
.\.venv\Scripts\ezcare-knowledge.exe benchmark lexical --sample 1000 --strategy parent_child --size 384 --overlap 10 --parent 1000 --split held_out
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model bge_m3 --sample 1000 --shared --max-chunks 1000 --max-queries 48 --batch 16 --threads 4 --minutes 15 --split held_out
& $benchmarkPython scripts/run_embedding_benchmark.py benchmark dense --model qwen3_embedding --sample 1000 --shared --max-chunks 1000 --max-queries 48 --batch 16 --threads 4 --minutes 15 --split held_out --dimensions 384 1024
.\.venv\Scripts\ezcare-knowledge.exe benchmark compare
```

The DLL directory line applies to this workstation. Where a compatible Microsoft C++ runtime is already installed, omit it. For an isolated local setup, verify the publisher signature of the app-local `msvcp140.dll`, `msvcp140_1.dll`, `vcruntime140.dll` and `vcruntime140_1.dll` before supplying the directory. [Verified runtime provenance](EMBEDDING_BENCHMARK.md)

## V0.2.2-C offline hybrid inspection

C operates on the existing B2 index and verified local model artifacts. Initialize the read-only migration, then use `pilot hybrid`, `pilot explain`, `pilot evaluate-hybrid` and `pilot benchmark-hybrid` from Core. `pilot inspect --chunk` remains available for an exact parent-span check. The fixed C judgments and generated result artifacts are separate from the B1 and B1.1 historical reports. No corpus refresh or embedding rebuild is required. [PowerShell reproduction](HYBRID_RETRIEVAL_RESULTS.md#powershell-reproduction)

D uses the same B2 manifest and approved runtime. Run `pilot adaptive`, `pilot corrective` or `pilot explain-graph` for offline scope, evidence and gap inspection. The D evaluation, lexical probes and timings use separate local receipts. [D PowerShell runbook](AGENTIC_RAG_EVALUATION.md#powershell-reproduction)

E exposes `acquisition run`, `replay`, `inspect`, `review`, `plan`, `maintenance` and separate exercises. It reads the existing acquisition journal and A4 output, then records candidate checkpoints in its own ledger. Rights-held items stay metadata-only. The verified work uses retained files, synthetic fixtures and zero live publisher traffic. [E PowerShell runbook](KNOWLEDGE_ACQUISITION_RESULTS.md#powershell-reproduction)

E1 adds `acquisition patient-centric-audit` and `acquisition patient-centric-plan` to the same CLI. They regenerate the metadata-only rights and 100-topic report and render the bounded owner-review queue. Content acquisition and new usage scopes await separate approval. [E1 reproduction](PATIENT_CENTRIC_ACQUISITION_RESULTS.md#reproduction)
