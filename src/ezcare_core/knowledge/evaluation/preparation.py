"""Reproducible E4 metadata, exact token budgets and a non-executable proposal."""

import json
import subprocess

from ..benchmark_artifacts import pins, reranker_pin, verify_model
from ..benchmark_dense import PROFILES
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError
from ..selection.execution_manifest import file_hash, python, runtime_identity, source_inputs
from .adapter import COMPARISON_COLLECTIONS
from .authorization import CONTRACT, home, implementation
from .comparisons import BASELINES, planned_queries
from .dataset import adjudication_packet, audit, load_inputs
from .history import E31, original, verify
from .profiling import Profile


def supplementary(suite):
    """Proposed search requests only; no medical answers, facts or labels."""
    forms = (
        "Which passages about {topic} explicitly limit the population? Keep those limits visible.",
        "Locate conflicting source statements about {topic}; preserve uncertainty and original context.",
        "Find evidence about {topic} itself, excluding passages that only mention the term in passing.",
        "Does the indexed source set contain patient-education material about {topic}? Report unavailable if absent.",
        "Which guidance about {topic} is foreign, and what jurisdiction does the source actually state?",
        "Locate wording saying evidence about {topic} is uncertain; preserve any negation.",
        "Find warning context about {topic}; also locate precaution context about {topic}.",
        "Find a source definition for {topic}, keeping the cited population and surrounding qualifications.",
    )
    questions = []
    for part in ("development", "frozen"):
        rows = [
            q for q in suite["questions"] if q["partition"] == part and q["kind"] == "information"
        ]
        for index, base in enumerate(rows):
            questions.append(
                base
                | {
                    "id": "e4-proposed:" + part + ":" + base["focus"],
                    "query": forms[(index + (1 if part == "frozen" else 0)) % len(forms)].format(
                        topic=base["focus"].replace("-", " ")
                    ),
                    "kind": "proposed_natural_language",
                    "judgments": None,
                    "author": "agent_proposal",
                    "medical_truth": False,
                    "approved_for_execution": False,
                }
            )
    return {
        "contract": "ezcare.query-candidates.e4.1",
        "questions": questions,
        "status": "proposals_require_independent_realism_scope_and_source_review",
        "included_in_initial_execution_proposal": False,
    }


def prepare(root, *, tokenize=True):
    target = home(root)
    target.mkdir(parents=True, exist_ok=True)
    profile = Profile()
    historical = original(root)
    reference = json.loads((PROJECT_ROOT / "data/evaluation/e4/e31-reference.json").read_bytes())
    verify(root, reference)
    suite, investigation = load_inputs(root)
    findings = audit(suite, investigation)
    packet = profile.call("source_context", adjudication_packet, root, suite)
    candidates = supplementary(suite)
    tracked = PROJECT_ROOT / "data/evaluation/e4"
    _write(tracked / "dataset-audit.json", canonical(findings))
    _write(tracked / "query-candidates.json", canonical(candidates))
    _write(target / "independent-adjudication.json", canonical(packet))
    questions = suite["questions"]
    pilot = [
        q for q in questions if q["partition"] == "development" and q["kind"] == "warning_signs"
    ]
    remaining = [q for q in questions if q["partition"] == "development" and q not in pilot]
    frozen = [q for q in questions if q["partition"] == "frozen"]
    model_pins = pins()
    for name in ("bge_small", "bge_m3", "qwen3_embedding"):
        profile.call(
            "manifest_validation", verify_model, root, name, model_pins[name], weights=True
        )
    profile.call(
        "manifest_validation", verify_model, root, "minilm_reranker", reranker_pin(), weights=True
    )
    runtime = profile.call("runtime_integrity", runtime_identity)
    _, texts = profile.call("global_authority", source_inputs, root, historical, with_text=True)
    inputs = [{"id": q["id"], "query": q["query"]} for q in questions if q["allowed_sources"]]
    variants = []
    for q in pilot:
        for i, wording in enumerate(planned_queries(q["query"], "multi_query")[1:], 1):
            variants.append({"id": q["id"] + ":multi:" + str(i), "query": wording})
    # Decomposition preparation uses explicit two-intent search requests. They
    # are separate proposals, never silently added to the old 320-question suite.
    decomposed = []
    for q in pilot:
        wording = (
            "Find warning context about "
            + q["focus"].replace("-", " ")
            + "; also locate precaution context about "
            + q["focus"].replace("-", " ")
            + "."
        )
        for i, piece in enumerate(planned_queries(wording, "decomposition")):
            decomposed.append({"id": q["id"] + ":decompose:" + str(i), "query": piece})
    all_inputs = inputs + variants + decomposed
    token_identity = digest(
        canonical(
            {
                "queries": all_inputs,
                "children": [
                    {"id": c["chunk_id"], "sha256": c["text_sha256"]}
                    for c in historical["children"]
                ],
                "models": {
                    name: {"pin": model_pins[name], "profile": PROFILES[name]}
                    for name in ("bge_small", "bge_m3", "qwen3_embedding")
                },
                "runtime": runtime,
                "encoder_sha256": file_hash(
                    PROJECT_ROOT / "src/ezcare_core/knowledge/benchmark_dense.py"
                ),
                "bootstrap_sha256": file_hash(PROJECT_ROOT / "scripts/tokenize_e4.py"),
            }
        )
    )
    token_file = target / "token-counts.json"
    if tokenize:
        result = subprocess.run(
            [str(python()), "-I", "-B", str(PROJECT_ROOT / "scripts/tokenize_e4.py")],
            input=canonical(
                {
                    "data_root": str(root),
                    "query_ids": [q["id"] for q in all_inputs],
                    "queries": [q["query"] for q in all_inputs],
                    "passages": [texts[c["chunk_id"]] for c in historical["children"]],
                }
            ),
            capture_output=True,
            check=False,
            timeout=300,
        )
        if result.returncode:
            _write(target / "tokenizer-failure.txt", result.stderr[-12000:])
            raise KnowledgeError(
                "Offline E4 tokenizer preparation failed; no embeddings generated."
            )
        tokens = json.loads(result.stdout)
        tokens["_input_identity_sha256"] = token_identity
        _write(token_file, canonical(tokens))
    else:
        tokens = json.loads(token_file.read_bytes())
        if tokens.get("_input_identity_sha256") != token_identity:
            raise KnowledgeError(
                "Token counts are stale for these queries, passages, runtime or tokenizer implementation; recount required."
            )

    phases = []

    def phase(
        identity,
        model,
        partition,
        cases,
        methods,
        seconds,
        *,
        new_inputs=None,
        passages=0,
        vector_phase=None,
    ):
        query_inputs = (
            new_inputs
            if new_inputs is not None
            else [{"id": q["id"], "query": q["query"]} for q in cases if q["allowed_sources"]]
        )
        counts = tokens[model]
        operations = ["query_embeddings", "evaluate"] if query_inputs else ["evaluate"]
        if passages:
            operations += ["passage_embeddings", "model_index"]
        limits = {operation: seconds for operation in operations}
        phases.append(
            {
                "id": identity,
                "model": model,
                "partition": partition,
                "methods": list(methods),
                "collections": list(COMPARISON_COLLECTIONS),
                "query_inputs": query_inputs,
                "query_vector_phase": vector_phase or identity,
                "evaluation_questions": cases,
                "query_embedding_count": len(query_inputs),
                "passage_embedding_count": passages,
                "maximum_query_tokens": sum(counts["queries"][q["id"]] for q in query_inputs),
                "maximum_passage_tokens": sum(counts["passages"]) if passages else 0,
                "maximum_query_length": max(
                    (counts["queries"][q["id"]] for q in query_inputs), default=0
                ),
                "maximum_passage_length": max(counts["passages"]) if passages else 0,
                "maximum_seconds": limits,
                "cpu_threads": 4,
                "batch_size": 16,
                "memory_bytes": (2 if model == "bge_small" else 6) * 1024**3,
                "storage_bytes": 64 * 1024**2,
                "new_database_bytes": 0 if not passages else 256 * 1024**2,
                "new_vector_payload_bytes": passages * (8 + 4 * PROFILES[model]["dimension"]),
                "operations": operations,
                "authorization": "not_approved",
                "maximum_retrieval_calls": len([q for q in cases if q["allowed_sources"]])
                * len(methods),
                "unavailable_outputs": sum(not q["allowed_sources"] for q in cases) * len(methods),
                "read_operations": [
                    "fresh source/context/rights/review checks",
                    "existing index state/terms/exact/lexical/context/assert",
                ],
                "write_operations": [
                    "E4-only approval-bound query checkpoints and result/profiling receipts"
                ]
                if not passages
                else [
                    "separately authorized E4-only model vector checkpoint and isolated experimental index; executor implementation review still required"
                ],
                "index_database": "ezcare_e3_experiment" if not passages else "ezcare_e4_" + model,
                "medical_evaluation_gate": "independent source/span/pool and publication leakage adjudication",
                "execution_ready": not passages and methods == BASELINES,
            }
        )

    phase("baseline20", "bge_small", "development", pilot, BASELINES, 21600)
    phase("development140", "bge_small", "development", remaining, BASELINES, 172800)
    phase("frozen160", "bge_small", "frozen", frozen, BASELINES, 172800)
    # Query generation has a separate shorter cap from retrieval evaluation.
    for item in phases:
        item["maximum_seconds"]["query_embeddings"] = 1800 if item["id"] == "baseline20" else 7200
    for model, seconds in (("bge_m3", 21600), ("qwen3_embedding", 43200)):
        phase(
            "model20-" + model, model, "development", pilot, ("dense_exact",), seconds, passages=595
        )
    phase(
        "minilm20",
        "bge_small",
        "development",
        pilot,
        ("minilm",),
        3600,
        new_inputs=[],
        vector_phase="baseline20",
    )
    phases[-1]["maximum_reranker_pairs"] = 400
    phases[-1]["maximum_reranker_pair_tokens"] = 512
    phases[-1]["maximum_reranker_input_tokens"] = 204800
    phases[-1]["reused_query_vector_phases"] = {"baseline20": 20}
    phase(
        "multi20",
        "bge_small",
        "development",
        pilot,
        ("multi_query",),
        7200,
        new_inputs=variants,
        vector_phase="baseline20",
    )
    phases[-1]["maximum_retrieval_calls"] = len(pilot) + len(variants)
    phases[-1]["reused_query_vector_phases"] = {"baseline20": 20}
    phase(
        "corrective20",
        "bge_small",
        "development",
        pilot,
        ("corrective",),
        7200,
        new_inputs=[],
        vector_phase="multi20",
    )
    phases[-1]["maximum_retrieval_calls"] = 40
    phases[-1]["reused_query_vector_phases"] = {"baseline20": 20, "multi20": len(variants)}
    phase(
        "decomposition20",
        "bge_small",
        "development",
        [],
        ("decomposition",),
        10800,
        new_inputs=decomposed,
    )
    phases[-1]["maximum_retrieval_calls"] = len(decomposed)
    phases[-1]["proposed_queries_require_independent_review"] = True
    files = [
        PROJECT_ROOT / "data/evaluation/selection/e3-suite.json",
        tracked / "dataset-audit.json",
        tracked / "query-candidates.json",
    ]
    manifest = {
        "contract": CONTRACT,
        "execution_approved": False,
        "index_access": "read_only_existing_candidate",
        "existing_index": E31,
        "historical_reference_sha256": digest(canonical(reference)),
        "source_authority": historical["inputs"],
        "review_generation": historical["review_generation"],
        "source_identities": historical["sources"],
        "children": historical["children"],
        "context_bindings_sha256": digest(canonical(historical["bindings"])),
        "runtime": runtime,
        "runtime_execution": "reference, CPU float32, fast tokenizer, no truncation, special tokens, four model threads",
        "models": {
            name: {
                "artifact": model_pins[name],
                "profile": PROFILES[name],
                "passage_prefix": "",
                "tokenization": "existing DenseEncoder._prepare; add_special_tokens=True; truncation=False; attention mask; native width",
                "local_artifacts_verified": True,
            }
            for name in ("bge_small", "bge_m3", "qwen3_embedding")
        },
        "reranker": reranker_pin(),
        "dataset_files": [
            {"path": p.relative_to(PROJECT_ROOT).as_posix(), "sha256": file_hash(p)} for p in files
        ],
        "suite_payload_sha256": digest(canonical(suite)),
        "adjudication_packet_sha256": digest(canonical(packet)),
        "token_counts_sha256": file_hash(token_file),
        "phases": phases,
        "candidate_scope": "same exact allowed-source versions/topic/aspects/collections and review mode before ranking; evidence-unit scoring, preserve Layout C gaps",
        "isolation": {
            "patient_data": False,
            "application_access": False,
            "network": False,
            "publisher_requests": 0,
            "provider_calls": 0,
            "model_download_bytes": 0,
            "b2_writes": False,
            "e31_writes": False,
            "clinical_approvals": 0,
            "medical_answers": 0,
            "paid_resources_inr": 0,
        },
        "baseline_first": "Only baseline20 is the initial approval candidate. All later phases need distinct operation receipts after reviewing the preceding result; no automatic continuation or E5.",
        "implementation": implementation(),
    }
    _write(target / "proposal.json", canonical(manifest))
    report = {
        "manifest_sha256": digest(canonical(manifest)),
        "phase_counts": [
            {
                k: p[k]
                for k in (
                    "id",
                    "query_embedding_count",
                    "passage_embedding_count",
                    "maximum_query_tokens",
                    "maximum_passage_tokens",
                    "maximum_retrieval_calls",
                    "execution_ready",
                )
            }
            for p in phases
        ],
        "preparation_profile": profile.report(),
        "embeddings_generated": 0,
        "medical_evaluation_queries": 0,
        "judgments_created": 0,
        "safety_forms": sum(r["priority"] == 0 for r in packet["association_forms"]),
        "dataset_audit": {k: v for k, v in findings.items() if k != "publication_pairs"},
    }
    _write(target / "preparation-results.json", canonical(report))
    return report
