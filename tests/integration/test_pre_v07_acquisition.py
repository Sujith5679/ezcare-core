import asyncio
import json
import sqlite3
from urllib.parse import parse_qs, urlsplit

from test_corpus import JATS

from ezcare_core.pre_v07 import acquisition
from ezcare_core.pre_v07 import permit as ledger
from ezcare_core.pre_v07.continuation import PIN, DataContinuation


def test_receipt_recovers_from_a_transient_windows_sharing_error(tmp_path, monkeypatch):
    permit = DataContinuation(PIN, home=tmp_path, approve=True)
    writer = ledger._write
    attempts = []

    def busy_once(path, data):
        attempts.append(data)
        if len(attempts) == 1:
            error = PermissionError("Fixture file is busy")
            error.winerror = 32
            raise error
        writer(path, data)

    monkeypatch.setattr(ledger, "_write", busy_once)
    permit.start("datasets")
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert permit.check("datasets")["requests"] == []


def test_interrupted_harvest_preserves_committed_page_and_exact_next_cursor(tmp_path, monkeypatch):
    permit = DataContinuation(PIN, home=tmp_path, approve=True)
    article = (
        JATS[JATS.index(b"<article ") :]
        .replace(b"Imaginary evidence review", b"Imaginary clinical evidence review")
        .replace(
            b"</article-meta>",
            b'<pub-date pub-type="epub"><year>2025</year><month>1</month><day>2</day></pub-date></article-meta>',
        )
    )
    first_page = (
        b'<OAI-PMH xmlns="http://www.openarchives.org/OAI/2.0/"><ListRecords><record><metadata>'
        + article
        + b"</metadata></record><resumptionToken>fixture-next</resumptionToken></ListRecords></OAI-PMH>"
    )

    async def fake_fetch(scope, url, **_):
        scope.request("datasets", url)
        if url.endswith("/robots.txt"):
            raw = b"User-agent: *\nAllow: /\n"
        elif "resumptionToken" in parse_qs(urlsplit(url).query):
            progress = json.loads((tmp_path / "dataset-progress.json").read_bytes())
            assert progress["pages_committed"] == progress["new_unique_publications"] == 1
            scope.outcome(url, "source_held", http_status=503)
            raise PermissionError("Fixture provider stopped")
        else:
            raw = first_page
        scope.charge("datasets", len(raw))
        scope.outcome(url, "received", bytes=len(raw), http_status=200)
        return raw

    monkeypatch.setattr(acquisition, "known_identities", lambda: (set(), {"version_rows": 0}))
    monkeypatch.setattr(acquisition, "fetch", fake_fetch)
    result = asyncio.run(acquisition.harvest(permit))
    assert result["stop_reason"] == "stopped_PermissionError"
    assert result["pages"] == result["new_unique_publications"] == 1
    assert json.loads((tmp_path / "dataset-results.json").read_bytes()) == result
    with sqlite3.connect(tmp_path / "data/registry/corpus.sqlite3") as database:
        assert database.execute("select count(*) from versions").fetchone() == (1,)
        entry = database.execute(
            "select cursor from discovery where key=?", (acquisition.CHECKPOINT,)
        ).fetchone()
    checkpoint = json.loads(entry[0])
    assert checkpoint["page"] == 1
    assert parse_qs(urlsplit(checkpoint["next_url"]).query) == {
        "verb": ["ListRecords"],
        "resumptionToken": ["fixture-next"],
    }
    assert [r["status"] for r in permit.read()["requests"]] == [
        "received",
        "received",
        "source_held",
    ]
    assert permit.read()["components"]["datasets"]["status"] == "closed"
