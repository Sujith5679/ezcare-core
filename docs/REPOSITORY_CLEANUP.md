# Pre-V0.7 repository hygiene

Core keeps the application under `src/ezcare_core`, React/PWA under `frontend`,
database contracts under `supabase`, and knowledge registries under `data`.
Existing evaluation reports remain in `docs/evaluation` and `docs/knowledge`.
Fifty-eight existing Python test modules now live in `tests/unit`, `integration`,
`security` and `e2e`. Pytest discovered 1,364 tests after the move. Shared setup
and the original narrow database fixture entry point stay under `tests`. Runtime
imports do not rely on those test folders. Historical demo scripts retain their
entry points because launch docs and recorded evaluations refer to them.

Core owns setup and maintenance entry points in `scripts`. The clean preparation
command composes the existing schema setup rather than copying migrations.
Gateway retains its existing contract and separate package. Model retains its
metadata, evaluation and training scaffold, with execution still disabled.
Each repository retains separate history. Existing Gateway documentation edits
and the uncommitted Model scaffold are preserved.

Sensitive and generated artefacts belong in ignored directories. Core keeps raw
data, notebooks, database snapshots, private screenshots and execution receipts
under `data/corpus` or `local-data` as appropriate. Gateway keeps traces under
ignored `traces`. Model keeps datasets and checkpoints outside tracked manifests.
No application records, keys, weights or expired receipts are included in these
source changes. Prior historical SQL and corpus evidence were preserved.

The clean and test environments have distinct containers, credentials and volumes.
The original development stack remains available by selecting `--environment development`.
[Setup and isolation verification](CLEAN_APPLICATION_SETUP.md)
