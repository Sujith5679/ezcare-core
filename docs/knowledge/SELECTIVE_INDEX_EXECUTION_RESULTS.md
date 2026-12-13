# E3.1 selective executor implementation results

E3 preparation at `c97be79` is accepted. E3.1 implements the offline executor and review remediations. **Implementation and synthetic tests have passed; the milestone is not finalized.** Final executable-manifest validation and the final B2 before/after fingerprint comparison remain pending. A runtime-inspection command could not execute because automatic approval review hit the account usage limit. This is recorded as an incomplete verification step, not a security acceptance or a waived requirement.

No real medical embedding, medical activation, publisher/provider request, model download, source-rights change, clinical approval, chatbot integration, commit or push has been performed. F06, authentication and all release gates remain open. E4 has not begun.

## Code remediation

The E3.1 SQL scope requires explicit topic, aspect, association IDs, collection and review mode before exact dense or lexical ranking. The common C adapter forwards the resolved focus and current eligible association pool, rejects out-of-scope backend rows, and verifies every returned source slice. Candidate inspection, technical review and unavailable clinical retrieval remain separate.

Context dependencies are keyed by child **and association**, rather than by child alone. A shared child can have independent qualification sets; a held qualification or rejected mapping cannot be satisfied using another association's context. The actual PostgreSQL fixtures verify both the positive shared-child case and these exclusions.

The new `ezcare_e3_experiment` database is separate from `ezcare_e3_fixture` and the active B2 database. It reuses the pinned B2 migration templates, private schema, forced RLS, NOLOGIN owner/indexer/reader roles and existing socket-only transport. E3.1 adds immutable executable manifests, owner-only scope approval, exact staging metadata, association-specific context, float32 binary vector checksums/identities and approval-bound activation. Real technical adjudication remains in the canonical E2 workflow; no real owner decision is applied by the executor.

## Bounded executor

The executor reuses the existing local BGE-small CPU implementation. It verifies model/tokenizer files and exact canonical child/context hashes; checks 384-dimensional finite normalized float32 results; uses deterministic input/output identities; and commits only validated complete batches to a SQLite checkpoint. Interruption/resume is idempotent and cannot replace an existing vector with a different result. The stored deadline is not reset by resume.

Worker processes use Windows Job Object memory containment, deadline/cancellation monitoring and a network-denying Python audit hook. Provider credentials are removed from worker environment variables. The worker independently checks the exact approval and manifest before medical model execution. There is no provider adapter, download or fallback path.

The historical E3 preparation artifact remains unchanged at SHA-256 `7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327`, with a preserved copy in ignored `data/corpus/selection-e31/historical-preparation.json`. Its checksum is never treated as execution approval.

## Generated executable proposal — validation pending

Preparation generated this new checksum:

`41d2844bc41069b72897cc43c59ec48a6574d058ba58fda005e38546b96491f5`

The artifact is `data/corpus/selection-e31/executable-manifest.json`; its report is `executable-report.json`. **Do not treat it as a finalized authorization request until final validation passes.** No owner approval receipt has been created for it.

The proposal retains 124 sources, 118 documents with children, 595 child embeddings, 138,230 input tokens, Layout C and the existing pinned BGE-small revision. It contains 1,422 child/association bindings. It preserves all gaps: 33 unrepresented spans, 20 additional partial spans, six unrepresented safety spans and eleven additional partial safety spans.

| Limit | Proposed bound |
| --- | ---: |
| CPU threads / batch size | 4 / 16 |
| Cumulative wall-clock deadline | 30 minutes |
| Process memory | 2 GiB |
| Database storage | 256 MiB |
| Working storage | 512 MiB |
| New child vector payload | 918,680 bytes |
| Model downloads | 0 |

Implementation pins extend beyond the old four files to Core/executor/authority/retrieval code, database migrations and overlays, source/model registries, dependency locks and worker bootstraps. An installed inference/Core-package/base-Python/native-runtime tree digest is included. The executable report lists added/modified dependency paths and changed authorization categories. Real execution requires separate explicit approval of the final validated checksum and scopes: embeddings, staging, activation and retrieval smoke verification. None is inherited from E3 acceptance.

Future smoke verification is prepared to reuse approved child vectors as deterministic query fixtures, with no extra query embeddings beyond the child-vector budget. It verifies the dense/lexical/hybrid integration procedurally and establishes no semantic accuracy.

## Completed verification

- **766 backend pytest cases passed**, including **53 new E3.1 cases**.
- **26 frontend Vitest cases passed**; ESLint, TypeScript and Vite build passed.
- Ruff lint and formatting passed.
- The 30 existing PostgreSQL fixture scenarios and 27 E3.1 scenarios passed separately. The new scenarios cover pre-ranking scope, independent context sets, source/version filters, review/context invalidation, withdrawal, supersession, denied rollback and approval-scope separation. All fixture writes are rolled back.
- Synthetic checkpoint interruption/resume and a replay with zero new worker calls passed.
- The pinned local BGE runtime was tested on two fixed nonclinical shelf/folder marker inputs. The recorded probe took 28.859 seconds and observed 833,126,400 bytes peak parent/worker memory. These are synthetic probe measurements, not medical indexing throughput. Probe vectors are discarded.

The 320-question suite remains unchanged, with null judgments. The metadata audit prepared 1,554 publication-pair entries for independent DOI/PMID/chapter/duplicate/related-publication review; its checks found zero cross-partition matches. This is not an independent leakage guarantee. No independent relevance judgments were generated or applied, and no frozen-partition tuning occurred. Materials are in ignored `data/corpus/selection-e31/independent-adjudication.json`.

## Outstanding finalization

1. Validate the executable checksum against current implementation, runtime, model, source and review dependencies; regenerate it if anything changed.
2. Complete the final read-only B2 document/section/parent/child/vector fingerprint comparison. The initial fingerprint receipt is preserved as `b2-before.json`.
3. Record final verified receipts and only then present the exact owner authorization request.

Actual medical embedding count, medical indexing throughput/storage/build time, real retrieval latency and medical activation remain **not executed**, pending separate owner approval after finalization. Synthetic verification does not establish clinical suitability, repair F06 or grant release acceptance.

## Local verification commands

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge execution status
& $knowledge execution validate --manifest-sha 41d2844bc41069b72897cc43c59ec48a6574d058ba58fda005e38546b96491f5
& $knowledge execution leakage
```

`execution fixtures` repeats the isolated synthetic worker/model and PostgreSQL checks. `authorize`, `embed`, `stage`, `activate`, `rollback` and `smoke` are separate owner operations; do not invoke authorization or medical execution without the explicit approval required by the E3.1 request. Stop after E3.1 owner review; E4 is not authorized.
