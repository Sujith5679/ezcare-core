# Pre-V0.7 dataset work

## December 24 verified inventory

Core revision `73fe49dd18c585fdde7f4a143280c3bb05ef3c69` is the starting
point for this data-only continuation. The [expanded inventory](DATA_EXPANSION.md)
separates **28,061 unique research publications** from **55,245 supplementary
Wikipedia articles**, 20 canonical textbook chapter rows, public guidance and
patient education. The historic 31,998 acquisition figure used a mixed
publication definition that included consumer resources.

The December 23 PMC continuation stopped on a read timeout after **1,280
committed pages and 351 new publications**, including 24 reviews and 327 other
research articles. Its closed receipt recorded 1,282 requests and
1,658,488,859 response bytes. The read-only journal has 351 versions and
702 artifacts. Page 1,281 returned 655,360 bytes of an incomplete response
and was never committed. The fresh checkpoint scope binds the closed receipt,
exact next-page cursor and preserved row counts. It stops if PMC rejects the
cursor. [Checkpoint scope](pmc-checkpoint-001.json)

## Historical accounting and execution

The read-only canonical journal census returned 30,982 normalized/version rows,
48,615 pending, 6,032 rejected, 30 quarantined, six duplicates, three rights-review
holds and one publisher-access hold. Phase A separately counted 1,016 legacy
Health Topics publications and 20 chapter records. That leaves **31,998 historical
publications and 20 chapters**, using the existing accounting. The current
body-eligible subset and clinical-use status were not reaudited. Retained books,
chunks, editions and chemical names stay outside the qualified-publication count.

The first approved batch fetched PMC's robots file (219 bytes) and closed before
the first publication request. The Windows Python installation lacked IANA
timezone data. The corrected continuation checks both US Eastern offsets to
conservatively enforce the off-peak window. On December 23 the owner launched
the continuation from PowerShell. PMC returned HTTP 200 for robots and for the
first OAI response. The runner stopped with `PermissionError` after receiving
263,113 bytes of that response. The stored transfer counter was 49 bytes short
of the recorded response bytes, which points to a local receipt write failure.
The original error did not record a Windows error code, so the cause is not
confirmed. The continuation journal contains zero records, artifacts and page
checkpoints. Both execution receipts remain closed.

The owner approved the follow-up [PMC-only manifest](../pre-v07-data-continuation-002.json)
on December 23. Execution started at 11:44 IST in
`local-data/pre-v07-data-continuation-002`. The manifest binds the closed receipt
and the empty journal. The runner accounts for transfer in 64 KiB blocks, retries only
temporary Windows receipt file errors, and records the stage and OS error code
if a receipt write still fails. Focused checks passed on a simulated sharing
error and an interrupted harvest. The failed page contained no committed
publications. The new run rechecked robots, requested that exact page once and
committed it before following the publisher's continuation token.
An in-flight read-only journal check verified page 48, 11 new publication
versions and 22 stored artifacts. Use the final result file for completed totals.

For an approved run, keep its PowerShell terminal open. The process opens its
acquisition window only during the approved off-peak period. Each committed page
prints its counts and updates `dataset-progress.json` under
the current batch folder. Accepted records and the next-page
checkpoint commit together in `data/registry/corpus.sqlite3` under that folder.
`dataset-results.json` records the totals and stop reason on normal exit,
handled errors or Ctrl+C. After a forced termination, inspect the committed journal
and receipt before preparing a separate bounded continuation. The command refuses
to start the same acquisition component twice.

To watch this run from a separate PowerShell terminal, run this from Core.

```powershell
Get-Content -LiteralPath '.\local-data\pmc-recovery-002-20261223-114411.log' -Tail 5 -Wait
```

PMC's current permitted bulk interfaces are OAI-PMH and the current cloud
dataset. The previous legacy FTP and cloud package files were retired in August
2026. This runner uses bounded serial OAI pages and the server-issued resumption
token, checks historical PMCID/PMID/DOI/content identities before admission, then
reuses the existing JATS and rights checks. New records remain in standalone local
staging. [PMC distribution documentation](https://pmc.ncbi.nlm.nih.gov/tools/textmining/)
[PMC OAI limits and formats](https://pmc.ncbi.nlm.nih.gov/tools/oai/)

The previous Model preparation remains 221 metadata rows in six families, split
220 training-labelled, one validation-labelled and zero evaluation-labelled.
**Zero records have training clearance.** There is insufficient eligible content
and independent held-out coverage for balanced manifests today. Preserve frozen
evaluation families and keep community material out of authoritative evidence.
Priority gaps include paediatrics, investigations, India-specific guidelines,
pharmacology and common conditions backed by current permitted references.

The manual acquisition instructions list publisher files, official routes and
current rights or access holds. [Manual acquisition](MANUAL_ACQUISITION.md)
