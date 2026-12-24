# Data expansion before V0.7

## Verified December 24 baseline

| Collection | Count | Basis |
| --- | ---: | --- |
| Research publications | 28,061 | 27,710 canonical scholarly rows and 351 new PMC rows after PMCID, PMID, DOI, URL and content-hash reconciliation |
| Wikipedia supplementary articles | 55,245 | Complete December 1 snapshot. 55,245 journal articles match the exported JSONL by unique page ID, revision, timestamp and content hash |
| Canonical textbook chapters | 20 | Separate chapter table. Historical OER staging and editions remain separate |
| Earlier OER staging | 212 records in 3 books | The Phase A generation reports 141 held records and 957 lexical chunks. Counts describe that generation |
| Earlier community staging | 5 records | Phase A2 curation-held conversations and comments |
| Prior PMC continuation | 1,280 pages | 351 versions and 702 committed artifacts. The next response was incomplete |

Wikipedia's 56,646-title input manifest yielded 1,517 resolved redirects,
nine unresolved redirects, 20 content holds, 210 titles absent from the dump
and one duplicate or superseded title outcome. Some outcomes arise from
redirect targets outside the original manifest. Nine unique owner XML inputs
contained 289 pages. The two differently named 50-page copies were byte
identical. The reconciled journal links 82 exact manual origins to 69 distinct
staged articles. Another 186 export pages matched a staged article at a
different revision, 12 titles were outside the manifest, and nine were
redirect exports. It reports zero manual additions. The inventory verifies
each manual batch hash and preserves the dated bulk revision where versions differ.

The canonical research domains include cardiology (2,512), laboratory and
diagnostics (1,484), paediatrics (537) and Indian healthcare (468). Domain
assignments can overlap. Staged sources also report coverage by source type.
Wikipedia title-keyword coverage is a rough navigation aid with 51,919
unclassified titles. It does not establish clinical coverage or quality.
Run `scripts/audit_expanded_datasets.py` to rebuild the ignored
`local-data/data-expansion-inventory-001.json` from the journals.

## New execution scopes

- [PMC checkpoint](pmc-checkpoint-001.json) permits the saved, uncommitted
  page 1,281 once after fresh authorization. Subsequent requests follow exact
  publisher tokens. The 1,280 committed pages stay closed and intact. A
  rejected token stops this run. Off-peak execution, immutable predecessor
  evidence and narrower budgets apply. [PMC OAI](https://pmc.ncbi.nlm.nih.gov/tools/oai/)
- [Supplementary scope](data-expansion-001.json) pins five Pressbooks editions,
  six chapter URLs and two XHTML exports plus publisher catalogue and robots
  checks. It also allows one India-focused Europe PMC query, at most six
  returned full-text JATS articles, three official community searches with
  bounded dependent reads, and selected NLM terminology requests.
- Europe PMC offers official FTP bulk distributions, OAI-PMH and REST. The
  selected REST pass checks identities before requesting text and item JATS
  permissions before retention. A future bulk mirror needs a separately
  pinned package, size and rights review. Open-access search results can
  include items whose actual reuse terms differ. [Official downloads](https://europepmc.org/downloads)
  · [Copyright and automated access](https://europepmc.org/Copyright)
- The Stack Exchange pipeline keeps screened questions, answers, comments,
  references and exact available revision identifiers, with per-item license
  and attribution. Comment histories are unavailable through this route.
  It discards raw community responses and holds sensitive personal material,
  ambiguous revisions and permissions. Community discussions stay in an
  educational collection with RAG, evaluation, fine-tuning, redistribution
  and provider sharing held. [API](https://api.stackexchange.com/docs)
  · [Per-revision licenses](https://biology.stackexchange.com/help/licensing)
- NLM RxNorm uses the nonproprietary name endpoint and current release.
  LOINC and ICD-10-CM use bounded terminology lookups. LOINC staging keeps
  the identifier and holds the display text until item-level third-party
  rights can be established. Code
  metadata carries source-specific terms and no inferred dosage, reference
  ranges, brand equivalence or India-specific approval. [RxNorm terms](https://www.lhncbc.nlm.nih.gov/RxNav/TermsofService.html)
  · [LOINC license](https://loinc.org/kb/license)
  · [ICD-10-CM files](https://www.cdc.gov/nchs/icd/icd-10-cm/files.html)

New execution requires explicit approval for the corresponding manifest.
After approval, use a dedicated PowerShell terminal from Core for the PMC
off-peak window. Keep each command on its own line.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
& '.\.venv\Scripts\python.exe' -u '.\scripts\pre_v07_acquire.py' --dataset-checkpoint --record-approval --wait-for-off-peak --authorization '1a95814754b2f1fbb33eea0a98da9ff6c3adde8fd213ef1c5d1a9dc1322219d6'
```

For the separately approved supplementary scope, run this from Core.

```powershell
& '.\.venv\Scripts\python.exe' -u '.\scripts\acquire_data_expansion.py' --record-approval --authorization '31946d8247fe5863e7f4bea6d225a1bac135af71c90c1bcbf02e3437a49b6b0b'
```

Remove `--record-approval` only when starting from an existing unopened PMC
receipt or recovering an interrupted supplementary worker whose scope is
still running within its deadline. The supplementary runner can reuse
hash-checked stored public payloads. Already attempted URLs without such
receipts stay held. A closed receipt needs distinct authorization.

## Rights and training readiness

All files and generated counts live under ignored local storage. The
versioned code and manifests preserve source identities, edition families and
permission evidence. New documents remain outside frozen evaluation splits
and current training manifests. TRU anatomy/title variants share one
adaptation family, and each Stack Exchange question and its replies share a
thread family. The title-keyword report does not validate leakage against
independent held-out content. Zero items receive training clearance.

The inspected manual inbox contains Wikipedia exports only. The
[publisher download list](MANUAL_ACQUISITION.md) gives the remaining exact
inputs. India-specific guideline full text remains held where the publisher
requires prior permission. [ICMR workflows](https://www.icmr.gov.in/downloadable-books)
