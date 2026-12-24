"""Reconcile the read-only Wikipedia and research journals into an ignored inventory."""

import json
import sqlite3
from collections import Counter
from contextlib import closing
from pathlib import Path

import acquire_wikipedia_dump as wiki

from ezcare_core.knowledge.corpus import _aliases
from ezcare_core.knowledge.documents import canonical
from ezcare_core.knowledge.pipeline import _write

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / "local-data"
SPECIALTIES = {
    "cardiovascular": ("cardiac", "heart", "cardio", "hypertension"),
    "pulmonary": ("pulmon", "respir", "asthma"),
    "paediatrics": ("pediatr", "paediatr", "children", "neonat"),
    "investigations": ("diagnos", "screening", "radiolog", "laboratory"),
    "pharmacology": ("pharmacol", "medication", "drug"),
    "infectious disease": ("infect", "dengue", "malaria", "tuberculosis"),
    "endocrinology": ("diabetes", "thyroid", "endocrin"),
    "neurology and mental health": ("neurol", "psych", "depression", "dementia"),
    "oncology": ("cancer", "tumor", "oncolog"),
    "anatomy and physiology": ("anatomi", "anatomy", "physiol"),
    "pathology": ("patholog", "histolog"),
}


def ro(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def load(path):
    return json.loads(path.read_bytes())


def classify(title, counts):
    matches = [
        area
        for area, words in SPECIALTIES.items()
        if any(word in title.casefold() for word in words)
    ]
    counts.update(matches or ["unclassified"])


def wikipedia():
    directory = wiki.HOME / "normalized/20261201"
    result = load(directory / "results.json")
    manifest = {entry["title"] for entry in load(directory / "medicine-titles.json")}
    redirects = load(directory / "redirects.json")
    with closing(ro(directory / "journal.sqlite3")) as db:
        assert db.execute("PRAGMA quick_check").fetchone() == ("ok",)
        identities = {
            page: (title, rev, stamp, content)
            for page, title, rev, stamp, content in db.execute(
                "SELECT page_id,title,revision_id,timestamp,content_sha256 FROM articles"
            )
        }
        states = dict(db.execute("SELECT state,count(*) FROM outcomes GROUP BY state"))
        assert states == result["title_outcomes"]
        assert len(identities) == sum(result["articles"].values())
        assert len(redirects) == result["resolved_redirects"]
        assert all(
            identities[entry["page_id"]][0] == entry["canonical_title"]
            for entry in redirects.values()
        )
        completed = {
            pin for (pin,) in db.execute("SELECT sha256 FROM manual_progress WHERE completed=-1")
        }
        origins = {}
        for page, revision, archive in db.execute("SELECT * FROM origins WHERE archive LIKE '{%'"):
            local = json.loads(archive)
            origins.setdefault(local["file_sha256"], set()).add((page, revision))
    unique = set()
    coverage = Counter()
    with (directory / "medical-articles.jsonl").open("rb") as stream:
        for line in stream:
            record = json.loads(line)
            page = record["page_id"]
            assert page not in unique and record["license_id"] == "CC-BY-SA-4.0"
            assert identities[page] == tuple(
                record[field]
                for field in ("title", "revision_id", "revision_timestamp", "content_sha256")
            )
            assert record["attribution"]["history_url"] and record["source_url"].endswith(
                f"?oldid={record['revision_id']}"
            )
            assert (
                record["collection"] == "supplementary_wikipedia"
                and record["clinical_authority"] is False
            )
            unique.add(page)
            classify(record["title"], coverage)
    assert len(unique) == len(identities)
    inputs = {}
    for path in wiki.manual_files():
        pin = wiki.digest_file(path)
        inputs.setdefault(pin, []).append(path)
    manual = []
    for pin, paths in sorted(inputs.items()):
        pages = Counter()
        matches = origins.get(pin, set())
        for element in wiki.manual_pages(paths[0]):
            title = wiki.title_key(element.findtext("title", ""))
            raw_id = element.findtext("id", "")
            page_id = int(raw_id) if raw_id.isdecimal() else -1
            revision = wiki.select_revision(element)
            if element.findtext("ns") != "0":
                pages["non_main_namespace"] += 1
            elif element.find("redirect") is not None:
                pages["redirect_export"] += 1
            elif revision and (page_id, revision[1]) in matches:
                pages["exact_revision_linked"] += 1
            elif title in manifest and page_id in identities and revision:
                pages["matching_article_different_revision"] += 1
            elif title in manifest:
                pages["manifest_title_without_exact_retained_identity"] += 1
            else:
                pages["outside_manifest"] += 1
        manual.append(
            {
                "sha256": pin,
                "files": [path.name for path in paths],
                "dispositions_by_exported_page": dict(pages),
                "processed": pin in completed,
                "exact_revision_origin_links": len(origins.get(pin, ())),
            }
        )
    assert set(inputs) == completed, (
        "New manual files or an incomplete import require reconciliation"
    )
    assert set(origins) <= completed
    return result | {
        "verified_unique_article_rows": len(unique),
        "specialty_title_matches": dict(coverage),
        "manual_batches": manual,
        "manual_exact_revision_origin_links": sum(map(len, origins.values())),
        "manual_distinct_exact_revision_articles": len(
            {page for refs in origins.values() for page, _ in refs}
        ),
    }


def research():
    ledgers = [
        ("canonical", ROOT / "data"),
        ("pmc_continuation_002", LOCAL / "pre-v07-data-continuation-002/data"),
        ("pmc_checkpoint_001", LOCAL / "pmc-checkpoint-001/data"),
    ]
    seen = set()
    counts = {}
    coverage = Counter()
    domains = {}
    for label, root in ledgers:
        path = root / "registry/corpus.sqlite3"
        if not path.is_file():
            continue
        types = Counter()
        with closing(ro(path)) as db:
            domains[label] = dict(
                db.execute(
                    """SELECT coalesce(t.domain, i.domain, 'unclassified'), count(DISTINCT i.id)
                   FROM items i JOIN versions v ON i.id=v.item AND i.current_hash=v.hash
                   LEFT JOIN research_topics t ON t.item=i.id
                   WHERE i.source IN ('pubmed_central','europe_pmc') AND i.status='normalized'
                   GROUP BY 1"""
                )
            )
            grouped_aliases = {}
            for alias, ident in db.execute("SELECT alias,item FROM aliases"):
                grouped_aliases.setdefault(ident, []).append(alias)
            for ident, document, source_type, content in db.execute(
                """SELECT items.id, items.candidate, versions.publication_type, versions.content_hash
                   FROM versions JOIN items ON items.id=versions.item AND items.current_hash=versions.hash
                   WHERE items.source IN ('pubmed_central','europe_pmc') AND items.status='normalized'"""
            ):
                candidate = json.loads(document)
                aliases = set(_aliases(candidate["identifiers"], candidate["url"], content))
                aliases.update(grouped_aliases.get(ident, ()))
                if aliases & seen:
                    types["duplicate_across_journals"] += 1
                    seen.update(aliases)
                    continue
                seen.update(aliases)
                types[source_type] += 1
                classify(candidate.get("title") or candidate.get("domain") or "", coverage)
        counts[label] = dict(types)
    for path in sorted((LOCAL / "data-expansion-001/staged/research_publications").glob("*.json")):
        record = load(path)
        aliases = set(
            _aliases(
                record["identifiers"],
                record["record"]["source_url"],
                record["record"]["content_sha256"],
            )
        )
        types = counts.setdefault("europe_pmc_expansion_001", Counter())
        if aliases & seen:
            types["duplicate_across_journals"] += 1
        else:
            types[record["record"]["publication_type"]] += 1
            classify(record["title"], coverage)
        seen.update(aliases)
    total = sum(
        n
        for types in counts.values()
        for kind, n in types.items()
        if kind != "duplicate_across_journals"
    )
    parent = LOCAL / "pre-v07-data-continuation-002"
    receipt = load(parent / "receipt.json")
    result = load(parent / "dataset-results.json")
    state = receipt["components"]["datasets"]
    assert result["new_unique_publications"] == 351 and state["status"] == "closed"
    return {
        "unique_research_publications": total,
        "by_source_and_type": counts,
        "registry_domain_counts": domains,
        "title_or_domain_keyword_counts": dict(coverage),
        "parent_pmc": {
            "pages": result["pages"],
            "journal_versions": 351,
            "requests": state["requests"],
            "bytes": state["bytes"],
            "stop_reason": result["stop_reason"],
        },
    }


def other_collections():
    results = {}
    for directory in (LOCAL / "data-expansion-001/staged").glob("*"):
        specialties = Counter()
        for path in directory.glob("*.json"):
            specialties[load(path).get("specialty", "unclassified")] += 1
        results[directory.name] = dict(specialties)
    with closing(ro(ROOT / "data/registry/corpus.sqlite3")) as db:
        results["canonical_textbook_chapters"] = db.execute(
            "SELECT count(*) FROM book_chapters"
        ).fetchone()[0]
        results["canonical_research_other_versions_by_source"] = dict(
            db.execute(
                "SELECT source,count(*) FROM items JOIN versions ON item=id WHERE source NOT IN ('pubmed_central','europe_pmc') GROUP BY source"
            )
        )
    for phase in ("phase-a-oer-001", "phase-a2-diversification-001"):
        root = ROOT / "data/corpus" / phase
        generation = load(root / "staging-active.json")["generation"]
        retained = load(root / "indexes" / generation / "results.json")
        results[phase] = {
            "generation": generation,
            "counts": retained["counts"],
            "collections": retained.get("collections", {}),
        }
    return results


if __name__ == "__main__":
    report = {
        "wikipedia": wikipedia(),
        "research": research(),
        "separate_collections": other_collections(),
        "training_clearance_granted": 0,
        "applications_activated": False,
    }
    out = LOCAL / "data-expansion-inventory-001.json"
    _write(out, canonical(report))
    print(
        json.dumps(
            {
                "report": str(out),
                "wikipedia_articles": report["wikipedia"]["verified_unique_article_rows"],
                "manual_exact_revision_links": report["wikipedia"][
                    "manual_exact_revision_origin_links"
                ],
                "publications": report["research"],
                "separate_collections": report["separate_collections"],
            }
        )
    )
