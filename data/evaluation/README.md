# Evaluation workspaces

`retrieval/`, `answer_quality/`, `safety/` and `benchmarks/` reserve separate workspaces for later evaluation. The `fixture` command uses an isolated `ingestion_fixture/` tree with synthetic content and a fixture flag in its manifests. The main dataset inventory never scans this directory.
