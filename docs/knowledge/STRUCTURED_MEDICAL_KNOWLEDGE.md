# E2 structured medical knowledge engine

E1.2 at `a5a3f9d` is accepted for offline synthetic development. E2 imports the accepted 124-document/396-span cohort as a structured **candidate registry** alongside document RAG. It creates no medical facts, answers, translations, embeddings, vector indexes or chatbot route. No publisher request or correspondence is needed or executed.

The registry uses Core's existing local SQLite/file-lock pattern at ignored `data/corpus/structured-e2/knowledge.sqlite3`. It adds no service, graph database, dependency or request-serving database grant. The original corpus, A4 authority and active 200-document B2 pilot are unchanged. Source excerpts remain canonical; registry evidence payloads contain only metadata, hashes and source/context pointers.

## Import and topic organization

`structured build` verifies the accepted recovery outputs and current source authority before importing 396 records and 808 associations. The importer is restricted to this cohort. Exact import pins bind the recovered evidence, selected-corpus manifest, catalogue, focus configuration and A4 generation. Identical re-import is idempotent and preserves review/lifecycle state; a changed import requires a separately reviewed registry version.

The 100-topic catalogue remains intact and the 20 focus views are populated. Fifteen engineering-equivalent views can be reached by their canonical catalogue identifiers. The five non-equivalent views retain explicit related links rather than inheriting medically narrower/broader meanings. Zero publisher synonyms are automatically verified. Unpopulated canonical concepts and unknown/unverified terms return explicit unavailability; ambiguous verified terms never select one meaning silently.

The [versioned contract](MEDICAL_EVIDENCE_CONTRACT.md) separates evidence pointers from focus/aspect associations and technical review. This preserves independent source identities, including possible conflicting statements. No text fusion or contradiction resolution creates a new medical assertion.

## Review and evidence quality

All 808 associations begin pending. All 124 warning/precaution associations, covering 106 distinct spans, are first in the owner review queue. Integrity success does not approve their semantic relevance. Import triage flags identify title-scope, population/uncertainty and non-equivalent-link questions; these are review aids, not truth labels.

Source inspection of one safety association per focus produced 20 **agent-authored proposals requiring owner adjudication**: ten proposed rejections and ten context-required cases. Examples include a common-cold warning match where “emergency” describes physicians, an incidental malaria comparison in a diabetes guideline, and drug-specific adverse-effect tables mapped to general symptom precautions. Narrow disease, population, foreign-guideline and low-certainty contexts must be retained. The separate source-linked suite records exact evidence revisions and source references without copied excerpts. It is not independent clinical ground truth and receives no semantic precision/recall score.

`structured review` requires an explicit owner confirmation, current evidence revision and finite decision reason. Acceptance also requires currently resolvable surrounding context. Reviews are append-only and checked against the latest bound receipt. Rejection, uncertainty and context-required states remain distinct. Technical acceptance never changes `clinical_review: pending`; qualified clinical review is outside E2.

## Ranking and boundaries

Ranking depends on the requested aspect. Textbooks can lead definition lookup; guidelines and systematic reviews receive different priorities for diagnostic, management, prevention and safety aspects. Narrative reviews are not universally placed above systematic reviews. Separate output dimensions record evidence type, checked publisher provenance, technical relevance, date/currency status, population, jurisdiction and qualification completeness. A source's licence, title, country or author affiliation cannot establish clinical authority/applicability.

All 124 source records retain `international` jurisdiction metadata. An IN-only request returns unavailable applicability; no Indian source meaning is inferred. The five Indian acquisition proposals and consolidated NLM permission request remain pending and unchanged. Actual evidence is English only. Hindi/Tamil are supported schema/filter values, with explicit unavailable results and no generated translations.

## Local use

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge structured build
& $knowledge structured stats
& $knowledge structured lookup fever --aspect warning_signs --limit 2
& $knowledge structured lookup 'focus:vomiting' --aspect precautions
& $knowledge structured lookup topic-003 --aspect definition --aspect prevention
& $knowledge structured queue --limit 12
& $knowledge structured evaluate
& $knowledge structured benchmark
```

Use `lookup --context` or `inspect <evidence-id> --context` to inspect currently permitted original source context. Without `--context`, output is source pointers and context hashes. A queue entry's association ID is reviewed with `review <association-id> <decision> --reason <reason> --revision <current-revision> --owner-confirmed`. Obtain the current revision from `inspect` first. Do not use those review commands to imply clinical approval. `invalidate <evidence-id> withdrawn|superseded` requires an explicit owner decision and finite reason; no restore/recovery bypass is provided.

No patient profile, report, clinical history or application session enters this engine. F06, authentication, source rights, qualified clinical review and release gates remain open. [Measured results](STRUCTURED_KNOWLEDGE_RESULTS.md). Stop for owner review before E3.
