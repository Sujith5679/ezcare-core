# V0.2.2-E controlled acquisition results

E exercised retained authorized artifacts and isolated synthetic fixtures. It recorded **zero live publisher requests, zero downloaded bytes, zero newly acquired publications and zero generated vectors**. Candidate decisions and dates stay in the E ledger. All medical evidence remains pending clinical review. [Workflow architecture](KNOWLEDGE_ACQUISITION_AGENT.md)

## Existing-artifact exercises

| Offline scenario | Observed result |
| --- | --- |
| Glaucoma patient education | One retained NEI item staged for rights review. No article body opened. |
| Maternal guideline coverage | Two retained NHM items staged for rights review. No article bodies opened. |
| India-specific hand hygiene | Structured jurisdiction gap in the reviewed exact catalogue. |
| Hindi patient education | Structured language gap in the reviewed exact catalogue. |
| Existing nursing coverage | The evidence was present and no intake was needed. |
| D missing-aspect outcome with existing nursing coverage | Routed to ranking or scope review with zero new intake. |
| Existing Open RN book and first chapter | Replayed checksum, normalization and A4 checks on two exact current versions. Both were recorded as canonical-version duplicates. |

The two Bookshelf replays verified 61,483 bytes of pinned local artifacts and reproduced 39 eligible sections, with zero derived corrections in those items. End-to-end latency was 3.20 seconds for the book and 2.78 seconds for the chapter. The retained exercise ledger ended with three rights holds and two canonical duplicates. A separate owner CLI check revalidated the book and returned a 327-character approved preview. The local NHM maintenance check found a rights hold and no new local version signal. Unseen changes at the publisher remain unverified.

The patient-education audit found 4,280 records with a license outside the current global automatic reuse rule. Additional findings included one privacy review, 59 visual-fidelity reviews, 949 currency reviews and 14 missing dates. The audit opened zero held bodies. [Source and rights breakdown](PATIENT_EDUCATION_COVERAGE.md)

## Synthetic boundary exercises

Thirteen unique fixture candidate versions were examined. Two versions of one fictional publication reached offline review, two candidates were exact-content duplicates, five were quarantined, and one each was held for privacy, rights and a source correction. One fixture entered with a withdrawal signal. The review exercise approved the two eligible versions for fixture-only planning, promoted them in the fixture ledger, restored the earlier eligible proposal, and then invalidated it on withdrawal. Seven fixture preview attempts were denied due to rights, privacy, or quarantine.

The first synthetic index proposal contained three child ranges and one parent, with 106 proxy tokens and an estimated 4,608 bytes of raw 384-dimensional vectors. The estimate uses the shared chunking strategy and a proxy tokenizer count. It is a simulated proposal, and the vector count remains zero.

In the measured run, cancellation returned a resumable checkpoint in about 267 ms, and an explicit resume reused the same candidate identity. A forced 60 ms parse wait stopped with a resumable checkpoint in about 92 ms end to end, including about 65 ms in the worker phase. The normally allowed slow fixture then completed and was recorded as a duplicate. The largest sampled fixture checkpoint was 69,632 ledger bytes. These observations describe the local worker and cleanup behavior.

Synthetic endpoint tests blocked unknown routes, private and loopback destinations, redirects and a mismatched connection peer. The exact public-peer case passed the policy check without opening a network connection. The separate Gateway exercise accepted a registered source-planning suggestion under Contract 0.1, rejected an unregistered action and authorized zero operations.

## Verification and index integrity

Backend regressions passed **460 pytest tests**, including 35 E cases. Frontend regressions passed **26 Vitest cases**, ESLint, TypeScript and build. Ruff lint and formatting passed. A synthetic receipt produced by D fed the E gap pathway, where the existing patient-education rights hold stopped byte intake. The E registry retained the controlled topic and gap signal.

Read-only before and after fingerprints covered the active BGE-small manifest, 200 document identities, 3,104 stored sections, 3,858 parents, 6,678 child identities and content hashes, and all 6,678 vector values. The active manifest remained `dbfdf6ad0b6dbd9f6e2b5841b13886c3be1ec5ecfda172a7325747eb5ace7e52`. [Pilot controls](KNOWLEDGE_DATABASE.md)

## PowerShell reproduction

Run from the Core directory with its existing Python environment. The D-to-E handoff also uses the existing isolated pilot in Docker Desktop.

```powershell
Set-Location 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$knowledge = '.\.venv\Scripts\ezcare-knowledge.exe'
& $knowledge acquisition patient-education-audit
& $knowledge acquisition source-policy --topic glaucoma
& $knowledge acquisition exercise --mode retained
& $knowledge acquisition exercise --mode fixture
& $knowledge acquisition gateway-fixture
& $knowledge acquisition maintenance nhm:maternal-health-cho-guidance-2022
$replay = & $knowledge acquisition replay ncbi_bookshelf:nbk610445 --resume
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$retainedId = ($replay | ConvertFrom-Json).candidates[0].id
& $knowledge acquisition inspect $retainedId --preview

docker start ezcare-b2-pilot
$dReceipt = 'data/corpus/e-d-synthetic-receipt.json'
$gap = & $knowledge pilot adaptive 'Find patient education explaining glaucoma in plain English.'
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
$gap | Set-Content -LiteralPath $dReceipt -Encoding Ascii
& $knowledge acquisition run --topic glaucoma --collection patient_education --d-receipt $dReceipt --resume
& $knowledge acquisition inventory
```

`acquisition inspect <candidate-id>` returns metadata and history. Add `--preview` for a currently permitted canonical excerpt, or use `--fixture --preview` for an eligible synthetic excerpt. Use `acquisition review` and `acquisition plan` with their confirmation and fixture options to inspect individual stage decisions. The repeatable scenario command runs the same synthetic transitions in a fresh isolated ledger. Measured JSON receipts are under `data/corpus/e-*-results.json`.

## Implementation files

- `src/ezcare_core/knowledge/controlled/` contains the LangGraph, finite contracts, source selection, SQLite ledger, A4 worker, offline evaluation and Gateway fixture.
- `src/ezcare_core/knowledge/cli.py` registers the acquisition commands.
- `tests/test_controlled_acquisition.py` verifies the E workflow and its boundaries.
- `PLAN.md`, `STATUS.md`, `README.md`, `docs/IMPLEMENTATION.md`, `docs/THREAT_MODEL.md`, and `docs/knowledge/{SOURCES,INGESTION,RETRIEVAL_ELIGIBILITY}.md` record E and its limits. The six new knowledge documents cover design, gap tracking, source and candidate policies, patient education and verification.

Rights clearance for patient education, verified multilingual items, current source-status checks, external acquisition authorization, clinical review, F06, authentication and release acceptance remain open. Full-corpus indexing, additional real candidate indexing and V0.2.2-F require separate approval.
