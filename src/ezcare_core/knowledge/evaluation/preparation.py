"""One small functional experiment; no labels, embeddings, indexing or query execution."""

import json
import subprocess

from ..benchmark_artifacts import pins, reranker_pin, verify_model
from ..benchmark_dense import PROFILES
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from ..selection.execution_manifest import file_hash, python, runtime_identity, source_inputs
from ..structured.contracts import ASPECTS
from .adapter import COMPARISON_COLLECTIONS
from .authorization import CONTRACT, home, implementation
from .comparisons import ABLATIONS, BASELINES, planned_queries
from .dataset import load_inputs, validate_partition
from .history import E31, original, verify
from .preflight import inspect_database

HISTORICAL = "4923f7eb55ec2a3a440dcad8651276e5b12f6a93c38369bff8260a6922918549"
PROMPTS = (
    (
        "fever",
        "Find warning and precaution passages about fever, retaining the source population and uncertainty.",
    ),
    ("asthma", "Locate sources about asthma that state limitations or qualifications."),
    (
        "headache",
        "Find source evidence about headache, including any stated population restrictions.",
    ),
    (
        "diabetes",
        "Find definition passages about diabetes; also locate precaution passages about diabetes.",
    ),
)


def prepare(root, *, tokenize=True):
    target = home(root)
    target.mkdir(parents=True, exist_ok=True)
    history = target / ("proposal-" + HISTORICAL + ".json")
    if not history.exists():
        raw = (target / "proposal.json").read_bytes()
        if digest(raw) != HISTORICAL:
            raise KnowledgeError("The historical E4 proposal must be preserved first.")
        _write(history, raw)
    if file_hash(history) != HISTORICAL:
        raise KnowledgeError("Historical E4 proposal changed.")
    old = original(root)
    refpath = PROJECT_ROOT / "data/evaluation/e4/e31-reference.json"
    reference = json.loads(refpath.read_bytes())
    verify(root, reference)
    inherited, _ = load_inputs(root)
    allowed = sorted(d for d, p in inherited["source_partition"].items() if p == "development")
    versions = {s["source"]["document_id"]: s["source"]["source_version"] for s in old["sources"]}
    children = {c["chunk_id"]: c for c in old["children"]}
    methods = BASELINES + ABLATIONS
    cases = []
    for focus, query in (*PROMPTS, ("constipation", ""), ("dehydration", "")):
        aspects = ASPECTS if query else ("warning_signs",)
        bindings = [
            b
            for b in old["bindings"]
            if b["focus"] == focus
            and b["aspect"] in aspects
            and children[b["child"]]["document_id"] in allowed
        ]
        variants = (
            list(dict.fromkeys(v for method in methods for v in planned_queries(query, method)))
            if query
            else []
        )
        cases.append(
            {
                "id": "engineering:" + focus,
                "focus": focus,
                "kind": "engineering_search" if query else "index_gap_control",
                "query": query,
                "variants": variants,
                "aspects": list(aspects),
                "partition": "development",
                "allowed_sources": allowed,
                "source_versions": {d: versions[d] for d in allowed},
                "indexed_units": len({b["evidence"] for b in bindings}),
                "indexed_children": len({b["child"] for b in bindings}),
                "judgments": None,
            }
        )
    if any(q["indexed_units"] == 0 for q in cases[:4]) or any(
        q["indexed_units"] != 0 for q in cases[4:]
    ):
        raise KnowledgeError("Declared functional/search and index-gap control scopes changed.")
    suite = {
        "contract": "ezcare.functional-cases.e4.1",
        "source_partition": inherited["source_partition"],
        "source_families": inherited["source_families"],
        "questions": cases,
        "purpose": "Nonclinical engineering behavior only; no medical relevance or clinical claims.",
    }
    validate_partition(suite)
    suitepath = PROJECT_ROOT / "data/evaluation/e4/engineering-cases.json"
    _write(suitepath, canonical(suite))
    queries = [
        {"id": "query-" + digest(q.encode())[:16], "query": q}
        for q in sorted({v for case in cases for v in case["variants"]})
    ]
    entry = pins()["bge_small"]
    verify_model(root, "bge_small", entry, weights=True)
    verify_model(root, "minilm_reranker", reranker_pin(), weights=True)
    runtime = runtime_identity()
    bindings, _ = source_inputs(root, old)
    if bindings != old["bindings"]:
        raise KnowledgeError("Current source/context/review bindings changed.")
    token_file = target / "engineering-token-counts.json"
    identity = digest(
        canonical(
            [
                queries,
                entry,
                PROFILES["bge_small"],
                runtime,
                file_hash(PROJECT_ROOT / "src/ezcare_core/knowledge/benchmark_dense.py"),
                file_hash(PROJECT_ROOT / "scripts/tokenize_e4.py"),
            ]
        )
    )
    if tokenize:
        result = subprocess.run(
            [str(python()), "-I", "-B", str(PROJECT_ROOT / "scripts/tokenize_e4.py")],
            input=canonical(
                {
                    "data_root": str(root),
                    "models": ["bge_small"],
                    "query_ids": [q["id"] for q in queries],
                    "queries": [q["query"] for q in queries],
                    "passages": [],
                }
            ),
            capture_output=True,
            timeout=120,
            check=False,
        )
        if result.returncode:
            raise KnowledgeError("Functional query tokenization failed; no vectors generated.")
        tokens = json.loads(result.stdout)
        tokens["input_sha256"] = identity
        _write(token_file, canonical(tokens))
    else:
        tokens = json.loads(token_file.read_bytes())
        if tokens.get("input_sha256") != identity:
            raise KnowledgeError("Query tokens are stale; recount required.")
    for q in queries:
        q["tokens"] = tokens["bge_small"]["queries"][q["id"]]
    phase = {
        "id": "engineering6",
        "purpose": "engineering_functional",
        "model": "bge_small",
        "partition": "development",
        "evaluation_questions": cases,
        "query_inputs": queries,
        "query_vector_phase": "engineering6",
        "query_embedding_count": len(queries),
        "passage_embedding_count": 0,
        "maximum_query_tokens": sum(q["tokens"] for q in queries),
        "maximum_query_length": max(q["tokens"] for q in queries),
        "methods": list(methods),
        "collections": list(COMPARISON_COLLECTIONS),
        "top_k": 5,
        "candidate_depth": 100,
        "context_characters": 32000,
        "cpu_threads": 4,
        "batch_size": 16,
        "memory_bytes": 2 * 1024**3,
        "storage_bytes": 64 * 1024**2,
        "new_database_bytes": 0,
        "new_vector_payload_bytes": 0,
        "operations": ["query_embeddings", "evaluate"],
        "maximum_seconds": {"query_embeddings": 1800, "evaluate": 1800},
        "shared_deadline": True,
        "maximum_retrieval_calls": sum(
            len(planned_queries(q["query"], m)) for q in cases[:4] for m in methods
        ),
        "maximum_reranker_pairs": 80,
        "execution_ready": True,
        "authorization": "not_approved",
    }
    proof = inspect_database(root)
    m = {
        "contract": CONTRACT,
        "execution_approved": False,
        "index_access": "read_only_existing_candidate",
        "existing_index": E31,
        "historical_proposal_sha256": HISTORICAL,
        "historical_reference_sha256": digest(canonical(reference)),
        "source_authority": old["inputs"],
        "review_generation": old["review_generation"],
        "source_identities": old["sources"],
        "children": old["children"],
        "context_bindings_sha256": digest(canonical(old["bindings"])),
        "runtime": runtime,
        "models": {"bge_small": {"artifact": entry, "profile": PROFILES["bge_small"]}},
        "reranker": reranker_pin(),
        "suite_file": suitepath.relative_to(PROJECT_ROOT).as_posix(),
        "suite_payload_sha256": digest(canonical(suite)),
        "dataset_files": [
            {"path": suitepath.relative_to(PROJECT_ROOT).as_posix(), "sha256": file_hash(suitepath)}
        ],
        "token_counts_file": token_file.name,
        "token_counts_sha256": file_hash(token_file),
        "database_proof": proof,
        "phases": [phase],
        "isolation": {
            "network": False,
            "model_downloads": False,
            "provider_calls": False,
            "patient_access": False,
            "b2_or_e31_writes": False,
            "clinical_approvals": 0,
            "medical_accuracy_scoring": False,
        },
        "implementation": implementation(),
    }
    _write(target / "proposal.json", canonical(m))
    report = {
        "manifest_sha256": digest(canonical(m)),
        "purpose": phase["purpose"],
        "query_vectors_proposed": len(queries),
        "query_tokens": phase["maximum_query_tokens"],
        "passage_vectors": 0,
        "cases": len(cases),
        "method_records": len(cases) * len(methods),
        "maximum_retrieval_calls": phase["maximum_retrieval_calls"],
        "maximum_reranker_pairs": 80,
        "actual_embeddings_generated": 0,
        "actual_corpus_queries": 0,
        "independent_labels_created": 0,
    }
    _write(target / "engineering-preparation.json", canonical(report))
    return report
