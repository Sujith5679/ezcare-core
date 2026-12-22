import json

import pytest

from ezcare_core.knowledge.documents import digest
from ezcare_core.pre_v07.manual import import_book


def test_publisher_import_checks_digests_and_keeps_restricted_chapters_held(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    output = tmp_path / "staging"
    catalogue = b'<a rel="license" href="https://creativecommons.org/licenses/by/4.0/">CC BY</a>'
    export = (
        b'<div class="chapter" id="chapter-one"><h1>Terminology</h1><p>Definition in an original fictional fixture.</p></div>'
        b'<div class="chapter" id="chapter-two"><h1>Others</h1><a rel="license" href="https://creativecommons.org/licenses/by-nc-sa/4.0/">CC BY NC SA</a><p>Held fixture text.</p></div>'
    )
    base = "https://wtcs.pressbooks.pub/medterm/"
    manifest = {
        "schema_version": 1,
        "book": "medterm",
        "acquisition": "owner_downloaded_with_permission",
        "acquired_on": "2026-12-01",
        "catalogue": {"file": "catalogue.html", "url": base, "sha256": digest(catalogue)},
        "export": {
            "file": "book.xhtml",
            "url": base + "open/download?type=xhtml",
            "sha256": digest(export),
        },
    }
    (inbox / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (inbox / "catalogue.html").write_bytes(catalogue)
    (inbox / "book.xhtml").write_bytes(export + b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        import_book(inbox, home=output)
    assert not output.exists()
    (inbox / "book.xhtml").write_bytes(export)
    result = import_book(inbox, home=output)
    assert result["chapters"] == 1 and result["held_or_duplicate"] == 1
    assert result["qualified_publications"] == result["training_cleared"] == 0
    row = json.loads((output / result["generation"] / "normalized.chapters.jsonl").read_bytes())
    assert row["license"] == "cc_by_4_0" and row["source_url"].endswith("#chapter-one")
