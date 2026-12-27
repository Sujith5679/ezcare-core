# EzCare dataset inventory

## Final application staging tranche

The registry audit counted 30,982 normalized versions across the retained
authority families. The newly approved local staging batch added a separate
generation with 2,033 vectors from 1,798 publications. Its 18,340 inspected
registry entries included 437 previously indexed documents, 263 held records,
and 15,840 records without an eligible passage. Two selected passages exceeded
the embedding token limit. The 13,385,728-byte staged SQLite index has SHA-256
`625e8efce0657c6dcc1e225929bca37af4e37f86d95c5a558df23ee3abd1eaba`.
The acquired count and existing active generation remain separate. Training
clearance is zero. [Scope and measured results](../FINAL_APPLICATION.md)

## Integrated educational and terminology indexes, 27 December 2026 IST

The separately versioned local education generation holds 517 passages and 517
BGE-small vectors from 437 explicitly eligible acquired publications. It draws
from 50 guidelines, 109 meta-analyses, 159 review articles and 119 systematic
reviews. These records were already in the inventory. The screened paragraphs
retain exact recorded rights and provenance. Their clinical review is pending,
and the new generation is excluded from provider sharing and training.

The local terminology index exposes exact-name lookup over 62,138 permitted
LOINC names and 723 unique RxNorm IDs from three retained search responses.
Historical fingerprints and source inventories remain separate. [Index generation and scopes](../INTEGRATED_APPLICATION.md#separate-data-preparation)

## Workspace educational index update, 27 December 2026 IST

The workspace build examined 396 evidence spans from an existing 124-document
registry. It activated 189 educational passages from 85 documents covering 20
topics, created 111 BGE-small vectors and reused 78 exact historical vectors.
It held 135 treatment or unsafe-span candidates and another 72 without an
eligible educational association. Research publication counts are unchanged.
The existing 924 pharmacology vectors remain available. [Index provenance and permissions](../WORKSPACE_REDESIGN.md)

## Product integration follow-up, 26 December 2026 IST

**28,088 unique research publications** now reconcile across the current
journals. The new PMC lease committed 300 pages, advanced the durable cursor
from page 1,280 to page 1,580, and retained **26** new unique publications
(20 research articles and six reviews). It closed at the page limit after
301 requests and 397,153,912 response bytes. The separate Europe PMC batch
retained **one** additional review. Five Europe PMC full-text requests timed
out. The research count includes 221 journal guidelines. Textbook chapters,
institutional guidance, Wikipedia articles, terminology and community records
have separate counts. [PMC OAI-PMH reuse and access policy](https://pmc.ncbi.nlm.nih.gov/tools/oai/)

The supplementary batch closed after **33 requests** and **1,216,404 bytes**.
It staged **seven** community educational items across the three approved
sites and **21** structured references (15 laboratory, four medication and
two disease terminology). It retained **zero** textbook chapters. Publisher
requests encountered HTTP 403, HTTP 504 and robots holds. Eighteen community
questions or answers were held for unavailable exact revision licenses.
Community items remain outside authoritative evidence and all supplementary
collections remain outside the active chatbot index.

The current reconciliation measured **36,932,210,793 logical bytes (36.93 GB)**
across `data/datasets`, `data/corpus`, `data/registry`, `data/reports`, the
manual inbox, the initial pre-V0.7 acquisition and two continuations, both
new acquisition scopes, and the product index and terminology staging. The
figure excludes model caches, database volumes and separate evaluation work.

The owner inbox now contains **eight** non-Wikipedia files, seven books and
one terminology ZIP. The audit found no exact textbook import manifests.
The Springer handbook is readable (644 pages, 28,542,290 bytes). The LOINC
archive is readable (92,815,327 bytes, 95 members, 1,063,582,650 bytes declared
uncompressed). The two files add **121,357,617 raw bytes** to the December 25
manual-inbox baseline. Their original paths and hashes are recorded in the
ignored product manual inventory. Historical Wikipedia is still **55,245**
unique entries with **82** manually linked exact revisions. It was reused
without downloading or activating it.

The LOINC 2.83 importer inspected **112,405** Group 1 rows and staged **62,138**
distinct active laboratory code/name records. The importer held **7,355** rows
with third-party notices or links and skipped **42,912** outside the chosen
scope. Output preserves the exact official identifier/display name pairs,
release, archive and license hashes. This is private terminology staging.
Generative RAG, evaluation, fine-tuning, redistribution and external provider
sharing are held separately. The source license requires attribution, identity
preservation and attention to item-level third-party terms. [LOINC license](https://loinc.org/kb/license)

The separately activated product index covers **70** previously acquired
pharmacology chapters with **924** vectors. The index adds **4,337,664 bytes**.
Its source and model authorization is educational and applies only to that
generation. [Build and execution results](../PRODUCT_INTEGRATION.md)

Read-only workspace snapshot, **25 December 2026, IST**. Core was at
`7483b8f`. The Model workspace contains preparation code and documentation,
with no initial Git revision. Paths in this report are relative to
`ezcare core/` unless a different root is named.

## Executive summary

| Collection | Verified holdings |
| --- | --- |
| Scholarly research | **28,061 unique publications**, including **351** from the closed PMC continuation. The **221** journal guidelines are already in this total. |
| Wikipedia | **55,245** unique supplementary articles. Both dated bulk files match the publisher checksums. **Nine** unique owner XML exports added **82** exact-revision provenance links and **zero** articles. |
| Medical textbooks | **Six** readable owner books awaiting import, **three** earlier complete OER exports, and **two** canonical Bookshelf editions with **20** separately stored chapter rows. The Phase A staging generation has **212** chapter records across its three exports. |
| Institutional guidelines and public guidance | **Three** clinical practice guidelines and **three** public-health or policy guidance items outside the research total. |
| Patient education | **4,280** retained records across MedlinePlus and five NIH institutes. Another **three** SA Health files are rights-held raw material. |
| Medication and terminology | **857** distinct RxNorm concept IDs across retained name responses, **three** ChEMBL compounds, and **11,645** Orphadata terms with **529** classification relationships. These use different units. |
| Community discussions | **Five** held Biology Stack Exchange records, comprising one question, three answers and one comment. |
| Training | **Zero** cleared items. The prior Model handoff has **221** metadata rows and an empty evaluation split. |

The surveyed acquisition, corpus and source-evidence directories contain
**36,790,372,939 logical bytes (36.79 GB or 34.26 GiB)**. The recursive manual
inbox accounts for **30,023,733,391 bytes** of that total. It contains six books,
19 physical copies of nine distinct Wikipedia XML exports, two verified bulk
files, and 15 generated support files. Physical storage counts every saved
copy. Dataset counts use committed identities and separate record types.

The main manual gaps are the edition catalogue and provenance files for the
new books, licensed chapter sources for the two TRU books and the Diehl-Jones
pathophysiology title, and a supported exact publisher export for pharmacology
if the existing PDF cannot be used. The paediatric handbook and fuller
terminology and India guideline collections remain pending exact-source and
operation review. The proposed PMC checkpoint and supplementary batch have
manifests on disk with no execution receipts in the inspected destinations.
[Owner download plan](MANUAL_ACQUISITION.md) · [Data expansion plan](DATA_EXPANSION.md)

## Storage and verification scope

| Physical storage scope | Files | Logical bytes |
| --- | ---: | ---: |
| `data/datasets/` | 86,917 | 6,145,108,578 |
| `data/corpus/`, `data/registry/`, `data/reports/` | 539 | 553,475,687 |
| `local-data/manual-acquisition/` | 42 | 30,023,733,391 |
| `local-data/pre-v07-execution-001/` and data continuations `001` and `002` | 718 | 66,377,315 |
| Local source probes and public evidence | 49 | 1,677,968 |
| **Acquisition, corpus and source evidence subtotal** | **88,265** | **36,790,372,939** |
| Additional Core evaluation storage | 334 | 579,993,418 |
| Additional Model preparation files under Core and prior dataset inventory JSON | 5 | 560,181 |
| **Subtotal including those evaluation and preparation files** | **88,604** | **37,370,926,538** |
| Separate Core model cache under `data/models/` | 40 | 4,601,235,316 |
| Model repository `data/`, `artifacts/` and `evaluation/` | 3 documentation files | 857 documentation bytes, zero dataset bytes |

The local source-probe row covers `a3-publisher-check`, `e1-rights`, and the
Phase D and Phase F `public` subdirectories. Evaluation and cache rows are
separate from acquired source bodies, even where they contain derived copies.
Totals exclude database service volumes, dependency caches, unrelated
application and test workspaces, and external stores absent from both
repositories. Six Phase F temporary test subdirectories were inaccessible
and are outside these totals. No junctions or symlinks were followed.

Verification used directory metadata, direct read-only journal queries,
existing acquisition and source receipts, whole-file hashes for the manual
inputs, parsed XML exports, HTML structure checks, and PDF samples from the
front, middle and end. Both Wikimedia files were rehashed against their pinned
publisher SHA-1 values. The exported JSONL line count matches the journal.
The book checks establish local readability and detect obvious truncation.
The six owner books lack exact-download checksum receipts, so completeness
against the publisher's original file was not independently established.
The inspection used local sources and made no changes to input data.
[Storage layout](DATASET_STRUCTURE.md) · [Source registry](../../data/registry/sources.json)
· [Wikimedia plan receipt](../../local-data/manual-acquisition/wikipedia/enwiki-plan.json)

## Manually acquired textbooks

All paths below start at `local-data/manual-acquisition/`. Each of the six
files is distinct by SHA-256, and none matches an artifact hash in the
canonical journal. The pressbook chapter-block counts describe export
structure, which can include front or back matter. The books remain raw.
CC BY 4.0 on the imprint permits attributed reuse of covered material subject
to its actual scope and exceptions. RAG review and fine-tuning clearance are
separate project decisions. **RAG is held and fine-tuning is uncleared for
every file in this table.**

| Edition and year | File, format and bytes | Local readability | License and usage restrictions | Duplicate and importer status | Publisher and source |
| --- | --- | --- | --- | --- | --- |
| **Health Alterations**. No edition number in the inspected imprint. The book metadata says **2024-09-01** and the export imprint says **©2025**. ISBN 978-1-957068-12-1. | `healthalts/Health-Alterations-1781195286.html` · Pressbooks HTML · **4,229,216** | Readable UTF-8, closing HTML tag, **158** separable blocks. | CC BY 4.0 parent. The export also declares CC BY-SA 4.0 and CC BY-NC-SA 4.0 in component material. Catalogue and section-level review required. | Unique raw file. The edition is configured in the manual importer. Requires a matching catalogue and manifest. The saved export's exact URL is unrecorded. | Open RN / WisTech Open. [Publisher edition](https://wtcs.pressbooks.pub/healthalts/) |
| **Nursing Health Promotion**, **2025**. Edition number unstated. ISBN 978-1-957068-18-3. | `healthpromo/Nursing-Health-Promotion-1781194504.html` · Pressbooks HTML · **6,488,048** | Readable UTF-8, closing HTML tag, **275** separable blocks. | CC BY 4.0 imprint with item exceptions. The local AI restriction detector also fired on ordinary prose unrelated to AI licensing. Confirm actual terms and review components before reuse. | Unique raw file. Pressbooks structure is readable, and the current manual importer lacks a `healthpromo` edition entry. | Open RN / WisTech Open. [Publisher edition](https://wtcs.pressbooks.pub/healthpromo/) · [Bookshelf edition](https://www.ncbi.nlm.nih.gov/books/NBK615319/) |
| **Medical Terminology 2e**, **2024**. ISBN 978-1-957068-06-0. | `medterm/Medical-Terminology-2e-1781195799.html` · Pressbooks HTML · **2,616,052** | Readable UTF-8, closing HTML tag, **148** separable blocks. | CC BY 4.0 imprint. Preserve attribution, exclude separately credited material and check exact edition terms. This is the Open RN title, separate from the similarly named eCampusOntario source. | Unique raw file. Edition configured in the manual importer. Requires a matching catalogue, exact export URL and manifest. | Open RN / WisTech Open. [Publisher edition](https://wtcs.pressbooks.pub/medterm/) |
| **Nursing: Mental Health and Community Concepts 2e**, **2025**. | `mental-health/Bookshelf_NBK616982.pdf` · text PDF · **35,417,448** | **1,476** pages, valid PDF trailer and readable sample text. | CC BY 4.0 WisTech Open imprint, with exceptions for credited components. Review the exact Bookshelf PDF and item terms. | Unique raw file. Current textbook importer lacks a PDF adapter and a mental-health edition entry. | Open RN / WisTech Open, distributed by NCBI Bookshelf. [NBK616982](https://www.ncbi.nlm.nih.gov/books/NBK616982/) |
| **Nursing Fundamentals 2e**, **2024** per the existing exact-item catalogue. | `nursing-fundamentals/Bookshelf_NBK610815.pdf` · text PDF · **44,478,974** | **1,499** pages, valid PDF trailer and readable sample text. | CC BY 4.0 Chippewa Valley Technical College imprint, with item exceptions. Review scope and credits before extraction. | Unique raw file. The retained canonical Open RN Bookshelf books are other editions/titles. Current textbook importer lacks a PDF adapter and a fundamentals edition entry. | Chippewa Valley Technical College / Open RN, distributed by NCBI Bookshelf. [NBK610815](https://www.ncbi.nlm.nih.gov/books/NBK610815/) |
| **Nursing Pharmacology 2e**, **2023**. | `nursing-pharmacology/Bookshelf_NBK595000.pdf` · text PDF · **152,126,014** | **965** pages, valid PDF trailer and readable sample text. | CC BY 4.0 Chippewa Valley Technical College imprint, with item exceptions. Exclude unverified credited media and apply exact-version attribution. | Unique raw file. Related to the separately retained Canadian pharmacology adaptation, with different edition and bytes. `pharmacology2e` is configured for a Pressbooks export; the current textbook importer does not accept this PDF. | Chippewa Valley Technical College / Open RN, distributed by NCBI Bookshelf. [NBK595000](https://www.ncbi.nlm.nih.gov/books/NBK595000/) |

Forbidden editions or components were not used to fill gaps. The six files
take **245,355,752 bytes**. There is no `manifest.json`, separate
`catalogue.html` or completed `local-data/manual-staging/` receipt for any of
them. The current importer expects a hash-checked publisher XHTML export or an
exact chapter HTML page and a verified edition catalogue. Its file cap is
24 MiB. Each PDF exceeds that cap as well as requiring a supported textbook
PDF path. The earlier NCBI BITS archive importer is a different input path.
[Importer](../../src/ezcare_core/pre_v07/manual.py) · [Publisher source catalogue](phase-a-source-catalogue.json)

## Manually acquired Wikipedia XML

Each row is one byte-identical file group. All listed files are readable
MediaWiki articles or redirects from English Wikipedia, with complete XML
structure and content read successfully. File paths in this table start at
`local-data/manual-acquisition/wikipedia/` and the size applies to **each**
listed file. The revision range identifies dates from the export, rather than
the edition date of the bulk dump. Wikipedia contributors are the credited
authors and Wikimedia hosts the source. CC BY-SA 4.0 applies to covered text
subject to attribution, derivative share-alike and item exceptions.
Supplementary RAG eligibility and fine-tuning each remain held. The Wikipedia
importer is available and the nine distinct batch hashes already have
completed processing checkpoints. [Special:Export](https://en.wikipedia.org/wiki/Special:Export)
· [Wikimedia terms](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use)
· [Local importer and runbook](WIKIPEDIA_ACQUISITION.md)

| English Wikipedia export | XML bytes per file | Pages and revision dates | Exact file paths and duplicate status |
| --- | ---: | --- | --- |
| Medical articles 001 | 4,362,104 | 50, 2024-01-10 to 2026-12-23 | `medical-articles-001.xml.xml`<br>`dumps/manual/Wikipedia-20261223062031.xml`<br>`dumps/manual/e58d26c858d97ccebe8e19a60d248bf3ef7cd409b62f56efc15499b9e08b431a.xml`<br>Three copies of one payload. |
| Medical priority 001 | 4,520,686 | 30, 2026-09-17 to 2026-12-22 | `medical-priority-001.xml`<br>`dumps/manual/7ccf89194cdabd0ee7478c76165a23a1dc15e9690cb662be0a3fe6bc8db80cae.xml`<br>One byte-identical archived copy. |
| Medical priority 002 | 3,957,526 | 30, 2026-11-23 to 2026-12-22 | `medical-priority-002.xml`<br>`dumps/manual/677e3cbe90c11ea3147e0f6f48be3dc143ecd41b51b16d30e14dba9c117be44d.xml`<br>One byte-identical archived copy. |
| Medical priority 003 | 4,082,575 | 29, 2026-11-11 to 2026-12-23 | `medical-priority-003.xml`<br>`dumps/manual/d82e6dd460f7a5839a8fe4459c3d5d5df25263dab274e150360a30b98536c99b.xml`<br>One byte-identical archived copy. |
| Medical priority 004 | 2,392,864 | 30, 2026-11-04 to 2026-12-23 | `medical-priority-004.xml`<br>`dumps/manual/14e0aeb5198cad8fea1a3c1bca9e96d5ec905fab49709998a69f069f78bd8e4d.xml`<br>One byte-identical archived copy. |
| Medical priority 005 | 2,087,171 | 30, 2016-08-10 to 2026-12-22 | `medical-priority-005.xml`<br>`dumps/manual/44bdb4ffcd692ac756bf7c5ee3ac0d11ffa61f43cd900a0cd04544e3e0d25c2e.xml`<br>One byte-identical archived copy. |
| Medical priority 006 | 1,709,233 | 30, 2017-09-17 to 2026-12-22 | `medical-priority-006.xml`<br>`dumps/manual/bac9e692ab3b824c5f378a39d6615b10c450b9aefe9cda532d1b60b2ab8424ab.xml`<br>One byte-identical archived copy. |
| Medical priority 007 | 1,617,080 | 30, 2018-02-01 to 2026-12-21 | `medical-priority-007.xml`<br>`dumps/manual/7e5c45e803a670eae1fe723a841768f7b6528646ae8881417489fe7fea38e0ef.xml`<br>One byte-identical archived copy. |
| Medical priority 008 | 2,248,631 | 30, 2018-04-29 to 2026-12-22 | `medical-priority-008.xml`<br>`dumps/manual/4b50bc0b85215ff27f25a3faba5eb7b2d3c85e599ff0597b1eefb02652c0334c.xml`<br>One byte-identical archived copy. |

Across the nine unique XML bodies the 289 pages yielded 82 exact-revision
links to 69 distinct staged articles. A further 186 pages matched a retained
article at a different revision, 12 titles were outside the manifest, and
nine were redirects. The dated bulk version remains canonical. The 19
physical copies occupy **58,317,844 bytes**, compared with **26,977,870 bytes**
for the nine distinct payloads. [Previous reconciliation](DATA_EXPANSION.md)

### Wikipedia bulk and generated files

| File under `wikipedia/` | Format, bytes and disposition |
| --- | --- |
| `dumps/20261201/enwiki-20261201-pages-articles-multistream.xml.bz2` | December 1 English Wikipedia snapshot. Compressed XML, **27,131,096,080** bytes. Recomputed SHA-1 `e24ed048726e23a7d99d265eda29925763aa569d` matches the publisher plan. |
| `dumps/20261201/enwiki-20261201-pages-articles-multistream-index.txt.bz2` | Paired offset index, **286,507,574** bytes. Recomputed SHA-1 `620da7cd7a11569f3883e763ab3e118db33a03f1` matches the publisher plan. |
| `normalized/20261201/journal.sqlite3` and `medical-articles.jsonl` in the same folder | **1,174,327,296** and **1,076,866,306** bytes. Both account for 55,245 articles, with unique journal page IDs, revisions and content hashes. |
| `normalized/20261201/medicine-titles.json`, `redirects.json` and `results.json` | **56,646** input titles, **1,517** resolved redirects and completed result. The journal also has nine unresolved redirects, 20 content holds, 210 missing titles and one duplicate or superseded outcome. |
| `enwiki-plan.json`, `run-approved-20261201.ps1`, six `enwiki-*.log`, `normalized/20261201/last-interruption.json` and `worker-lock.sqlite3` | Acquisition metadata, logs and worker control file. The old interruption record precedes the completed result. |

The official snapshot and paired index are finished. The completed staging
receipt records seven archive requests and 235 assessment requests. The
selected articles remain supplementary, with the same item-rights and
activation holds as the XML batches. [Dated Wikimedia release](https://dumps.wikimedia.org/enwiki/20261201/)
· [Completed result](../../local-data/manual-acquisition/wikipedia/normalized/20261201/results.json)

## Consolidated holdings and readiness

| Dataset | What is present | Permissions and deduplication |
| --- | --- | --- |
| Canonical PMC and Europe PMC research | **27,710** current scholarly versions, including 27,704 PMC and six Europe PMC. Combined types are 10,580 systematic reviews, 6,885 meta-analyses, 10,024 other review articles and 221 journal guidelines. | Canonical license counts are 26,477 CC BY 4.0, 790 CC BY 3.0, 410 CC BY 2.0 and 33 CC0. Item-level quality and existing retrieval scopes apply. Earlier A2 reused one canonical review. |
| PMC continuation 002 | **351** current CC BY 4.0 records in isolated staging, 327 research articles and 24 reviews. The journal holds **702** artifacts and **1,280** committed pages. | Zero overlapping published aliases with the canonical scholarly journal. The receipt closed on a timeout after 1,282 requests and 1,658,488,859 transfer bytes. The next response was partial and never committed. Both earlier attempts have zero committed publications. |
| Canonical Bookshelf | Nursing Advanced Skills, 1e (NBK594492), and Nursing Management and Professional Concepts, 2e (NBK610445). **Two** CC BY 4.0 parent packages and **20** separate chapter rows. | Exact BITS archive receipts and original edition rights remain in the registry. The six owner files are separate editions or titles. |
| Earlier Phase A OER | Clinical Procedures for Safer Patient Care (2015), Fundamentals of Nursing Pharmacology, 1st Canadian edition, and Vital Sign Measurement Across the Lifespan, 2nd Canadian edition. **Three** complete publisher exports, **212** staged chapter records and **957** lexical chunks. | CC BY book declarations with component exceptions. Phase A lists 52 offline candidates, 19 section-restricted and 141 currency-held chapter records. Existing private retrieval serves only the scoped pharmacology subset. The two other books remain on currency holds. |
| Non-journal guidance | **Three clinical guidelines** (two NHM and one WHO) and **three public-health or policy guidance items** (two WHO and one NCVBDC). | Separate scope from the 221 journal guidelines. NHM exact-item free-distribution terms, NCVBDC faithful-context attribution, and WHO CC BY-NC-SA 3.0 IGO restrictions stay attached. No blanket generative reuse or fine-tuning clearance. |
| Patient education | **1,016** MedlinePlus Health Topics, **2,939** Genetics, **303** Medical Tests, **11** NIDDK, **4** NIMH, **3** NCI, **2** NHLBI and **2** NEI. Two NEI publisher-check bodies equal the canonical entries and add no record. | Aggregate **4,280**. NLM US-public-domain and NIH agency terms are recorded, with separate third-party, regional and derivative-use review. SA Health's three retained raw documents have item-level NC/ND restrictions. Wayne State's exact PDF remains unavailable after the earlier 403. |
| Medication names | **Four** drug-name responses across Phases D/F, on RxNorm release 07-Dec-2026, API 3.1.358. Aspirin 164 IDs, acetaminophen/paracetamol 583 IDs and metformin 134 IDs. | Acetaminophen and paracetamol response bodies are byte-identical. Across releases sampled here there are **857** unique RxCUIs. Nonproprietary US public name data has a scoped local workflow. It carries no Indian formulary, prescribing or model-use clearance. |
| Disease and laboratory terminology | Orphadata July 2026 release, **11,645** English ORPHA terms and **529** classification relationships. Three ChEMBL_37 compound-name records. MedlinePlus test descriptions are counted only under patient education. | Orphadata CC BY 4.0 attribution and AI disclosure requirements. ChEMBL CC BY-SA 3.0 chemical-reference scope. No retained LOINC or ICD-10-CM expansion results found. |
| Community | One Biology Stack Exchange question, three answers and one comment. | CC BY-SA 3.0 per retained item. All five remain curation-held outside RAG and fine-tuning. No acquired threads found for Medical Sciences or Psychology and Neuroscience in the planned new scope. |
| Unprocessed and held material | **Six** owner book files await import. The canonical journal records **48,615 pending** candidates, 6,032 rejected, 30 quarantined, six duplicate, three rights-review and one publisher-access-held item. | Queue entries are candidate or disposition counts. They do not measure downloaded texts or add to published totals. The three SA Health raw bodies are the documented rights holds noted above. |
| Model preparation | Model has no training dataset body or checkpoints in the inspected data or artifact paths. Core holds **221** metadata records in six families, prepared as **220 training-labelled, one validation-labelled and zero evaluation** rows. | Labels describe intended splits. Every row is held pending source and dataset review. The frozen evaluation fixtures and historical indexes remain separate. |

The older **31,998** figure used mixed acquisition accounting and included
consumer resources. The research census above uses current committed
scholarly identities. Clinical review and fine-tuning clearance have not been
inferred from normalized state, a license label, or the existence of an index.
[Corpus results](CORPUS_RESULTS.md) · [Rights matrix](DATASET_RIGHTS_MATRIX.md)
· [Phase A OER](PHASE_A_RESULTS.md) · [Phase A2](PHASE_A2_RESULTS.md)
· [Prior Phase D RxNorm receipt](../../local-data/phase-d-functional-001/source-results.json)

## Remaining manual acquisition and evidence

| Planned source | Already present | Missing file or permission |
| --- | --- | --- |
| Open RN Medical Terminology and Health Alterations | Readable full-book HTML bodies in `medterm/` and `healthalts/`. | Save the matching [Medical Terminology catalogue](https://wtcs.pressbooks.pub/medterm/) and [Health Alterations catalogue](https://wtcs.pressbooks.pub/healthalts/) as `catalogue.html` in their folders. Record the real export URL, acquisition date and both hashes in each `manifest.json`. If the saved HTML cannot be matched to a supported export route, the required files are the exact [Medical Terminology XHTML](https://wtcs.pressbooks.pub/medterm/open/download?type=xhtml) and [Health Alterations XHTML](https://wtcs.pressbooks.pub/healthalts/open/download?type=xhtml) as `book.xhtml`. Health Alterations also needs component-license resolution. |
| Open RN Nursing Pharmacology 2e | Exact Bookshelf PDF, unsupported by the current textbook importer. | For the existing importer, save the [catalogue](https://wtcs.pressbooks.pub/pharmacology2e/) as `pharmacology2e/catalogue.html`, the [XHTML export](https://wtcs.pressbooks.pub/pharmacology2e/open/download?type=xhtml) as `pharmacology2e/book.xhtml`, and a hash manifest. The PDF remains available for a separately supported path. |
| Open RN Nursing Health Promotion, Nursing Fundamentals and Mental Health | One HTML and two Bookshelf PDFs present. | Catalogue and exact edition rights evidence plus a manifest per edition. Use the [Health Promotion catalogue](https://wtcs.pressbooks.pub/healthpromo/), [Fundamentals NBK610815](https://www.ncbi.nlm.nih.gov/books/NBK610815/) and [Mental Health NBK616982](https://www.ncbi.nlm.nih.gov/books/NBK616982/). The existing files can be reviewed for supported HTML/BITS inputs or a future textbook PDF scope. |
| TRU Human Anatomy and Physiology I | No owner catalogue or chapter files found. | Save the [edition catalogue](https://human-anatomy-i.pressbooks.tru.ca/) and [tissues](https://human-anatomy-i.pressbooks.tru.ca/chapter/unit-6-tissue-structure-and-functions/) or [homeostasis](https://human-anatomy-i.pressbooks.tru.ca/chapter/unit-8-homeostasis/) chapter HTML under `tru-ap-i/<chapter>/`, with a manifest per chapter. |
| TRU Human Anatomy and Physiology II | No owner catalogue or chapter files found. | Save the [edition catalogue](https://human-anatomy-ii.pressbooks.tru.ca/) and [development](https://human-anatomy-ii.pressbooks.tru.ca/chapter/unit-3-reproduction-and-development/) or [blood](https://human-anatomy-ii.pressbooks.tru.ca/chapter/unit-7-blood/) chapter HTML under `tru-ap-ii/<chapter>/`, with a manifest per chapter. |
| Introduction to Pathophysiology (Diehl-Jones) | No corresponding owner file found. | Save the [catalogue](https://pressbooks.pub/wdjones/) and [cell and tissue adaptation](https://pressbooks.pub/wdjones/chapter/chapter-two-cell-and-tissue-adaptation-injury-and-death/) or [cancer](https://pressbooks.pub/wdjones/chapter/chapter-four-cancer/) chapter HTML under `wdjones/<chapter>/`, with its manifest. |
| Handbook of Children and Screens | `9783031693625.pdf` is present at the inbox root. | Save the [edition catalogue](https://link.springer.com/book/10.1007/978-3-031-69362-5) and a manifest linking the existing source file. Chapter-level rights and PDF import review remain required. |
| LOINC release | `Loinc_2.83.zip` and its embedded license are present at the inbox root. Exact Group 1 pairs were staged locally. | Further application or model use requires operation-specific review. [Publisher download page](https://loinc.org/downloads) |
| India NLEM and guideline targets | Older retained NHM, NCVBDC and WHO items are already inventoried. No new manual NLEM or ICMR workflow PDF found. | For permitted use, pin `india/nlem-2022/reportnlem2022.pdf` and exact rights evidence. Keep the ICMR paediatric and extrapulmonary TB workflow and other NHM proposals link-only until current item rights are reviewed. [NLEM PDF](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadPublic_NoticesFiles/reportnlem2022.pdf) · [ICMR workflows](https://www.icmr.gov.in/downloadable-books) · [NHM](https://nhm.gov.in/) |
| OpenStax Anatomy and Physiology 2e | No exact current publisher edition pinned in the owner inbox. | Exact current edition and written downstream AI permission where required. Earlier edition labels and related adaptations do not resolve the current OpenStax terms. [Publisher edition](https://openstax.org/books/anatomy-and-physiology-2e/pages/index) |
| PMC cloud and Europe PMC bulk | Historical and checkpoint holdings above. No new cloud inventory or approved separate bulk mirror found in this scope. | Select and approve exact release inventory and per-article metadata/JATS bodies, or continue the checkpoint path if authorized and accepted. Preserve version, license and source hashes. No fixed new object keys are specified in the manual plan. [PMC cloud](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) · [Europe PMC exports](https://europepmc.org/downloads) |
| Wikimedia and Stack Exchange | Wikimedia archive, index and nine owner batches are complete. Only the Biology Stack Exchange seed is retained. | Wikimedia needs no repeat download. The EdTech/community expansion, targeted Europe PMC search, bounded medication and lab lookups, and PMC page 1,281 are grouped API scopes, not owner-file downloads. The manifests exist without new local execution receipts. [Supplementary scope](data-expansion-001.json) · [PMC scope](pmc-checkpoint-001.json) |

The remaining metadata-only catalogue candidates, including eCampusOntario
terminology, OpenStax medical-surgical nursing, newer TMU assessment,
restricted pathology, nutrition and surgical books, historical Gutenberg,
full ChEMBL and DrugCentral collections, are permission or currency holds.
The small retained ChEMBL sample remains separate from the full release.
NLM/NIH international reuse and AI terms, provider sharing, community
share-alike, and manuscript-level third-party restrictions remain distinct
review decisions. [Publisher catalogue and dispositions](phase-a-source-catalogue.json)
· [Operation-specific rights](DATASET_RIGHTS_MATRIX.md)
