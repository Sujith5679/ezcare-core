"""E4 approvals bind new code/data and an independent absolute budget.

No E3.1 receipt, checkpoint or expired deadline is accepted here. Preparation
does not create an approval. Each phase and operation needs a distinct receipt.
"""

import json
import math
import time

from ..documents import canonical, digest
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from ..selection.execution_manifest import file_hash, implementation_pins
from .history import original, verify

CONTRACT = "ezcare.retrieval-evaluation.e4.2"
OPERATIONS = {"query_embeddings", "evaluate", "passage_embeddings", "model_index"}


def home(root):
    return safe_path(root, "corpus", "evaluation-e4")


def implementation():
    files = implementation_pins()
    extra = list((PROJECT_ROOT / "data/evaluation/e4").glob("*.json"))
    extra += list((PROJECT_ROOT / "scripts").glob("*e4*.py"))
    extra += list((PROJECT_ROOT / "tests").glob("test_retrieval_evaluation*.py"))
    files.update({p.relative_to(PROJECT_ROOT).as_posix(): file_hash(p) for p in extra})
    return dict(sorted(files.items()))


def proposal(root, checksum):
    if (
        not isinstance(checksum, str)
        or len(checksum) != 64
        or any(c not in "0123456789abcdef" for c in checksum)
    ):
        raise KnowledgeError("Invalid E4 proposal checksum.")
    versioned = home(root) / ("proposal-" + checksum + ".json")
    return json.loads(
        (versioned if versioned.is_file() else home(root) / "proposal.json").read_bytes()
    )


def validate(root, expected, *, check_runtime=True, profile=None):
    from ..benchmark_artifacts import pins, reranker_pin, verify_model
    from ..benchmark_dense import PROFILES
    from ..selection.execution_manifest import runtime_identity, source_inputs

    def measured(name, function, *args, **kwargs):
        return (
            profile.call(name, function, *args, **kwargs) if profile else function(*args, **kwargs)
        )

    value = proposal(root, expected)
    if (
        digest(canonical(value)) != expected
        or value.get("contract") != CONTRACT
        or value.get("implementation") != implementation()
        or value.get("index_access") != "read_only_existing_candidate"
        or value.get("execution_approved") is not False
    ):
        raise KnowledgeError(
            "E4 proposal/checksum/implementation changed; separate approval required."
        )
    reference = json.loads((PROJECT_ROOT / "data/evaluation/e4/e31-reference.json").read_bytes())
    verify(root, reference)
    old = original(root)
    if value["historical_reference_sha256"] != digest(canonical(reference)):
        raise KnowledgeError("E4 historical reference changed.")
    if (
        old["review_generation"] != value["review_generation"]
        or old["inputs"] != value["source_authority"]
    ):
        raise KnowledgeError("E4 source/review identity changed.")
    if (
        value["existing_index"] != reference["executable_sha256"]
        or value["source_identities"] != old["sources"]
        or value["children"] != old["children"]
        or value["context_bindings_sha256"] != digest(canonical(old["bindings"]))
    ):
        raise KnowledgeError("E4 index/source/context identity changed.")
    if file_hash(home(root) / value["token_counts_file"]) != value["token_counts_sha256"]:
        raise KnowledgeError("E4 review packet or exact token budget changed.")
    historical = home(root) / ("proposal-" + value["historical_proposal_sha256"] + ".json")
    if file_hash(historical) != value["historical_proposal_sha256"]:
        raise KnowledgeError("Historical E4 proposal changed.")
    for artifact in value["dataset_files"]:
        if file_hash(PROJECT_ROOT / artifact["path"]) != artifact["sha256"]:
            raise KnowledgeError("Evaluation dataset changed.")
    if check_runtime and measured("runtime_integrity", runtime_identity) != value["runtime"]:
        raise KnowledgeError("Installed model runtime changed.")
    # This reuses source/context validation only, never E3.1 execution approval.
    bindings, _ = measured("global_authority", source_inputs, root, old)
    if bindings != old["bindings"]:
        raise KnowledgeError("Experimental source/context bindings changed.")
    for name, model in value["models"].items():
        if model["artifact"] != pins()[name] or model["profile"] != PROFILES[name]:
            raise KnowledgeError("Model registry changed.")
        # Fresh full bytes, local-only; no downloads or optional runtime substitution.
        measured("manifest_validation", verify_model, root, name, model["artifact"], weights=True)
    if value["reranker"] != reranker_pin():
        raise KnowledgeError("Reranker pin changed.")
    measured(
        "manifest_validation",
        verify_model,
        root,
        "minilm_reranker",
        value["reranker"],
        weights=True,
    )
    if "continuation" in value:
        from .continuation import verify_origin

        verify_origin(root, value)
    return value


def require_receipt(root, manifest, expected, phase_id, operation, *, now=None):
    if operation not in OPERATIONS:
        raise KnowledgeError("Unsupported E4 operation.")
    if digest(canonical(manifest)) != expected or manifest.get("contract") != CONTRACT:
        raise KnowledgeError("Wrong E4 manifest identity.")
    phase = next((p for p in manifest["phases"] if p["id"] == phase_id), None)
    if phase is None or operation not in phase["operations"]:
        raise KnowledgeError("Operation outside the exact E4 phase.")
    path = home(root) / ("approval-" + expected + "-" + phase_id + "-" + operation + ".json")
    try:
        receipt = json.loads(path.read_bytes())
    except (ValueError, OSError):
        raise KnowledgeError("Separate explicit E4 owner approval is missing.") from None
    started, deadline = receipt.get("started_at_epoch"), receipt.get("deadline_epoch")
    current = time.time() if now is None else now
    if (
        receipt.get("contract") != "ezcare.e4-owner-approval.1"
        or receipt.get("manifest_sha256") != expected
        or receipt.get("phase") != phase_id
        or receipt.get("operation") != operation
        or receipt.get("owner_confirmed") is not True
        or receipt.get("actor") != "local_owner"
        or any(
            isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
            for v in (started, deadline)
        )
        or not started <= current < deadline
        or not 0 < deadline - started <= phase["maximum_seconds"][operation]
    ):
        raise KnowledgeError("E4 authorization identity, scope or absolute deadline is invalid.")
    return receipt, phase


def medical_evaluation_gate(adjudication):
    if (
        not adjudication
        or adjudication.get("origin") != "independent"
        or adjudication.get("leakage_review") != "independently_cleared"
        or not adjudication.get("reviewer")
        or not adjudication.get("receipt_sha256")
    ):
        raise KnowledgeError(
            "Independent dataset/leakage adjudication is required before medical evaluation."
        )
