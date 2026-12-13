"""Authorized synthetic-only executor checks; never creates medical approvals."""

import json
import tempfile
import time
from pathlib import Path

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from . import execution_db, index
from .execution import Checkpoint, checked_vector, run_batches
from .execution_manifest import home, python
from .execution_resources import run_worker

FIXED_TEXTS = [
    "SYNTHETIC FIXTURE: the blue marker is on the shelf.",
    "SYNTHETIC FIXTURE: the green folder is beside the desk.",
]


def run(root):
    target = home(root) / "synthetic-fixtures"
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="executor-", dir=target) as temporary:
        folder = Path(temporary)
        payload = {"kind": "fixture", "texts": FIXED_TEXTS, "tokens": [12, 13]}
        command = [
            str(python()),
            "-I",
            "-B",
            str(PROJECT_ROOT / "scripts/run_selective_execution.py"),
        ]
        result, resources = run_worker(
            command,
            payload,
            deadline=time.time() + 60,
            memory_limit=2 * 1024**3,
            storage_path=folder,
            storage_limit=512 * 1024**2,
        )
        for vector in result["vectors"]:
            checked_vector(vector)
        value = {
            "model": {"fixture": True},
            "tokenizer": {"fixture": True},
            "runtime": {"fixture": True},
            "children": [
                {
                    "chunk_id": digest(str(i).encode()),
                    "text_sha256": digest(text.encode()),
                    "tokens": n,
                }
                for i, (text, n) in enumerate(zip(FIXED_TEXTS, [12, 13], strict=True))
            ],
            "limits": {
                "batch_size": 1,
                "maximum_children": 2,
                "maximum_embedding_tokens": 25,
                "maximum_new_vector_bytes": 3088,
                "wall_time_minutes": 1,
                "maximum_process_memory_bytes": 2 * 1024**3,
                "maximum_working_storage_bytes": 512 * 1024**2,
            },
        }
        texts = {c["chunk_id"]: t for c, t in zip(value["children"], FIXED_TEXTS, strict=True)}
        checkpoint = Checkpoint(
            folder / "fixture.sqlite3", digest(canonical(value)), value["limits"]
        )
        calls = 0

        def interrupted(batch, inputs, deadline):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise KnowledgeError("Synthetic interruption.")
            return {"vectors": [result["vectors"][0]], "tokens": [batch[0]["tokens"]]}, resources

        try:
            try:
                run_batches(
                    value, texts, checkpoint, validate_current=lambda: None, worker=interrupted
                )
            except KnowledgeError:
                pass
            if len(checkpoint.existing(value["children"], value)) != 1:
                raise KnowledgeError("Fixture partial checkpoint failed.")

            def resume(batch, inputs, deadline):
                return {
                    "vectors": [result["vectors"][1]],
                    "tokens": [batch[0]["tokens"]],
                }, resources

            resumed = run_batches(
                value, texts, checkpoint, validate_current=lambda: None, worker=resume
            )
            replay = run_batches(
                value, texts, checkpoint, validate_current=lambda: None, worker=lambda *_: None
            )
            if resumed["reused"] != 1 or replay["created"] != 0:
                raise KnowledgeError("Fixture resume/replay failed.")
        finally:
            checkpoint.close()
        probe, probe_resources = run_worker(
            command,
            {"kind": "fixture_model", "texts": FIXED_TEXTS, "data_root": str(root)},
            deadline=time.time() + 120,
            memory_limit=2 * 1024**3,
            storage_path=folder,
            storage_limit=512 * 1024**2,
        )
        for vector in probe["vectors"]:
            checked_vector(vector)
        if len(probe["vectors"]) != 2:
            raise KnowledgeError("Pinned-runtime synthetic model probe failed.")
        report = {
            "legacy_sql": index.fixture(),
            "execution_sql": execution_db.fixture(),
            "worker_hash_fixture_vectors": 2,
            "pinned_BGE_nonclinical_probe_vectors": 2,
            "pinned_BGE_probe": probe_resources,
            "pinned_BGE_probe_tokens": probe["tokens"],
            "resume": resumed,
            "idempotent_replay": replay,
            "worker_resources": resources,
            "medical_embeddings": 0,
            "real_owner_approvals_created": 0,
            "retained_fixture_vectors": 0,
            "fixture_texts": "fixed nonclinical shelf/folder markers only; no recovered medical text",
        }
    _write(home(root) / "synthetic-verification.json", canonical(report))
    return report


def leakage_review(root):
    """Metadata findings and null adjudication slots; frozen suite is never rewritten."""
    suite_path = PROJECT_ROOT / "data/evaluation/selection/e3-suite.json"
    original = suite_path.read_bytes()
    suite = json.loads(original)
    data = json.loads((root / "corpus/selection-e3/investigation.json").read_bytes())
    sources = data["sources"]
    pairs = []

    def identifiers(source):
        values = {}
        for key, value in source.get("identifiers", {}).items():
            text = str(value).strip().casefold()
            if key.casefold() == "doi":
                text = (
                    text.removeprefix("https://doi.org/")
                    .removeprefix("http://dx.doi.org/")
                    .removeprefix("doi:")
                    .strip()
                )
            if text:
                values[key.casefold()] = text
        return values

    import re

    from .evaluation import STOP

    for i, a in enumerate(sources):
        for b in sources[i + 1 :]:
            signals = []
            ia, ib = identifiers(a), identifiers(b)
            for key in ("doi", "pmid", "pmcid", "book_id", "chapter_id"):
                if ia.get(key) and ia.get(key) == ib.get(key):
                    signals.append("shared_" + key)
            if a["content_hash"] == b["content_hash"]:
                signals.append("identical_content")
            if set(a["section_hashes"]) & set(b["section_hashes"]):
                signals.append("shared_context_hash")
            wa = set(re.findall(r"[a-z]{3,}", a["title"].casefold())) - STOP
            wb = set(re.findall(r"[a-z]{3,}", b["title"].casefold())) - STOP
            score = len(wa & wb) / max(1, len(wa | wb))
            if score >= 0.35:
                signals.append("potential_related_publication")
            if a["id"].startswith("ncbi_bookshelf:") and b["id"].startswith("ncbi_bookshelf:"):
                signals.append("chapter_or_book_family")
            if signals:
                pairs.append(
                    {
                        "sources": [a["id"], b["id"]],
                        "versions": [a["version"], b["version"]],
                        "signals": signals,
                        "title_jaccard": score,
                        "cross_partition": suite["source_partition"][a["id"]]
                        != suite["source_partition"][b["id"]],
                        "independent_adjudication": None,
                    }
                )
    report = {
        "suite_payload_sha256": digest(canonical(suite)),
        "suite_file_sha256": digest(original),
        "questions": 320,
        "publication_pairs_for_independent_review": pairs,
        "cross_partition_review_pairs": sum(p["cross_partition"] for p in pairs),
        "independent_relevance_judgments_created": 0,
        "frozen_tuning": False,
        "review_requirements": [
            "confirm DOI/PMID/canonical IDs and book/chapter/series links",
            "inspect duplicates and related-publication leakage before scoring",
            "independent source/span/aspect/population/jurisdiction labels; do not use agent proposals as ground truth",
        ],
        "question_adjudication_materials": [
            {
                "question_id": q["id"],
                "partition": q["partition"],
                "allowed_sources": q["allowed_sources"],
                "source_versions": q["source_versions"],
                "reviewer": None,
                "judgments": None,
            }
            for q in suite["questions"]
        ],
    }
    if suite_path.read_bytes() != original:
        raise KnowledgeError("Frozen evaluation suite changed during metadata review.")
    _write(home(root) / "independent-adjudication.json", canonical(report))
    return {
        "questions": 320,
        "review_pairs": len(pairs),
        "cross_partition_review_pairs": report["cross_partition_review_pairs"],
        "independent_relevance_judgments_created": 0,
        "suite_unchanged": True,
        "suite_payload_sha256": report["suite_payload_sha256"],
    }
