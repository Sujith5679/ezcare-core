"""Unadjudicated E4 question preparation with deterministic source-family partitioning."""

import json
import re
import time
from collections import defaultdict

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from .investigation import proposals

KINDS = {
    "information": (
        "Find source-linked definition evidence for {topic}.",
        "Locate definition sources about {topic}; do not generate an answer.",
    ),
    "warning_signs": (
        "Find original warning context for {topic}.",
        "Retrieve warning-sign evidence about {topic} with its qualifications.",
    ),
    "precautions": (
        "Find source precautions for {topic}.",
        "Locate precaution statements about {topic} with complete context.",
    ),
    "negation_uncertainty": (
        "Retrieve negated or uncertain source wording concerning {topic}.",
        "Find qualifications and uncertainty around {topic} without paraphrasing.",
    ),
    "population": (
        "Find population restrictions in sources about {topic}.",
        "Retrieve child/adult scope around {topic}; do not infer applicability.",
    ),
    "ambiguous_terminology": (
        "Resolve whether MS is an approved synonym for {topic}.",
        "Is PAH an unambiguous source-verified term for {topic}?",
    ),
    "irrelevant_distractor": (
        "Distinguish incidental {topic} mentions from source evidence.",
        "Find sources about {topic}, withholding unrelated medication adverse-effect passages.",
    ),
    "foreign_guidance": (
        "Find jurisdiction-qualified source material about {topic}.",
        "Retrieve foreign guidance about {topic}; do not imply Indian applicability.",
    ),
}
STOP = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "of",
    "in",
    "for",
    "with",
    "on",
    "to",
    "from",
    "clinical",
    "practice",
    "guideline",
    "guidelines",
    "review",
    "management",
    "recommendations",
}


def families(sources):
    parent = {s["id"]: s["id"] for s in sources}

    def find(key):
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    def words(title):
        return set(re.findall(r"[a-z]{3,}", title.casefold())) - STOP

    for i, a in enumerate(sources):
        for b in sources[i + 1 :]:
            aw, bw = words(a["title"]), words(b["title"])
            union = aw | bw
            related = bool(union) and len(aw & bw) / len(union) >= 0.55
            book = a["id"].startswith("ncbi_bookshelf:") and b["id"].startswith("ncbi_bookshelf:")
            shared = bool(set(a["section_hashes"]) & set(b["section_hashes"]))
            identifiers_a = {str(v).casefold() for v in a.get("identifiers", {}).values() if v}
            identifiers_b = {str(v).casefold() for v in b.get("identifiers", {}).values() if v}
            same_publication = bool(identifiers_a & identifiers_b)
            if (
                a["content_hash"] == b["content_hash"]
                or a["source_url"] == b["source_url"]
                or related
                or shared
                or book
                or same_publication
            ):
                parent[find(b["id"])] = find(a["id"])
    return {s["id"]: find(s["id"]) for s in sources}


def prepare_suite(root):
    home = safe_path(root, "corpus", "selection-e3")
    investigation = json.loads((home / "investigation.json").read_bytes())
    sources = investigation["sources"]
    grouping = families(sources)
    inspected = {p["document"] for p in proposals()}
    development_families = {grouping[doc] for doc in inspected}
    partition = {
        doc: ("development" if group in development_families else "frozen")
        for doc, group in grouping.items()
    }
    # Non-inspected families stay frozen; no model selection or relevance tuning occurs in E3.
    topic_sources = defaultdict(set)
    for row in investigation["associations"]:
        topic_sources[row["focus"]].add(row["source"]["document_id"])
    questions = []
    for focus, documents in sorted(topic_sources.items()):
        for part, offset in (("development", 0), ("frozen", 1)):
            allowed = sorted(doc for doc in documents if partition[doc] == part)
            for kind, templates in KINDS.items():
                questions.append(
                    {
                        "id": f"{part}:{focus}:{kind}",
                        "partition": part,
                        "focus": focus,
                        "kind": kind,
                        "query": templates[offset].format(topic=focus.replace("-", " ")),
                        "allowed_sources": allowed,
                        "source_availability": "available" if allowed else "unavailable",
                        "source_versions": {
                            s["id"]: s["version"] for s in sources if s["id"] in allowed
                        },
                        "judgments": None,
                        "adjudication": "pending_independent_source_relevance_and_qualified_clinical_review",
                    }
                )
    suite = {
        "contract": "ezcare.selection-evaluation.e3.1",
        "base_revision": "11b2135",
        "purpose": "E4 retrieval comparisons only; no answer or clinical correctness metrics",
        "questions": questions,
        "source_families": grouping,
        "source_partition": partition,
        "development_inspected_sources": sorted(inspected),
        "grouping_policy": "exact source/version/URL, identical content or selected section hashes, title-token Jaccard >=0.55, all Bookshelf records grouped; unknown bibliographic relations require independent leakage review",
        "freeze": "question wording, source partitions and versions fixed by payload SHA256; labels remain null",
        "independence": "not independently adjudicated; proposals are never relevance ground truth",
        "mandatory_before_E4": [
            "independent publication-family/leakage adjudication including DOI/PMID/series relations",
            "independent source/span/aspect/population/jurisdiction labels",
            "enforce allowed_sources on every development/frozen retrieval; no frozen tuning",
            "report unavailable partition/topic cells; never substitute other-partition sources",
        ],
        "comparisons": {
            "models": ["bge_small", "bge_m3", "qwen3_embedding"],
            "layouts": ["A", "B", "C"],
            "retrieval": ["dense_exact", "lexical", "hybrid"],
            "reranker": "existing pinned MiniLM, opt-in after exact manifest approval",
        },
    }
    path = PROJECT_ROOT / "data/evaluation/selection/e3-suite.json"
    if path.exists() and json.loads(path.read_bytes()) != suite:
        raise KnowledgeError("The E3 frozen suite differs; changes require owner review.")
    _write(path, (json.dumps(suite, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode())
    return {
        "questions": len(questions),
        "topics": len(topic_sources),
        "sources": {
            name: sum(p == name for p in partition.values()) for name in ("development", "frozen")
        },
        "unavailable_question_cells": sum(not q["allowed_sources"] for q in questions),
        "independent_judgments": 0,
        "suite_sha256": digest(canonical(suite)),
    }


def benchmark(root):
    from ..benchmark import _resource
    from ..eligibility import permit
    from ..structured.store import Store
    from .planning import distribution
    from .retrieval import OfflineRequest, OfflineRetrieval

    timings = []
    outcomes = []
    with Store(root) as store:
        focuses = [row[0] for row in store.db.execute("select id from focuses order by id")]
        record = store.evidence(store.queue()[0]["evidence"])[0]
        started = time.perf_counter()
        for _ in range(10000):
            permit(record, "pending", "current")
        policy_ms = (time.perf_counter() - started) * 1000 / 10000
    for focus in focuses:
        with Store(root) as store:
            started = time.perf_counter()
            result = OfflineRetrieval(root, store).run(
                OfflineRequest(topic=focus, aspects=("precautions",), limit=1)
            )
            timings.append((time.perf_counter() - started) * 1000)
            outcomes.append({"focus": focus, "outcome": result["outcome"]})
    report = {
        "contract": "ezcare.selection-performance.e3.1",
        "structured_adapter_ms": distribution(timings),
        "in_memory_policy_ms_per_call": policy_ms,
        "policy_iterations": 10000,
        "outcomes": outcomes,
        "resource": _resource(),
        "authority_cache": "request_scoped_only",
        "comparison": "not a paired performance claim against historical E2; fresh authority checks retained",
        "real_embeddings": 0,
    }
    _write(safe_path(root, "corpus", "selection-e3", "performance.json"), canonical(report))
    return report
