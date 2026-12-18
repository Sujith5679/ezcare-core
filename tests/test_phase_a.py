"""Focused publisher rights, extraction and isolated retrieval checks; no network."""

import sqlite3
from contextlib import nullcontext

import pytest

from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.oer import chapter_parts, parse, rights
from ezcare_core.knowledge.registry import KnowledgeError


def license_html(value="by/4.0"):
    return f'<a rel="license" href="https://creativecommons.org/licenses/{value}/">License</a>'


@pytest.mark.parametrize(
    "extra",
    [
        "This book may not be used in the training of large language models without permission.",
        "Generative AI software ingestion is not permitted.",
    ],
)
def test_ai_notice_blocks_apparently_permissive_book(extra):
    r = rights((license_html() + extra).encode())
    assert r["no_ai_clause"] and set(r["operations"].values()) == {"held"}


@pytest.mark.parametrize("value", ["by-nc/4.0", "by-nc-sa/4.0", "by-nd/4.0", "by/unknown"])
def test_item_restrictions_and_unknown_terms_do_not_inherit_permission(value):
    assert rights(license_html(value).encode())["operations"]["fine_tuning"] == "held"


def test_rights_are_conditional_and_model_training_remains_disabled():
    r = rights(license_html().encode())
    assert set(r["operations"]) == {"rag", "fine_tuning", "evaluation", "redistribution"}
    assert r["operations"]["rag"].startswith("permitted_with_")
    assert r["training_execution_authorized"] is False
    assert rights(b"No rights declaration")["rights_state"] == "rights_review_required"
    assert (
        rights((license_html() + license_html("by-nc/4.0")).encode())["rights_state"]
        == "rights_review_required"
    )


def test_inherited_export_rights_do_not_override_credited_restrictions():
    parent = rights(license_html().encode())
    assert rights(b"<p>Synthetic first-party text.</p>", parent) == parent
    assert (
        rights(
            b'<a href="https://creativecommons.org/licenses/by-nc-sa/4.0/">Adaptation credit</a>',
            parent,
        )["rights_state"]
        == "rights_review_required"
    )


def test_chapter_extraction_excludes_navigation_and_preserves_numeric_negation_and_locations():
    raw = b'<nav>Unrelated navigation</nav>\n<section id="chapter-blue" data-type="chapter"><h1>Blue</h1><p>Do not round 3.50 mg/L to 35.0.</p><br/><h2>Safety</h2><p>Unknown; no inference.</p><script>bad()</script></section><footer>Footer</footer>'
    sections, locations, _ = parse(raw)
    text = "\n".join(s.text for s in sections)
    assert "3.50 mg/L" in text and "35.0" in text and "Do not" in text
    assert all(v not in text for v in ("navigation", "bad()", "Footer"))
    assert [s.heading for s in sections] == ["Blue", "Safety"]
    assert all(p["line"] >= 2 for p in locations)


def test_native_tables_keep_headers_decimals_and_flag_complex_layout():
    raw = b'<section data-type="chapter"><h1>Grid</h1><table><tr><th>Marker</th><th>Value</th></tr><tr><td>Blue</td><td>2.75 units</td></tr></table><table><tr><td colspan="2">Uncertain layout</td></tr></table></section>'
    sections, _, holds = parse(raw)
    assert "Marker | Value" in sections[0].text and "Blue | 2.75 units" in sections[0].text
    assert "complex_table_layout_review" in holds[0]


def test_export_chapters_are_exact_slices_and_unreadable_structures_fail_closed():
    raw = b'<html>\n<section data-type="chapter" id="a"><h1>A</h1><p>Blue.</p></section>\n<section data-type="chapter" id="b"><h1>B</h1><p>Green.</p></section></html>'
    parts = chapter_parts(raw)
    assert len(parts) == 2 and parts[1][1] == 3 and parts[1][2] == "b"
    assert parts[0][0] in raw and parts[1][0] in raw
    export = (
        b'<div class="chapter numberless " id="chapter-blue"><h1>Blue</h1><p>3.50 mg/L</p></div>'
    )
    assert chapter_parts(export)[0][0] == export
    assert "3.50 mg/L" in parse(export)[0][0].text
    with pytest.raises(KnowledgeError):
        parse(b"<div>Unstructured text.</div>")


@pytest.mark.parametrize(
    "host,role,allowed",
    [
        ("opentextbc.ca", "oer_export", True),
        ("opentextbc.ca", "content", False),
        ("www.sahealth.sa.gov.au", "oer_export", False),
    ],
)
def test_xml_media_is_scoped_to_explicit_oer_export_role(monkeypatch, host, role, allowed):
    from unittest.mock import Mock

    from ezcare_core.knowledge.controlled.network_worker import exchange

    response = Mock(status=200)
    response.getheader.side_effect = lambda key, default=None: {
        "Content-Type": "text/xml; charset=utf-8",
        "Content-Length": "4",
    }.get(key, default)
    response.read.side_effect = [b"test", b""]
    connection = Mock(verified_peer="8.8.8.8")
    connection.getresponse.return_value = response
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.PinnedHTTPS", Mock(return_value=connection)
    )
    monkeypatch.setattr(
        "socket.getaddrinfo", Mock(return_value=[(None, None, None, None, ("8.8.8.8", 443))])
    )
    row, body = exchange("https://" + host + "/export", role, 512, 2)
    assert (body == b"test") == allowed
    if not allowed:
        assert row["state"] == "network_or_integrity_held"


def test_real_pipeline_fixture_keeps_holds_out_of_retrieval_and_detects_source_mutation(
    tmp_path, monkeypatch
):
    from ezcare_core.knowledge import phase_a_stage as s

    root = tmp_path / "data"
    root.mkdir()
    h = s.home(root)
    h.mkdir(parents=True)
    (h / "recovery.json").write_bytes(canonical({"historical_pins": {}}))
    (root / "registry").mkdir()
    with sqlite3.connect(root / "registry/corpus.sqlite3") as db:
        db.execute("create table versions(content_hash text)")
    base = "https://opentextbc.ca/fixture/"
    book = dict(
        id="fixture",
        title="SYNTHETIC Blue Handbook",
        publisher="SYNTHETIC Publisher",
        url=base,
        domains=["synthetic"],
        currency="unassessed",
        published=None,
        date_precision="unknown",
    )
    pages = [
        dict(book="fixture", role="policy", url=base),
        dict(book="fixture", role="content", url=base + "blue", format="chapter_html"),
        dict(book="fixture", role="content", url=base + "restricted", format="chapter_html"),
    ]
    m = dict(
        id="phase-a-fixture",
        books=[book],
        pages=pages,
        limits=dict(response_bytes=1024**2, storage_bytes=8 * 1024**2, max_chunks=50),
    )
    materials = {
        base: license_html().encode(),
        base + "blue": (
            '<section data-type="chapter" id="blue"><h1>Blue</h1><p>SYNTHETIC blue marker is an imaginary fixture, not clinical advice.</p></section>'
            + license_html()
        ).encode(),
        base + "restricted": (
            '<section data-type="chapter"><h1>Restricted</h1><p>SYNTHETIC restricted canary.</p></section>'
            + license_html("by-nc/4.0")
        ).encode(),
    }
    rows = []
    for url, body in materials.items():
        file = digest(body) + ".html"
        (h / file).write_bytes(body)
        rows.append(dict(url=url, file=file, sha256=digest(body), started_epoch=1))

    class Fetch:
        home = h
        limits = m["limits"]
        receipt = {"pages": rows}

        def __init__(self, *args, **kwargs):
            pass

        def canonical_write(self, *args):
            return nullcontext()

        def write_report(self, path, data):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)

    monkeypatch.setattr(s, "manifest", lambda: m)
    monkeypatch.setattr(s, "BatchFetch", Fetch)
    report = s.stage(root)
    assert (
        report["counts"]["normalized_records"] == 1 and report["counts"]["rights_held_objects"] == 1
    )
    result = s.query(root, "blue marker")
    assert result["hits"] and result["generated_answer"] is None
    assert not s.query(root, "restricted canary")["hits"]
    from ezcare_core.knowledge.realtime.contracts import Request

    e = s.evidence(
        root,
        Request(
            query="blue marker", topic="synthetic", allowed_sources=("fixture",), method="lexical"
        ),
    )
    assert e.outcome == "candidate_evidence" and e.answers_generated == 0
    assert (
        s.evidence(
            root, Request(query="blue marker", topic="synthetic", allowed_sources=("fixture",))
        ).outcome
        == "unsupported_scope"
    )
    assert (
        s.evidence(
            root,
            Request(
                query="blue marker",
                topic="synthetic",
                allowed_sources=("fixture",),
                method="lexical",
                rerank=True,
            ),
        ).outcome
        == "unsupported_scope"
    )
    with pytest.raises(KnowledgeError):
        s.query(root, "blue marker", allowed_books=())
    with pytest.raises(KnowledgeError):
        s.query(root, "blue marker", allowed_books=("unapproved",))
    p = result["hits"][0]["provenance"]
    (root / p["record_path"]).write_text("{}", encoding="utf-8")
    with pytest.raises(KnowledgeError):
        s.query(root, "blue marker")
