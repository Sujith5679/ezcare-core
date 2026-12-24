# Owner downloads and offline import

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
`healthalts` publisher export. Put the HTML, XHTML and `manifest.json` in one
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
