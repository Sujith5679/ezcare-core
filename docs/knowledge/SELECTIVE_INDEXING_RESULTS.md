# E3 selection and selective indexing preparation results

The owner accepted E2 at `11b2135` and authorized E3 preparation. This milestone uses the existing local corpus and model/tokenizer pins. No publisher/provider request, real embedding, medical index activation, application/chatbot integration, clinical approval, commit or push is performed.

## Evidence investigation

All **808 associations**, including **124 safety-priority associations / 106 spans**, were investigated through current source/context checks and automated review signals. These are source-integrity and text-cue checks, not 808 independent relevance judgments.

| Automated signal | Associations flagged |
| --- | ---: |
| Medication/adverse-effect context | 217 |
| Study/service setting | 108 |
| Population restriction | 343 |
| Negation | 431 |
| Uncertainty | 400 |
| Foreign-guidance wording | 30 |

Signals overlap. The original 20 source-inspection proposals plus 12 additional safety proposals give **15 proposed rejections / 17 context-required proposals**. Zero were applied automatically. **808 owner technical decisions remain pending; clinical approvals and independent relevance judgments remain zero.** [Selection policy and investigation limitations](KNOWLEDGE_SELECTION_POLICY.md)

## Measured layout comparison

The same pinned BGE-small tokenizer and existing protected chunker were used for all three layouts: 384-token child, 800-token local parent, 10% overlap, no tokenizer truncation. Existing weights were not loaded. Numbers describe embedding inputs and source-storage estimates, not generated vectors.

| Measure | A: full permitted sections | B: recovered ranges | C: evidence-focused children + complete recorded context |
| --- | ---: | ---: | ---: |
| Documents with child chunks | 124 | 123 | 118 |
| Canonical sections retained for source storage/context | 3,296 | 319 | 500 |
| Child chunks | 6,112 | 735 | 595 |
| Local parents | 3,602 | 427 | 391 |
| Child tokens, median / P95 / max | 146 / 376 / 384 | 145 / 373 / 383 | 276 / 377 / 384 |
| Total embedding input tokens | 1,062,688 | 122,383 | 138,230 |
| Repeated child hashes | 76 | 4 | 0 |
| Overlap characters | 287,026 | 58,594 | 22,164 |
| Float32 vector payload estimate, including 8-byte vector header | 9,436,928 B | 1,134,840 B | 918,680 B |
| Canonical section UTF-8 bytes | 5,211,913 | 1,120,349 | 1,198,314 |
| Estimated database bytes | 47,891,209 | 6,251,181 | 5,363,450 |
| Safety spans with any child representation | 100/106 | 106/106 | 100/106 |
| Safety spans completely covered by child units | 89/106 | 100/106 | 89/106 |
| Represented safety spans with complete recorded context links | 100/106 | 3/106 | 100/106 |

Across all 396 source records, A/C represent 363 spans, completely cover 343 in child units and link recorded full context for 363. B represents 395, completely covers 388 and preserves recorded full context for 25. These counts are automated structural coverage, not independent medical relevance.

B's exact-range starts can produce different protected units from complete canonical sections; its better span coverage does not establish safe surrounding context. A/C retain the same 40 oversized atomic-unit and 84 oversized-table holds from full-section chunking. C does not truncate or bypass those holds to improve coverage. Complete recorded section/ancestor context is not a clinical adequacy judgment. Referenced tables elsewhere, specialty/population scope and semantic relevance remain review questions.

Required recorded context across the 396 source pointers ranges from **66 to 37,277 characters**, median **3,194**, P95 **31,045**. C keeps 595 source-focused embedding inputs and records complete context dependencies rather than embedding all surrounding source text. Six candidate documents have no C child representation; the maximum source manifest still explicitly lists all 124 candidates. Unrepresented/partial records remain gaps, not approved omissions or completed topic coverage.

Database estimates use canonical section UTF-8 bytes + three times vector payload for heap/index allowance + 2,200 bytes/child + 256 bytes/parent. They exclude WAL/temp/backup and are estimates, not measured indexed medical database sizes. No actual E3 medical index exists.

**Recommend C for an initial offline candidate experiment**, subject to explicit approval of the exact manifest and acceptance of its recorded gaps. BGE-small is the reproducible baseline proposal, not the final model choice. BGE-M3 and Qwen3-Embedding-0.6B configurations retain existing pinned artifacts, pooling, normalization, dimensions, query prefixes and limits for E4; neither executes here.

## Exact authorization proposal

The ignored `data/corpus/selection-e3/manifest.json` is the owner-review artifact; `selection validate` reports its exact SHA-256 and current source validity. Its checksum binds all 124 source identities/versions/hashes, 595 child locators/context links, review generation, policy/code pins and model/tokenizer revisions. Execution flags remain false.

**Exact proposed manifest SHA-256:** `7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327`. `selection validate` rechecked every child slice and recorded context dependency against current permitted canonical sources. The logical future namespace is `ezcare_e3_experiment`; only the separate synthetic fixture database is installed now. A separately reviewed executor/activation change is still required after any owner authorization; there is no real uploader enabled by this preparation.

- Baseline model: `BAAI/bge-small-en-v1.5`, revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, 384-dimensional normalized CLS, cosine. Reuse existing local weights; **zero download budget**.
- Layout C: 595 proposed embeddings / **138,230 total input tokens**; complete source/context revalidation required at execution.
- Vector payload cap: **918,680 bytes**; database cap **256 MiB**; new working-storage cap **512 MiB**; process memory cap **2 GiB**; four CPU threads, batch 16, **30-minute wall-time cap**.
- Scope: isolated candidate research only. No clinical use, patient endpoint, publisher/provider requests, paid fallback, B2 change or final model selection.
- Separate owner authorization must identify the exact final manifest SHA-256, cohort, model, layout, caps and whether medical activation is permitted. E3 provides no command that treats approval as already granted. Any changed source/review/policy/model/layout/resource pin invalidates this proposal.

## Evaluation, verification and limitations

The source-family-separated suite has **320 questions / 20 topics / eight scenario types / two partitions**, with **72 development and 52 frozen sources**. All manually inspected proposal-source families remain development-only. Eight question cells have no source in their partition and report unavailable. All labels are null; no clinical correctness or independent relevance score is claimed. Metadata family checks must receive independent DOI/PMID/series/close-publication and leakage review before E4 scoring or tuning. [Prepared suite](../../data/evaluation/selection/e3-suite.json)

The separate database `ezcare_e3_fixture` reuses the exact B2 migrations with namespace/role adaptation plus the E3 policy overlay. Rollback-only real PostgreSQL fixtures verify **30 named SQL scenarios**, including reader/indexer/request-role denials, forced RLS, manifest immutability, source/vector checksum failures, context dependencies, synthetic dense/lexical retrieval, review isolation, atomic switches, rollback, rejection, withdrawal, supersession, permission loss and stale authority. One synthetic fixture vector is rolled back; zero medical vectors or active medical indexes are retained.

**713 backend pytest cases passed, including 71 new E3 cases; 26 frontend cases passed.** Ruff lint/format, ESLint, TypeScript and build passed. The separate PostgreSQL fixture passed all 30 named SQL scenarios. Tests cover operation rights, source/collection/context gates, rejected and pending review isolation, exact manifest/child validation, protected chunk units, family partitions and the common dense/lexical/hybrid adapter with synthetic responses. The fixture database retains zero documents, children, vectors or index manifests after rollback. Its measured database size is 11,097,779 bytes, including schema/fixed overhead and rollback allocation; this is not the medical index's storage size.

Final preparation took **157.950 seconds** and generated **2,316,657 bytes** of local metadata/manifests/receipts. Twenty common structured-adapter requests over all focused topics returned candidate evidence, with P50 **3,968.888 ms**, P95 **4,274.131 ms**. Shared in-memory policy averaged **0.000765 ms/call** over 10,000 iterations, excluding source checks. Whole-process peak RSS was **197,476,352 bytes**. The final lookup run overlapped the tokenizer dry run, so these are workstation-load observations, not isolated latency targets or a paired speed comparison with E2/dense retrieval. Fresh source/authority checks remain enabled. The fixture schema/lifecycle invocation took **878.063 ms** on the recorded run. Exact receipts are in ignored `data/corpus/selection-e3/verification.json`.

Read-only before/after B2 checks matched the active manifest `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`, authority `446cc482a5e3ce0298dda34af2f6717adb5ddfd0ae0216a860e144168d4859c4`, and complete document/section/parent/child/vector fingerprints: 200 documents, 3,104 sections, 3,858 parents, 6,678 children and 6,678 vectors. Exact receipts stay in ignored `data/corpus/selection-e3/`. The proposed data-storage estimates above exclude fixed database overhead as well as WAL/temp/backup.

Source collections remain 60 guidelines, five textbook records and 59 research reviews; no patient education, verified Indian knowledge, verified real synonyms, Hindi/Tamil coverage or clinical approval is added. F06 and all authentication/security/release gates remain open.

## Reproduction

Use the existing Python 3.13 Core environment, local accepted corpus and locked B1 tokenizer runtime. No dependency/model installation is needed on the current workstation. Source operations fail closed when pins or local files are absent.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge selection investigate
& $knowledge selection prepare
& $knowledge selection validate
& $knowledge selection evaluation
& $knowledge selection lookup fever --aspect precautions
& $knowledge selection lookup fever --mode technical
& $knowledge selection lookup fever --path hybrid
& $knowledge selection fixture
& $knowledge selection benchmark
```

`prepare` is a tokenizer/layout dry run; `fixture` requires the existing pinned socket-only PostgreSQL container and makes only rollback-only synthetic writes in the separate E3 database. The hybrid medical lookup reports not authorized. Existing `structured` commands remain available. Generated medical source pointers and receipts stay ignored; tracked evaluation files contain metadata, questions and unapplied proposals only. Stop after E3 preparation for owner review; E4 is not started.
