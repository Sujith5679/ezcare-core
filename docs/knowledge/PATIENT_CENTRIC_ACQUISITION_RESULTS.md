# E1 patient-centric acquisition and licensing results

## Approved acquisition continuation — 2026-12-12

The authorized initial batch was executed. **Three new medical HTML publications were retained, all under item-specific rights hold. Zero were normalized, zero became eligible for offline indexing, and no vectors or index rows were created. The patient-oriented eligible-dataset objective remains blocked.** This is separate from the accepted investigation recorded below.

| Source | Actual new medical bodies | Normalized / eligible | Observed result |
| --- | ---: | ---: | --- |
| SA Health | 3 | 0 / 0 | Common cold, influenza and viral gastroenteritis. Each item's `dcterms.rights` declares BY-NC-ND unless otherwise marked. The site's CC BY 4.0 policy explicitly gives specific item terms priority. Conflict held for clarification; no permissive interpretation or source activation. |
| Health New Zealand | 0 | 0 / 0 | Copyright and catalogue accessible; robots.txt disallows this crawler. All 11 pinned medical candidate URLs remained unrequested. The migrated-site applicability and individual publication terms remain unverified. |
| Wayne State | 0 | 0 / 0 | Asthma metadata declares CC0. Owner separately approved the resolved download and then its exact official redirect. The redirect destination returned HTTP 403. No PDF body, extraction or visual-fidelity assessment; no alternative download attempted. |

The three SA bodies occupy **194,286 bytes**, stored once in hash-sharded `data/datasets/sa_health/patient_education/raw/`. The canonical acquisition journal records exact canonical URL identities and rights-held status; E's separate review ledger records three versioned candidate decisions. No normalized record or A4 active-manifest entry was added. Rights are checked before A4 medical-body processing, so actual quality and privacy results are **not assessed**, rather than passed. Previously retained rights-held bodies were not reopened.

### Exact identities and rights evidence

The supplied SA percent-encoded copyright and Conditions URLs returned HTTP 302 to a 404 page; those destinations were not followed. Independently pinned homepage discovery reached the official literal-plus links. The current [SA copyright notice](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/copyright) states CC BY 4.0 and third-party/mark exceptions, while its specific-licence section gives item terms priority. Its retained SHA-256 is `df9f736296eb582f178573358055bdf2321146b2a5d62d4ba258dccfdfac240e`. The notice was last updated 29 July 2026. The three contradictory item declarations prevent permission clearance.

| SA publication | Official canonical URL | Raw SHA-256 |
| --- | --- | --- |
| Common cold | [Publisher page](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/conditions/infectious+diseases/common+cold/common+cold+-+including+symptoms+treatment+and+prevention) | `209bb8f92d4a24027ab0cdaa6a498365880342a9d57ed78fa09d0e928beae248` |
| Influenza | [Publisher page](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/conditions/infectious+diseases/flu/influenza+seasonal+-+including+symptoms+treatment+and+prevention) | `a7d4200b476d4b8a19def2bdb9fc7704ade8e64c1b413e4c9973c14778b75434` |
| Viral gastroenteritis | [Publisher page](https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/conditions/infectious+diseases/viral+gastroenteritis/viral+gastroenteritis+-+including+symptoms+treatment+and+prevention) | `777399bbc7f447350ded3cad3c9d01dce497e7353ed02e9d9404b8d8bc49ebcb` |

Each requested sitemap alias and its attested canonical identity is pinned in [the government manifest](../../data/registry/patient-government-batch.json). The exact policy, catalogue, robots, discovery and request URLs, status codes, public peers, retained object checksums and blockers are in [the metadata receipt](../../data/registry/patient-acquisition-receipt.json). Medical bodies are ignored by Git.

New Zealand's [copyright page](https://www.healthnz.govt.nz/copyright) describes CC BY 4.0 first-party text, excluding photographs, illustrations, logos and third-party copyright. Its opening ownership statement still names `info.health.nz`; no individual migrated medical page was requested to resolve applicability. The [robots policy](https://www.healthnz.govt.nz/robots.txt) permits named search engines but disallows other crawlers. EzCare did not impersonate one. Retained policy SHA-256: `d13d8fca3a4ee374da62bcef33680bba219b6d563ed81158e97c080849c7372e`; robots: `b67c0f72aea8c78711642a9397a0aa6acc92838b2de46d9f33857a4f3d9bf750`.

Wayne's exact routes and separate owner approvals are in [its manifest](../../data/registry/patient-wayne-batch.json). The metadata-selected `/context/pat_edu_proj/article/1033/type/native/viewcontent` returned 302; the approved `/cgi/viewcontent.cgi?params=/context/pat_edu_proj/article/1033/type/native/&path_info=` returned 403. The access-held metadata candidate is recorded in the canonical journal. No PDF parser extension was necessary because no PDF was obtained. Visual fidelity remains an explicit prerequisite.

### Resource use and coverage

| Batch | Requests | Response-body bytes retained/read | New medical bodies |
| --- | ---: | ---: | ---: |
| Combined government batch | 16 / 80 | 3,015,417 / 52,428,800 | 3 / 20 |
| Separately approved Wayne batch | 3 / 8 | 2,079 / 8,388,608 | 0 / 1 |
| Total | 19 | 3,017,496 | 3 |

Government responses comprised 13 HTTP 200 results and three held redirects; Wayne returned one 200 robots policy, one 302 and one 403. Counts include discovery/policy attempts. Transfer measures bytes actually read from response bodies, excluding unread error bodies, headers and TLS overhead. Concurrency was one. TLS verification stayed enabled. Government HTML stayed below 2 MiB per response. The batch-owned artifacts and reports used approximately **3.04 MiB** before the final metadata handoff receipt; the receipt records the final exact disjoint file sizes. Shared canonical-journal and E-ledger allocations are listed separately because they also contain historical work. The historical corpus was preserved.

The official SA sitemap exposed 1,441 unique links of all kinds; the combined filtered catalogues exposed 274 condition-path URLs (248 SA, 26 NZ). These include catalogue and category pages and do not establish a count of eligible publications. No source has a verified eligible expansion catalogue.

Existing normalized patient-education records remain **4,280**, including all **4,258 NLM and 22 NIH** rights holds. Three new source-linked restricted candidates map to existing topics `topic-001`, `topic-002`, and `topic-021`. The prior catalogue already had candidate links for those topics: topics with source-linked candidates stay **93/100**, while eligible topic coverage stays **0/100**. Independently reviewed warning, precaution, population and jurisdiction aspects remain zero. Actual held documents have no automated aspect mappings; their medical sections were not processed past the rights gate. All nine aspects remain restricted or unassessed. Hindi, Tamil and India-applicable reviewed evidence remain zero. The new raw-body jurisdiction distribution is AU: 3, NZ: 0, IN: 0. No translations were generated or foreign numbers rewritten.

### Implementation and verification

`controlled/network.py` checks exact URL authorization, all resolved addresses, actual TCP and TLS peers, hostname-verified TLS, response type and size, cumulative requests/transfer, storage, timeouts, rate limiting and cancellation. It connects to a checked literal IP with publisher hostname SNI; redirects are never followed automatically. Cached objects are checksum checked; failed attempts are not silently retried. HTTP 429 holds the source. Offline continuation refuses uncached network requests.

`controlled/government.py` supplies reusable SA/NZ discovery, identity, rights, date and article-boundary adapters. It preserves hierarchy, negations, numerical units and foreign guidance, excludes website controls and holds unknown item terms, third-party ownership and uncertain visuals. Potential aspect matches carry section identifiers, section offsets and exact original HTML section character ranges where unambiguous; they remain unreviewed. The existing E read-only, network-denied worker runs A4 before canonical acceptance. Privacy failures prevent normalized-record persistence. Tests exercise these paths with isolated synthetic HTML, including the real worker subprocess. No permissive source policy was added to A4.

`controlled/patient_batch.py` reuses `Corpus`, its immutable artifacts/versioning and cursor journal, plus E's `Store`, `Gap`, `Item` and transitions. New sources remain disabled in the general registry. Review findings stay in E's candidate layer instead of rewriting the active global A4 snapshot, whose checksum participates in B2 authority. Bounded stage writes and serialized transport remain within the initial limits. E preview/index-plan controls are unchanged; general government-candidate previews are not enabled.

Final verification: **519 backend pytest cases**, including **44 new acquisition cases**, and **26 frontend Vitest cases**; Ruff lint/format, ESLint, TypeScript and Vite build passed. Both offline resume and `--fetch` resume reused existing objects and made **zero additional requests**. The active B2 manifest remains `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`; authority remains `446cc482a5e3ce0298dda34af2f6717adb5ddfd0ae0216a860e144168d4859c4`. Read-only checks matched 200 documents, 3,104 sections, 3,858 parents, 6,678 children and every stored vector fingerprint. Exact values are in the metadata receipt.

### Tested continuation commands

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge acquisition patient-centric-batch
& $knowledge acquisition inventory
& $knowledge acquisition patient-centric-plan
Get-Content -Raw 'data\registry\patient-acquisition-receipt.json' | ConvertFrom-Json
```

`patient-centric-batch` is offline by default. Its optional `--fetch` uses only remaining pinned initial-batch authorization and respects recorded rights/access holds; the verified resume made no requests. Do not delete receipts to reset budgets. Changed policies, fresh publisher access or expansion require a separately reviewed manifest and authorization. Local generated files are `data/corpus/e1-government-batch/{network,results,coverage,expansion-proposals}.json` and `data/corpus/e1-wayne-batch/network.json`.

The 100/300/500/1,000-publication outputs are **unapproved planning checkpoints**, not completed or eligible batch manifests. Expansion is conditional on a successful rights-cleared pilot. [Nine publisher clarification drafts](PUBLISHER_CLARIFICATION_DRAFTS.md) are ready for owner use and remain unsent. Resolve SA item terms, obtain publisher-permitted NZ access and Wayne download access, then assess actual medical quality, visual fidelity and clinical applicability. F06, authentication and release acceptance remain open. No E2 work began.

## Historical accepted investigation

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
