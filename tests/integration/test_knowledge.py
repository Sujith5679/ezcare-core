import asyncio
import json
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import httpx2 as httpx
import pytest
from pydantic import ValidationError
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, TextStringObject

from ezcare_core.knowledge import pipeline as storage
from ezcare_core.knowledge.cli import FixtureStream, fixture_archive, main
from ezcare_core.knowledge.documents import parse_document, safe_xml
from ezcare_core.knowledge.medlineplus import MedlinePlus, archive_topics
from ezcare_core.knowledge.pipeline import Pipeline
from ezcare_core.knowledge.registry import (
    APPROVED_ID,
    CATALOG,
    KnowledgeError,
    Registry,
    load_registry,
    safe_path,
)

FIRST = date(2026, 1, 2)
SECOND = date(2026, 1, 3)


def topic(
    number, title="Fictional display", text="A made-up tile.", *, language="English", extra=""
):
    return (
        f'<health-topic id="{number}" title="{title}" url="https://medlineplus.gov/exhibit{number}.html" '
        f'language="{language}" date-created="01/01/2025">'
        f"<also-called>Sample exhibit</also-called><group>Fixture group</group>"
        f"<full-summary><h2>Display</h2><p>{text}</p></full-summary>{extra}</health-topic>"
    )


class Publisher:
    def __init__(self):
        self.archives = {FIRST: fixture_archive(FIRST, [topic(1)])}
        self.requests = []
        self.redirect = False

    def __call__(self, request):
        url = str(request.url)
        self.requests.append(url)
        if url == CATALOG:
            links = [
                f'<a href="/xml/mplus_topics_compressed_{day}.zip">Archive</a>'
                for day in self.archives
            ]
            links.append(
                '<a href="https://other.test/xml/mplus_topics_compressed_2099-01-01.zip">Disallowed</a>'
            )
            return httpx.Response(200, stream=FixtureStream("".join(links).encode()))
        if self.redirect:
            return httpx.Response(302, headers={"Location": "https://other.test/redirect"})
        release = date.fromisoformat(url.removesuffix(".zip")[-10:])
        assert url == f"https://medlineplus.gov/xml/mplus_topics_compressed_{release}.zip"
        return httpx.Response(200, stream=FixtureStream(self.archives[release]))


@pytest.fixture
def workspace(tmp_path):
    publisher = Publisher()
    pipeline = Pipeline(
        tmp_path / "knowledge root",
        load_registry(),
        adapter=MedlinePlus(httpx.MockTransport(publisher)),
    )
    return pipeline, pipeline.registry.source(APPROVED_ID), publisher


def fetch(pipeline, source, release=None):
    return asyncio.run(pipeline.download(source, release))


def prepare(pipeline, source):
    raw, _ = fetch(pipeline, source)
    derivative, _ = pipeline.process(source, raw.version)
    return raw, derivative


def test_registry_only_approves_expected_sources_and_has_all_categories():
    registry = load_registry()
    assert len(registry.sources) == 24
    assert all(
        not registry.source(name).enabled
        for name in ("sa_health", "health_new_zealand", "wayne_state")
    )
    assert {source.id for source in registry.sources if source.enabled} == {
        APPROVED_ID,
        "medlineplus_genetics",
        "medlineplus_medical_tests",
        "nhm",
        "ncvbdc",
        "who",
        "cdc",
        "pubmed_central",
        "europe_pmc",
        "niddk",
        "nci",
        "nhlbi",
        "nimh",
        "nei",
        "ncbi_bookshelf",
        "orphadata",
    }
    assert all(
        source.policy_url.startswith("https://") and source.reuse for source in registry.sources
    )


@pytest.mark.parametrize(
    ("index", "change"),
    [
        (0, {"directory": "../escape"}),
        (0, {"directory": "medlineplus/NUL"}),
        (0, {"official_url": "https://medlineplus.gov@other.test/xml.html"}),
        (0, {"license_id": "unknown"}),
        (3, {"enabled": True}),
        (1, {"directory": "medlineplus"}),
        (1, {"id": APPROVED_ID}),
    ],
)
def test_registry_rejects_unsafe_paths_conflicts_and_unreviewed_approval(index, change):
    configuration = load_registry().model_dump(mode="json")
    configuration["sources"][index].update(change)
    with pytest.raises(ValidationError):
        Registry.model_validate(configuration)


def test_dataset_paths_refuse_indirection(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    blocked = root / "datasets" / "example"
    real = Path.is_symlink
    monkeypatch.setattr(Path, "is_symlink", lambda path: path == blocked or real(path))
    with pytest.raises(KnowledgeError, match="inside"):
        safe_path(root, "datasets", "example", "raw")


def test_disabled_source_is_listed_without_network_or_directories(workspace):
    pipeline, _, publisher = workspace
    source = pipeline.registry.source("icmr_treatment_workflows")
    with pytest.raises(KnowledgeError, match="disabled"):
        fetch(pipeline, source)
    with pytest.raises(KnowledgeError, match="disabled"):
        pipeline.process(source)
    row = next(item for item in pipeline.inventory()["datasets"] if item["source_id"] == source.id)
    assert row["acquisition_status"] == "disabled" and row["document_count"] == 0
    assert not publisher.requests and not pipeline.path(source).exists()


def test_acquisition_preserves_provenance_and_only_publishes_approved_fields(workspace):
    pipeline, source, publisher = workspace
    related = '<related-topic id="9" url="https://medlineplus.gov/sandbox.html">Fixture link</related-topic>'
    external = '<site url="https://other.test/content"><standard-description>EXCLUDED THIRD PARTY</standard-description></site>'
    publisher.archives[FIRST] = fixture_archive(
        FIRST, [topic(1, extra=related + external), topic(2, language="Spanish")]
    )
    raw, derivative = prepare(pipeline, source)
    assert pipeline.validate(source)["processed"] == "valid"
    assert all(
        pipeline.path(source, folder).is_dir()
        for folder in ("raw", "processed", "manifests", "quarantine")
    )
    data = pipeline.path(source, "processed", f"{raw.version}.jsonl").read_bytes()
    (document,) = map(json.loads, data.splitlines())
    assert (
        document["source_url"].endswith("/exhibit1.html")
        and document["source_version"] == raw.version
    )
    assert document["publisher"] == source.publisher and document["attribution"].startswith(
        "Source: MedlinePlus"
    )
    assert document["sections"][0] == {"heading": "Display", "level": 2, "text": "A made-up tile."}
    assert document["synonyms"] == ["Sample exhibit"] and document["related_topics"][0][
        "document_id"
    ].endswith(":9")
    assert document["published_on"] == "2025-01-01" and document["revised_on"] is None
    assert b"EXCLUDED THIRD PARTY" not in data and b"other.test" not in data
    assert (
        raw.topics_seen == 2
        and derivative.excluded_language == 1
        and len(derivative.documents) == 1
    )
    row = pipeline.inventory()["datasets"][0]
    assert (
        row["document_count"] == 1
        and row["raw_bytes"] == raw.size
        and row["processed_bytes"] == len(data)
    )
    assert row["current_candidate_version"] == raw.version and row["approved_version"] is None
    assert (pipeline.root / "registry" / "inventory.json").is_file()


def test_exact_duplicates_and_restricted_topics_are_recorded_separately(workspace):
    pipeline, source, publisher = workspace
    publisher.archives[FIRST] = fixture_archive(
        FIRST,
        [
            topic(1),
            topic(2),
            topic(3, extra="<copyright>Restricted</copyright>"),
            topic(4),
            topic(4),
        ],
    )
    raw, derivative = prepare(pipeline, source)
    assert (
        len(derivative.documents) == 1
        and derivative.duplicates == 1
        and derivative.quarantined == 3
    )
    rejections = json.loads(pipeline.path(source, "quarantine", f"{raw.version}.json").read_bytes())
    assert len(rejections) == 4 and all(
        "reason" in row and "message" not in row for row in rejections
    )
    assert any("rights notice" in row["reason"] for row in rejections)


def test_incremental_updates_reuse_unchanged_content_and_detect_withdrawals(workspace):
    pipeline, source, publisher = workspace
    publisher.archives[FIRST] = fixture_archive(
        FIRST,
        [
            topic(1, "Stable"),
            topic(2, "Updated"),
            topic(3, "Withdrawn"),
            topic(5, "Restricted later"),
        ],
    )
    before, first = prepare(pipeline, source)
    publisher.archives[SECOND] = fixture_archive(
        SECOND,
        [
            topic(1, "Stable"),
            topic(2, "Updated", "Another tile."),
            topic(4, "Added"),
            topic(5, "Restricted later", extra="<rights>Verify</rights>"),
        ],
    )
    assert not asyncio.run(pipeline.updates(source))["downloaded"]
    current, second = prepare(pipeline, source)
    assert second.baseline == before.version and second.reused == 1
    assert second.added == (f"{source.id}:4",) and second.modified == (f"{source.id}:2",)
    assert second.withdrawn == (f"{source.id}:3",) and second.withheld == (f"{source.id}:5",)
    assert pipeline.validate(source, before.version)["processed"] == "valid"
    assert pipeline.process(source, before.version) == (first, False)
    assert asyncio.run(pipeline.updates(source))["downloaded"]
    count = sum(url.endswith(".zip") for url in publisher.requests)
    assert fetch(pipeline, source) == (current, False)
    assert fetch(pipeline, source, SECOND) == (current, False)
    assert sum(url.endswith(".zip") for url in publisher.requests) == count == 2
    assert pipeline.process(source, current.version) == (second, False)


def test_interruption_cannot_publish_partial_or_replace_existing_version(workspace, monkeypatch):
    pipeline, source, publisher = workspace
    first, _ = prepare(pipeline, source)
    publisher.archives[SECOND] = fixture_archive(SECOND, [topic(1, text="Updated.")])
    second, _ = fetch(pipeline, source)
    original = storage._write

    def fail_manifest(path, content):
        if path.name == f"{second.version}.json" and path.parent.name == "manifests":
            raise OSError("synthetic interruption")
        return original(path, content)

    monkeypatch.setattr(storage, "_write", fail_manifest)
    with pytest.raises(OSError, match="interruption"):
        pipeline.process(source)
    assert pipeline.validate(source)["processed"] == "not_processed"
    assert pipeline.inventory()["datasets"][0]["current_candidate_version"] == first.version
    monkeypatch.setattr(storage, "_write", original)
    pipeline.process(source)
    assert pipeline.validate(source)["processed"] == "valid"
    assert pipeline.validate(source, first.version)["processed"] == "valid"


def test_processing_is_byte_reproducible_between_roots(workspace, tmp_path):
    pipeline, source, publisher = workspace
    entry, manifest = prepare(pipeline, source)
    other = Pipeline(
        tmp_path / "second", pipeline.registry, adapter=MedlinePlus(httpx.MockTransport(publisher))
    )
    new, reproduced = prepare(other, source)
    assert entry.version == new.version
    assert manifest.document_sha256 == reproduced.document_sha256
    assert (
        pipeline.path(source, "processed", f"{entry.version}.jsonl").read_bytes()
        == other.path(source, "processed", f"{entry.version}.jsonl").read_bytes()
    )


@pytest.mark.parametrize("artifact", ["raw", "processed", "quarantine"])
def test_validation_detects_tampering(workspace, artifact):
    pipeline, source, _ = workspace
    entry, _ = prepare(pipeline, source)
    folder = pipeline.path(source, artifact)
    next(folder.iterdir()).write_bytes(b"changed")
    with pytest.raises(KnowledgeError, match="checksum"):
        pipeline.validate(source, entry.version)


def test_redirect_and_timeout_do_not_publish_download(workspace):
    pipeline, source, publisher = workspace
    publisher.redirect = True
    with pytest.raises(KnowledgeError, match="HTTP 302"):
        fetch(pipeline, source)
    assert all("other.test" not in request for request in publisher.requests)

    def unavailable(request):
        raise httpx.ReadTimeout("private error", request=request)

    timed = Pipeline(
        pipeline.root, pipeline.registry, adapter=MedlinePlus(httpx.MockTransport(unavailable))
    )
    with pytest.raises(KnowledgeError, match="timed out"):
        fetch(timed, source)
    assert pipeline.inventory()["datasets"][0]["downloaded_versions"] == 0


def test_oversized_response_is_never_consumed():
    def respond(_):
        return httpx.Response(200, headers={"Content-Length": "99999999"})

    with pytest.raises(KnowledgeError, match="size limit"):
        asyncio.run(MedlinePlus(httpx.MockTransport(respond)).releases())


def test_corrupted_archive_is_quarantined_without_publishing(workspace):
    pipeline, source, publisher = workspace
    publisher.archives[FIRST] = b"not a ZIP archive"
    with pytest.raises(KnowledgeError, match="integrity"):
        fetch(pipeline, source)
    assert not list(pipeline.path(source, "raw").iterdir())
    reasons = list(pipeline.path(source, "quarantine").glob("rejected-*.json"))
    assert len(reasons) == 1 and "integrity" in json.loads(reasons[0].read_bytes())["reason"]


@pytest.mark.parametrize(
    "name", ["../escape.xml", "/absolute.xml", "extra.xml", "nested/mplus_topics_2026-01-02.xml"]
)
def test_zip_member_paths_are_rejected(name):
    stream = BytesIO()
    with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr(name, "<document />")
    with pytest.raises(KnowledgeError, match="outside"):
        archive_topics(stream.getvalue(), FIRST)


@pytest.mark.parametrize(
    "xml",
    [
        b'<!DOCTYPE document SYSTEM "external.dtd"><document/>',
        b'<!DOCTYPE document [<!ENTITY demo "text">]><document/>',
    ],
)
def test_untrusted_xml_declarations_are_rejected(xml):
    with pytest.raises(KnowledgeError, match="prohibited"):
        safe_xml(xml)


def test_exact_publisher_public_declaration_is_removed_without_resolving_dtd():
    declaration = b'<!DOCTYPE health-topics PUBLIC "-//NLM//DTD health-topics //EN" "https://medlineplus.gov/xml/mplus_topics.dtd">'
    valid = f'<health-topics total="1" date-generated="{FIRST:%m/%d/%Y}">{topic(1)}</health-topics>'.encode()
    for prefix in (declaration, declaration.replace(b"medlineplus.gov", b"other.test")):
        stream = BytesIO()
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
            archive.writestr(
                f"mplus_topics_{FIRST}.xml",
                b'<?xml version="1.0" encoding="UTF-8"?>\n' + prefix + valid,
            )
        if prefix == declaration:
            assert len(archive_topics(stream.getvalue(), FIRST)) == 1
        else:
            with pytest.raises(KnowledgeError, match="prohibited"):
                archive_topics(stream.getvalue(), FIRST)


@pytest.mark.parametrize(
    ("format", "data"),
    [
        (
            "xml",
            b'<document language="en"><title>Exhibit</title><section heading="Label" level="2"> A tile. </section></document>',
        ),
        (
            "json",
            b'{"language":"en","title":"Exhibit","sections":[{"level":2,"heading":"Label","text":" A tile. "}]}',
        ),
        (
            "html",
            b'<html lang="en"><head><title>Exhibit</title></head><body><h2>Label</h2><script>EXCLUDED</script><p>A tile.</p></body></html>',
        ),
    ],
)
def test_normalized_text_parsers_keep_sections(format, data):
    result = parse_document(data, format)
    assert result.title == "Exhibit" and result.language == "en"
    assert [part.model_dump() for part in result.sections] == [
        {"heading": "Label", "level": 2, "text": "A tile."}
    ]


def fixture_pdf(*, text):
    writer = PdfWriter()
    writer.add_metadata({"/Title": "Exhibit"})
    page = writer.add_blank_page(200, 200)
    writer.root_object[NameObject("/Lang")] = TextStringObject("en")
    if text:
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
        )
        content = DecodedStreamObject()
        content.set_data(b"BT /F1 12 Tf 40 100 Td (A tile.) Tj ET")
        page[NameObject("/Contents")] = writer._add_object(content)
        writer.add_outline_item(title="Exhibit label", page_number=0)
    out = BytesIO()
    writer.write(out)
    return out.getvalue()


def test_pdf_parser_extracts_text_and_rejects_nontext_and_corruption():
    assert parse_document(fixture_pdf(text=True), "pdf").sections[0].model_dump() == {
        "heading": "Exhibit label",
        "level": 1,
        "text": "A tile.",
    }
    with pytest.raises(KnowledgeError, match="OCR"):
        parse_document(fixture_pdf(text=False), "pdf")
    with pytest.raises(KnowledgeError, match="malformed"):
        parse_document(b"broken PDF", "pdf", language="en")


def test_language_and_unknown_markup_fail_closed():
    with pytest.raises(KnowledgeError, match="English"):
        parse_document(
            b'<html lang="fr"><head><title>Exhibit</title></head><body>Tile.</body></html>', "html"
        )
    with pytest.raises(KnowledgeError, match="shape"):
        parse_document(b"<unrecognized/>", "xml", language="en")


def test_offline_cli_fixture_never_populates_the_main_corpus(tmp_path, capsys):
    assert main(["--data-root", str(tmp_path), "fixture"]) == 0
    output = json.loads(capsys.readouterr().out)
    assert (
        output["fixture"]
        and output["created_processed_snapshot"]
        and output["processed"] == "valid"
    )
    assert output["documents"] == 1 and output["quarantined"] == 1
    assert (tmp_path / "evaluation" / "ingestion_fixture" / "registry" / "inventory.json").is_file()
    assert not (tmp_path / "datasets").exists()
    assert main(["--data-root", str(tmp_path), "stats", APPROVED_ID]) == 0
    assert (
        json.loads(capsys.readouterr().out)["datasets"][0]["acquisition_status"] == "not_acquired"
    )
