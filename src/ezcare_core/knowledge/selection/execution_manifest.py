"""E3.1 executable proposal. A historical preparation checksum is never approval."""

import hashlib
import json
import stat
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..benchmark_artifacts import pins, verify_model
from ..documents import canonical, digest
from ..eligibility import Eligibility, Scope, permit
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store
from . import execution_budget as budget
from .planning import validate_child

HISTORICAL = "7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327"
CONTRACT = "ezcare.selective-execution.e31.2"
GAPS = {
    "unrepresented_spans": 33,
    "partial_spans": 20,
    "unrepresented_safety_spans": 6,
    "partial_safety_spans": 11,
}
SCOPES = ("embeddings", "stage", "activate", "retrieval_smoke")


def home(root):
    return safe_path(root, "corpus", "selection-e31")


def python():
    return PROJECT_ROOT / "tools/embedding-benchmark/.venv/Scripts/python.exe"


def file_hash(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            result.update(block)
    return result.hexdigest()


def implementation_pins():
    files = set((PROJECT_ROOT / "src/ezcare_core").rglob("*.py"))
    files.update((PROJECT_ROOT / "supabase/migrations").glob("*.sql"))
    files.update((PROJECT_ROOT / "supabase/experiments").glob("*.sql"))
    files.update((PROJECT_ROOT / "supabase/tests").glob("*selection*.sql"))
    files.add(PROJECT_ROOT / "supabase/tests/e31_execution.sql")
    files.add(PROJECT_ROOT / "supabase/tests/e31_budget_v1.sql")
    files.update((PROJECT_ROOT / "data/registry").glob("*.json"))
    for name in (
        "pyproject.toml",
        "uv.lock",
        "tools/embedding-benchmark/pyproject.toml",
        "tools/embedding-benchmark/uv.lock",
        "scripts/run_embedding_benchmark.py",
        "scripts/run_selective_execution.py",
        "supabase/images.lock.json",
        "data/evaluation/selection/e3-suite.json",
    ):
        files.add(PROJECT_ROOT / name)
    return {p.relative_to(PROJECT_ROOT).as_posix(): file_hash(p) for p in sorted(files)}


def runtime_identity():
    code = "import sys,json,importlib.metadata as m;print(json.dumps({'base':sys.base_prefix,'python':sys.version,'packages':{n:m.version(n) for n in ('torch','numpy','transformers','tokenizers','safetensors','onnxruntime','filelock')}}))"
    try:
        probe = subprocess.run(
            [str(python()), "-B", "-c", code], capture_output=True, timeout=30, check=True
        )
        metadata = json.loads(probe.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise KnowledgeError("The pinned local runtime metadata is unavailable.") from None
    roots = {
        "inference": python().parents[1],
        "core_packages": PROJECT_ROOT / ".venv/Lib/site-packages",
    }
    base = Path(metadata.pop("base"))
    roots.update({f"base_{name}": base / name for name in ("Lib", "DLLs")})
    entries = []
    for label, root in roots.items():
        for path in sorted(root.rglob("*")):
            if "__pycache__" in path.parts or path.suffix in {".pyc", ".pyo"}:
                continue
            info = path.stat()
            if stat.S_ISREG(info.st_mode):
                entries.append(
                    (label + "/" + path.relative_to(root).as_posix(), info.st_size, path)
                )
    for path in sorted(base.glob("*.dll")) + sorted(base.glob("python*.exe")):
        entries.append(("base/" + path.name, path.stat().st_size, path))
    native = PROJECT_ROOT / "local-data/b1-native-runtime"
    if native.exists():
        for path in sorted(native.rglob("*.dll")):
            entries.append(
                ("native/" + path.relative_to(native).as_posix(), path.stat().st_size, path)
            )

    def hash_entry(entry):
        name, size, path = entry
        return [name, size, file_hash(path)]

    # Same files, byte hashes, row order and digest; no metadata-only hash cache.
    # Four coarse work queues avoid allocating one Future for each installed file.
    def hash_group(offset):
        return [(index, hash_entry(entries[index])) for index in range(offset, len(entries), 4)]

    with ThreadPoolExecutor(max_workers=4) as pool:
        indexed = [item for group in pool.map(hash_group, range(4)) for item in group]
    rows = [row for _, row in sorted(indexed)]
    return {
        **metadata,
        "file_count": len(rows),
        "installed_bytes": sum(r[1] for r in rows),
        "installed_tree_sha256": digest(canonical(rows)),
        "roots": "Core inference environment, Core packages, base Python stdlib/DLLs and existing Core-local native DLLs; bytecode excluded; worker disables bytecode writes",
    }


def source_inputs(root, preparation, *, with_text=False, documents=None):
    """Check all canonical references and construct exact per-association dependencies."""
    texts = {}
    bindings = []
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        queue = store.queue()
        if digest(canonical(queue)) != preparation["review_generation"]:
            raise KnowledgeError("The structured review/lifecycle generation changed.")
        by_evidence = {}
        for row in queue:
            by_evidence.setdefault(row["evidence"], []).append(row)
        with Authority(root, meta["inputs"]["a4"]) as access:
            sources = {
                row["source"]["document_id"]: row
                for row in preparation["sources"]
                if documents is None or row["source"]["document_id"] in documents
            }
            loaded = {}
            evidence_cache = {}
            inspected = set()
            for row in sources.values():
                document, finding, _, safe = access.load(row["source"], row["quality_hash"])
                loaded[row["source"]["document_id"]] = safe
                docid = row["source"]["document_id"]
                if "database_sections" in preparation:
                    for ordinal, sha in preparation["database_sections"][docid].items():
                        if int(ordinal) not in safe or digest(safe[int(ordinal)].encode()) != sha:
                            raise KnowledgeError(
                                "An executable database section is outside current permitted content."
                            )
                    expected = {
                        "title": document["title"]
                        if finding["eligibility"] == "offline_synthetic_evaluation"
                        else "",
                        "evidence": finding["evidence"]["publication_type"],
                        "jurisdiction": document["jurisdiction"],
                        "specialty": "unassessed",
                        "source": row["source"]["source"],
                        "collections": sorted(
                            c
                            for c in row["collections"]
                            if c
                            in {"clinical_guidelines", "medical_references", "biomedical_research"}
                        ),
                    }
                    if preparation["database_documents"][docid] != expected:
                        raise KnowledgeError(
                            "Executable source classification/provenance metadata changed."
                        )
            for child in preparation["children"]:
                if child["document_id"] not in sources:
                    continue
                source = sources[child["document_id"]]
                safe = loaded[child["document_id"]]
                validate_child(child, source["source"], safe)
                if with_text:
                    texts[child["chunk_id"]] = safe[child["section"]][child["start"] : child["end"]]
                for required in child["required_context"]:
                    identity = required["evidence"]
                    if identity not in evidence_cache:
                        evidence_cache[identity] = store.evidence(identity)
                    r, lifecycle, revision = evidence_cache[identity]
                    if (
                        r.source.document_id != child["document_id"]
                        or r.source.source_version != child["source_version"]
                        or r.section != child["section"]
                        or r.start >= child["end"]
                        or r.end <= child["start"]
                        or required["sections"] != r.context.section_hashes
                    ):
                        raise KnowledgeError(
                            "A child/evidence/context binding disagrees with its source."
                        )
                    for association in by_evidence[r.id]:
                        permit(r, association["decision"], lifecycle, Scope(operation="index_plan"))
                        if identity not in inspected:
                            Eligibility(access).check(
                                r,
                                association["decision"],
                                lifecycle,
                                scope=Scope(operation="index_plan"),
                            )
                            inspected.add(identity)
                        bindings.append(
                            {
                                "child": child["chunk_id"],
                                "association": association["id"],
                                "evidence": r.id,
                                "revision": revision,
                                "focus": association["focus"],
                                "aspect": association["aspect"],
                                "decision": association["decision"],
                                "lifecycle": lifecycle,
                                "section": r.section,
                                "start": r.start,
                                "end": r.end,
                                "span_sha256": r.span_hash,
                                "context": r.context.section_hashes,
                                "clinical_review": "pending",
                            }
                        )
        with Authority(root, meta["inputs"]["a4"]) as final:
            for row in sources.values():
                final.load(row["source"], row["quality_hash"])
    with Store(root) as fresh:
        if digest(canonical(fresh.queue())) != preparation["review_generation"]:
            raise KnowledgeError("Review state changed during source validation.")
    return sorted(bindings, key=lambda b: (b["child"], b["association"])), texts


def prepare(root):
    target = home(root)
    target.mkdir(parents=True, exist_ok=True)
    previous = budget.previous(target, preserve=True)
    original = (safe_path(root, "corpus", "selection-e3", "manifest.json")).read_bytes()
    prior = json.loads(original)
    if digest(canonical(prior)) != HISTORICAL:
        raise KnowledgeError("E3.1 requires the exact accepted historical preparation manifest.")
    history = target / "historical-preparation.json"
    if history.exists() and history.read_bytes() != original:
        raise KnowledgeError("The preserved preparation artifact changed.")
    if not history.exists():
        _write(history, original)
    bindings, _ = source_inputs(root, prior)
    verify_model(root, "bge_small", pins()["bge_small"], weights=True)
    value = {
        "contract": CONTRACT,
        "base_revision": "f2da1e8",
        "historical_preparation_sha256": HISTORICAL,
        "dataset": "medical_candidate",
        "namespace": "ezcare_e3_experiment",
        "mode": "offline_candidate",
        "sources": prior["sources"],
        "children": prior["children"],
        "bindings": bindings,
        "inputs": prior["inputs"],
        "review_generation": prior["review_generation"],
        "layout": prior["layout"],
        "model": prior["model"],
        "tokenizer": prior["tokenizer"],
        "limits": prior["limits"] | {"wall_time_minutes": 90},
        "resource_budget_amendment": budget.AMENDMENT,
        "gaps": GAPS,
        "implementation": implementation_pins(),
        "runtime": runtime_identity(),
        "execution_validation_policy": {
            "runtime": "complete byte hashes in worker before and after every medical batch; parent verifies receipts and whole-run boundary hashes",
            "runtime_hash_workers": 4,
            "batch_order": "document_id then chunk_id; same approved child identities and batch-size cap",
            "source": "fresh complete batch document/context closure in worker and parent before/after every batch; fresh document closure before every staged write; full cohort execution/stage boundary checks; global authority/review generation checked every time",
            "cache": "request-local source deduplication only; no persistent authority or runtime hash cache",
        },
        "required_approval_scopes": list(SCOPES),
        "authorization": "pending_exact_owner_approval",
        "clinical_retrieval": False,
        "network_access": False,
        "model_downloads": False,
        "smoke_queries": [
            {"focus": "fever", "query": "fever", "aspects": ["precautions"]},
            {"focus": "asthma", "query": "asthma", "aspects": ["warning_signs"]},
        ],
        "changed_authorization_dependencies": [
            "versioned resource budget amendment: only cumulative deadline 30 to 90 minutes; no inherited authorization or checkpoint",
            "post-validation, staging, activation and final-smoke deadline enforcement",
            "equivalent complete runtime byte hashes with four hashing workers",
            "deterministic source-local batch order without changing the approved cohort or vector/token caps",
            "worker runtime checks before/after each batch with verified parent receipts",
            "request-local source deduplication and complete batch/staging dependency closures; fresh global generation and full cohort boundary checks retained",
            "new bounded executor, checkpoint and resource monitor",
            "complete Core/knowledge/authority/retrieval/CLI and dependency-lock pins",
            "installed inference/Core-package/base-Python/native-runtime tree digest",
            "new experiment database schema and approval controls",
            "topic and association filters before ranking; association-specific context sets",
            "exact association/revision/span/context bindings; source cohort/layout/model and non-deadline caps unchanged",
        ],
    }
    from .execution import input_identity

    value["embedding_inputs"] = {c["chunk_id"]: input_identity(value, c) for c in value["children"]}
    sections = {}
    with Store(root) as store:
        for row in store.db.execute("select id from evidence order by id"):
            record, _, _ = store.evidence(row[0])
            sections.setdefault(record.source.document_id, {}).update(record.context.section_hashes)
    for c in value["children"]:
        sections[c["document_id"]][str(c["section"])] = next(
            s["sections"][str(c["section"])]
            for s in value["sources"]
            if s["source"]["document_id"] == c["document_id"]
        )
    value["database_sections"] = sections
    value["database_layout_id"] = digest(canonical(["e31-layout", value["layout"]]))
    value["database_documents"] = {}
    with Authority(root, value["inputs"]["a4"]) as access:
        for source in value["sources"]:
            document, finding, _, _ = access.load(source["source"], source["quality_hash"])
            value["database_documents"][source["source"]["document_id"]] = {
                "title": document["title"]
                if finding["eligibility"] == "offline_synthetic_evaluation"
                else "",
                "evidence": finding["evidence"]["publication_type"],
                "jurisdiction": document["jurisdiction"],
                "specialty": "unassessed",
                "source": source["source"]["source"],
                "collections": sorted(
                    c
                    for c in source["collections"]
                    if c in {"clinical_guidelines", "medical_references", "biomedical_research"}
                ),
            }
    value["database_targets"] = [
        {
            "doc": s["source"]["document_id"],
            "id": digest(
                canonical(
                    [s["source"]["document_id"], s["source"]["source_version"], s["quality_hash"]]
                )
            ),
            "version": s["source"]["source_version"],
            "finding": s["quality_hash"],
            "sections": len(sections[s["source"]["document_id"]]),
            "children": sum(
                c["document_id"] == s["source"]["document_id"] for c in value["children"]
            ),
        }
        for s in value["sources"]
    ]
    old_pins = prior["implementation"]
    value["implementation_dependency_changes"] = {
        "added": sorted(set(value["implementation"]) - set(old_pins)),
        "removed": sorted(set(old_pins) - set(value["implementation"])),
        "modified": {
            name: {"before": old_pins[name], "after": newhash}
            for name, newhash in value["implementation"].items()
            if name in old_pins and old_pins[name] != newhash
        },
    }
    value["budget_amendment_implementation_changes"] = {
        "added": sorted(set(value["implementation"]) - set(previous["implementation"])),
        "removed": sorted(set(previous["implementation"]) - set(value["implementation"])),
        "modified": {
            name: {"before": previous["implementation"][name], "after": sha}
            for name, sha in value["implementation"].items()
            if name in previous["implementation"] and previous["implementation"][name] != sha
        },
    }
    budget.validate(value, previous, prior)
    checksum = digest(canonical(value))
    _write(target / "executable-manifest.json", canonical(value))
    report = {
        "manifest_sha256": checksum,
        "authorization": "not_approved",
        "resource_budget_amendment": budget.AMENDMENT,
        "budget_amendment_implementation_changes": value["budget_amendment_implementation_changes"],
        "source_documents": len(value["sources"]),
        "searchable_documents": len({c["document_id"] for c in value["children"]}),
        "child_embeddings": len(value["children"]),
        "input_tokens": sum(c["tokens"] for c in value["children"]),
        "association_bindings": len(bindings),
        "limits": value["limits"],
        "gaps": GAPS,
        "changed_authorization_dependencies": value["changed_authorization_dependencies"],
        "implementation_dependency_changes": value["implementation_dependency_changes"],
    }
    _write(target / "executable-report.json", canonical(report))
    return report


def validate(root, expected, *, check_runtime=True, with_text=False, documents=None):
    value = json.loads((home(root) / "executable-manifest.json").read_bytes())
    if (
        digest(canonical(value)) != expected
        or value["contract"] != CONTRACT
        or value["historical_preparation_sha256"] != HISTORICAL
        or value["mode"] != "offline_candidate"
        or value["authorization"] != "pending_exact_owner_approval"
        or value["clinical_retrieval"] is not False
        or value.get("network_access") is not False
        or value.get("model_downloads") is not False
        or value.get("dataset") != "medical_candidate"
        or value.get("namespace") != "ezcare_e3_experiment"
        or value.get("required_approval_scopes") != list(SCOPES)
        or value["implementation"] != implementation_pins()
    ):
        raise KnowledgeError(
            "Executable manifest/code pins changed or scope is invalid; fresh owner approval is required."
        )
    historical = json.loads((home(root) / "historical-preparation.json").read_bytes())
    if digest(canonical(historical)) != HISTORICAL:
        raise KnowledgeError("Historical preparation integrity failed.")
    for key in (
        "sources",
        "children",
        "layout",
        "model",
        "tokenizer",
        "inputs",
        "review_generation",
    ):
        if value[key] != historical[key]:
            raise KnowledgeError("Executable geometry/model/limits exceed the accepted proposal.")
    budget.validate(value, budget.previous(home(root)), historical)
    if (
        value["gaps"] != GAPS
        or len(value["children"]) != 595
        or sum(c["tokens"] for c in value["children"]) != 138230
    ):
        raise KnowledgeError("Protected coverage or computation budget changed.")
    verify_model(root, "bge_small", pins()["bge_small"], weights=True)
    if value["model"]["artifacts"] != [pins()["bge_small"]]:
        raise KnowledgeError("The approved model registry pin changed.")
    if check_runtime and value["runtime"] != runtime_identity():
        raise KnowledgeError(
            "Installed runtime dependencies changed; fresh manifest approval is required."
        )
    if documents is not None and (
        not documents or set(documents) - {s["source"]["document_id"] for s in value["sources"]}
    ):
        raise KnowledgeError("Source-validation closure is outside the executable cohort.")
    bindings, texts = source_inputs(root, value, with_text=with_text, documents=documents)
    child_ids = {
        c["chunk_id"]
        for c in value["children"]
        if documents is None or c["document_id"] in documents
    }
    expected_bindings = [b for b in value["bindings"] if b["child"] in child_ids]
    if bindings != expected_bindings:
        raise KnowledgeError("Association-specific source context changed.")
    from .execution import input_identity

    if value["embedding_inputs"] != {
        c["chunk_id"]: input_identity(value, c) for c in value["children"]
    }:
        raise KnowledgeError("Embedding input identities changed.")
    return value, texts
