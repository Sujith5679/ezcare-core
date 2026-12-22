"""Isolated synthetic adapter/A4 tests; no publisher requests or clinical approval."""

import json

import pytest

from ezcare_core.knowledge.benchmark_corpus import allowed_sections
from ezcare_core.knowledge.controlled import government as g
from ezcare_core.knowledge.controlled.contracts import Gap
from ezcare_core.knowledge.controlled.patient_batch import load_batch
from ezcare_core.knowledge.corpus import Candidate, Corpus, record
from ezcare_core.knowledge.documents import canonical, digest
from ezcare_core.knowledge.quality_rules import assess
from ezcare_core.knowledge.registry import PROJECT_ROOT, KnowledgeError

URL = "https://www.sahealth.sa.gov.au/conditions/synthetic-example"
POLICY = {
    "verified_first_party_cc_by_4_0": True,
    "sha256": "fixture-policy-hash",
    "url": "https://www.sahealth.sa.gov.au/copyright",
}


def html(*, rights="CC BY 4.0", holder="Government of South Australia", body=""):
    return (
        f'<html><head><meta name="dcterms.rights" content="{rights}">'
        f'<meta name="dcterms.rightsHolder" content="{holder}">'
        '<meta name="dcterms.created" content="2026-01-01">'
        '<meta name="dcterms.modified" content="2026-02-01">'
        '<meta name="dcterms.language" content="en-AU"></head>'
        '<nav>DO NOT RETAIN NAVIGATION</nav><section class="main-content">'
        "<h1>Synthetic education example</h1><button>On this page</button>"
        "<p>This is a synthetic parser fixture with no clinical authority.</p>"
        "<h2>Warning signs</h2><p>Do not erase this synthetic warning: call 000 in Australia.</p>"
        "<h3>Precautions</h3><p>Do not change the fictional value 12 mg or 3.5 mmol/L.</p>"
        f"{body}</section><footer>DO NOT RETAIN FOOTER</footer></html>"
    ).encode()


@pytest.mark.parametrize(
    "rights",
    ["Copyright (CC) BY-NC-ND unless marked otherwise", "All rights reserved", "CC BY-ND 4.0"],
)
def test_item_specific_license_overrides_site_permission(rights):
    _, evidence = g.describe(html(rights=rights), "sa_health", URL, POLICY)
    assert evidence["rights"] == "item_license_conflict"
    with pytest.raises(KnowledgeError):
        g.normalize(html(rights=rights), "sa_health", URL, POLICY)


@pytest.mark.parametrize("holder", ["Third Party Foundation", "Another Publisher"])
def test_third_party_holder_excluded(holder):
    with pytest.raises(KnowledgeError):
        g.normalize(html(holder=holder), "sa_health", URL, POLICY)


@pytest.mark.parametrize(
    "body",
    ["<p>Used with permission of an external publisher.</p>", "<p>Copyright by Third Party.</p>"],
)
def test_third_party_body_requires_review(body):
    with pytest.raises(KnowledgeError):
        g.normalize(html(body=body), "sa_health", URL, POLICY)


def test_missing_site_license_fails_closed():
    with pytest.raises(KnowledgeError):
        g.normalize(html(), "sa_health", URL, {})


def test_unknown_item_terms_are_not_inferred_to_be_open():
    with pytest.raises(KnowledgeError):
        g.normalize(html(rights="Contact the publisher for a licence"), "sa_health", URL, POLICY)


@pytest.mark.parametrize(
    "url",
    [
        "http://www.sahealth.sa.gov.au/a",
        "https://evil.example/a",
        "https://www.sahealth.sa.gov.au/a#b",
        "https://www.sahealth.sa.gov.au/a?b=c",
    ],
)
def test_exact_official_publication_identity(url):
    with pytest.raises(KnowledgeError):
        g.normalize(html(), "sa_health", url, POLICY)


def test_foreign_warnings_negations_numbers_and_units_are_preserved():
    parsed, evidence = g.normalize(html(), "sa_health", URL, POLICY)
    text = "\n".join(s.text for s in parsed.sections)
    assert "Do not erase" in text and "000 in Australia" in text
    assert "12 mg" in text and "3.5 mmol/L" in text
    assert "NAVIGATION" not in text and "FOOTER" not in text and "On this page" not in text
    assert evidence["jurisdiction"] == "AU"
    assert "not_authorized_for_India" in evidence["jurisdiction_restriction"]
    assert parsed.published_on.isoformat() == "2026-01-01"
    assert parsed.revised_on.isoformat() == "2026-02-01"
    assert parsed.sections[-1].level == 3


def test_aspect_matches_keep_exact_offsets_but_are_not_reviewed():
    raw = html()
    parsed, evidence = g.normalize(raw, "sa_health", URL, POLICY)
    rows = g.aspect_candidates(parsed, evidence)
    assert {r["aspect"] for r in rows} >= {"warning_signs", "precautions"}
    for row in rows:
        assert row["independently_reviewed"] is False
        assert row["source_offset_scope"] == "exact_source_html_section"
        excerpt = raw.decode()[row["source_start"] : row["source_end"]]
        assert parsed.sections[row["section_id"] - 1].heading in excerpt


def test_catalogue_discovery_excludes_external_and_fragment_links():
    raw = b'<a href="/conditions/example">Example</a><a href="https://evil.example/conditions/x">Third party</a><a href="/conditions/x#part">Fragment</a>'
    assert g.discover(raw, "sa_health", URL) == [
        "https://www.sahealth.sa.gov.au/conditions/example"
    ]


def test_nz_uses_own_article_boundary_and_jurisdiction():
    raw = (
        html()
        .replace(b'<section class="main-content">', b"<main>")
        .replace(b"</section>", b"</main>")
        .replace(b"Government of South Australia", b"Health New Zealand")
        .replace(b"en-AU", b"en-NZ")
    )
    _, evidence = g.normalize(
        raw, "health_new_zealand", "https://www.healthnz.govt.nz/health-topics/example", POLICY
    )
    assert evidence["jurisdiction"] == "NZ"


@pytest.mark.parametrize(
    "body, expected",
    [("<img src='excluded.png' alt='Unreviewed diagram'>", True), ("<p>Text only.</p>", False)],
)
def test_visual_fidelity_gate_is_conservative(body, expected):
    _, evidence = g.normalize(html(body=body), "sa_health", URL, POLICY)
    assert bool(evidence["visual_sections"]) == expected


def test_a4_privacy_hold_survives_source_adapter():
    parsed, evidence = g.normalize(
        html(body="<p>Contact synthetic.person@example.test for this patient.</p>"),
        "sa_health",
        URL,
        POLICY,
    )
    candidate = Candidate(
        source="sa_health",
        directory="sa_health/patient_education",
        category="patient_education",
        key="fixture",
        url=URL,
    )
    doc = record(
        candidate,
        parsed,
        publisher="Synthetic fixture",
        jurisdiction="AU",
        license_id="cc_by_4_0",
        license_url=POLICY["url"],
        redistribution="fixture only",
        attribution="Synthetic fixture",
        audience="public",
        publication_type="patient_education",
    )
    result = assess(
        doc.model_dump(mode="json"),
        {"format": "government_first_party_html", "visual_sections": evidence["visual_sections"]},
    )
    assert not allowed_sections(result)
    assert result["eligibility"] == "privacy_review_required"


def test_canonical_artifact_deduplication(tmp_path):
    with Corpus(tmp_path, 1024**2) as corpus:
        first = corpus.artifact("sa_health/patient_education", "raw", "html", html())
        size = corpus.stored_bytes
        assert corpus.artifact("sa_health/patient_education", "raw", "html", html()) == first
        assert corpus.stored_bytes == size
        changed = corpus.artifact(
            "sa_health/patient_education", "raw", "html", html(body="<p>New version.</p>")
        )
        assert changed != first
        assert digest((tmp_path / first).read_bytes()) == digest(html())


@pytest.mark.parametrize(
    "field,value",
    [("publications", 21), ("requests", 81), ("response_bytes", 2097153), ("concurrency", 2)],
)
def test_batch_caps_cannot_be_enlarged(tmp_path, field, value):
    registry = tmp_path / "registry"
    registry.mkdir()
    manifest = json.loads(
        (PROJECT_ROOT / "data/registry/patient-government-batch.json").read_text()
    )
    manifest["limits"][field] = value
    (registry / "patient-government-batch.json").write_bytes(canonical(manifest))
    with pytest.raises(KnowledgeError):
        load_batch(tmp_path, "government")


def test_patient_topic_taxonomy_stays_finite():
    assert Gap("topic-001", "patient_education", "patient_education", jurisdiction="AU")
    with pytest.raises(KnowledgeError):
        Gap("topic-101", "patient_education", "patient_education")


def test_rights_held_intake_resumes_without_normalization_or_index_writes(tmp_path):
    from unittest.mock import Mock

    from ezcare_core.knowledge.controlled.patient_batch import stage
    from ezcare_core.knowledge.controlled.store import Store

    sentinel = tmp_path / "corpus" / "manifests" / "active-a4-sentinel.json"
    sentinel.parent.mkdir(parents=True)
    sentinel.write_bytes(b"active pilot authority unchanged")
    raw = html(rights="CC BY-NC-ND")
    page = {"source": "sa_health", "url": URL, "topic_ids": ["topic-001"]}
    fetch = Mock(manifest={"id": "synthetic-isolated"})
    with Corpus(tmp_path, 1024**2) as corpus, Store(tmp_path) as store:
        first = stage(corpus, store, fetch, page, raw, POLICY)
        second = stage(corpus, store, fetch, page, raw, POLICY)
        assert first["id"] == second["id"]
        assert first["state"] == "rights_review_required"
        assert len(store.list_candidates()) == 1
        assert corpus.db.execute("select count(*) from artifacts").fetchone()[0] == 1
        assert corpus.db.execute("select count(*) from versions").fetchone()[0] == 0
        assert not first["finding"]["a4_eligible"]
        assert first["finding"]["a4_state"] == "not_run_rights_hold"
    assert sentinel.read_bytes() == b"active pilot authority unchanged"


@pytest.mark.parametrize("private", [False, True])
def test_isolated_e_worker_runs_a4_before_canonical_acceptance(tmp_path, private, monkeypatch):
    from unittest.mock import Mock

    from ezcare_core.knowledge.controlled import patient_batch
    from ezcare_core.knowledge.controlled.patient_batch import stage
    from ezcare_core.knowledge.controlled.store import Store

    registry = tmp_path / "registry"
    registry.mkdir()
    page = {"source": "sa_health", "role": "content", "url": URL, "topic_ids": ["topic-001"]}
    (registry / "patient-government-batch.json").write_bytes(canonical({"pages": [page]}))
    raw = html(body="<p>This patient: synthetic.person@example.test.</p>" if private else "")
    with Corpus(tmp_path, 1024**2) as corpus, Store(tmp_path) as store:
        if not private:
            worker = patient_batch.run_worker
            monkeypatch.setattr(patient_batch, "run_worker", Mock(side_effect=KeyboardInterrupt))
            with pytest.raises(KeyboardInterrupt):
                stage(corpus, store, Mock(manifest={"id": "synthetic-isolated"}), page, raw, POLICY)
            assert store.list_candidates()[0]["state"] == "acquired"
            assert corpus.db.execute("select count(*) from versions").fetchone()[0] == 0
            monkeypatch.setattr(patient_batch, "run_worker", worker)
        row = stage(corpus, store, Mock(manifest={"id": "synthetic-isolated"}), page, raw, POLICY)
        assert row["state"] == (
            "privacy_review_required" if private else "eligible_for_offline_review"
        )
        assert row["finding"]["a4_eligible"] is not private
        assert corpus.db.execute("select count(*) from versions").fetchone()[0] == (
            0 if private else 1
        )
        assert not (tmp_path / "corpus/manifests/quality.sqlite3").exists()
