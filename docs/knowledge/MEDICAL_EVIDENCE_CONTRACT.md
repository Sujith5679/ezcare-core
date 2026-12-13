# Medical evidence contract v1

Contract identifier: `ezcare.medical-evidence.v1`. This is an offline **candidate/reference contract**, not a medical fact, answer, clinical approval or permission to execute a clinical action. Pydantic contracts reject unknown fields and invalid source offsets. The physical registry is normalized so one source span can support several separately reviewed associations without copying medical text.

| Entity | Versioned identity and content |
| --- | --- |
| Topic | The original 100 stable `topic-NNN` identifiers and canonical names. Their catalogue remains unchanged. |
| Focus | The 20 accepted E1.2 engineering views, stable focus IDs, names and explicit catalogue-link relation. Fifteen views have engineering-label equivalence; five have related, non-equivalent scope. |
| Evidence | 396 stable span IDs; exact source document/version; raw/normalized paths and hashes; section and Unicode character offsets; span/section/original/cleaned content hashes; A4 payload hash; publisher, source type, collection, attribution and licence; dates/language/jurisdiction; qualification and surrounding-context references. No excerpt body is stored. |
| Association | 808 independently identifiable focus/aspect links, each with pending technical relevance and clinical status. General management is normalized to the `management` aspect. One evidence pointer can support several associations. |
| Terminology | Source-linked proposed/verified/rejected publisher synonyms or broader/narrower/related relationships. Verified synonym lookup requires explicit reviewer provenance and a currently valid source-range hash. No synonym was verified by the E2 import. |
| Technical review | Append-only accept, reject, uncertain or context-required decision, finite reason, local owner actor, timestamp and exact evidence revision. It does not change clinical review. |
| Lifecycle | Current/withdrawn/superseded local pointer state plus events. Current A4/source authority is rechecked independently; a locally current pointer can still be denied. |

Aspects are `definition`, `causes`, `symptoms`, `diagnostic_information`, `management`, `prevention`, `warning_signs`, `precautions` and `population`. Source integrity, technical relevance and qualified clinical review are separate dimensions. E2 can record technical review only; its clinical status is constrained to `pending` and there is no clinical-approval command.

## Source and context semantics

Offsets are half-open `[start,end)` Unicode-character ranges in the exact A4-cleaned section, not byte offsets or positions in an invented paraphrase. The raw/normalized pins and A4 transformation hash retain the reconstruction path. Context stores the complete required section and ancestor identities/hashes. Negation, uncertainty and population cue ranges point into that source; they are deterministic text cues, not verified medical assertions or an exhaustive clinical qualification review.

Resolution verifies current A4 eligibility, canonical source version, file/content hashes, metadata, permitted sections, hierarchy and every qualification range. Only current permitted source text can satisfy a context reference. A held/missing ancestor, changed hash, unavailable qualification or insufficient aggregate character budget returns structured insufficiency. No cached recovery excerpt can reconstruct excluded information. The registry stores no medical excerpt cache.

Optional lookup text is returned once per unique document/version/section/hash in `source_context`, within the aggregate context budget. Individual evidence results retain source offsets and context pointers. This pool is ephemeral and is removed along with candidate references on final authority failure.

Publication/revision dates describe publisher metadata, not verified medical currency. `none_recorded` withdrawal/supersession means no qualifying recorded signal; E2 does not refresh publisher status. Indian affiliation never establishes clinical jurisdiction or patient applicability. Population and Indian applicability remain unassessed. English/Hindi/Tamil record types are supported, while all actual imported records remain English and no authoritative translation coverage is claimed.

## Operation eligibility and lookup outcomes

E3 shares the operation/review/collection policy with its adapter over vector retrieval. The v1 evidence records and their operation grants remain unchanged. Offline `index_plan` is bounded source-context/layout analysis and grants no real embedding or activation permission. Candidate, technical and unavailable clinical modes remain distinct. [Unified E3 eligibility](UNIFIED_EVIDENCE_ELIGIBILITY.md)

The E2 scope permits only `offline_lookup` and `source_context_inspection`, conditional on fresh authority and permissions. It grants no embedding, public redistribution, answer-generation or clinical-use operation. A permissive source licence does not expand the owner's current workflow authorization. Existing NLM, NIH, Indian/WHO and publisher-access holds remain unchanged.

Lookups return `candidate_evidence`, explicit unknown/ambiguous/unpopulated scope, unavailable evidence, insufficient context, or current-authority/source denial. Returned rows remain visibly unreviewed candidates even after technical acceptance; `verified_medical_knowledge` remains false. Rejected associations and withdrawn/superseded pointers are withheld. `accepted_only` currently returns no actual evidence because the owner has applied no technical acceptances.

The five related views (vomiting, dehydration, anaemia, allergies and skin infections) do not silently populate narrower/broader canonical topics. Use their explicit focus IDs for candidate inspection. Canonical requests without an equivalent populated view return unavailable scope. Verified synonyms are never inferred from the engineering search-term lists.

Implementation: `src/ezcare_core/knowledge/structured/{contracts,store,authority,importer,service,ranking,cli,evaluation}.py`. Storage and source-linked evaluation receipts are described in [the engine design](STRUCTURED_MEDICAL_KNOWLEDGE.md) and [lookup architecture](TOPIC_LOOKUP_ARCHITECTURE.md).
