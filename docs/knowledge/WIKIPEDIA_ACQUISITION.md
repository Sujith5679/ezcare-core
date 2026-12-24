# English Wikipedia medicine supplement

## Snapshot and approval

On 2026-12-23, metadata discovery matched both `latest` files to the completed
`20261201` release, using exact byte sizes and the dated publisher checksums.
Only directory and status metadata was fetched to generate the plan.
[Latest listing](https://dumps.wikimedia.org/enwiki/latest/)
· [Dated release and checksums](https://dumps.wikimedia.org/enwiki/20261201/)

| Pinned file | Bytes | Publisher SHA-1 |
| --- | ---: | --- |
| Article multistream XML | 27,131,096,080 | `e24ed048726e23a7d99d265eda29925763aa569d` |
| Multistream article index | 286,507,574 | `620da7cd7a11569f3883e763ab3e118db33a03f1` |
| Total archives | 27,417,603,654 | |

The local plan is `local-data/manual-acquisition/wikipedia/enwiki-plan.json`.
Its SHA-256 is
`5088691fe534533402619b1ae136c5704b4e3874f50bc2a9d76a091aa1bc54c3`.
The preflight saw 70.68 GB free, against 36.01 GB needed for the remaining
archives and the 8 GiB staging reserve. The runner checks free space again at
launch. The owner must approve this exact plan before the first `run`. The
budget is INR 0, 16 archive requests and 450 category requests, with serial
requests, no redirects or automatic retries, and a seven-day network receipt.
The aggregate response-body ceiling is 27,552,346,120 bytes, including bounded
assessment responses and interrupted-transfer allowance. The command holds on
publisher errors. A manual restart spends from the same receipt and respects
the same expiry. [Wikimedia API etiquette](https://www.mediawiki.org/wiki/API:Etiquette)

The owner approved this pin on December 23. The run started in a dedicated
PowerShell window at 12:36 IST. It writes progress to
`local-data/manual-acquisition/wikipedia/enwiki-20261201-20261223-123657.log`.
The supplied `Wikipedia-20261223062031.xml` was verified as an English
Wikipedia export with 50 main-namespace pages, then copied to `dumps/manual/`.
The original download remains in place. It will enter the same title and
revision deduplication pass as the bulk archives.

All 17 assessment categories completed in 235 requests. The generated title
manifest contains 56,646 entries, including 98 Top, 1,090 High and 11,808 Mid
importance titles. Forty-eight of the 50 titles from the owner export matched
the completed manifest. That is a title match count, before revision
deduplication and content screening.
The 286,507,574-byte index passed the publisher checksum. The dated XML
archive was still downloading at 12:42 IST. The final article and
deduplication counts will come from `results.json`.

The December 23 archive connection timed out after saving 7,255,097,344 bytes
of XML. On December 24 the dedicated PowerShell run resumed from that exact
offset. Wikimedia returned HTTP 206 and the runner appended new bytes. This
used the third of 16 archive requests under the original receipt. Archive
requests now allow 120 seconds of socket inactivity. The timeout reports the
saved offset for a manual resume. The replay fixture verifies one request per
invocation and preservation of the saved chunk.

The 08:07 IST run timed out after saving 19,215,155,200 XML bytes. At 09:47 IST,
Wikimedia again returned HTTP 206 at the saved offset and the runner appended
new bytes. That response ended early after 20,219,805,274 XML bytes were saved.
At 10:00 IST the fifth archive request returned HTTP 206 for that exact offset
under the same receipt. A connection reset left 22,498,360,922 bytes saved.
The sixth archive request at 11:05 IST resumed at that offset and saved
26,711,539,290 bytes before another connection reset. At 11:34 IST the
seventh archive request received HTTP 206 at the new offset and appended
new bytes. The current log is
`local-data/manual-acquisition/wikipedia/enwiki-20261201-resume-20261224-113409.log`.
The full 27,131,096,080-byte XML archive passed the publisher checksum on
December 24 at 11:37 IST. Both pinned archives are complete. The runner
started its local multistream index scan with no further network requests.

## Dedicated PowerShell terminal

After owner approval, open a separate PowerShell terminal and run each line
from top to bottom. The Python process belongs to that terminal. Keep it open
while the job runs.

```powershell
Set-Location -LiteralPath 'C:\Users\sujit\Desktop\ezcare\ezcare core'
$wikiPlan = '.\local-data\manual-acquisition\wikipedia\enwiki-plan.json'
$wikiLog = Join-Path '.\local-data\manual-acquisition\wikipedia' ('enwiki-20261201-{0}.log' -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
& '.\.venv\Scripts\python.exe' -u '.\scripts\acquire_wikipedia_dump.py' run --plan $wikiPlan --authorization '5088691fe534533402619b1ae136c5704b4e3874f50bc2a9d76a091aa1bc54c3' 2>&1 | Tee-Object -FilePath $wikiLog
```

To resume after an interruption, use the same plan and command while the
approval is current. The runner retains `.part` archives and requires HTTP
`206`, the exact content range and matching length before appending. Files
move to their final names only after the publisher SHA-1 and size match. The
same checks apply to already completed archives. Successful category pages and
selected XML streams commit independently in SQLite. A restart uses those
checkpoints. A separate terminal can check local counts without network access.

```powershell
& '.\.venv\Scripts\python.exe' '.\scripts\acquire_wikipedia_dump.py' status --plan '.\local-data\manual-acquisition\wikipedia\enwiki-plan.json'
```

Use `discover --plan <new-local-plan.json>` for a fresh metadata-only
preflight. It checks the official listings and the dated status files and
reports exact sizes, available disk space and a new SHA-256. The new plan
requires its own download approval.

## Selection, manual files and outputs

- The runner follows Wikimedia API continuation tokens across WikiProject
  Medicine importance and quality categories. The title manifest retains Low,
  Unknown and unassessed entries. Extraction prioritizes Top, High and Mid.
  It keeps the source category, capture time and response hash for each
  membership. Category assessments reflect capture time and may differ from
  the December article snapshot. They reflect editorial ratings and carry
  no clinical validation. [Assessment scheme](https://en.wikipedia.org/wiki/Wikipedia:WikiProject_Medicine/Assessment)
  · [Category API](https://www.mediawiki.org/wiki/API:Categorymembers)
- The runner verifies both compressed archives and uses the index to seek
  only into bzip2 streams with selected main-namespace titles or redirect
  targets. It streams each selected XML segment and never writes unpacked
  dump XML. Full-file verification requires the complete dated XML download.
  The published index gives offsets, with integrity checks published for
  whole files. [Multistream dump format](https://meta.wikimedia.org/wiki/Data_dumps/Dump_format)
- Put owner-downloaded English Wikipedia `Special:Export` files under
  `local-data/manual-acquisition/wikipedia/dumps/manual/`. Plain `.xml`,
  `.xml.bz2` and `.xml.gz` are accepted. The runner also discovers files
  directly under the Wikipedia staging folder and copies them into the
  manual archive by SHA-256. The dated bulk revision takes precedence when
  present, while exact manual duplicates add provenance to the staged record.
  Manual exports can fill gaps for eligible titles. The import checks XML
  format, English Wikipedia site metadata and local content identity.
  [Wikipedia exports](https://en.wikipedia.org/wiki/Special:Export)
- Raw archives live in `dumps/20261201/`. The separate
  `normalized/20261201/` folder holds `medicine-titles.json`,
  `journal.sqlite3`, `medical-articles.jsonl`, `redirects.json` and
  `results.json`. A handled interruption writes `last-interruption.json`.
  Each article includes page and revision IDs, timestamp, revision URL,
  contributor history, content hash and rights. Articles preserve
  sectional wikitext without template or media expansion.
- The collection remains supplementary. Article text carries the
  CC BY-SA 4.0 attribution and item-level review requirements.
  Retrieval activation, provider sharing, redistribution, evaluation,
  fine-tuning and clinical use stay gated. [Wikimedia reuse terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)
