# V0.2.2-A4 retrieval eligibility

E3 exposes the existing source gates through a shared operation-specific interface for structured lookup and its isolated adapter over C. Candidate and technical modes are separate, clinical mode is unavailable, and real embedding/activation operations remain denied. No source hold or permission is relaxed. [Unified eligibility](UNIFIED_EVIDENCE_ELIGIBILITY.md) · [Selection results](SELECTIVE_INDEXING_RESULTS.md)

E2 preserves these gates for structured candidate lookup. Source-pointer integrity does not establish topic relevance, aspect support or clinical applicability. Every returned reference is revalidated against current A4/current-source authority, full required context and a fresh final check. Missing/held ancestor or qualification context produces insufficiency; no cached recovery excerpt reconstructs it. Technical review and local lifecycle records can restrict a candidate, never override source denial or grant clinical approval. [E2 contract](MEDICAL_EVIDENCE_CONTRACT.md) · [Measured results](STRUCTURED_KNOWLEDGE_RESULTS.md)

The quality layer classifies local reference material for the next offline synthetic retrieval evaluation. The chatbot, application storage and clinical approvals have no A4 integration. Every published A4 finding carries clinical review `pending`.

| State | Criteria |
| --- | --- |
| `offline_synthetic_evaluation` | Globally reusable text, canonical integrity and no observed quality gate requiring review. |
| `restricted_sections` | The analysis found an explicit section-level visual dependence signal. Future evaluation must enforce the section exclusions before using other content. |
| `requires_structural_review` | Source structure unavailable, original headings not aligned, empty normalized text or unresolved encoding/control markers. |
| `requires_visual_fidelity_review` | Complex table geometry, likely PDF reading-order issue, or visuals whose role could not be verified. |
| `requires_source_currency_review` | Older evidence, future-dated publication metadata or a recorded correction signal. A foundational source stays available for manual evaluation of applicability. |
| `license_restricted` | The record falls outside the current globally reusable CC BY/CC0 automatic evaluation boundary. Receipt-only material can still be inspected within the previously approved local scope. |
| `privacy_review_required` | Explicit identifier or suspicious contact/context match. Legacy preview and export are held. Heuristic screening does not establish anonymization. |
| `untrusted_content_review` | Instruction-like content or suspicious markup. Legacy preview and export are held until review. |
| `withdrawn_or_superseded` | An observed withdrawal, retraction or concern status, or a source version that has been superseded. |
| `quarantined` | The acquisition journal already excludes the item. A4 reports its identity and reason without loading excluded prose. |

A primary state is chosen in restrictive order. Secondary reasons and section-specific holds remain visible. Privacy, suspicious content and withdrawal checks take precedence over license and formatting checks. Unknown and restricted sections require explicit handling before any future retrieval implementation. Quality metadata is explainable and separate from clinical approval, evidence grading and F06. [Quality findings](CORPUS_QUALITY_RESULTS.md)

B2 applies the A4 and B1.1 rules before accepting content for the exact owner-approved cohort. Current source version and finding must match during staging and retrieval. Lost authority blocks evidence reads and activation. Denial applies to every historical index and parent span. The pilot retains the pending clinical-review status. [B2 retrieval security](KNOWLEDGE_DATABASE.md#lifecycle-and-retrieval-security)

E candidate rights and A4 findings apply to local replay and previews. Successful technical review records a candidate decision. It grants no active retrieval or clinical authority. E's index proposals, promotion and rollback use a separate fixture ledger. A detected real status change produces a review proposal for the existing B2 authority boundary. [Candidate review](CANDIDATE_REVIEW_WORKFLOW.md)

E1 records separate proposed permissions for nine operations, including embeddings, excerpts, generative RAG, redistribution and training. A metadata-confirmed topic association leaves aspect adequacy unassessed. All proposed permission changes remain pending, with current A4 rules authoritative. [E1 dataset rights](DATASET_RIGHTS_MATRIX.md)

