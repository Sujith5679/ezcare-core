"""Offline fixture verification for bounded, candidate-only acquisition."""

import asyncio
import json
from hashlib import md5
from types import SimpleNamespace

import httpx2 as httpx
import pytest

from ezcare_core.knowledge import acquisition as acq
from ezcare_core.knowledge import research
from ezcare_core.knowledge.cli import FixtureStream
from ezcare_core.knowledge.corpus import MIB, BudgetError, Corpus, quarantine
from ezcare_core.knowledge.corpus_cli import _acquire, _baseline, _run_research
from ezcare_core.knowledge.curated import check_item, curated_document, load_manifest
from ezcare_core.knowledge.documents import digest
from ezcare_core.knowledge.registry import KnowledgeError, load_registry
from ezcare_core.knowledge.research import (
    Ineligible,
    _cloud_xml,
    acquire_research,
    discovery_candidate,
    jats_document,
)

GENETICS_XML = b"""<summaries xmlns="https://medlineplus.gov/download/ghr-summaries-20250602.xsd">
<gene-summary id="500"><gene-symbol>FAKE1</gene-symbol><name>Fictional gene</name>
<ghr-page>https://medlineplus.gov/genetics/gene/fake1</ghr-page>
<text-list><text><text-role>description</text-role><html xmlns:h="http://www.w3.org/1999/xhtml">
<h:p>First fictional paragraph.</h:p><h:p>Second fictional paragraph.</h:p>
</html></text></text-list><reviewed>2025-02</reviewed><published>2025-02-12</published></gene-summary>
</summaries>"""
HTML = b"""<html lang="en"><h1>Fictional Exhibit</h1><div class="main"><h2>Details</h2>
<p>A fictional blue tile.</p><p>Handle with care.</p><script>IGNORE THIS</script></div>
<div class="side">EXCLUDE SIDEBAR</div><div class="lt-disclaimer"><p>Demo notice.</p></div>
<span id="lastupdate">Last updated February 12, 2025</span></html>"""
JATS = b"""<!DOCTYPE article
 PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Archiving and Interchange DTD with MathML3 v1.4 20241031//EN" "JATS-archivearticle1-4-mathml3.dtd">
<article article-type="systematic-review" xml:lang="en" xmlns:xlink="http://www.w3.org/1999/xlink">
<front><journal-meta><publisher><publisher-name>Fictional Publisher</publisher-name></publisher></journal-meta>
<article-meta><article-id pub-id-type="pmcid">PMC90000001</article-id><article-id pub-id-type="doi">10.12345/fake</article-id>
<title-group><article-title>Imaginary evidence review</article-title></title-group>
<contrib-group><contrib contrib-type="author"><name><given-names>A.</given-names><surname>Example</surname></name></contrib></contrib-group>
<abstract><p>Fictional abstract.</p></abstract>
<permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"><license-p>CC BY.</license-p></license></permissions>
</article-meta></front><body><sec><title>Exhibit</title><p>Imaginary review text.</p>
<table-wrap><caption><p>A sample table</p></caption><table><tr><td>one</td><td>two</td></tr></table></table-wrap>
</sec></body><back><ref-list><ref>Sample citation.</ref></ref-list></back></article>"""


def article(source="pubmed_central", **changes):
    row = {
        "source": "MED",
        "pmcid": "PMC90000001",
        "pmid": "91000001",
        "doi": "10.12345/fake",
        "title": "Imaginary evidence review",
        "pubTypeList": {"pubType": ["Systematic Review"]},
        "isOpenAccess": "Y",
        "firstPublicationDate": "2025-03-01",
    } | changes
    return discovery_candidate(source, "systematic_reviews", "cardiology", row)


def test_genetics_normalization_keeps_stable_id_dates_and_paragraphs():
    candidate, node, namespace = next(acq.genetics_records(GENETICS_XML))
    doc = acq.genetics_document(candidate, node, namespace)
    assert candidate.directory == "medlineplus/genetics/genes"
    assert doc.document_id == "medlineplus_genetics:genes-500"
    assert doc.published_on.isoformat() == "2025-02-12"
    assert doc.source_metadata["publisher_reviewed"] == "2025-02"
    assert doc.sections[0].text.splitlines() == [
        "First fictional paragraph.",
        "Second fictional paragraph.",
    ]
    assert doc.clinical_review == "pending"


@pytest.mark.parametrize(
    "xml",
    [
        b'<!DOCTYPE summaries [<!ENTITY value "unsafe">]><summaries>&value;</summaries>',
        GENETICS_XML.replace(b"medlineplus.gov", b"elsewhere.invalid"),
        GENETICS_XML.replace(b' id="500"', b' id="../500"'),
        GENETICS_XML.replace(b"gene-summary", b"unknown-summary"),
    ],
)
def test_bulk_rejects_untrusted_structure_and_identity(xml):
    with pytest.raises(KnowledgeError):
        list(acq.genetics_records(xml))


@pytest.mark.parametrize(
    "source, data, expected",
    [
        (
            acq.GENETICS,
            b"<genetics_home_reference_topic_list><topic><url>https://medlineplus.gov/genetics/understanding/basics/example</url></topic></genetics_home_reference_topic_list>",
            "educational_content",
        ),
        (
            acq.TESTS,
            b'<a href="/lab-tests/example/">Sample</a><a href="https://other.invalid/lab-tests/evil/">x</a><a href="/lab-tests/">index</a>',
            "medical_tests",
        ),
    ],
)
def test_official_indexes_only_emit_eligible_article_links(source, data, expected):
    (candidate,) = acq.nlm_links(source, data)
    assert candidate.category == expected and candidate.url.endswith("/example/")
    doc = acq.nlm_html(candidate, HTML)
    rendered = " ".join(section.text for section in doc.sections)
    assert "Handle with care." in rendered and "Demo notice." in rendered
    assert "IGNORE THIS" not in rendered and "EXCLUDE SIDEBAR" not in rendered
    assert doc.revised_on.isoformat() == "2025-02-12"


@pytest.mark.parametrize(
    "patch",
    [
        {"license_id": "cc_by_nc_nd"},
        {"download_url": "https://www.who.int@elsewhere.invalid/file.pdf"},
        {"rights_url": "http://www.who.int/rights"},
        {"category": "../../other"},
        {"pdf_first_page": 5, "pdf_last_page": 2},
    ],
)
def test_curated_requires_item_rights_review_and_official_origin(patch):
    who = next(item for item in load_manifest() if item.source == "who")
    with pytest.raises(KnowledgeError):
        check_item(who.model_copy(update=patch))


def test_curated_html_preserves_scope_and_changed_hash_fails_closed():
    template = next(item for item in load_manifest() if item.source == "who")
    item = template.model_copy(
        update={"format": "html", "html_scope": "main", "sha256": digest(HTML)}
    )
    assert "Handle with care." in curated_document(item, HTML).sections[0].text
    with pytest.raises(KnowledgeError, match="artifact_changed"):
        curated_document(item, HTML + b" ")


def test_research_normalization_preserves_evidence_structure_and_rights():
    result = jats_document(article(), JATS, {"cloud_license": "CC BY"})
    assert result.license_id == "cc_by_4_0" and result.publication_type == "systematic_reviews"
    assert result.publisher == "Fictional Publisher" and result.authors == ("A. Example",)
    assert result.identifiers == {
        "pmcid": "PMC90000001",
        "pmid": "91000001",
        "doi": "10.12345/fake",
    }
    assert "one | two" in result.sections[1].text and result.sections[-1].heading == "References"
    assert "table_layout_requires_review" in result.flags


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        (b"licenses/by/4.0", b"licenses/by-nc/4.0", Ineligible),
        (b' article-type="systematic-review"', b' article-type="retraction"', Ineligible),
        (
            b"</article-meta>",
            b'<related-article related-article-type="expression-of-concern"/></article-meta>',
            Ineligible,
        ),
        (b"PMC90000001", b"PMC90000002", KnowledgeError),
        (b'EN" "JATS', b"EN\" [<!ENTITY x 'nested'>] \"JATS", KnowledgeError),
    ],
)
def test_jats_rejects_bad_licenses_unsafe_metadata_and_malicious_xml(old, new, error):
    with pytest.raises(error):
        jats_document(article(), JATS.replace(old, new), {})


def test_correction_and_preprint_discovery_metadata_is_kept_separate():
    corrected = article(commentCorrectionList={"commentCorrection": [{"type": "Erratum in"}]})
    assert jats_document(corrected, JATS, {}).correction_status == "notice_present"
    assert article(pubTypeList={"pubType": ["Preprint", "Review"]}).metadata["discovery_rejection"]
    assert article(source="europe_pmc", isOpenAccess="N") is None


def test_journal_dedup_version_history_and_integrity(tmp_path):
    with Corpus(tmp_path, 128 * MIB) as corpus:
        candidate = article()
        second = article("europe_pmc")
        corpus.discover([candidate, second])
        raw = corpus.artifact(candidate.directory, "raw", "xml", JATS)
        corpus.accept(
            corpus.item(candidate), jats_document(candidate, JATS, {}), raw, candidate.directory
        )
        assert corpus.owners(second.identifiers, second.url) == {corpus.item(candidate)["id"]}
        corpus.accept(corpus.item(second), jats_document(second, JATS, {}), raw, second.directory)
        assert corpus.item(second)["status"] == "duplicate"
        edited = JATS.replace(b"Imaginary review text", b"Corrected review text")
        new_raw = corpus.artifact(candidate.directory, "raw", "xml", edited)
        corpus.accept(
            corpus.item(candidate),
            jats_document(candidate, edited, {}),
            new_raw,
            candidate.directory,
        )
        report = corpus.report()
        assert report["version_count"] == 2 and report["licensing"][0]["documents"] == 1
        assert report["coverage"][0]["domain"] == "cardiology"
        assert corpus.validate()["artifacts_validated"] == 4
        (tmp_path / new_raw).write_bytes(b"modified")
        with pytest.raises(KnowledgeError, match="integrity"):
            corpus.validate()


def test_interrupted_object_staging_resumes_without_refetch_or_pending_duplicates(tmp_path):
    candidate = article()
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([candidate])
        raw = corpus.artifact(candidate.directory, "raw", "xml", JATS)
        corpus.save_cursor(candidate.key, raw)
    with Corpus(tmp_path, 128 * MIB) as corpus:
        item = corpus.item(candidate)
        assert item["status"] == "pending" and corpus.cursor(candidate.key) == raw
        assert corpus.artifact(candidate.directory, "raw", "xml", JATS) == raw
        corpus.accept(item, jats_document(candidate, JATS, {}), raw, candidate.directory)
        corpus.discover([candidate])
        assert not corpus.entries(candidate.source, None, None, 1, ("pending",))
        assert corpus.validate()["artifacts_validated"] == 2


def test_quarantine_records_reason_and_hash_only(tmp_path):
    candidate = article()
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([candidate])
        quarantine(corpus, corpus.item(candidate), candidate, b"RESTRICTED BODY", "invalid")
        marker = next(tmp_path.glob("datasets/**/quarantine/**/*.json"))
        assert json.loads(marker.read_bytes())["source_sha256"] == digest(b"RESTRICTED BODY")
        assert b"RESTRICTED BODY" not in marker.read_bytes()


def test_storage_budget_rejects_before_artifact_is_written(tmp_path):
    with Corpus(tmp_path, 1) as corpus:
        with pytest.raises(BudgetError, match="storage limit"):
            corpus.artifact("example", "raw", "xml", b"sample")
        assert not list(tmp_path.glob("datasets/**/*"))


def _response(data, status=200, headers=None):
    return httpx.Response(status, headers=headers, stream=FixtureStream(data))


def test_fetcher_rate_limit_retry_bounded_and_no_redirects(monkeypatch):
    requests = []
    pauses = []

    async def sleep(seconds):
        pauses.append(seconds)

    monkeypatch.setattr(acq.asyncio, "sleep", sleep)

    def respond(request):
        requests.append(request)
        if len(requests) == 1:
            return _response(b"", 429, {"Retry-After": "2"})
        if len(requests) == 3:
            return _response(b"", 302, {"Location": "https://unknown.invalid/"})
        return _response(b"sample")

    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(respond), follow_redirects=False
        ) as client:
            fetch = acq.Fetcher(client, max_bytes=100, max_requests=3, concurrency=2)
            assert await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/") == b"sample"
            with pytest.raises(acq.FetchError, match="302"):
                await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/")
            with pytest.raises(BudgetError):
                await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/")
            with pytest.raises(acq.FetchError, match="unapproved"):
                await fetch.get("http://medlineplus.gov/lab-tests/", acq.NLM_HOST, "/lab-tests/")

    asyncio.run(exercise())
    assert len(requests) == 3 and max(pauses) > 1.5


def test_fetcher_preserves_long_retry_after_without_blocking_batch():
    requests = []

    def respond(request):
        requests.append(request)
        return _response(b"", 429, {"Retry-After": "3600"})

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            fetch = acq.Fetcher(client, max_bytes=100, max_requests=5, concurrency=2)
            with pytest.raises(acq.FetchError, match="429"):
                await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/")
            with pytest.raises(acq.FetchError, match="batch_window"):
                await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/")

    asyncio.run(exercise())
    assert len(requests) == 1


@pytest.mark.parametrize(
    ("budget", "max_body", "error"),
    [
        (4, 20, BudgetError),
        (30, 4, acq.FetchError),
    ],
)
def test_fetcher_caps_transfer_and_object_sizes(budget, max_body, error):
    async def exercise():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: _response(b"12345"))
        ) as client:
            fetch = acq.Fetcher(client, max_bytes=budget, max_requests=1, concurrency=1)
            with pytest.raises(error):
                await fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/", max_body=max_body)

    asyncio.run(exercise())


@pytest.mark.parametrize(
    ("license", "retracted", "should_fetch_xml"),
    [
        ("CC BY", False, True),
        ("CC BY-NC", False, False),
        ("CC BY", True, False),
    ],
)
def test_pmc_cloud_checks_current_metadata_and_licenses_before_xml(
    license, retracted, should_fetch_xml
):
    urls = []
    pmcid = "PMC90000001"
    name = f"{pmcid}.2"

    def respond(request):
        path = request.url.path
        urls.append(path)
        if path == "/":
            return _response(
                f"<ListBucketResult><IsTruncated>false</IsTruncated><CommonPrefixes><Prefix>{pmcid}.1/</Prefix></CommonPrefixes><CommonPrefixes><Prefix>{name}/</Prefix></CommonPrefixes></ListBucketResult>".encode()
            )
        if path == f"/metadata/{name}.json":
            metadata = {
                "pmcid": pmcid,
                "version": 2,
                "is_pmc_openaccess": True,
                "is_manuscript": False,
                "is_historical_ocr": False,
                "is_retracted": retracted,
                "license_code": license,
                "xml_url": f"s3://pmc-oa-opendata/{name}/{name}.xml?md5={md5(JATS, usedforsecurity=False).hexdigest()}",
            }
            return _response(json.dumps(metadata).encode())
        return _response(JATS)

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            fetch = acq.Fetcher(client, max_bytes=MIB, max_requests=4, concurrency=1)
            if should_fetch_xml:
                data, _, meta = await _cloud_xml(article(), fetch)
                assert data == JATS and meta["publisher_version"] == "2"
            else:
                with pytest.raises(Ineligible):
                    await _cloud_xml(article(), fetch)

    asyncio.run(exercise())
    assert urls == ["/", f"/metadata/{name}.json"] + (
        [f"/{name}/{name}.xml"] if should_fetch_xml else []
    )


def test_nlm_end_to_end_budget_resume_and_atomic_update(tmp_path, monkeypatch):
    original_client = httpx.AsyncClient
    requests = []
    current = HTML

    def respond(request):
        requests.append(request.url.path)
        if request.url.path == "/lab-tests/":
            return _response(b'<a href="/lab-tests/example/">fixture</a>')
        return _response(current)

    def client(**options):
        return original_client(**options, transport=httpx.MockTransport(respond))

    monkeypatch.setattr(httpx, "AsyncClient", client)
    options = SimpleNamespace(
        command="acquire",
        category=None,
        domain=None,
        limit=1,
        batch_size=1,
        max_transfer_mib=1,
        max_requests=1,
        concurrency=1,
        measure_memory=False,
    )
    with Corpus(tmp_path, 128 * MIB) as corpus:
        result = asyncio.run(_acquire(corpus, options, [acq.TESTS]))
        assert result["sources"][0]["pending_acquisition"] == 1
        assert "transfer or" not in (result["batch"]["stop_reason"] or "")
        options.command = "resume"
        options.max_requests = 2
        result = asyncio.run(_acquire(corpus, options, [acq.TESTS]))
        assert result["sources"][0]["unique_eligible"] == 1
        assert requests == ["/lab-tests/", "/lab-tests/example/"]
        current = HTML.replace(b"blue", b"green")
        options.command = "update-corpus"
        result = asyncio.run(_acquire(corpus, options, [acq.TESTS]))
        assert result["version_count"] == 2
        assert corpus.validate()["artifacts_validated"] == 5


def test_europe_pmc_deduplicates_before_download_and_checks_new_jats(tmp_path):
    calls = []
    alternate = JATS.replace(b"PMC90000001", b"PMC90000002").replace(b"/fake", b"/other")
    alternate = alternate.replace(
        b"Imaginary evidence review", b"Different imaginary evidence review"
    )

    def respond(request):
        calls.append(request.url.path)
        return _response(alternate)

    with Corpus(tmp_path, 128 * MIB) as corpus:
        pmc = article()
        duplicate = article("europe_pmc")
        new = article("europe_pmc", pmcid="PMC90000002", pmid="91000002", doi="10.12345/other")
        corpus.discover([pmc, duplicate, new])
        original = corpus.artifact(pmc.directory, "raw", "xml", JATS)
        corpus.accept(corpus.item(pmc), jats_document(pmc, JATS, {}), original, pmc.directory)

        async def exercise():
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                fetch = acq.Fetcher(client, max_bytes=MIB, max_requests=2, concurrency=2)
                options = SimpleNamespace(
                    command="resume", category=None, domain=None, batch_size=2
                )
                await acquire_research(corpus, fetch, options, "europe_pmc", 2)

        asyncio.run(exercise())
        assert calls == ["/europepmc/webservices/rest/PMC90000002/fullTextXML"]
        assert corpus.item(duplicate)["status"] == "duplicate"
        assert corpus.item(new)["status"] == "normalized"


def test_esearch_splits_over_limit_and_resumes_beyond_ten_thousand(tmp_path, monkeypatch):
    sizes = []
    ranges = []

    async def ncbi(_fetch, endpoint, **parameters):
        if endpoint == "esearch":
            term = parameters["term"]
            bounds = research.re.search(r"(\d{4}/\d{2}/\d{2}):(\d{4}/\d{2}/\d{2})\[pdat\]", term)
            assert bounds and '"cc by license"[filter]' in term and '"cc0 license"[filter]' in term
            lower, upper = bounds.groups()
            ranges.append((lower, upper))
            sizes.append(parameters["retmax"])
            if lower == "1990/01/01" and upper == research.date.today().strftime("%Y/%m/%d"):
                return {"esearchresult": {"count": "12000", "idlist": []}}
            start = 100_000 if lower == "1990/01/01" else 200_000
            offset = parameters["retstart"]
            ids = list(range(start + offset, start + min(6_000, offset + parameters["retmax"])))
            return {"esearchresult": {"count": "6000", "idlist": list(map(str, ids))}}
        ids = parameters["id"].split(",")
        return {
            "result": {"uids": ids}
            | {
                uid: {
                    "uid": uid,
                    "title": "Fictional systematic review",
                    "articleids": [{"idtype": "pmcid", "value": f"PMC{uid}"}],
                }
                for uid in ids
            }
        }

    monkeypatch.setattr(research, "_ncbi_json", ncbi)
    for expected in (6000, 12000):
        with Corpus(tmp_path, 128 * MIB) as corpus:
            report = asyncio.run(
                research.discover_research(
                    corpus,
                    None,
                    research.PMC,
                    24,
                    "systematic_reviews",
                    "indian_healthcare",
                    page_size=250,
                )
            )
            assert report["new_candidates"] == 6000
            assert corpus.report()["sources"][0]["discovered"] == expected
    assert max(sizes) == 250 and len(set(ranges)) == 3


def test_coverage_queue_prioritizes_sparse_domains_and_keeps_secondary_tags(tmp_path):
    cardiology = article()
    alternate = article(pmcid="PMC90000002", pmid="91000002", doi="10.12345/other")
    sparse = alternate.model_copy(update={"domain": "indian_healthcare"})
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([cardiology])
        raw = corpus.artifact(cardiology.directory, "raw", "xml", JATS)
        corpus.accept(
            corpus.item(cardiology), jats_document(cardiology, JATS, {}), raw, cardiology.directory
        )
        corpus.discover([cardiology.model_copy(update={"domain": "public_health"})])
        new_cardiology = article(pmcid="PMC90000003", pmid="91000003", doi="10.12345/third")
        corpus.discover([new_cardiology, sparse])
        (chosen,) = corpus.entries(research.PMC, None, None, 1, ("pending",), balanced=True)
        assert chosen["domain"] == "indian_healthcare"
        assert corpus.item(cardiology)["domain"] == "cardiology"
        assert corpus.report()["secondary_research_topics"] == [
            {"domain": "public_health", "documents": 1}
        ]


def test_research_budget_preserves_committed_batch_and_restarts(tmp_path, monkeypatch):
    first = article()
    second = article(pmcid="PMC90000002", pmid="91000002", doi="10.12345/other")
    alternate = JATS.replace(b"PMC90000001", b"PMC90000002").replace(b"/fake", b"/other")
    alternate = alternate.replace(
        b"Imaginary evidence review", b"Different imaginary evidence review"
    )
    calls = []

    async def cloud(candidate, _fetch):
        calls.append(candidate.key)
        if candidate == second and calls.count(second.key) == 1:
            raise BudgetError("Synthetic transfer limit")
        return (JATS if candidate == first else alternate), None, {"cloud_license": "CC BY"}

    options = SimpleNamespace(
        command="resume", category=None, domain=None, batch_size=2, queue_only=True
    )
    monkeypatch.setattr(research, "_cloud_xml", cloud)
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([first, second])
        with pytest.raises(BudgetError, match="Synthetic"):
            asyncio.run(acquire_research(corpus, None, options, research.PMC, 2))
        assert corpus.item(first)["status"] == "normalized"
        assert corpus.item(second)["status"] == "pending"
        assert corpus.validate()["artifacts_validated"] == 2
    with Corpus(tmp_path, 128 * MIB) as corpus:
        asyncio.run(acquire_research(corpus, None, options, research.PMC, 2))
        assert corpus.item(second)["status"] == "normalized"
        assert corpus.validate(incremental=True)["artifacts_validated"] == 2
        assert corpus.validate(incremental=True)["artifacts_validated"] == 0
    assert calls == [first.key, second.key, second.key]


def test_recheck_legacy_quarantine_preserves_original_decision(tmp_path, monkeypatch):
    candidate = article()

    async def cloud(_candidate, _fetch):
        raise Ineligible("incompatible_or_unresolved_cloud_license")

    monkeypatch.setattr(research, "_cloud_xml", cloud)
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([candidate])
        corpus.transition(
            corpus.item(candidate), "quarantined", "invalid_research_source_or_content"
        )
        options = SimpleNamespace(
            command="retry", category=None, domain=None, batch_size=1, legacy_quarantine_only=True
        )
        assert asyncio.run(acquire_research(corpus, None, options, research.PMC, 2)) == 1
        assert corpus.item(candidate)["status"] == "rejected"
        assert [row[0] for row in corpus.db.execute("SELECT reason FROM events ORDER BY id")] == [
            "invalid_research_source_or_content",
            "incompatible_or_unresolved_cloud_license",
        ]


@pytest.mark.parametrize(
    "fragment",
    [
        b'<named-content content-type="patient-id">synthetic</named-content>',
        b"<p>Medical record number: synthetic</p>",
    ],
)
def test_identifiable_patient_markers_withhold_unstored_source(fragment):
    private = JATS.replace(b"</body>", fragment + b"</body>")
    with pytest.raises(Ineligible, match="suspected_identifiable_patient_information"):
        jats_document(article(), private, {})


def test_jats_distinguishes_online_publication_and_advance_issue():
    date_tags = (
        b'<pub-date pub-type="epub"><year>2026</year><month>12</month><day>4</day></pub-date>'
        b'<pub-date pub-type="ppub"><year>2027</year><month>1</month></pub-date>'
    )
    document = jats_document(
        article(firstPublicationDate="2027-01-01"),
        JATS.replace(b"</article-meta>", date_tags + b"</article-meta>"),
        {},
    )
    assert document.published_on.isoformat() == "2026-12-04"
    assert document.source_metadata["issue_publication_date"] == "2027-01"


def test_continuation_reports_cancellation_and_resumes_queue(tmp_path, monkeypatch):
    first = article()
    second = article(pmcid="PMC90000002", pmid="91000002", doi="10.12345/other")
    alternate = JATS.replace(b"PMC90000001", b"PMC90000002").replace(b"/fake", b"/other")
    alternate = alternate.replace(
        b"Imaginary evidence review", b"Different imaginary evidence review"
    )
    options = SimpleNamespace(
        target=2,
        sources=[research.PMC],
        category=None,
        domain=None,
        batch_size=1,
        limit=1,
        max_transfer_mib=1,
        max_requests=5,
        concurrency=1,
        session_minutes=1,
    )
    registry = load_registry()
    baseline = _baseline(tmp_path, registry)
    calls = []
    block = True

    async def exercise(corpus):
        started = asyncio.Event()

        async def cloud(candidate, _fetch):
            calls.append(candidate.key)
            if candidate == second and block:
                started.set()
                await asyncio.Future()
            return (JATS if candidate == first else alternate), None, {"cloud_license": "CC BY"}

        monkeypatch.setattr(research, "_cloud_xml", cloud)
        task = asyncio.create_task(_run_research(corpus, options, registry, baseline))
        await asyncio.wait_for(started.wait(), timeout=3)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([first, second])
        asyncio.run(exercise(corpus))
        report_file = tmp_path / "reports" / "acquisition" / "research-run.json"
        report = json.loads(report_file.read_bytes())
        assert report["state"] == "cancelled" and report["current_count"] == 1
        assert corpus.item(second)["status"] == "pending"
    block = False
    with Corpus(tmp_path, 128 * MIB) as corpus:
        final = asyncio.run(_run_research(corpus, options, registry, baseline))
        assert final["state"] == "target_reached" and final["current_count"] == 2
    assert calls == [first.key, second.key, second.key]


def test_coverage_groups_publication_years_independently(tmp_path):
    first = article(firstPublicationDate="2026-12-04")
    second = article(
        pmcid="PMC90000002",
        pmid="91000002",
        doi="10.12345/other",
        firstPublicationDate="2027-01-01",
    )
    different = JATS.replace(b"PMC90000001", b"PMC90000002").replace(b"/fake", b"/other")
    different = different.replace(
        b"Imaginary evidence review", b"Different imaginary evidence review"
    )
    with Corpus(tmp_path, 128 * MIB) as corpus:
        corpus.discover([first, second])
        for candidate, xml in ((first, JATS), (second, different)):
            raw = corpus.artifact(candidate.directory, "raw", "xml", xml)
            corpus.accept(
                corpus.item(candidate), jats_document(candidate, xml, {}), raw, candidate.directory
            )
        rows = corpus.report()["coverage"]
        assert {(row["publication_year"], row["documents"]) for row in rows} == {
            ("2026", 1),
            ("2027", 1),
        }


def test_fetcher_bounds_concurrent_reads_and_stops_at_deadline(monkeypatch):
    active = peak = 0

    async def no_wait(*_):
        return None

    monkeypatch.setattr(acq.Fetcher, "_pace", no_wait)

    class TimedStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            try:
                await asyncio.sleep(0.001)
                yield b"synthetic"
            finally:
                active -= 1

    async def exercise():
        transport = httpx.MockTransport(lambda _: httpx.Response(200, stream=TimedStream()))
        async with httpx.AsyncClient(transport=transport) as client:
            fetch = acq.Fetcher(client, max_bytes=256, max_requests=12, concurrency=3)
            results = await asyncio.gather(
                *[fetch.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/") for _ in range(12)]
            )
            assert results == [b"synthetic"] * 12
            assert peak == 3 and active == 0
            stopped = acq.Fetcher(client, max_bytes=256, max_requests=1, concurrency=1, deadline=0)
            with pytest.raises(BudgetError, match="time limit"):
                await stopped.get(acq.TESTS_INDEX, acq.NLM_HOST, "/lab-tests/")
            assert stopped.requests == 0

    asyncio.run(exercise())
