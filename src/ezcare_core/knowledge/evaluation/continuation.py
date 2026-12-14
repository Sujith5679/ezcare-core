"""One versioned E4 continuation: reuse historical inputs, never their execution authority."""

import copy
import json
import math
import sqlite3
import zipfile
from contextlib import closing

from ..documents import canonical, digest
from ..eligibility import Eligibility, Scope
from ..registry import KnowledgeError
from ..selection.execution_manifest import file_hash
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store
from .authorization import home, implementation, proposal, require_receipt
from .contracts import Hit
from .metrics import score

PARENT = "37bd51e96117f64ae35b43b00dec1ef12891d57d6822a5d638845ebeb7411bf0"


def paths(checksum):
    return {
        "manifest": "proposal-" + checksum + ".json",
        "queries": "queries-" + checksum + "-engineering6/queries.sqlite3",
        "results": "results-" + checksum + "-engineering6/results.sqlite3",
        "query_receipt": "approval-" + checksum + "-engineering6-query_embeddings.json",
        "evaluation_receipt": "approval-" + checksum + "-engineering6-evaluate.json",
        "query_completion": "queries-" + checksum + "-engineering6/operation-receipt.json",
        "summary": "execution-summary-" + checksum + ".json",
        "failure": "execution-failure-" + checksum + ".json",
        "protection": "protection-" + checksum + ".json",
        "archive": "history/engineering6-" + checksum + ".zip",
    }


def phase_for(parent, elapsed):
    phase = copy.deepcopy(parent["phases"][0])
    phase.update(
        operations=["evaluate"],
        maximum_seconds={"evaluate": phase["maximum_seconds"]["evaluate"] - math.ceil(elapsed)},
        query_embedding_count=0,
        maximum_query_tokens=0,
        reused_query_embeddings=10,
        reused_query_tokens=203,
        maximum_retrieval_calls=44,
        remaining_result_records=52,
    )
    if phase["maximum_seconds"]["evaluate"] <= 0:
        raise KnowledgeError("No original execution allowance remains to propose.")
    return phase


def result_rows(path, receipt):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("pragma query_only=on")
        if db.execute("select payload from meta").fetchall() != [(canonical(receipt).decode(),)]:
            raise KnowledgeError("Historical result receipt changed.")
        return {row[0]: row for row in db.execute("select id,state,payload,sha from results")}


def verify_origin(root, manifest):
    """Check immutable bytes and historical receipts without reviving their deadline."""
    origin = manifest["continuation"]
    checksum = origin["parent_sha256"]
    parent = proposal(root, checksum)
    if digest(canonical(parent)) != checksum or "continuation" in parent:
        raise KnowledgeError("Continuation must reference the exact original E4 proposal.")
    names = paths(checksum)
    folder = home(root)
    if set(origin["files"]) != set(names.values()) or any(
        file_hash(folder / name) != sha for name, sha in origin["files"].items()
    ):
        raise KnowledgeError("Historical continuation inputs changed.")
    data = {
        k: json.loads((folder / names[k]).read_bytes())
        for k in (
            "query_receipt",
            "evaluation_receipt",
            "query_completion",
            "summary",
            "failure",
            "protection",
        )
    }
    for op, key in (("query_embeddings", "query_receipt"), ("evaluate", "evaluation_receipt")):
        saved, _ = require_receipt(
            root, parent, checksum, "engineering6", op, now=data[key]["started_at_epoch"]
        )
        if saved != data[key]:
            raise KnowledgeError("Historical owner receipt changed.")
    keys = ("started_at_epoch", "deadline_epoch")
    if any(data["query_receipt"][k] != data["evaluation_receipt"][k] for k in keys):
        raise KnowledgeError("Historical operation deadlines disagree.")
    failure = data["failure"]
    elapsed = failure["elapsed_seconds"]
    if (
        failure["operation"] != "evaluate"
        or failure["status"] != "failed"
        or failure["error_type"] != "FileNotFoundError"
        or type(elapsed) not in (int, float)
        or not math.isfinite(elapsed)
        or elapsed <= 0
    ):
        raise KnowledgeError("Historical interruption provenance is invalid.")
    summary = data["summary"]
    if (
        summary["manifest_sha256"] != checksum
        or summary["operation_failure"] != failure
        or any(
            summary["checkpoint_hashes"][k] != file_hash(folder / names[k])
            for k in ("queries", "results")
        )
        or (
            summary["query_vectors"],
            summary["query_tokens"],
            summary["completed_result_records"],
            summary["retrieval_requests"],
            summary["reranker_pairs"],
            summary["new_passage_vectors"],
        )
        != (10, 203, 2, 2, 0, 0)
    ):
        raise KnowledgeError("Historical execution summary/checkpoints disagree.")
    completed = data["query_completion"]
    if (
        completed["operation"] != "query_embeddings"
        or completed["result"]["result"]
        != {"query_vectors": 10, "passage_vectors": 0, "phase": "engineering6"}
        or any(completed[k] != data["query_receipt"][k] for k in keys)
        or not 0
        < completed["wall_seconds"]
        <= data["query_receipt"]["deadline_epoch"] - data["query_receipt"]["started_at_epoch"]
        or completed["result"]["resources"]["peak_tree_bytes"] > parent["phases"][0]["memory_bytes"]
    ):
        raise KnowledgeError("Historical query completion is invalid.")
    archive = folder / names["archive"]
    if file_hash(archive) != data["protection"]["implementation_archive_sha256"]:
        raise KnowledgeError("Historical implementation archive changed.")
    with zipfile.ZipFile(archive) as saved:
        if saved.read("proposal.json") != (folder / names["manifest"]).read_bytes() or any(
            digest(saved.read(name)) != sha for name, sha in parent["implementation"].items()
        ):
            raise KnowledgeError("Historical executable bytes changed.")
    expected = copy.deepcopy(parent)
    expected.update(
        continuation=origin,
        implementation=manifest["implementation"],
        phases=[phase_for(parent, elapsed)],
    )
    if manifest != expected or origin["contract"] != "ezcare.e4-continuation.1":
        raise KnowledgeError("Continuation expands the approved experiment conditions.")
    rows = result_rows(folder / names["results"], data["evaluation_receipt"])
    first = parent["phases"][0]["evaluation_questions"][0]["id"]
    if (
        set(rows) != {first + ":structured", first + ":dense_exact"}
        or {k: row[3] for k, row in rows.items()} != origin["inherited_result_sha256"]
    ):
        raise KnowledgeError("Continuation does not preserve exactly the two completed results.")
    return parent, rows


def inherited_results(root, manifest):
    """Revalidate provisional evidence against current source authority; do no retrieval."""
    parent, rows = verify_origin(root, manifest)
    phase = parent["phases"][0]
    cases = {q["id"]: q for q in phase["evaluation_questions"]}
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        with Authority(root, meta["inputs"]["a4"]) as access:
            for key, (_, state, body, sha) in rows.items():
                value = json.loads(body)
                case = cases[value["question"]]
                hits = [Hit.model_validate(h) for h in value["hits"]]
                metrics = score(
                    None,
                    hits,
                    dataset_sha256=parent["suite_payload_sha256"],
                    generation=parent["review_generation"],
                    outcome=value["outcome"],
                )
                metrics["not_scored"] = "nonclinical_functional_experiment"
                if (
                    state != "complete"
                    or digest(body.encode()) != sha
                    or value["manifest_sha256"] != manifest["continuation"]["parent_sha256"]
                    or value["purpose"] != "engineering_functional"
                    or value["outcome"] != "candidate_evidence"
                    or value["question"] + ":" + value["method"] != key
                    or value["metrics"] != metrics
                    or value["work"] != {"retrieval_calls": 1, "reranker_pairs": 0}
                    or len(value["attempts"]) != 1
                    or value["attempts"][0]["query_sha256"] != digest(case["query"].encode())
                    or value["attempts"][0]["outcome"] != value["outcome"]
                    or not hits
                    or len({h.evidence for h in hits}) > phase["top_k"]
                ):
                    raise KnowledgeError("Provisional result payload/provenance is invalid.")
                mapped = {
                    a.evidence: decision
                    for a, decision in store.associations(case["focus"], case["aspects"])
                }
                for hit in hits:
                    record, lifecycle, _ = store.evidence(hit.evidence)
                    if (
                        hit.evidence not in mapped
                        or record.source.document_id not in case["allowed_sources"]
                        or case["source_versions"].get(record.source.document_id)
                        != record.source.source_version
                    ):
                        raise KnowledgeError(
                            "Inherited evidence escaped its original source scope."
                        )
                    context = Eligibility(access).check(
                        record,
                        mapped[hit.evidence],
                        lifecycle,
                        scope=Scope(collections=tuple(phase["collections"])),
                        budget=phase["context_characters"],
                    )
                    _, _, allowed, safe = access.load(record.source, record.quality_hash)
                    if not (
                        hit.span.section == record.section
                        and hit.span.start < record.end
                        and hit.span.end > record.start
                    ):
                        raise KnowledgeError(
                            "Inherited evidence does not overlap its source pointer."
                        )
                    for span in (hit.span, *hit.context_spans):
                        text = safe.get(span.section, "")
                        if (
                            (span.document, span.version)
                            != (record.source.document_id, record.source.source_version)
                            or span.section not in allowed
                            or span.end > len(text)
                            or digest(text[span.start : span.end].encode()) != span.sha256
                        ):
                            raise KnowledgeError(
                                "Inherited source span/hash is no longer permitted."
                            )
                    expected_context = {
                        (p["section"], p["start"], p["end"], p["sha256"])
                        for p in context["context"]
                        if p["end"] > p["start"]
                    }
                    if {
                        (p.section, p.start, p.end, p.sha256) for p in hit.context_spans
                    } != expected_context or set(hit.context_hashes) != {
                        p["sha256"] for p in context["context"]
                    }:
                        raise KnowledgeError("Inherited required context changed.")
    return rows


def prepare(root):
    """Write an additive, content-addressed proposal; never create an owner receipt."""
    folder = home(root)
    parent = proposal(root, PARENT)
    names = paths(PARENT)
    failure = json.loads((folder / names["failure"]).read_bytes())
    receipt = json.loads((folder / names["evaluation_receipt"]).read_bytes())
    rows = result_rows(folder / names["results"], receipt)
    value = copy.deepcopy(parent)
    value.update(
        phases=[phase_for(parent, failure["elapsed_seconds"])],
        implementation=implementation(),
        continuation={
            "contract": "ezcare.e4-continuation.1",
            "parent_sha256": PARENT,
            "files": {name: file_hash(folder / name) for name in names.values()},
            "inherited_result_sha256": {key: row[3] for key, row in rows.items()},
        },
    )
    inherited_results(root, value)
    from .encoding import load_queries

    if len(load_queries(root, value, digest(canonical(value)), value["phases"][0])) != 10:
        raise KnowledgeError("All ten completed query vectors are required.")
    payload = canonical(value)
    checksum = digest(payload)
    target = folder / ("proposal-" + checksum + ".json")
    if target.exists():
        if target.read_bytes() != payload:
            raise KnowledgeError("Never replace a pinned continuation proposal.")
    else:
        with target.open("xb") as output:
            output.write(payload)
    return {
        "manifest_sha256": checksum,
        "new_embeddings": 0,
        "reused_queries": 10,
        "inherited_results": len(rows),
        "remaining_records": 52,
        "maximum_retrieval_requests": 44,
        "maximum_reranker_pairs": 80,
        "maximum_seconds": value["phases"][0]["maximum_seconds"]["evaluate"],
        "execution_authorized": False,
    }
