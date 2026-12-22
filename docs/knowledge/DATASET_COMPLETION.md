# Pre-V0.7 dataset work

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
conservatively enforce the off-peak window. The owner approved the data-only
continuation and its process is waiting for that window. Its current acquisition
count is **zero**. The original receipt is retained.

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
