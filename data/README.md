# EzCare knowledge data

Open `datasets/medlineplus/health_topics` for the preserved snapshot and `datasets/medlineplus/genetics` or `datasets/medlineplus/medical_tests` for the expanded NLM sources. Individually reviewed publications and scholarly articles use publisher and category folders. Restricted-license material has a separate path. The journal keeps a canonical current record and its version history.

Run `ezcare-knowledge corpus-stats` for the combined inventory, `coverage` for domain counts and `licensing` for item classifications. Inspect generated reports under `reports/acquisition`, `reports/coverage`, `reports/licensing` and `reports/validation`. [Tracked reviewed items](registry/curated-items.json) · [Storage and counts](../docs/knowledge/CORPUS_RESULTS.md)

This directory holds locally acquired reference material and separate evaluation fixtures. The source registry is tracked. Downloads, normalized text, manifests, quarantine entries and operational reports are ignored by Git. All normalized reference documents await clinical review. The directory has no connection to live chat or retrieval.

| Directory | Where to look |
| --- | --- |
| `registry/` | The tracked `sources.json` defines permissions and paths. Generated `inventory.json` lists the current local state. Tracked `snapshots.json` records byte and document counts and checksums for the verified acquisition. [Source registry](registry/sources.json) · [Snapshot record](registry/snapshots.json) |
| `datasets/` | Collections organized by publisher and category. Start with the MedlinePlus Health Topics README for the first active collection. [Health Topics](datasets/medlineplus/health_topics/README.md) |
| `evaluation/` | Retrieval, answer quality, safety and benchmark workspaces. The offline ingestion exercise writes to `evaluation/ingestion_fixture/`. [Evaluation workspace](evaluation/README.md) |
| `reports/` | Version-specific acquisition and processing metrics. [Report guide](reports/README.md) |

Run `uv run --locked --offline ezcare-knowledge list-datasets` from Core to generate the central inventory. A directory or README identifies an intended collection. The inventory and version manifests record what was actually downloaded and processed. [Ingestion commands](../docs/knowledge/INGESTION.md) · [Full layout](../docs/knowledge/DATASET_STRUCTURE.md)

For title, publisher and domain inspection, generate `reports/inventory/documents.csv` with `ezcare-knowledge document-inventory`. The CSV gives the stable document ID, source and license, and canonical record path and line. Use `show-document` with that ID for metadata or a bounded text preview and `export-document` for eligible CC BY and CC0 text. `quality-audit` reads the corpus and publishes aggregate flags without rewriting source records. [Inspection commands](../docs/knowledge/INGESTION.md#v022-a3-diversification-commands) · [Data quality findings](../docs/knowledge/DATA_QUALITY_AUDIT.md)

The tracked [Bookshelf editions](registry/books.json) and [Orphadata release definitions](../src/ezcare_core/knowledge/terminology.py) pin approved publisher artifacts. Their local contents are ignored by Git.
