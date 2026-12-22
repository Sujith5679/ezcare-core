"""Offline coverage of authorized book, text, terminology and inspection boundaries."""

import asyncio
import csv
import json
import tarfile
from io import BytesIO
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge import books
from ezcare_core.knowledge.cli import main
from ezcare_core.knowledge.corpus import MIB, Candidate, Corpus, record
from ezcare_core.knowledge.curated import curated_document, load_manifest
from ezcare_core.knowledge.documents import ParsedText, Section, digest
from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.terminology import LICENSE, normalized_terms


def _tar(files):
    stream = BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as out:
        for name, data in files.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            out.addfile(member, BytesIO(data))
    return stream.getvalue()


def _bits(chapter):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE book-part-wrapper PUBLIC "-//NLM//DTD BITS Book Interchange DTD v2.0 20151225//EN" "http://jats.nlm.nih.gov/extensions/bits/2.0/BITS-book2.dtd">
<book-part-wrapper xmlns:xlink="http://www.w3.org/1999/xlink" from-where="body">
<book-meta><permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions>
<contrib-group><contrib><name><surname>Example</surname><given-names>A.</given-names></name></contrib></contrib-group>
</book-meta><book-part id="ch{chapter}">
<book-part-meta><title-group><title>Fictional Chapter {chapter}</title></title-group><label>{chapter}</label></book-part-meta>
<body><sec><title>Preserve warning</title><p>This is a synthetic text. Keep 2–4 mL distinct from 2.4 mL.</p>
<sec><title>Inner section</title><p>Do not combine the fictional units.</p></sec></sec></body>
<back><ref-list><title>References</title><ref>Example citation.</ref></ref-list></back>
</book-part></book-part-wrapper>""".encode()


def _book(data):
    return books.BookItem(
        source="ncbi_bookshelf",
        accession="NBK910001",
        title="Synthetic Reference",
        edition="2e",
        publisher="Fictional Publisher",
        category="reference_books",
        domain="general_medicine",
        publication_type="reference_book",
        audience="learners",
        download_url="https://ftp.ncbi.nlm.nih.gov/pub/litarch/ab/cd/fixture_NBK910001.tar.gz",
        sha256=digest(data),
        license_id="cc_by_4_0",
        rights_evidence="Synthetic CC BY fixture.",
    )


def test_book_retains_hierarchy_authors_citations_and_stable_independent_chapters():
    data = _tar(
        {
            "fixture/ch12.nxml": _bits(12),
            "fixture/ch2.nxml": _bits(2),
            "fixture/image.png": b"unneeded",
        }
    )
    parent, children = books.book_records(_book(data), data)
    chapters = [doc for doc, _ in children]
    assert parent.source_metadata["edition"] == "2e" and parent.authors == ("A. Example",)
    assert [c.title for c in chapters] == ["Fictional Chapter 2", "Fictional Chapter 12"]
    assert len({c.document_id for c in chapters}) == 2
    assert chapters[0].source_metadata["parent_document_id"] == parent.document_id
    assert "2–4 mL" in chapters[0].sections[0].text
    assert chapters[0].sections[1].level > chapters[0].sections[0].level
    assert chapters[0].sections[-1].text == "Example citation."


@pytest.mark.parametrize("case", ["restricted", "traversal", "changed"])
def test_books_fail_closed_on_rights_or_archive_changes(case):
    path = "../chapter.nxml" if case == "traversal" else "chapter.nxml"
    content = _bits(1)
    if case == "restricted":
        content = content.replace(b"licenses/by/", b"licenses/by-nc/")
    data = _tar({path: content})
    with pytest.raises(KnowledgeError):
        books.book_records(_book(data), data + b"x" if case == "changed" else data)


def test_book_is_one_publication_and_resume_skips_completed_package(tmp_path, monkeypatch):
    data = _tar({"ch1.nxml": _bits(1), "ch2.nxml": _bits(2)})
    item = _book(data)
    monkeypatch.setattr(books, "load_books", lambda: [item])
    calls = []

    async def get(url, *_args, **_kwargs):
        calls.append(url)
        return data

    with Corpus(tmp_path, 128 * MIB) as corpus:
        opts = SimpleNamespace(command="acquire", category=None, domain=None)
        assert (
            asyncio.run(books.acquire_books(corpus, SimpleNamespace(get=get), opts, item.source, 2))
            == 1
        )
        assert (
            asyncio.run(books.acquire_books(corpus, SimpleNamespace(get=get), opts, item.source, 2))
            == 0
        )
        assert corpus.report()["sources"][0]["unique_eligible"] == 1
        assert corpus.report()["book_chapters"] == [{"source": item.source, "chapters": 2}]
        assert len(calls) == 1
        alternate = Candidate(
            source="ahrq",
            directory="ahrq/guidelines",
            category="guidelines",
            key="nbk910001",
            url=item.url,
            identifiers={"nbk": item.accession},
        )
        assert corpus.owners(alternate.identifiers, alternate.url) == {
            corpus.item(item.candidate())["id"]
        }
        corpus.validate()


def test_agency_text_scope_excludes_figure_credit_and_preserves_qualifiers():
    it = next(item for item in load_manifest() if item.source == "niddk")
    body = b"""<html lang="en"><main class="health-detail-content">
    <h2>Safety</h2><p>This fictional test does not confirm disease.</p>
    <figure><img src="/graphic"><figcaption>Third-party content</figcaption></figure>
    <p>Keep this warning and its 2.0 mg unit.</p></main><footer>Ignored footer</footer></html>"""
    snapshot = it.model_copy(update={"sha256": digest(body)})
    d = curated_document(snapshot, body)
    text = " ".join(s.text for s in d.sections)
    assert "does not confirm" in text and "2.0 mg" in text
    assert "Third-party content" not in text and "Ignored footer" not in text
    with pytest.raises(KnowledgeError, match="artifact_changed"):
        curated_document(snapshot, body + b" ")


def test_terminology_keeps_orpha_codes_and_checks_embedded_release_license():
    domain = {
        "JDBOR": [
            {
                "date": "2000-01-01",
                "Availability": [
                    {
                        "Licence": [
                            {
                                "ShortIdentifier": "CC-BY-4.0",
                                "LegalCode": LICENSE,
                            }
                        ]
                    }
                ],
                "DisorderList": [
                    {
                        "count": "1",
                        "Disorder": [
                            {
                                "OrphaCode": "12345",
                                "Name": [{"lang": "en", "label": "Fictional condition"}],
                                "DisorderType": [{"Name": [{"lang": "en", "label": "Disease"}]}],
                                "DisorderGroup": [{"Name": [{"lang": "en", "label": "Disorder"}]}],
                                "ExternalReferenceList": [
                                    {
                                        "ExternalReference": [
                                            {"Source": "Uncleared vocabulary", "Reference": "B7"}
                                        ]
                                    }
                                ],
                            }
                        ],
                    }
                ],
            }
        ]
    }

    def data():
        return _tar({"en_product1.json": json.dumps(domain).encode()})

    _, records = normalized_terms("nomenclature", data())
    assert records[0].orpha_code == "ORPHA:12345"
    assert "B7" not in records[0].model_dump_json()
    domain["JDBOR"][0]["Availability"][0]["Licence"][0]["ShortIdentifier"] = "Restricted"
    with pytest.raises(KnowledgeError, match="rights"):
        normalized_terms("nomenclature", data())


def test_classification_relationship_is_not_a_publication():
    data = f"""<JDBOR date="2000-01-01"><Availability><Licence><ShortIdentifier>CC-BY-4.0</ShortIdentifier>
<LegalCode>{LICENSE}</LegalCode></Licence></Availability><ClassificationList><Classification>
<ClassificationNodeRootList><ClassificationNode><Disorder><OrphaCode>1</OrphaCode></Disorder>
<ClassificationNodeChildList><ClassificationNode><Disorder><OrphaCode>2</OrphaCode></Disorder></ClassificationNode>
</ClassificationNodeChildList></ClassificationNode></ClassificationNodeRootList></Classification></ClassificationList></JDBOR>""".encode()
    _, rows = normalized_terms("disease_relationships", data)
    assert [(row.parent, row.child, row.kind) for row in rows] == [
        ("ORPHA:1", "ORPHA:2", "relationship")
    ]


def _fixture_record(corpus, key, license_id, text):
    candidate = Candidate(
        source="pubmed_central",
        directory="pubmed_central/review_articles",
        category="review_articles",
        key=key,
        url=f"https://example.invalid/{key}",
        domain="cardiology",
    )
    corpus.discover([candidate])
    doc = record(
        candidate,
        ParsedText(title=f"Fixture {key}", language="en", sections=(Section(text=text),)),
        publisher="Fixture Publisher",
        jurisdiction="international",
        license_id=license_id,
        license_url="https://creativecommons.org/licenses/by/4.0/",
        redistribution="Fixture terms",
        attribution="Synthetic author",
        audience="researchers",
        publication_type="review_articles",
    )
    raw = corpus.artifact(candidate.directory, "raw", "xml", key.encode())
    corpus.accept(corpus.item(candidate), doc, raw, candidate.directory)


def test_offline_inspection_inventory_preview_licensing_and_quality(tmp_path, capsys):
    with Corpus(tmp_path, 128 * MIB) as corpus:
        _fixture_record(corpus, "known", "cc_by_4_0", "Synthetic warning with 2–3 mL.")
        _fixture_record(
            corpus, "restricted", "cc_by_nc_sa_3_0_igo", "Synthetic restricted example."
        )
        _fixture_record(corpus, "private-marker", "cc_by_4_0", "Medical record number: fictional.")
    root = ["--data-root", str(tmp_path)]
    assert (
        main(
            [
                *root,
                "list-documents",
                "--title",
                "known",
                "--publisher",
                "Fixture",
                "--domain",
                "cardiology",
            ]
        )
        == 0
    )
    assert (
        json.loads(capsys.readouterr().out)["documents"][0]["document_id"] == "pubmed_central:known"
    )
    assert main([*root, "show-document", "pubmed_central:known", "--preview", "90"]) == 0
    assert "2–3 mL" in json.loads(capsys.readouterr().out)["document"]["preview"]
    assert main([*root, "show-document", "pubmed_central:private-marker", "--preview", "90"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["preview_withheld"] and "preview" not in result["document"]
    assert main([*root, "export-document", "pubmed_central:known", "--format", "markdown"]) == 0
    assert capsys.readouterr().out.startswith("# Fixture known")
    assert main([*root, "export-document", "pubmed_central:restricted"]) == 1
    capsys.readouterr()
    assert main([*root, "quality-audit"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["observations"]["explicit_patient_identifier_markers"] == 1
    with (tmp_path / report["path"]).open(encoding="utf8", newline="") as f:
        assert len(list(csv.DictReader(f))) == report["publications"] == 3


def test_a3_general_research_commands_stop_before_opening_the_journal(tmp_path, capsys):
    assert (
        main(["--data-root", str(tmp_path), "continue-research", "--sources", "pubmed_central"])
        == 1
    )
    assert "paused" in capsys.readouterr().err
    assert not (tmp_path / "registry" / "corpus.sqlite3").exists()
