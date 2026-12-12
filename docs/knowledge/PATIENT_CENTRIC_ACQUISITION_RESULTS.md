# E1 patient-centric acquisition and licensing results

E1 completed the rights and metadata investigation and the offline corpus audit. The owner authorized at most 30 official metadata-and-rights requests, 12 MiB total and 2 MiB per page. Actual usage was **26 requests and 1,048,345 response-body bytes**. Twenty requests returned HTTP 200, including two NCBI access challenges. Three exact item requests returned 301, two endpoints returned 403, and one failed hostname resolution. Canonical Wayne item metadata URLs were requested directly with redirects disabled. Access-denied pages and challenges stayed held.

No new medical publication was acquired or normalized. No embeddings or additional real index rows were generated. Source policies and exact publication metadata were retained as investigation evidence. Rights holds and activation decisions remain pending. [Detailed rights findings](DATASET_RIGHTS_MATRIX.md)

## Results and reviewable outputs

- All 4,280 existing patient-education records have source-specific rights and operation decisions in the metadata audit.
- The three tracked JSON manifests contain eight source policies, 100 topics, six source-specific acquisition or rights proposals, and nine draft publisher clarification requests.
- Wayne State supplies three exact CC0 item candidates. Each still requires an approved content request, individual rights check and visual-fidelity review. The current E worker accepts reviewed XML/JSON replays and fixtures; a PDF intake extension must be reviewed within E before these items are processed.
- NHS, MedlinePlus and NIH reuse terms need operation-specific decisions for the planned India-facing RAG and distribution uses. Existing artifacts should be reused after a documented policy decision.
- Source activation, candidate review and future indexing have separate queues. Each proposal names sources, endpoints, publications, requests, transfer, storage, processing limits and its gate.

The machine-readable acquisition proposal is ready for owner review. For Wayne, the proposed first content batch is one owner-selected exact item, at most eight requests, 8 MiB transfer, 12 MiB storage and 60 seconds processing. Resolve and pin its official download link before authorizing the content request. The current authorization covers only investigation. Other proposals cover exact edition metadata and rights review, NHS use clarification, retained first-party re-evaluation, and scoped India and WHO review.

The record-level audit groups exact license classes, source terms, retained ownership scope, geography, third-party exclusions and each requested operation. The 4,258 NLM and 22 NIH records are candidates for a separately documented scope decision or publisher clarification. Zero records received a new permission grant. All nine expanded operations remain pending, while historical exact-artifact storage and normalization retain their original scope.

## Reproduction

Backend verification passed **475 pytest cases**, including 15 new E1 cases. Frontend verification passed **26 Vitest cases**, lint, TypeScript and build. Ruff passed. Read-only fingerprints matched the existing 200 documents, 3,104 sections, 3,858 parents, 6,678 children and 6,678 vector values under the original active B2 manifest.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge acquisition patient-centric-audit
& $knowledge acquisition patient-centric-plan
```

The first command reads current validated A4 metadata and writes `data/corpus/patient-centric-e1/coverage.json`. The second renders the review queue and proposed limits. They perform zero publisher requests. The approved online investigation receipt, URLs, HTTP outcomes and SHA-256 values are recorded in `data/registry/patient-rights.json`. Its retained page bodies reside under `local-data/e1-rights/`.

## Changed files

The implementation extends `controlled/cli.py` with two E commands and adds `controlled/patient_centric.py`. Three JSON manifests and their `.gitignore` exceptions hold rights, topics and proposals. `tests/test_patient_centric.py` checks operation, territory, attribution, unknown rights, source-link and topic behavior. Project and knowledge documentation record the findings and review gates.

E2, content acquisition, permission-policy changes, additional indexing and clinical approval require separate owner review. F06, authentication and release gates remain open.
