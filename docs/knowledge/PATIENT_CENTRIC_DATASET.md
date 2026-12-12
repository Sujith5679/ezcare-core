# E1 patient-centric dataset strategy

## Initial acquisition continuation — 2026-12-12

Three SA publications now have raw, checksum-verified canonical artifacts and versioned E review identities. They remain rights-held before medical normalization/A4; no additional patient evidence is eligible. NZ disallows automated access and Wayne returned 403 at the approved PDF route. New adapters and the existing isolated worker are verified with synthetic fixtures, not clinically validated. [Actual acquisition report](PATIENT_CENTRIC_ACQUISITION_RESULTS.md)

The canonical structure is `data/datasets/<source>/patient_education/{raw,processed}/<hash-prefix>/`, the existing `registry/corpus.sqlite3` journal, and E's separate `corpus/acquisition-e/review.sqlite3` candidate ledger. Raw medical content is stored once and ignored by Git. Batch receipts/coverage/proposals live under `corpus/e1-government-batch/`. Source entries remain disabled and global A4/B2 authority is unchanged. All original 4,280 normalized education records and their holds remain; three new raw candidates are not counted as normalized records. Expansion proposals are unapproved checkpoints because the eligible pilot has not succeeded.

The owner accepted E and prioritized the knowledge foundation before grounded answers. E1 uses three logical retrieval tiers. Tier 1 covers patient education, prevention and general warning information. Tier 2 covers guidelines, diagnostics, textbooks and population or Indian references. Tier 3 preserves biomedical research. The tiers describe retrieval priority and leave clinical applicability for review.

The new manifests are `data/registry/patient-rights.json`, `medical-topics.json` and `patient-source-proposals.json`. They complement the existing source registry. A separate operation evaluator defaults unknown or unapproved permissions to denied. Its proposed grants have no effect on A4 or B2. Open-source software licensing remains independent of source text, figures, embeddings, training data and generated adaptations.

E1 extends the existing E CLI with `patient-centric-audit` and `patient-centric-plan`. It reads validated A4 metadata, records source-specific rights, and verifies exact candidate URLs before linking them to a topic. It opens zero held bodies. The resulting matrix retains separate language, jurisdiction, rights, quality and aspect-review states. Future source intake must reuse E's staged decisions and A4 checks after exact source and budget authorization. [Coverage](TOPIC_COVERAGE_RESULTS.md) · [Rights](DATASET_RIGHTS_MATRIX.md)
