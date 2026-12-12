# Knowledge acquisition reports

Processing creates one JSON report per source and snapshot. It records the baseline, normalization counts, exclusions, byte sizes, checksums and review status. The version manifest in the dataset directory is the completion record. Reports are local generated data.

Expansion reports live under `acquisition/`, `coverage/`, `licensing/` and `validation/`. The acquisition reports retain bounded batch measurements and completed checkpoints. The central acquisition inventory includes the original Health Topics snapshot. Checkpoint validation reports list verified artifact counts and current source states. See the tracked corpus results for the owner review summary. [Corpus results](../../docs/knowledge/CORPUS_RESULTS.md)
