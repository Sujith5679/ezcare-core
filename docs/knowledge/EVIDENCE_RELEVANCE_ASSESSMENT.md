# E4 evidence relevance assessment

This is an independent-review contract and deterministic form verifier. It neither classifies real medical relevance automatically nor changes technical/clinical review state. No model-assisted medical assessment or Gateway call is executed.

## Why recovery produced irrelevant associations

The original E1.2 recovery in `controlled/recovery.py` discovers engineering topic aliases in eligible source sections, opens whole-paragraph windows with neighbours, and tests generic aspect regular expressions in those windows. Candidate selection prefers topic/aspect coverage and distinct source documents under fixed bounds. E2 imports the resulting mappings as pending associations. E3 validates source/context, eligibility and binding integrity, while intentionally preserving the pending decisions.

This establishes term/cue co-occurrence rather than a semantic relationship. A topic can occur incidentally in an adverse-effect list or comparison; a warning/caution term can apply to a different condition, procedure, study model, institution or workforce. A section can combine negated statements, narrow populations, different guideline jurisdictions and cross-referenced tables. Broader/related engineering aliases can map non-equivalent concepts. Coverage-oriented selection can retain these candidates when direct evidence is absent. Ranking and complete byte-valid context do not repair that mismatch.

Existing E2/E3 source-inspection proposals illustrate these failure mechanisms. Their 15 proposed rejections and 17 context-required proposals remain **agent-authored, unapplied and non-independent**. They are evidence for investigating the candidate-generation method, not 32 accepted labels or a measured semantic false-positive rate. [Original E2 investigation](STRUCTURED_KNOWLEDGE_RESULTS.md), [E3 policy](KNOWLEDGE_SELECTION_POLICY.md).

## Safety-first blinded review

The separate local E4 packet includes all 808 associations. Its first 124 entries are the warning/precaution associations over 106 distinct spans. Every entry carries the exact evidence revision; topic/aspect; source document/version; raw and normalized hashes/paths; canonical section and Unicode offsets; span/section hashes; quality/source authority; permitted original context/ancestor references and context hashes. All assessment fields, independent reviewer, receipt and clinical approval remain blank. Existing proposed decisions are excluded to reduce anchoring.

Permitted context comes from fresh E2 `Authority` and `Eligibility` checks. `structured inspect <evidence-id> --context` resolves current original wording. The packet stores pointers and provenance, not a new medical text corpus. No held body is reconstructed from cached snippets. Recheck current source version, rights, section/ancestor permission, hash, lifecycle and revision at review time. Any change invalidates the packet's evidence dependency and subsequent execution approval.

Review one partition per session. Provide the question and scope plus all currently permitted required context; ask the reviewer to identify missing external dependencies instead of guessing. Independently assess alternative relevant sources and hard negatives, including ones the automated mapping omitted. Preserve disagreement and uncertainty. A frozen review packet is not development tuning material.

## Assessment contract

`Assessment` in `evaluation/contracts.py` is a strict eight-dimension form:

| Dimension | Permitted review values |
| --- | --- |
| Direct topic relevance | direct, incidental, unrelated, uncertain |
| Aspect relevance | direct, incidental, unrelated, uncertain |
| Evidence stance | supporting, contradictory, neutral, uncertain |
| Population | matches, restricted, mismatch, uncertain |
| Jurisdiction | matches, foreign-qualified, mismatch, uncertain |
| Negation | present, absent, uncertain |
| Uncertainty | present, absent, uncertain |
| Context | sufficient, insufficient, external dependency, uncertain |

Every field defaults to null. A deterministic check lists unfilled fields and review holds for incidental/unrelated/uncertain scope, population/jurisdiction restrictions and missing context. It makes **no relevance decision or approval**. Supporting and contradictory evidence can both be relevant to an uncertainty question; stance alone cannot set relevance grade. Negation must be interpreted against the source wording, not stripped or converted into support. A foreign-qualified label does not establish Indian clinical applicability.

Independent question judgments additionally require exact source spans/hashes, grade 0–3, explicit hard-negative status, independently required warning/precaution/population spans, complete required context, evidence-availability status, exhaustive-pool review, dataset checksum, current authority/review generation and reviewer/receipt provenance. Agent proposals and null judgments cannot satisfy these requirements. Contradictory or incomplete reviewer records fail consistency checks. Null and unresolved are retained rather than coerced to negative or absent.

## Separation of decisions

Source integrity means the bytes and declared permissions/context are current. Independent relevance means the source addresses this particular query, aspect and scope. Qualified clinical validity is a further question, including currency, population and local applicability. E4 reports these separately and provides no clinical-validity score.

Independent assessment does not call `Store.review`, update pending mappings, reject a source or grant clinical approval. An owner may later apply a revision-bound technical receipt through the existing E2 workflow. That changes the review generation and invalidates any earlier E4 proposal; it never promotes clinical status automatically. No evidence is removed simply because an agent proposed rejection.

Future model-assisted assessment must use the existing versioned Gateway, with a separately approved exact input/source set, model/runtime, resource budget and prompt/output contract. Model judgments remain proposals requiring independent review; no direct provider SDK, live Groq, automatic assessment service or medical answer generation is introduced here.
