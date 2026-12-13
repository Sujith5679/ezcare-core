"""Approved candidate staging/activation and deterministic retrieval smoke fixtures."""

import struct
import time

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from ..structured.authority import Authority
from ..structured.store import Store
from . import execution_db as db
from . import execution_manifest as manifests
from .execution import Checkpoint, check_runtime_receipt, require_approval
from .execution_resources import run_worker


def config_id(checksum):
    return "bge-small-e31-" + checksum[:16]


def authority(value, checksum):
    return digest(canonical([checksum, value["inputs"], value["review_generation"]]))


def run_home(root, checksum):
    return manifests.home(root) / ("run-" + checksum)


def register(root, value, checksum, *, deadline):
    receipt = require_approval(root, checksum, "stage")
    db.initialize()
    db.call(
        "approve_execution",
        [
            {
                "manifest_sha": checksum,
                "canonical": canonical(value).decode(),
                "scopes": receipt["scopes"],
                "owner_confirmed": True,
            }
        ],
        owner=True,
        deadline=deadline,
    )


def stage(root, checksum):
    require_approval(root, checksum, "stage")
    value, _ = manifests.validate(root, checksum)
    target = run_home(root, checksum)
    checkpoint = Checkpoint(
        target / "vectors.sqlite3", checksum, value["limits"], existing_only=True
    )
    started = time.monotonic()

    def invoke(operation, payloads):
        return db.call(operation, payloads, deadline=checkpoint.deadline)

    try:
        vectors = checkpoint.existing(value["children"], value)
        if len(vectors) != len(value["children"]):
            raise KnowledgeError(
                "Complete verified embedding checkpoint is required before staging."
            )
        if time.time() >= checkpoint.deadline:
            raise KnowledgeError("Cumulative execution deadline exhausted.")
        register(root, value, checksum, deadline=checkpoint.deadline)
        stamp = authority(value, checksum)
        observations = []
        with Authority(root, value["inputs"]["a4"]) as current:
            for s in value["sources"]:
                _, finding, _, _ = current.load(s["source"], s["quality_hash"])
                observations.append(
                    {
                        "doc": s["source"]["document_id"],
                        "version": s["source"]["source_version"],
                        "finding": s["quality_hash"],
                        "state": finding["eligibility"],
                        "reasons": finding["eligibility_reasons"],
                        "accepted": True,
                    }
                )
        invoke(
            "control",
            [
                {
                    "action": "sync",
                    "manifest_sha": checksum,
                    "authority": stamp,
                    "observations": observations,
                }
            ],
        )
        layout = digest(canonical(["e31-layout", value["layout"]]))
        invoke(
            "control",
            [
                {
                    "action": "begin",
                    "manifest_sha": checksum,
                    "index": checksum,
                    "authority": stamp,
                    "deadline_epoch": checkpoint.deadline,
                    "layout": layout,
                    "config": config_id(checksum),
                    "contract": value["layout"],
                    "configs": [
                        {
                            "id": config_id(checksum),
                            "dimension": 384,
                            "metric": "cosine",
                            "contract": {
                                "manifest_sha256": checksum,
                                "model": value["model"],
                                "runtime": value["runtime"],
                            },
                        }
                    ],
                    "targets": value["database_targets"],
                }
            ],
        )
        lengths, usage = run_worker(
            [
                str(manifests.python()),
                "-I",
                "-B",
                str(PROJECT_ROOT / "scripts/run_selective_execution.py"),
            ],
            {"kind": "parent_counts", "data_root": str(root), "manifest_sha256": checksum},
            deadline=checkpoint.deadline,
            memory_limit=value["limits"]["maximum_process_memory_bytes"],
            storage_path=target,
            storage_limit=value["limits"]["maximum_working_storage_bytes"],
        )
        parent_tokens = lengths["tokens"]
        check_runtime_receipt(value, lengths, checksum)
        if len(parent_tokens) != len(value["children"]) or max(parent_tokens, default=0) > 800:
            raise KnowledgeError("Approved complete local parent token bounds differ.")
        tokens = {c["chunk_id"]: n for c, n in zip(value["children"], parent_tokens, strict=True)}
        targets = {t["doc"]: t for t in value["database_targets"]}
        staged = 0
        for source in value["sources"]:
            docid = source["source"]["document_id"]
            # Initial/final stage validation covers the full cohort; each write rechecks
            # its entire source/context dependency closure against fresh authority.
            manifests.validate(root, checksum, check_runtime=False, documents=(docid,))
            if time.time() >= checkpoint.deadline:
                raise KnowledgeError("Staging deadline exhausted.")
            docid = source["source"]["document_id"]
            record = targets[docid]
            with Authority(root, value["inputs"]["a4"]) as access:
                document, _, _, safe = access.load(source["source"], source["quality_hash"])
                sections = []
                for ordinal, sha in sorted(
                    value["database_sections"][docid].items(), key=lambda p: int(p[0])
                ):
                    ordinal = int(ordinal)
                    body = safe.get(ordinal)
                    if body is None or digest(body.encode()) != sha:
                        raise KnowledgeError("Required canonical section is no longer available.")
                    section_id = digest(canonical([record["id"], ordinal, sha]))
                    children = []
                    for c in value["children"]:
                        if c["document_id"] != docid or c["section"] != ordinal:
                            continue
                        stored = vectors[c["chunk_id"]]
                        children.append(
                            {
                                "id": c["chunk_id"],
                                "parent": digest(
                                    canonical(
                                        [section_id, layout, c["parent_start"], c["parent_end"]]
                                    )
                                ),
                                "pstart": c["parent_start"],
                                "pend": c["parent_end"],
                                "parent_tokens": tokens[c["chunk_id"]],
                                "start": c["start"],
                                "end": c["end"],
                                "tokens": c["tokens"],
                                "sha": c["text_sha256"],
                                "body": body[c["start"] : c["end"]],
                                "input_sha": stored["input_sha"],
                                "vector": list(struct.unpack(">384f", stored["data"])),
                                "binary_sha": stored["binary_sha"],
                                "vector_identity": stored["identity"],
                            }
                        )
                    # B2 transport accepts vector's textual representation.
                    for c in children:
                        c["vector"] = "[" + ",".join(repr(v) for v in c["vector"]) + "]"
                    sections.append(
                        {
                            "id": section_id,
                            "ordinal": ordinal,
                            "role": "body",
                            "heading": "",
                            "body": body,
                            "sha": sha,
                            "children": children,
                        }
                    )
                payload = {
                    **record,
                    "source": source["source"]["source"],
                    "cleaned_sha": source["cleaned_sha256"],
                    "license": source["license"],
                    "clinical_review": "pending",
                    "title": document["title"],
                    "specialty": "unassessed",
                    "evidence": document["publication_type"],
                    "jurisdiction": document["jurisdiction"],
                    "reference": source["source"],
                    "collections": [
                        c
                        for c in source["collections"]
                        if c in {"clinical_guidelines", "medical_references", "biomedical_research"}
                    ],
                    "sections": sections,
                }
            payload.update(value["database_documents"][docid])
            invoke(
                "stage",
                [
                    {
                        "manifest_sha": checksum,
                        "index": checksum,
                        "authority": stamp,
                        "document": payload,
                    }
                ],
            )
            staged += 1
        bindings = []
        children = {c["chunk_id"]: c for c in value["children"]}
        for binding in value["bindings"]:
            docid = children[binding["child"]]["document_id"]
            version = targets[docid]["id"]
            bindings.append(
                {
                    **{
                        key: binding[key]
                        for key in (
                            "child",
                            "association",
                            "evidence",
                            "revision",
                            "focus",
                            "aspect",
                        )
                    },
                    "context": [
                        {
                            "ordinal": int(i),
                            "section": digest(canonical([version, int(i), sha])),
                            "sha": sha,
                        }
                        for i, sha in sorted(binding["context"].items())
                    ],
                }
            )
        for offset in range(0, len(bindings), 64):
            invoke(
                "control",
                [
                    {
                        "manifest_sha": checksum,
                        "index": checksum,
                        "action": "bind",
                        "bindings": bindings[offset : offset + 64],
                    }
                ],
            )
        manifests.validate(root, checksum, check_runtime=False)
        checkpoint.check_deadline()
        result = {
            "manifest_sha256": checksum,
            "documents": staged,
            "children": len(value["children"]),
            "binding_count": len(bindings),
            "seconds": time.monotonic() - started,
            "tokenizer_peak_bytes": usage["peak_tree_bytes"],
            "state": "staged_not_activated",
        }
        _write(target / "staging-results.json", canonical(result))
        return result
    finally:
        checkpoint.close()


def activate(root, checksum, *, rollback=False):
    require_approval(root, checksum, "activate")
    value, _ = manifests.validate(root, checksum)
    checkpoint = Checkpoint(
        run_home(root, checksum) / "vectors.sqlite3", checksum, value["limits"], existing_only=True
    )
    try:
        checkpoint.check_deadline()
        result = db.call(
            "control",
            [
                {
                    "action": "rollback" if rollback else "activate",
                    "manifest_sha": checksum,
                    "index": checksum,
                    "authority": authority(value, checksum),
                }
            ],
            deadline=checkpoint.deadline,
        )[0]
        checkpoint.check_deadline()
        return result | {"clinical_retrieval": False}
    finally:
        checkpoint.close()


def smoke(root, checksum):
    require_approval(root, checksum, "retrieval_smoke")
    require_approval(root, checksum, "activate")
    value, _ = manifests.validate(root, checksum)
    from .retrieval import OfflineRequest, OfflineRetrieval

    checkpoint = Checkpoint(
        run_home(root, checksum) / "vectors.sqlite3", checksum, value["limits"], existing_only=True
    )
    results = []
    try:
        checkpoint.check_deadline()
        vectors = checkpoint.existing(value["children"], value)
        for case in value["smoke_queries"]:
            linked = next(
                (
                    b
                    for b in value["bindings"]
                    if b["focus"] == case["focus"] and b["aspect"] in case["aspects"]
                ),
                None,
            )
            if linked is None:
                continue
            query_vector = list(struct.unpack(">384f", vectors[linked["child"]]["data"]))
            for path in ("structured", "dense", "lexical", "hybrid"):
                if time.time() >= checkpoint.deadline:
                    raise KnowledgeError("Smoke verification exceeded execution deadline.")
                with Store(root) as store:
                    service = OfflineRetrieval(
                        root,
                        store,
                        approved_manifest=checksum,
                        embedding=lambda *_, vector=query_vector: vector,
                        read=lambda payload: db.call(
                            "hybrid", [payload], deadline=checkpoint.deadline
                        )[0],
                    )
                    started = time.perf_counter()
                    result = service.run(
                        OfflineRequest(
                            topic=case["focus"],
                            query=case["query"],
                            aspects=tuple(case["aspects"]),
                            path=path,
                            limit=3,
                        )
                    )
                    checkpoint.check_deadline()
                    results.append(
                        {
                            "focus": case["focus"],
                            "path": path,
                            "outcome": result["outcome"],
                            "milliseconds": (time.perf_counter() - started) * 1000,
                        }
                    )
        checkpoint.check_deadline()
        report = {
            "manifest_sha256": checksum,
            "results": results,
            "query_vectors": "existing approved child vectors used as deterministic query fixtures; no new query encodings",
            "semantic_accuracy_metrics": None,
            "clinical_approvals": 0,
        }
        _write(run_home(root, checksum) / "smoke-results.json", canonical(report))
        return report
    finally:
        checkpoint.close()
