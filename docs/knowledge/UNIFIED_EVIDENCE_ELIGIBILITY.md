# Unified evidence eligibility — E3.1

`src/ezcare_core/knowledge/eligibility.py` supplies the shared operation/review/collection boundary for E2 lookup and the E3 adapter over C's vector retrieval. It preserves A4/source authority as a separate mandatory check. The accepted active B2 implementation is not modified or promoted to a new source cohort.

## Operations and modes

| Request | Required scope |
| --- | --- |
| `lookup` | Existing `offline_lookup` permission plus current source/context authority. |
| `source_context` | Existing `source_context_inspection` permission; complete permitted source context only. |
| `index_plan` | Authorized offline layout/token/storage analysis using permitted canonical content; grants no embedding or activation permission. |
| Real embedding, activation, redistribution, answer generation or clinical execution | Denied by the common policy and absent from the E3 medical CLI. |

`offline_candidate` may inspect pending, uncertain, context-required or technically accepted mappings within offline research scope. Rejected mappings and non-current source/evidence lifecycle are denied. `technical` additionally requires explicit current technical acceptance. `clinical` always returns unavailable; no aspect is clinically approved.

## Required checks

Before source access, check finite operation/mode, exact allowed licence identity, attribution/publisher/rights provenance, evidence operation scope, current lifecycle, review decision and collection/population/jurisdiction filters. Unknown, conflicting, NC/ND, NLM/NIH agency-text or other held rights do not become grants through a permissive substring or a model/prompt.

Then resolve exact current document/version and A4 payload, permitted sections, raw/normalized/content/section/span hashes, privacy/narrative/held-duplicate gates, source metadata and recorded qualification/ancestor context. Missing or held context and insufficient aggregate character budget fail closed. Source context is original source text, never a reconstructed cached recovery excerpt.

The vector adapter additionally verifies every returned child and local parent against canonical permitted slices, a current topic/aspect association and the requested review mode. SQL checks index/model/source generation, scope bindings, collection filters, context dependencies and vector checksums. The E3 schema can execute only synthetic fixture staging. It grants no rights for the real medical proposal.

Fresh final source authority and review/lifecycle generation checks precede output. Denial clears references and original-context pools. There is no fallback to another source version, cached text, unapproved model or provider. These checks establish procedural integrity; they do not establish semantic relevance, clinical qualification completeness beyond recorded dependencies, or suitability for patients.

## Authority, invalidation and release

A4/canonical-source status and local technical/lifecycle decisions are independent deny dimensions. Withdrawal, supersession, permission changes, stale manifests, rejected mappings and held required context apply across historical indexes and rollback. The SQL request snapshot includes review/context mutations; Python checks a fresh structured-review generation and current A4/source authority. No persistent cross-request cache is introduced.

Source-operation holds, clinical review, authentication and F06 remain open. This offline owner-tool boundary does not authorize request-serving application access or repair database-owner isolation. E5 requires a separately reviewed generation-bound invalidation design with equivalent final checks; successful performance measurements do not waive these requirements.
