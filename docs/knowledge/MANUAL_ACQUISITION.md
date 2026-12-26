# Owner downloads and offline import

Check the [current dataset inventory](DATASET_INVENTORY.md) before downloading.
The owner already supplied the Springer handbook and the LOINC 2.83 archive.
Review the current holds and missing rights evidence in the inventory. The
following command stages the pinned LOINC archive for private terminology
review and processes any valid textbook manifests in the owner inbox.

```powershell
& '.\.venv\Scripts\python.exe' scripts/audit_product_manual.py --stage-loinc
```

Free access and reuse rights are separate. Download directly through the approved
publisher interface only when the source permits the operation. Preserve the exact
edition, rights notice and source URLs. Keep files in ignored local storage.

| Source | Exact required files | Disposition |
| --- | --- | --- |
| [Open RN Medical Terminology](https://wtcs.pressbooks.pub/medterm/) | Save the catalogue HTML and publisher [XHTML export](https://wtcs.pressbooks.pub/medterm/open/download?type=xhtml). | Automated access was held after publisher robots HTTP 403. Use a publisher-provided download where available and retain the edition-level CC BY notice. Chapter exceptions remain held. |
| [Open RN Health Alterations](https://wtcs.pressbooks.pub/healthalts/) | Save the catalogue HTML and publisher [XHTML export](https://wtcs.pressbooks.pub/healthalts/open/download?type=xhtml). | Same publisher access hold. Record exact edition and rights. |
| [PMC Cloud documentation](https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/) | Obtain the current inventory and exact article version metadata JSON plus JATS XML described in the [bucket documentation](https://pmc-oa-opendata.s3.amazonaws.com/README.txt). | Legacy archives retired. Preserve article-level license, content hashes and version. Current manual book importer does not ingest these objects. |
| [Europe PMC downloads](https://europepmc.org/downloads) | Retain official release metadata and permitted JATS full text with article identifiers and section rights. | Metadata and full-text permissions differ. Earlier API errors and source holds remain recorded. |
| [OpenStax Anatomy and Physiology 2e](https://openstax.org/books/anatomy-and-physiology-2e/pages/index) | Exact edition and written downstream AI permission where required by the publisher. | Held. Older license labels do not clear the current edition. |
| [India NHM guidelines](https://nhm.gov.in/) | Exact published guideline PDF, version/date and written or explicit item-level reuse terms. | Hold ingestion until these rights, currency and jurisdiction are confirmed. |
| [Wikipedia exports](https://en.wikipedia.org/wiki/Special:Export) and [Stack Exchange API](https://api.stackexchange.com/docs) | Revision/author attribution and the applicable contribution license. | Supplementary collections only. Community discussions remain outside authoritative clinical evidence. |

English Wikipedia XML exports have a separate bulk and manual importer with
revision-level deduplication. [Wikipedia acquisition](WIKIPEDIA_ACQUISITION.md)

The current offline importer accepts an owner-supplied Open RN `medterm` or
`healthalts` publisher export, Open RN pharmacology 2e, TRU Anatomy and
Physiology I and II, and William Diehl-Jones's Introduction to Pathophysiology.
The approved formats are a Pressbooks XHTML export or an exact publisher
chapter HTML page. Put the catalogue HTML, export and `manifest.json` in one
folder under `local-data/manual-acquisition`. Replace the digest placeholders with
the lowercase SHA-256 from `Get-FileHash -Algorithm SHA256`.

```json
{
  "schema_version": 1,
  "book": "medterm",
  "acquisition": "owner_downloaded_with_permission",
  "acquired_on": "2026-12-22",
  "catalogue": {"url": "https://wtcs.pressbooks.pub/medterm/", "file": "catalogue.html", "sha256": "REPLACE"},
  "export": {"url": "https://wtcs.pressbooks.pub/medterm/open/download?type=xhtml", "file": "book.xhtml", "sha256": "REPLACE"}
}
```

```powershell
.venv\Scripts\python.exe scripts/import_publisher_export.py local-data/manual-acquisition/medterm
```

The importer verifies paths, bytes and explicit publisher rights, bounds chapter
parsing and filters held sections. It writes a versioned staging receipt and
normalized chapters under ignored `local-data/manual-staging`. Chapter rows do
not increase the publication ledger. Licensing, model-training clearance,
provider sharing and clinical review remain separate decisions.

## Remaining files by source

The December 24 inbox scan found only Wikipedia files. No publisher book
could be imported from that inbox. For publisher routes held by robots or
redirects, save the actual files in a regular browser using the official
publisher interface, where the publisher permits the operation. A saved
download/error page does not substitute for the requested export.

| Publisher source | Exact owner files and destination under `local-data/manual-acquisition/` |
| --- | --- |
| [Open RN Medical Terminology](https://wtcs.pressbooks.pub/medterm/) | `medterm/catalogue.html` from the catalogue and `medterm/book.xhtml` from the [XHTML export](https://wtcs.pressbooks.pub/medterm/open/download?type=xhtml), plus `manifest.json`. |
| [Open RN Health Alterations](https://wtcs.pressbooks.pub/healthalts/) | `healthalts/catalogue.html` and `healthalts/book.xhtml` from the [XHTML export](https://wtcs.pressbooks.pub/healthalts/open/download?type=xhtml), plus `manifest.json`. |
| [Open RN Nursing Pharmacology 2e](https://wtcs.pressbooks.pub/pharmacology2e/) | `pharmacology2e/catalogue.html` and `pharmacology2e/book.xhtml` from the [XHTML export](https://wtcs.pressbooks.pub/pharmacology2e/open/download?type=xhtml), plus `manifest.json`. |
| [TRU Anatomy and Physiology I](https://human-anatomy-i.pressbooks.tru.ca/) | Save the catalogue plus the [tissue chapter](https://human-anatomy-i.pressbooks.tru.ca/chapter/unit-6-tissue-structure-and-functions/) or [homeostasis chapter](https://human-anatomy-i.pressbooks.tru.ca/chapter/unit-8-homeostasis/) as HTML under `tru-ap-i/<chapter>/`. Each folder takes its own manifest. |
| [TRU Anatomy and Physiology II](https://human-anatomy-ii.pressbooks.tru.ca/) | Save the catalogue plus the [reproduction and development chapter](https://human-anatomy-ii.pressbooks.tru.ca/chapter/unit-3-reproduction-and-development/) or [blood chapter](https://human-anatomy-ii.pressbooks.tru.ca/chapter/unit-7-blood/) as HTML under `tru-ap-ii/<chapter>/`. Each folder takes its own manifest. |
| [Introduction to Pathophysiology](https://pressbooks.pub/wdjones/) | Save the catalogue plus [cell and tissue adaptation](https://pressbooks.pub/wdjones/chapter/chapter-two-cell-and-tissue-adaptation-injury-and-death/) or [cancer](https://pressbooks.pub/wdjones/chapter/chapter-four-cancer/) as HTML under `wdjones/<chapter>/`. |
| [Handbook of Children and Screens](https://link.springer.com/book/10.1007/978-3-031-69362-5) | Paediatric development supplement. Candidate `pediatrics/children-and-screens/book.pdf` from the [publisher PDF](https://link.springer.com/content/pdf/10.1007/978-3-031-69362-5.pdf) and `catalogue.html`. Individual chapter rights and PDF extraction require a separate import scope. |
| [LOINC release](https://loinc.org/downloads) | Optional owner login and license acceptance for `Loinc_2.83.zip`. Preserve the archive and license in `terminology/loinc-2.83/`. The current pilot uses scoped code and name lookups. |
| [India NLEM 2022 PDF](https://cdsco.gov.in/opencms/resources/UploadCDSCOWeb/2018/UploadPublic_NoticesFiles/reportnlem2022.pdf) | Hold ingestion. For a future permitted release, pin `india/nlem-2022/reportnlem2022.pdf` with exact rights evidence. |
| [ICMR Standard Treatment Workflows](https://www.icmr.gov.in/downloadable-books) | Prior publisher permission is required for reuse of the workflow text. Keep the official [paediatric and extrapulmonary TB PDF](https://www.icmr.gov.in/icmrobject/custom_data/pdf/downloadable-books/ICMR_STW_PTB_EPTB.pdf) as a source link until permission is available. |

For chapter HTML keep the same schema and set `export.url` to the exact
chapter page. `catalogue.url` stays on the edition's root. The importer
screens chapter-specific terms and holds third-party material.
