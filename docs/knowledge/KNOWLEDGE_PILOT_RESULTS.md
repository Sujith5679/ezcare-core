# V0.2.2-B2 isolated indexing pilot results

The pinned Supabase PostgreSQL image stored the approved 200-document cohort on a dedicated local volume. It used PostgreSQL 17.12 and pgvector 0.8.2. The database container used Docker network mode `none`, zero port bindings and an empty PostgreSQL `listen_addresses`. Application and Auth services were outside this isolated database run. [Architecture and threat boundary](KNOWLEDGE_DATABASE.md)

## Ingestion and eligibility

| Observed measure | Result |
| --- | ---: |
| Document versions indexed | 200 |
| Eligible sections stored | 3,104 |
| Sections represented by child chunks | 3,100 |
| Excluded sections | 1,119 |
| Parent spans | 3,858 |
| Child chunks and embedding rows | 6,678 |
| Oversized units held intact | 43 table and 25 prose units |
| Longest actual BGE-small passage | 384 tokens |
| B1.1 benchmark vectors reused | 0 |
| Distinct newly encoded vectors used | 6,621 |
| Known terminology and classification rows | 11,645 terms and 529 relationships |
| Child and parent source checks | 6,678 checked with zero held-content and restricted-section leakage |

The B2 layout used the BGE-small tokenizer, body-only passage format, 384 child tokens, 800 parent tokens and 10% overlap. The earlier B1.1 layout used the BGE-M3 tokenizer and 1,000-token parents. B2 used a separate cache. A preliminary B2 encode omitted the launcher’s native-runtime fingerprint and was repeated under the pinned launcher. Only the fingerprinted vectors entered PostgreSQL. The successful indexed pass encoded 6,621 distinct vectors, with 12 cache lookups and 45 repeated inputs deduplicated within their batches. The initial complete layout took 139.18 seconds including source and provenance checks. It prepared roughly 48 child chunks/s, and the local vector pass took 730.80 seconds or 9.06 newly encoded vectors/s. The indexing process peaked at .71 GiB of host working set. PostgreSQL committed the 200 documents and 6,678 child rows in 47.09 elapsed seconds including client transfer, about 142 child rows/s.

The active manifest is `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`. Generated receipts live in `data/evaluation/retrieval/knowledge_pilot/`. The pilot copies only source-linked eligible records and separate verified terminology data. Every document remains pending clinical review.

## Collections and terminology

| Collection | Documents | Availability |
| --- | ---: | --- |
| Biomedical research | 160 | Eligible offline evidence |
| Clinical guidelines | 36 | Eligible offline evidence |
| Medical references | 4 | Eligible offline evidence |
| Indian healthcare | 6 | Cross-cutting membership |
| Medical terminology | 0 | 11,645 verified terms and 529 classification relationships |
| Patient education | 0 | Unavailable under current eligibility rules |
| Medication knowledge | 0 | Reserved |

India membership can overlap another collection. The A4-derived metadata supplied no eligible document-level MeSH codes or publisher synonyms for this cohort. The exact lookup and source-linked code boundaries were exercised with a synthetic MeSH fixture. The populated Orphadata records and source-provided relationships retain their original provenance.

## Database performance and storage

| Measured PostgreSQL storage after index rebuild | Bytes |
| --- | ---: |
| Private knowledge tables and their indexes | 71,565,312 |
| Vector column values | 10,310,832 |
| BGE-small HNSW index | 13,516,800 |
| Child passage GIN index | 4,096,000 |

Each component is included in the private-schema total. The HNSW rebuild took 0.857 seconds and the GIN rebuild took 0.349 seconds, including client elapsed time.

| Retrieval path | Median server time, unfiltered | Median server time, guideline filter |
| --- | ---: | ---: |
| Exact vector | 80.67 ms | 33.04 ms |
| HNSW vector | 61.39 ms | 31.14 ms |
| Independent lexical | 64.60 ms | 29.52 ms |

Four synthetic research queries ran three times with and without the guideline filter. HNSW recovered each exact top-ten result set across those 24 trials. The query plan exercised HNSW for approximate candidates and GIN for lexical matching. More selective filters can exhaust the bounded candidate set and return fewer results. For all eight distinct query and filter pairs, PostgreSQL's exact top-ten set matched offline exact cosine ranking on the same B2 vectors and layout. The maximum observed cosine distance difference was about 0.00000011. Earlier B1.1 exact results used a different layout. These measurements establish search consistency on the pilot data. Medical relevance and clinical suitability remain unevaluated in B2.

The earlier tokenizer-exact corpus count projected 692,787 child chunks. At 384 float32 dimensions this would require about 0.99 GiB of raw vectors. Using the pilot's mean rate and one fresh vector per planned child would take about 21.2 hours on the same host. Linear extrapolation from pilot index sizes gives about 1.31 GiB of HNSW and 0.40 GiB of GIN. Those planning estimates depend on the eventual model, tokenizer, duplicate rate, chunk layout and index behavior. The count-only traversal left the remaining corpus unembedded. [Corpus count](INFERENCE_OPTIMIZATION.md#completed-exact-corpus-count)

## Lifecycle and verification

- A resume found 6,678 cache entries and reused 200 committed documents with zero fresh encodes or new document writes. The replayed database stage took 9.54 elapsed seconds. The active manifest and indexed row counts stayed the same.
- Database fixtures verified incompatible vector dimensions, collection and metadata filters, parent bounds, incomplete manifest isolation, replay, supersession, denial of withdrawn content and associated terms, and safe rollback. The fixtures ran in a transaction and left the 200-document pilot intact.
- A fresh disposable database replayed the existing pgvector migration and six B2 migrations. The second initialization verified the seven checksums without reapplying them. The rollback-only fixtures passed on both the disposable database and the populated pilot.
- All 23 private tables enforce RLS. Local SQL verified that `anon`, `authenticated`, `authenticator` and `service_role` could access neither pilot tables nor functions. Dedicated reader and indexing roles have scoped functions. The private schema remains outside the Supabase Data API.
- Offline regressions passed 370 backend pytest cases and 26 frontend Vitest cases. Ruff lint and formatting, frontend lint, TypeScript and the frontend build passed.

The pilot remains limited to local offline inspection. Independent relevance and translation adjudication, patient-education evidence eligibility, clinical review, production model selection, F06 and the existing release gates remain open. Full-corpus indexing and V0.2.2-C require separate owner approval.

## PowerShell reproduction

Run from `ezcare core` with the existing locked Core and B1 Python environments and cached image. Start the isolated container once. Subsequent sessions can use `docker start ezcare-b2-pilot` if it is stopped. The startup command has no published ports or mounts of host evidence directories. Keep the existing named volume for resume.

```powershell
$image = (Get-Content .\supabase\images.lock.json -Raw | ConvertFrom-Json).db
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
try {
    docker run --pull never --detach --name ezcare-b2-pilot --label 'org.ezcare.scope=knowledge-b2' --network none --mount 'type=volume,source=ezcare-b2-pilot-data,target=/var/lib/postgresql/data' --env POSTGRES_PASSWORD $image postgres -c 'listen_addresses=' -c 'password_encryption=scram-sha-256'
} finally {
    Remove-Item Env:/POSTGRES_PASSWORD
}
docker exec --user postgres ezcare-b2-pilot psql -XAt -d postgres -c "select current_setting('server_version'), current_setting('listen_addresses')"
.\.venv\Scripts\ezcare-knowledge.exe pilot init
$benchmarkPython = '.\tools\embedding-benchmark\.venv\Scripts\python.exe'
$env:EZCARE_B1_DLL_DIRECTORY = (Resolve-Path 'local-data/b1-native-runtime').Path
& $benchmarkPython scripts/run_embedding_benchmark.py pilot plan --child-size 384 --parent-cap 800 --overlap 10
& $benchmarkPython scripts/run_embedding_benchmark.py pilot index --minutes 50
& $benchmarkPython scripts/run_embedding_benchmark.py pilot resume --minutes 15
& $benchmarkPython scripts/run_embedding_benchmark.py pilot validate
& $benchmarkPython scripts/run_embedding_benchmark.py pilot inventory
& $benchmarkPython scripts/run_embedding_benchmark.py pilot models
& $benchmarkPython scripts/run_embedding_benchmark.py pilot stats
& $benchmarkPython scripts/run_embedding_benchmark.py pilot exact 'clinical guideline' --k 10
& $benchmarkPython scripts/run_embedding_benchmark.py pilot approx 'clinical guideline' --collection clinical_guidelines --k 10
& $benchmarkPython scripts/run_embedding_benchmark.py pilot lexical 'chronic kidney disease' --k 5
& $benchmarkPython scripts/run_embedding_benchmark.py pilot terminology 'ORPHA:58'
& $benchmarkPython scripts/run_embedding_benchmark.py pilot benchmark --measure-index-build
```

Use `pilot plan` for a count and eligibility check before indexing. Use `pilot inspect --chunk <id>` with a returned approved child identifier to inspect its exact parent span. The guarded maintenance commands are `pilot deny <source-id> --reason <reason>`, `pilot invalidate <manifest-id>` and `pilot rollback <manifest-id>`. The last operation requires a fully loaded ready manifest whose evidence still matches current authority. Assertions for the database fixture use a transaction that rolls back at the end.

```powershell
@'
from pathlib import Path
from ezcare_core.knowledge import pilot_db
pilot_db.verify_container()
print(pilot_db.sql(Path("supabase/tests/knowledge_pilot.sql").read_text(encoding="utf-8")).decode())
'@ | .\.venv\Scripts\python.exe -
```

## Implementation files

- Cohort and local artifacts in `data/registry/knowledge-pilot.json` and `.gitignore`.
- Planner, socket transport and CLI in `src/ezcare_core/knowledge/pilot_plan.py`, `pilot_db.py`, `pilot_cli.py` and `cli.py`.
- Six B2 migrations in `supabase/migrations/`, numbered `20261212000100` through `20261212000600`.
- Offline and database verification in `tests/test_knowledge_pilot.py` and `supabase/tests/knowledge_pilot.sql`.
- Project and design updates in `AGENTS.md`, `PLAN.md`, `STATUS.md`, `README.md`, `docs/IMPLEMENTATION.md`, `docs/DATABASE_DESIGN.md` and `docs/THREAT_MODEL.md`.
- Knowledge documentation updates in `docs/knowledge/INGESTION.md`, `DATASET_STRUCTURE.md`, `RETRIEVAL_ELIGIBILITY.md`, `KNOWLEDGE_DATABASE.md` and this report.
