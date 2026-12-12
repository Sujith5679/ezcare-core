# Dataset structure and review boundaries

B2 pins the approved document identities in `data/registry/knowledge-pilot.json`. The source journal, normalized artifacts and A4 findings remain canonical. Generated pilot cache and reports live under `data/evaluation/retrieval/knowledge_pilot/`. PostgreSQL stores the verified evidence projection and index lifecycle separately from the offline acquisition journal. [Knowledge database](KNOWLEDGE_DATABASE.md)

## Expanded collections

V0.2.2-A2 keeps the existing Health Topics paths. Expansion artifacts use `data/datasets/<publisher>/<category>/`, with additional Genetics subtypes and restrictive-license folders where needed. Each active dataset uses `raw`, `processed`, `manifests` and `quarantine` for publisher bytes, normalized JSONL, integrity or metadata receipts and exclusion receipts. The first two hash characters shard the files. Each expanded JSONL file contains one record.

| Collection | Categories |
| --- | --- |
| `medlineplus/health_topics` | Existing dated ZIP and JSONL snapshots |
| `medlineplus/genetics` | `conditions`, `genes`, `chromosomes`, `mitochondrial_dna`, `educational_content` |
| `medlineplus/medical_tests` | English items from the official test index |
| `icmr`, `mohfw`, `nhm`, `ncvbdc` | Reviewed manifest categories for workflows, guidelines, programmes and prevention |
| `who`, `cdc` | Reviewed public health, clinical guidance, disease reference and prevention |
| `pubmed_central`, `europe_pmc` | `guidelines`, `systematic_reviews`, `meta_analyses` and bounded `review_articles` |

The local `registry/corpus.sqlite3` journal stores version history, published artifact paths and hashes, aliases, discovery and refresh cursors, status and acquisition times. `corpus-stats` writes the central inventory with the original snapshot and expanded datasets. All artifacts and reports remain local. [Actual acquired collections](CORPUS_RESULTS.md)

Evaluation maintains separate retrieval, answer quality, safety and benchmark areas. MedQA, MedMCQA, PubMedQA and MIRAGE require independent rights and split review before acquisition. Benchmark questions, answers and held-out material stay in evaluation.

## A3 collections and local inspection

| Collection | Active content and reserved categories |
| --- | --- |
| `ncbi_bookshelf/textbooks` | Active BITS XML books and chapters. `clinical_guidelines`, `reference_books` and `evidence_reports` are reserved for separately approved items. |
| `niddk` | Active `patient_education`, `diseases` and `diagnostic_information`. |
| `nih` | Active `nci`, `nhlbi`, `nimh` and `other_institutes/nei` cohorts. `nia`, `ninds` and other institute pathways require their own exact-item checks. |
| `orphadata` | Active `nomenclature` and `disease_relationships`. `disease_knowledge` is reserved for an approved standalone narrative release. |
| `who` and `nhm` | Restricted-license directories preserve the terms on the exact approved scopes. |
| `ahrq`, `openstax` and `ncdc_india` | Reserved for verified eligible reports, exact textbook editions and Indian public-health guidance. A reserved category has no acquired records. |

Each active collection uses `raw`, `processed`, `manifests` and `quarantine`. Original eligible XML, JSON archives and PDFs retain their native formats. Article HTML and WHO PDFs with mixed rights use exact hash receipts in `manifests` and store only the cleared extracted text. Quarantine retains reason codes and hashes. A Bookshelf parent has the archive receipt, BITS source identity and edition metadata. Child chapters point to the parent and retain raw BITS XML. Structured rare-disease releases use separate journal entries and retain the official original bytes.

`reports/inventory/documents.csv` maps stable document IDs to source URL, license, canonical artifact path and JSONL line. Parent and child IDs are explicit. `reports/quality/latest.json` contains local quality counts and coarse markers. The index excludes terminology rows and historical or ineligible versions.

## A4 quality layer

The generated `data/corpus/` directory is excluded from Git. `manifests/` contains the separate quality SQLite index and active inventory. `cleaned/` contains replayable delta pointers. `quality_reports/` contains summary, validation, per-record investigations and sampling. `review_required/` contains acquisition dispositions and any explicit publisher status observations. `duplicate_reports/` and `terminology/` hold candidate relationships and the exact release references. Source datasets and acquisition state remain under their established paths. [A4 pipeline](CLEANING_PIPELINE.md)

## B1 evaluation layer

`data/evaluation/retrieval/embedding_benchmark/` contains ignored sample, query, judgment and experiment artifacts. `corpus_samples/` and `chunks/` contain canonical identifiers, source versions, section offsets and hashes. `queries/development/` and `queries/held_out/` retain the split. `embeddings/<model>/vectors.sqlite3` stores bounded cache checkpoints. `results/` records run-kind JSON and `reports/` contains cross-run output. `data/models/embeddings/` holds verified, revision-specific model files outside Git. The lightweight model manifest stays tracked under `data/registry/embedding-models.json`. [Benchmark rules](EMBEDDING_BENCHMARK.md)

## Original Health Topics layout

```text
data/
├── datasets/
│   ├── medlineplus/
│   │   ├── health_topics/    Active acquisition, all outputs pending clinical review
│   │   ├── genetics/         Disabled
│   │   └── medical_tests/    Disabled
│   ├── icmr/
│   │   ├── treatment_workflows/
│   │   └── clinical_guidelines/
│   ├── mohfw/
│   ├── who/
│   ├── cdc/
│   ├── pubmed_central/
│   ├── ncvbdc/
│   └── nhm/
├── evaluation/
│   ├── retrieval/
│   ├── answer_quality/
│   ├── safety/
│   ├── benchmarks/
│   └── ingestion_fixture/   Generated only by the offline exercise
├── registry/
│   ├── sources.json         Tracked acquisition policies
│   ├── snapshots.json       Tracked checksums and counts from verified acquisitions
│   └── inventory.json       Generated local status of every dataset
├── reports/
└── README.md
```

| Path in an active dataset | Contents |
| --- | --- |
| `raw/<sha256>.zip` | Original publisher bytes. Content-addressed storage avoids extra raw copies. |
| `processed/<version>.jsonl` | One normalized document per line. Each record carries its source, license, review status and hashes. |
| `manifests/<version>.download.json` | Acquisition date, originating URL, archive checksum, size, rights policy and record count. |
| `manifests/<version>.json` | Committed candidate, processing time, prior baseline, document inventory, exact duplicate counts, hashes and added, modified, withdrawn and withheld document IDs. |
| `quarantine/<version>.json` | Reasons for invalid, restricted or duplicate records. Whole-archive failures have separate reason files. These files hold no copied document payload. |
| `README.md` | Source, rights, dataset format, acquisition guide and review status. |

`<version>` is the publisher's release date plus the full raw SHA-256. MedlinePlus IDs are namespaced by source, remain stable across releases and are never used as paths. Dataset paths come from validated lowercase names in the registry. Path handling rejects path traversal, reserved Windows names, symlinks and junctions inside the data root. Version storage and file locks are portable across Windows and Linux. Verification in this milestone ran on Windows.

The inventory distinguishes a downloaded release, a processed candidate and an approved version. Every `approved_version` stays empty in this milestone. Future chunking, embeddings and hybrid or agentic retrieval may consume a separately reviewed normalized version. Raw archives, quarantine records and evaluation workspaces are excluded from that source boundary. [Local data guide](../../data/README.md) · [Ingestion procedures](INGESTION.md)
