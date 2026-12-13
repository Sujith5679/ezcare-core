# V0.2.2-B2 medical knowledge database

E3 preparation reuses this implementation in a separate synthetic-only database with namespace/role adaptation and a review/context/checksum overlay. Active B2 data, original migrations, cohort, manifest and retrieval algorithms are unchanged. This is not authorization for medical selective indexing. [E3 architecture](SELECTIVE_INDEXING_ARCHITECTURE.md) · [Measured proposal](SELECTIVE_INDEXING_RESULTS.md)

The owner approved only the pinned 200-document B1.1 cohort. The B2 registry contains the exact source IDs, and a database allowlist independently restricts accepted document identities. The offline CLI runs against the existing pinned Supabase PostgreSQL 17.12 image and pgvector 0.8.2 on a separate local volume with Docker networking disabled and PostgreSQL TCP listeners disabled. It uses the Docker-controlled Unix socket and the image's migration role only in the isolated pilot. The Supabase Data API configuration continues to expose only `app_api`. This pilot shares no application database, Auth state, patient data or application credentials. F06 remains open.

## Entities and collection scope

```mermaid
erDiagram
    APPROVED_COHORT ||--o| DOCUMENTS : permits
    APPROVED_COHORT ||--o| FINDINGS : governs
    SOURCES ||--o{ DOCUMENTS : provides
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS ||--o{ MEMBERSHIPS : belongs
    COLLECTIONS ||--o{ MEMBERSHIPS : classifies
    DOCUMENT_VERSIONS ||--o{ SECTIONS : contains
    SECTIONS ||--o{ PARENTS : bounds
    PARENTS ||--o{ CHILDREN : expands
    CHILDREN ||--o{ EMBEDDINGS : encodes
    EMBEDDING_CONFIGS ||--o{ EMBEDDINGS : identifies
    LAYOUTS ||--o{ PARENTS : defines
    LAYOUTS ||--o{ INDEX_VERSIONS : selects
    INDEX_VERSIONS ||--o{ INDEX_DOCUMENTS : stages
    INDEX_VERSIONS ||--o{ INDEXING_RUNS : journals
    INDEX_VERSIONS ||--o| ACTIVE_INDEXES : publishes
    SECTIONS ||--o{ TERM_ASSOCIATIONS : mentions
    TERMINOLOGY ||--o{ TERM_ASSOCIATIONS : names
    TERMINOLOGY ||--o{ TERM_RELATIONS : classifies
```

| Collection | Pilot scope |
| --- | --- |
| Clinical guidelines | Eligible guidelines with offline provenance |
| Biomedical research | Eligible reviews, meta-analyses and other approved research |
| Medical references | Eligible textbook material and chapters |
| Indian healthcare | Cross-cutting jurisdiction or approved India classification |
| Patient education | Unavailable until evidence meets existing licensing and quality gates |
| Medication knowledge | Reserved for a later milestone |
| Medical terminology | Separate verified terms and source-provided classification relationships |

Membership rows reference document versions. They share the same sections, parent/child spans and vectors. Reference records retain the canonical normalized and raw artifact locators, checksums, A4 finding, license and clinical review status. Eligibility enforcement precedes structure generation. Parent spans reference the same eligible section, with zero-based source coordinates. Child contents must exactly match their section substring. Stored child and section hashes are validated in PostgreSQL. Section excerpts in a restricted document omit its title and heading metadata under the existing B1.1 rule. [A4 controls](RETRIEVAL_ELIGIBILITY.md)

## Model spaces and independent retrieval

Each model configuration pins repository revision, artifact hashes, tokenizer, query and passage formats, pooling, normalization, dimensions, scoring and inference precision and runtime. The pilot registers BGE-small 384, MedCPT 768, BGE-M3 1,024 and Qwen3 384, 512 and 1,024. Only BGE-small is indexed on the actual 200 documents. Deterministic fixtures exercise alternate scoring and dimensions.

One dimensionless pgvector table holds native vectors. A composite foreign key ties configuration, width and metric to the model contract. A dimension check and a cosine nonzero-norm check enforce that contract. Exact ranking filters by configuration first. The pilot HNSW expression index applies to the one eligible BGE-small configuration and its 384-dimensional cosine space. Separate model-specific indexes can be considered once other spaces warrant them. This design supports multiple model identities even at the same width and avoids repeating the schema for each width. [pgvector index strategies](https://github.com/pgvector/pgvector/tree/v0.8.2#filtering)

Lexical ranking uses a generated `simple` tsvector, GIN, `plainto_tsquery` and `ts_rank_cd`. The simple dictionary avoids English stemming and retains stopwords. PostgreSQL still parses punctuation and scientific tokens through its text-search parser. Exact terminology lookup supports codes, labels and normalized aliases separately. PostgreSQL ranking and AND-style query parsing differ from BM25. B2 measures the lexical and vector paths independently. [PostgreSQL text search](https://www.postgresql.org/docs/17/textsearch-controls.html)

## Lifecycle and retrieval security

1. Reverify the exact source cohort and current A4 snapshot. Preserve explicit excluded states without loading excluded bodies.
2. Commit a staging manifest with model space, source receipt, layout and expected per-document counts. A bounded vector cache binds the execution profile, layout and passage identities.
3. Load each document and its complete eligible spans in one transaction. Replaying a committed document leaves the rows intact. An interrupted or incomplete manifest remains unavailable for retrieval.
4. Check the authority and completed targets before switching a model's active manifest. The reader resolves the active source version and denies withdrawn or newly restricted evidence. A separate monotonic denial record applies to every index version and prevents its restoration through rollback.
5. Invalidate whole indexes through the restricted maintenance function. Historical private vectors may remain in storage for replay and comparison. Retrieval sees only rows authorized by the active manifest and current findings. The CLI compares the external A4 receipt before and after evidence reads to fail closed on source changes.

Tables use force-enabled RLS and a dedicated no-login ownership role. Read and indexing roles are also no-login. They receive only execute on their scoped functions, with fixed search paths and no base-table grants. The Docker and database administrators remain trusted inside this isolated environment. Request-serving roles, including Supabase's service role, receive no schema usage. Source text and synthetic queries enter PostgreSQL through bound values over stdin. Maintenance uses the same isolated socket and the existing owner-controlled Docker boundary. This does not change the Supabase application lifecycle or F06 acceptance. [PostgreSQL row security](https://www.postgresql.org/docs/17/ddl-rowsecurity.html)

The vocabulary store uses the pinned Orphadata releases with Orphanet attribution under CC BY 4.0. Associations are limited to matching codes present in a verified eligible section. No synonym or classification is inferred. [Terminology provenance](MEDICAL_TERMINOLOGY.md)
