"""Approval-bound baseline evaluation; never called by preparation or test discovery."""

import json
import sqlite3
import time
from functools import partial

from filelock import FileLock

from ..documents import canonical, digest
from ..registry import KnowledgeError
from ..retrieval.ranking import fuse
from ..selection.retrieval import OfflineRequest, OfflineRetrieval
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store
from .adapter import EvaluationAccess, aspects
from .authorization import home, medical_evaluation_gate, require_receipt, validate
from .comparisons import BASELINES, configuration, weighted_hybrid
from .contracts import Hit, Span
from .dataset import load_inputs
from .metrics import score
from .profiling import Profile


def timed_authority(profile):
    class TimedAuthority(Authority):
        def __enter__(self):
            return profile.call("global_authority", super().__enter__)

        def inspect(self, *args, **kwargs):
            return profile.call("source_context", super().inspect, *args, **kwargs)

    return TimedAuthority


def evidence_hits(result, store):
    hits = []
    if result.get("path") == "structured":
        for rows in result["results"].values():
            for row in rows:
                r = row["evidence"]
                hits.append(
                    Hit(
                        evidence=r["id"],
                        span=Span(
                            document=r["source"]["document_id"],
                            version=r["source"]["source_version"],
                            section=r["section"],
                            start=r["start"],
                            end=r["end"],
                            sha256=r["span_hash"],
                        ),
                        context_hashes=tuple(p["sha256"] for p in row["resolution"]["context"]),
                    )
                )
    else:
        for row in result.get("results", {}).get("passages", []):
            ids = row["publication"]["associations"]
            for association in ids:
                item = store.db.execute(
                    "select evidence from associations where id=?", (association,)
                ).fetchone()
                r, _, _ = store.evidence(item[0])
                hits.append(
                    Hit(
                        evidence=r.id,
                        span=Span(
                            document=row["document_id"],
                            version=row["source_version"],
                            section=row["section_ordinal"],
                            start=row["child_offsets"][0],
                            end=row["child_offsets"][1],
                            sha256=row["child_sha256"],
                        ),
                        context_hashes=tuple(
                            p["sha256"]
                            for p in result["source_context"]
                            if p["document"] == r.source.document_id
                            and p["version"] == r.source.source_version
                            and str(p["section"]) in r.context.section_hashes
                        ),
                    )
                )
    return hits


def retrieval_outcome(result):
    """Normalize a verified empty search; context/authority failures stay failures."""
    outcome = result["outcome"]
    if outcome != "unavailable_or_insufficient_evidence":
        return outcome
    diagnostics = json.dumps(
        {
            "diagnostics": result.get("diagnostics", []),
            "missing_aspects": result.get("missing_aspects", {}),
        }
    )
    if any(
        word in diagnostics
        for word in ("budget", "denied", "withdrawn", "superseded", "permission", "held")
    ):
        return "evidence_withheld"
    return "missing_evidence"


def evaluate_phase(root, checksum, phase_id, adjudication):
    """Worker-side loop; run via the existing bounded process executor only.

    This first executor intentionally accepts the five baseline methods only.
    Optional ablations/model indexes are separately specified preparation scopes.
    """
    manifest = validate(root, checksum)
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, "evaluate")
    medical_evaluation_gate(adjudication)
    if (
        receipt.get("adjudication_sha256") != digest(canonical(adjudication))
        or adjudication.get("dataset_sha256") != manifest["suite_payload_sha256"]
        or adjudication.get("generation") != manifest["review_generation"]
    ):
        raise KnowledgeError(
            "Independent judgments are not bound to this exact evaluation approval."
        )
    if not phase["execution_ready"] or tuple(phase["methods"]) != BASELINES:
        raise KnowledgeError(
            "Targeted ablations/model indexing require separate executor review and approval."
        )
    suite, _ = load_inputs(root)
    by_question = {row["question"]: row for row in adjudication["judgments"]}
    if set(by_question) != {q["id"] for q in phase["evaluation_questions"]}:
        raise KnowledgeError("Every evaluation question requires its own independent judgments.")
    target = home(root) / ("results-" + checksum + "-" + phase_id)
    target.mkdir(parents=True, exist_ok=True)
    completed = 0
    with FileLock(target / "run.lock", timeout=0):
        with sqlite3.connect(target / "results.sqlite3") as ledger:
            ledger.execute("create table if not exists meta(payload text not null)")
            ledger.execute(
                "create table if not exists results(id text primary key,state text,payload text)"
            )
            saved = ledger.execute("select payload from meta").fetchall()
            identity = canonical(receipt).decode()
            if saved and saved != [(identity,)]:
                raise KnowledgeError("Cannot reset E4 evaluation approval/deadline.")
            if not saved:
                ledger.execute("insert into meta values(?)", (identity,))
                ledger.commit()
            for question in phase["evaluation_questions"]:
                for method in phase["methods"]:
                    key = question["id"] + ":" + method
                    previous = ledger.execute(
                        "select state from results where id=?", (key,)
                    ).fetchone()
                    if previous:
                        if previous[0] != "complete":
                            raise KnowledgeError(
                                "An interrupted reserved evaluation cannot be replayed automatically."
                            )
                        completed += 1
                        continue
                    require_receipt(root, manifest, checksum, phase_id, "evaluate")
                    ledger.execute("insert into results values(?,'reserved',null)", (key,))
                    ledger.commit()
                    profile = Profile()
                    hits, outcome = [], "partition_source_unavailable"
                    if question["allowed_sources"]:
                        access = EvaluationAccess(
                            root,
                            checksum,
                            phase_id,
                            question["id"],
                            suite,
                            adjudication,
                            method=method,
                            profile=profile,
                        )
                        config = configuration(method, access.embedding_space)
                        with Store(root) as store:
                            reader = OfflineRetrieval(
                                root,
                                store,
                                authority=timed_authority(profile),
                                verify_inputs=partial(
                                    profile.call, "manifest_validation", validate_inputs
                                ),
                                evaluation_access=access,
                                retrieval_config=config,
                                embedding=partial(
                                    profile.call, "query_encoding", access.query_vector
                                ),
                                read=access.read,
                                fusion=partial(
                                    profile.call,
                                    "fusion",
                                    weighted_hybrid if method == "weighted_hybrid" else fuse,
                                ),
                            )
                            path = {
                                "dense_exact": "dense",
                                "weighted_hybrid": "hybrid",
                                "rrf": "hybrid",
                            }.get(method, method)
                            result = reader.run(
                                OfflineRequest(
                                    topic="focus:" + question["focus"],
                                    query=question["query"],
                                    path=path,
                                    aspects=aspects(question["kind"]),
                                    allowed_sources=tuple(question["allowed_sources"]),
                                    limit=20,
                                    context_characters=32000,
                                    collections=tuple(phase["collections"]),
                                )
                            )
                            hits = evidence_hits(result, store)
                            # E2's per-aspect results become one declared evidence-unit order.
                            hits = hits[:20]
                            outcome = retrieval_outcome(result)
                            access.generation()
                    scored = score(
                        by_question[question["id"]],
                        hits,
                        dataset_sha256=manifest["suite_payload_sha256"],
                        generation=manifest["review_generation"],
                        outcome=outcome,
                    )
                    if scored["semantic"] is None:
                        raise KnowledgeError(
                            "Medical relevance scoring is blocked by missing/invalid independent labels."
                        )
                    payload = {
                        "question": question["id"],
                        "method": method,
                        "outcome": outcome,
                        "metrics": scored,
                        "profile": profile.report(),
                        "hits": [hit.model_dump() for hit in hits],
                    }
                    require_receipt(root, manifest, checksum, phase_id, "evaluate")
                    if time.time() >= receipt["deadline_epoch"]:
                        raise KnowledgeError("E4 deadline expired before result commit.")
                    ledger.execute(
                        "update results set state='complete',payload=? where id=?",
                        (canonical(payload).decode(), key),
                    )
                    ledger.commit()
                    completed += 1
    return {
        "phase": phase_id,
        "completed": completed,
        "answers_generated": 0,
        "clinical_approvals": 0,
    }


def run_evaluation(root, checksum, phase_id, adjudication):
    """Bounded parent entry point; approval is checked before process creation."""
    from ..registry import PROJECT_ROOT
    from ..selection.execution_resources import run_worker

    manifest = validate(root, checksum)
    receipt, phase = require_receipt(root, manifest, checksum, phase_id, "evaluate")
    medical_evaluation_gate(adjudication)
    target = home(root) / ("results-" + checksum + "-" + phase_id)
    target.mkdir(parents=True, exist_ok=True)
    result, resources = run_worker(
        [
            str(PROJECT_ROOT / ".venv/Scripts/python.exe"),
            "-I",
            "-B",
            str(PROJECT_ROOT / "scripts/run_e4_evaluation.py"),
        ],
        {
            "data_root": str(root),
            "manifest_sha256": checksum,
            "phase": phase_id,
            "adjudication": adjudication,
        },
        deadline=receipt["deadline_epoch"],
        memory_limit=phase["memory_bytes"],
        storage_path=target,
        storage_limit=phase["storage_bytes"],
    )
    require_receipt(root, manifest, checksum, phase_id, "evaluate")
    validate(root, checksum)
    require_receipt(root, manifest, checksum, phase_id, "evaluate")
    return {"result": result, "resources": resources}
