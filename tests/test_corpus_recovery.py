"""Synthetic recovery eligibility, exact source-span and India-signal boundaries."""

import json
from collections import defaultdict
from contextlib import contextmanager

import pytest

from ezcare_core.knowledge.benchmark_corpus import Passage
from ezcare_core.knowledge.controlled import recovery as r
from ezcare_core.knowledge.documents import Section, canonical, content_hash, digest
from ezcare_core.knowledge.registry import KnowledgeError


def part(text, section=1):
    return Passage(
        "synthetic:reference",
        "version1",
        section,
        text,
        "body",
        "",
        "",
        "guidelines",
        "offline_synthetic_evaluation",
    )


def test_focus_views_do_not_invent_ids_or_redefine_existing_catalogue():
    focus, catalogue = r.configuration()
    ids = {row["id"] for row in catalogue}
    assert len(catalogue) == 100 and len(focus["focuses"]) == 20
    assert all(set(f["catalogue_links"]) <= ids for f in focus["focuses"])
    related = {
        f["id"]
        for f in focus["focuses"]
        if f["link_relation"] == "related_catalogue_scope_not_equivalent"
    }
    assert {"vomiting", "dehydration", "skin-infections"} <= related


def test_windows_preserve_entire_paragraphs_and_neighbour_qualifications():
    text = "Only an adult synthetic population is represented.\nFever is a fictional marker.\nDo not change 2.5 mg or 3.5 mmol/L; applicability remains uncertain.\n"
    lo, hi = next(r.windows(text, r.term_pattern(["fever"])))
    assert text[lo:hi] == text
    assert not list(r.windows(text, r.term_pattern(["fever"]), limit=10))


def test_word_boundaries_do_not_match_cold_chain_or_indiana():
    assert not r.term_pattern(["common cold"]).search("cold chain")
    assert not r.INDIA.search("Indiana")


@pytest.mark.parametrize(
    "kind,expected",
    [
        ("guidelines", "professional_reference"),
        ("nursing_textbook", "professional_reference"),
        ("systematic_reviews", "biomedical_research"),
        ("review_articles", "biomedical_research"),
        ("patient_education", "patient_education"),
    ],
)
def test_research_is_not_reclassified_as_patient_education(kind, expected):
    assert r.composition(kind) == expected


def test_affiliation_is_distinct_from_study_location_or_applicability():
    raw = b"<article><front><aff>Department of Synthetic Studies, India</aff></front><body>Not part of affiliation.</body></article>"
    flags, refs = r.india_signals(
        [part("Synthetic general medical reference.")],
        "international",
        "review_articles",
        r.affiliation(raw),
    )
    assert flags["author_affiliation"]
    assert not flags["study_population"] and not flags["study_location"]
    assert not flags["verified_applicability_to_indian_patients"] and not refs


def test_india_mention_alone_cannot_establish_guideline_jurisdiction():
    flags, _ = r.india_signals(
        [part("India is mentioned in a fictional comparison.")], "international", "guidelines"
    )
    assert not any(flags.values())


def test_population_location_and_guideline_candidates_retain_source_offsets():
    text = "Indian patients were mentioned. A fictional study was conducted in India. Indian guideline recommendations require review."
    flags, refs = r.india_signals([part(text)], "international", "guidelines")
    assert (
        flags["study_population"]
        and flags["study_location"]
        and flags["guideline_jurisdiction_candidate"]
    )
    assert not flags["verified_applicability_to_indian_patients"]
    assert all(digest(text[x["start"] : x["end"]].encode()) == x["sha256"] for x in refs)


def test_candidate_keeps_parent_context_negation_and_units():
    text = "Fever is a fictional marker. Do not alter 2.5 mg."
    p = part(text, 2)
    result = {
        "evidence": {
            "license": "cc_by_4_0",
            "license_url": "fixture",
            "jurisdiction": "international",
        },
        "source_url": "https://fixture.invalid/reference",
        "source_publisher": "Synthetic publisher",
        "original_content_sha256": "a" * 64,
        "cleaned_content_sha256": "b" * 64,
        "normalized_structure": [{"parent": None}, {"parent": 1}],
    }
    row = r.candidate(
        p,
        result,
        {},
        "q" * 64,
        0,
        len(text),
        ["definition", "precautions"],
        "fever",
        {},
        ([], digest(text.encode())),
    )
    assert row["text"] == text and row["required_source_context"]["ancestor_sections"] == [1]
    assert row["clinical_review"] == "pending" and not row["independently_reviewed_aspects"]


def test_duplicate_evidence_merges_mappings_and_preserves_provenance():
    pools = defaultdict(lambda: defaultdict(list))
    for doc in ("fixture:one", "fixture:two"):
        row = {
            "id": doc,
            "document": doc,
            "version": "v",
            "section": 1,
            "start": 0,
            "end": 9,
            "source": {},
            "quality_sha256": "q",
            "sha256": "same-excerpt",
            "section_sha256": "same-qualified-section",
            "license": "cc_by_4_0",
            "focus": "fever",
            "aspects": ["definition"],
            "rank": [0, doc],
        }
        pools["fever"]["definition"].append(row)
    selected = r.choose(pools, {"documents_per_focus": 10, "candidates_per_aspect": 6})
    assert len(selected) == 1
    assert len(selected[0]["alternate_provenance"]) == 1
    assert selected[0]["mappings"] == [
        {
            "focus": "fever",
            "aspect": "definition",
            "status": "automated_candidate",
            "independently_reviewed": False,
        }
    ]


@pytest.mark.parametrize(
    "state",
    [
        "license_restricted",
        "privacy_review_required",
        "requires_visual_fidelity_review",
        "requires_source_currency_review",
        "withdrawn_or_superseded",
    ],
)
def test_recovery_never_opens_held_source_records(tmp_path, monkeypatch, state):
    @contextmanager
    def snapshot(_):
        yield {"artifact_checksum": "a" * 64}, None, {}

    monkeypatch.setattr(r, "audited_snapshot", snapshot)
    monkeypatch.setattr(
        r.quality, "_findings", lambda _: [{"eligibility": state, "document_id": "synthetic:held"}]
    )
    monkeypatch.setattr(
        r.quality, "_payload", lambda *_: pytest.fail("A held payload was requested.")
    )
    monkeypatch.setattr(
        r, "_passages", lambda *_: pytest.fail("A held medical body was requested.")
    )
    result = r.run(tmp_path, progress=False)
    assert result["selected_documents"] == 0 and result["primary_states"][state] == 1


def test_recovery_secondary_gate_denies_before_source_file_read(tmp_path, monkeypatch):
    ref = {"source_version": "v"}

    @contextmanager
    def snapshot(_):
        yield {"artifact_checksum": "a" * 64}, None, {"synthetic:blocked": ref}

    monkeypatch.setattr(r, "audited_snapshot", snapshot)
    monkeypatch.setattr(
        r.quality,
        "_findings",
        lambda _: [
            {
                "document_id": "synthetic:blocked",
                "pipeline": r.quality.VERSION,
                "eligibility": "restricted_sections",
            }
        ],
    )
    monkeypatch.setattr(r.quality, "_payload", lambda _: {"reference": ref})
    monkeypatch.setattr(r, "_passages", lambda *_: pytest.fail("A secondary-held body was opened."))
    result = r.run(tmp_path, progress=False)
    assert result["secondary_and_body_exclusions"] == {"secondary_gate": 1}


@pytest.mark.parametrize("fault", ["authority", "eligibility", "offset", "qualification"])
def test_verifier_rejects_stale_held_or_tampered_context(tmp_path, monkeypatch, fault):
    home = tmp_path / "corpus/recovery-e1.2"
    home.mkdir(parents=True)
    source = {"source_version": "v", "raw_path": "synthetic.xml", "raw_hash": "hash"}
    quality = {"reference": source}
    authority = {"artifact_checksum": "original"}
    text = "Fever is a synthetic marker. Do not change 2.5 mg."
    value = {
        "document": "fixture:one",
        "source": source,
        "quality_sha256": digest(canonical(quality)),
        "clinical_review": "pending",
        "independently_reviewed_aspects": [],
        "section": 1,
        "start": 0,
        "end": len(text),
        "text": text,
        "sha256": digest(text.encode()),
        "section_sha256": digest(text.encode()),
        "qualifications": [],
    }
    if fault == "offset":
        value["end"] += 1
    if fault == "qualification":
        value["qualifications"] = [{"start": 0, "end": 5, "sha256": "wrong"}]
    data = canonical(value) + b"\n"
    (home / "evidence.jsonl").write_bytes(data)
    (home / "results.json").write_bytes(
        canonical(
            {
                "a4_authority": authority,
                "artifacts": {"evidence.jsonl": {"sha256": digest(data), "bytes": len(data)}},
            }
        )
    )

    @contextmanager
    def snapshot(_):
        yield (
            ({"artifact_checksum": "changed"} if fault == "authority" else authority),
            None,
            {"fixture:one": source},
        )

    monkeypatch.setattr(r, "audited_snapshot", snapshot)
    monkeypatch.setattr(r.quality, "document_quality", lambda *_: quality)
    monkeypatch.setattr(r, "allowed_sections", lambda _: None if fault == "eligibility" else [1])
    if fault in {"authority", "eligibility"}:
        monkeypatch.setattr(r, "_passages", lambda *_: pytest.fail("Held source body was opened."))
    else:
        monkeypatch.setattr(r, "_passages", lambda *_: [part(text)])
        monkeypatch.setattr(r.quality, "_file", lambda *_: b"synthetic fixture")
    with pytest.raises(KnowledgeError):
        r.verify(tmp_path)


def test_complete_synthetic_recovery_and_finalization_are_reproducible(tmp_path, monkeypatch):
    text = "Fever is a synthetic marker. Symptoms in adults require caution. Do not alter 2.5 mg."
    docid = "synthetic:reference"
    raw = b"<article><front><aff>Synthetic institute, India</aff></front></article>"
    source = {
        "document_id": docid,
        "source": "synthetic",
        "source_version": "version1",
        "raw_path": "synthetic.xml",
        "raw_hash": digest(raw),
    }
    doc = {
        "document_id": docid,
        "title": "Synthetic reference \u2010",
        "sections": [Section(text=text).model_dump()],
        "content_sha256": content_hash("Synthetic reference \u2010", (Section(text=text),)),
        "jurisdiction": "international",
        "license_id": "cc_by_4_0",
    }
    finding = {
        "reference": source,
        "normalized_structure": [{"section": 1, "parent": None}],
        "original_content_sha256": doc["content_sha256"],
        "cleaned_content_sha256": doc["content_sha256"],
        "source_url": "https://fixture.invalid/reference",
        "source_publisher": "Synthetic publisher",
        "evidence": {
            "publication_type": "guidelines",
            "license": "cc_by_4_0",
            "license_url": "https://fixture.invalid/license",
            "jurisdiction": "international",
            "attribution": "Synthetic fixture",
            "published_on": "2026-01-01",
        },
    }

    @contextmanager
    def snapshot(_):
        yield {"artifact_checksum": "synthetic-a4"}, None, {docid: source}

    monkeypatch.setattr(r, "audited_snapshot", snapshot)
    monkeypatch.setattr(
        r.quality,
        "_findings",
        lambda _: [
            {
                "document_id": docid,
                "eligibility": "offline_synthetic_evaluation",
                "pipeline": r.quality.VERSION,
                "payload_hash": digest(canonical(finding)),
            }
        ],
    )
    monkeypatch.setattr(r.quality, "_payload", lambda _: finding)
    monkeypatch.setattr(r.quality, "document_quality", lambda *_: finding)
    monkeypatch.setattr(r.quality, "_get_record", lambda *_: doc)
    monkeypatch.setattr(r.quality, "_file", lambda *_: raw)
    monkeypatch.setattr(r, "allowed_sections", lambda _: [1])
    monkeypatch.setattr(r, "_passages", lambda *_: [part(text)])
    r.run(tmp_path, progress=False)
    first = r.complete(tmp_path)
    second = r.complete(tmp_path)
    assert first["selected_documents"] == first["selected_evidence_spans"] == 1
    assert first["artifacts"] == second["artifacts"]
    assert r.verify(tmp_path)["clinical_approval"] is False
    inventory = json.loads(
        (tmp_path / "corpus/recovery-e1.2/india.json").read_text(encoding="utf-8")
    )
    span = inventory[0]["affiliation_source_ranges"][0]
    assert digest(raw[span["start_byte"] : span["end_byte"]]) == span["sha256"]
