# Offline retrieval contract v1

`RetrievalService.run(Request, Config) -> Result` produces the internal result version `ezcare.knowledge.retrieval.v1`. It accepts a synthetic query of 1 to 400 characters, an optional ordered collection set and explicit specialty, evidence type, source, jurisdiction and version filters. The CLI implements one approved local embedding adapter. Alternate registered configurations can be exercised with injected embeddings and matching active manifests.

| Field | Meaning |
| --- | --- |
| `query_id`, `query` | Digest of NFC and whitespace-normalized query, original and normalized text, deterministic hints, exact identifiers and verified expansions |
| `configuration`, `manifest` | Versioned operational parameters and active source-bound B2 manifest |
| `requested_collections`, `available_collections`, `filters` | Effective selected collections, populated evidence collections, and unchanged metadata filters |
| `candidate_counts`, `explanation` | Dense and lexical counts, fallback, deduplicated fusion count, path ranks, raw scores, RRF contributions, final ranks and reasons for omitted candidates |
| `passages` | Exact eligible child spans and hashes, stable child/parent/section/document/version identifiers, clinical review state, publisher URL, provenance fields and license |
| `parents` | Unique eligible parent spans with zero-based source offsets, token cost and hash |
| `terminology` | Verified exact and alias matches, eligibility association flag, license, release digest and source-provided classification relationships |
| `diagnostics`, `sufficiency`, `limitations` | Observed scope, corpus, ranking and budget issues, explicit insufficiency or unassessed adequacy, and review limits |
| `timings_ms` | Offline wall time by component and end to end |

Normal output has an empty per-candidate explanation list. The owner CLI's `explain` operation adds bounded rank and outcome metadata. Child offsets are zero-based half-open, and parent text is assembled from the same verified section. Setting the parent budget to zero requests child passages alone. Parent records are omitted whole on exhaustion, with an omission count and a separate heuristic cue count for warning or qualification wording. A mixed-outcome wording diagnostic flags possible polarity differences for review. It does not establish contradiction, agreement or applicability.

`insufficient_evidence` identifies missing selected coverage, too few eligible candidates, unsupported exact identifiers, or context restrictions under the selected budget. `unassessed` means retrieval returned evidence and did not encounter these procedural blockers. All evidence remains pending review. No universal similarity threshold is used.

A changed manifest, stale A4 receipt, revoked result or source integrity failure terminates the operation with a sanitized error before returning evidence. Diagnostics are for local inspection and include no request-serving credentials or dataset-local canonical paths. [Architecture](HYBRID_RETRIEVAL_ARCHITECTURE.md)
