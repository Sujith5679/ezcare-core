"""Offline fixtures for resumable Wikimedia downloads and selective publication staging."""

import bz2
import hashlib
import importlib.util
import io
import json
import sqlite3
from pathlib import Path

import pytest


@pytest.fixture
def runner():
    path = Path(__file__).resolve().parents[2] / "scripts/acquire_wikipedia_dump.py"
    spec = importlib.util.spec_from_file_location("acquire_wikipedia_dump", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Response(io.BytesIO):
    def __init__(self, data, status, headers):
        super().__init__(data)
        self.status = status
        self.headers = headers


def test_range_resume_preserves_bytes_and_verifies_pin(runner, tmp_path):
    content = b"0123456789"
    suffix = runner.SUFFIXES[0]
    name = f"enwiki-20261201-{suffix}"
    partial = tmp_path / (name + ".part")
    partial.write_bytes(content[:4])
    info = {"bytes": len(content), "sha1": hashlib.sha1(content).hexdigest()}

    class Client:
        valid = False

        def open(self, url, *, timeout, **headers):
            assert url == f"{runner.BASE}20261201/{name}"
            assert timeout == runner.ARCHIVE_IDLE_TIMEOUT
            assert headers == {"Range": "bytes=4-"}
            if self.valid:
                return Response(
                    content[4:], 206, {"Content-Range": "bytes 4-9/10", "Content-Length": "6"}
                )
            return Response(content, 200, {"Content-Length": "10"})

    client = Client()
    with sqlite3.connect(":memory:") as db:
        db.executescript(runner.SCHEMA)
        runner.authorize(db, "fixture")
        with pytest.raises(ValueError, match="pinned byte range"):
            runner.download(db, client, "20261201", suffix, info, tmp_path)
        assert partial.read_bytes() == content[:4]
        client.valid = True
        path = runner.download(db, client, "20261201", suffix, info, tmp_path)
        assert path.read_bytes() == content
        assert not partial.exists()
        assert db.execute("SELECT count(*) FROM requests").fetchone() == (2,)
        bad_info = {**info, "sha1": "0" * 40}
        with pytest.raises(ValueError, match="checksum mismatch"):
            runner.download(db, client, "20261201", suffix, bad_info, tmp_path)


def test_idle_timeout_preserves_last_chunk_and_uses_one_request(runner, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "CHUNK", 4)
    content = b"0123456789"
    suffix = runner.SUFFIXES[1]
    info = {"bytes": len(content), "sha1": hashlib.sha1(content).hexdigest()}

    class StalledResponse(Response):
        def read(self, size):
            if self.tell() == 4:
                raise TimeoutError("test inactivity")
            return super().read(size)

    class Client:
        def open(self, _url, *, timeout, **headers):
            if not headers:
                return StalledResponse(content, 200, {"Content-Length": "10"})
            assert headers == {"Range": "bytes=4-"}
            return Response(
                content[4:], 206, {"Content-Range": "bytes 4-9/10", "Content-Length": "6"}
            )

    client = Client()
    partial = tmp_path / f"enwiki-20261201-{suffix}.part"
    with sqlite3.connect(":memory:") as db:
        db.executescript(runner.SCHEMA)
        runner.authorize(db, "fixture")
        with pytest.raises(TimeoutError, match="4 of 10 bytes saved"):
            runner.download(db, client, "20261201", suffix, info, tmp_path)
        assert partial.read_bytes() == content[:4]
        assert db.execute("SELECT count(*) FROM requests").fetchone() == (1,)
        assert (
            runner.download(db, client, "20261201", suffix, info, tmp_path).read_bytes() == content
        )
        assert db.execute("SELECT count(*) FROM requests").fetchone() == (2,)


def test_selective_multistream_redirect_manual_dedup_and_attribution(runner, tmp_path, monkeypatch):
    def page(title, ident, body="", namespace=0, redirect=""):
        marker = f'<redirect title="{redirect}" />' if redirect else ""
        return (
            f"<page><title>{title}</title><ns>{namespace}</ns><id>{ident}</id>{marker}"
            f"<revision><id>{100 + ident}</id><timestamp>2026-01-01T01:02:03Z</timestamp>"
            f"<model>wikitext</model><format>text/x-wiki</format><text>{body}</text></revision></page>"
        ).encode()

    root = b'<?xml version="1.0"?><mediawiki xmlns="http://www.mediawiki.org/xml/export-0.11/">'
    site = b"<siteinfo><base>https://en.wikipedia.org/wiki/Main_Page</base></siteinfo>"
    alias = page("Fixture alias", 11, redirect="Canonical: article")
    article = page(
        "Canonical: article", 12, "Lead &amp; description.\n== Overview ==\nSection text."
    )
    talk = page("Talk: Canonical article", 15, "Talk contents", namespace=1)
    manual_only = page("Manual topic", 16, "Manual-only fixture.")
    manual_target = page("Manual canonical", 17, "Manual canonical fixture.")
    manual_alias = page("Manual alias", 18, redirect="Manual canonical")
    blocks = (
        bz2.compress(root + site + alias),
        bz2.compress(article + talk),
        b"intentionally unreadable block",
        bz2.compress(b"</mediawiki>"),
    )
    raw = tmp_path / "bulk"
    raw.mkdir()
    dump = raw / "enwiki-fixture.xml.bz2"
    dump.write_bytes(b"".join(blocks))
    first_offset = len(blocks[0])
    irrelevant_offset = first_offset + len(blocks[1])
    index = raw / "fixture-index.bz2"
    index.write_bytes(
        bz2.compress(
            f"0:11:Fixture alias\n{first_offset}:12:Canonical: article\n"
            f"{first_offset}:15:Talk: Canonical article\n{irrelevant_offset}:99:Other topic\n".encode()
        )
    )
    monkeypatch.setattr(runner, "HOME", tmp_path)
    (tmp_path / "owner.xml").write_bytes(
        root + site + talk + article + manual_only + manual_target + manual_alias + b"</mediawiki>"
    )

    with sqlite3.connect(":memory:") as db:
        db.executescript(runner.SCHEMA)
        for title, category in (
            ("Fixture alias", "Top-importance medicine articles"),
            ("Canonical: article", "Mid-importance medicine articles"),
            ("Canonical: article", "GA-Class medicine articles"),
            ("Manual topic", "Unassessed medicine articles"),
            ("Manual alias", "Low-importance medicine articles"),
            ("Talk: Canonical article", "Low-importance medicine articles"),
        ):
            db.execute(
                "INSERT INTO assessments VALUES (?,?,?,?,?)", (title, category, 1, "now", "hash")
            )
        db.commit()
        manifest = runner.title_manifest(db, tmp_path)
        assert next(iter(manifest)) == "Fixture alias"
        assert manifest["Canonical: article"]["quality"] == ["GA"]
        runner.extract(db, dump, index, "20261201", manifest)
        runner.extract(db, dump, index, "20261201", manifest)
        runner.import_manual(db, manifest)
        runner.import_manual(db, manifest)
        runner.publish(db, tmp_path, "20261201")
        records = [
            json.loads(line)
            for line in (tmp_path / "medical-articles.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
    article_record, manual_record, canonical_manual_record = records
    assert article_record["source_url"].endswith("?oldid=112")
    assert article_record["sections"][1] == {"heading": "Overview", "wikitext": "Section text."}
    assert article_record["attribution"]["history_url"].endswith("action=history")
    assert article_record["clinical_authority"] is False
    assert len(article_record["acquisition_sources"]) == 2
    assert manual_record["origin"] == "manual"
    assert canonical_manual_record["title"] == "Manual canonical"
    assert json.loads((tmp_path / "redirects.json").read_text()) == {
        "Fixture alias": {"canonical_title": "Canonical: article", "page_id": 12},
        "Manual alias": {"canonical_title": "Manual canonical", "page_id": 17},
    }


def test_parser_rejects_dtd_and_requires_complete_xml(runner):
    with pytest.raises(ValueError, match="DTD"):
        list(runner.stream_documents([b'<!DOCTYPE mediawiki [<!ENTITY x "text">]><mediawiki/>']))
    with pytest.raises(runner.expat.ExpatError):
        list(runner.stream_documents([b"<mediawiki><page>"]))


def test_assessment_resumes_server_cursor_without_repeating_completed_page(runner, monkeypatch):
    category = "Top-importance medicine articles"
    monkeypatch.setattr(runner, "CATEGORIES", {category: ("importance", "Top")})

    class Client:
        calls = 0

        def metadata(self, url, _limit):
            self.calls += 1
            if self.calls == 2:
                raise OSError("interrupted")
            if self.calls == 3:
                assert "cmcontinue=cursor" in url
                return b'{"query":{"categorymembers":[{"ns":0,"title":"B","pageid":3}]}}'
            assert "cmcontinue" not in url
            return (
                b'{"continue":{"continue":"-||","cmcontinue":"cursor"},"query":{"categorymembers":'
                b'[{"ns":1,"title":"Talk:A","pageid":2},{"ns":2,"title":"User:Fixture","pageid":9}]}}'
            )

    client = Client()
    with sqlite3.connect(":memory:") as db:
        db.executescript(runner.SCHEMA)
        runner.authorize(db, "fixture")
        with pytest.raises(OSError, match="interrupted"):
            runner.assessments(db, client)
        runner.assessments(db, client)
        runner.assessments(db, client)
        assert db.execute("SELECT title FROM assessments ORDER BY title").fetchall() == [
            ("A",),
            ("B",),
        ]
        assert db.execute("SELECT count(*) FROM requests").fetchone() == (3,)
