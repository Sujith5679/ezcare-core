"""Exact, owner-requested E3.1 budget proposal; never an execution approval."""

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import KnowledgeError

PREVIOUS = "93c9c15f0ecf8942b4cbaede494dad2851cab0524fea8d4a11bd7f3f4ae1f77e"
HISTORICAL = "7bc8fa30b54d30b6b96b97aac81781bdd1e659941e2c8ed11803f46a09bba327"
LIMITS = {
    "maximum_documents": 124,
    "maximum_children": 595,
    "maximum_embedding_tokens": 138230,
    "cpu_threads": 4,
    "batch_size": 16,
    "wall_time_minutes": 90,
    "maximum_process_memory_bytes": 2147483648,
    "maximum_database_bytes": 268435456,
    "maximum_working_storage_bytes": 536870912,
    "maximum_new_vector_bytes": 918680,
    "maximum_model_download_bytes": 0,
}
AMENDMENT = {
    "contract": "ezcare.resource-budget-amendment.e31.1",
    "previous_executable_sha256": PREVIOUS,
    "historical_preparation_sha256": HISTORICAL,
    "changes": {"wall_time_minutes": {"from": 30, "to": 90}},
    "deadline_policy": "one cumulative deadline; no reset, extension or inherited approval",
}


def check_limits(limits, amendment):
    if canonical(limits) != canonical(LIMITS) or canonical(amendment) != canonical(AMENDMENT):
        raise KnowledgeError("Only the versioned 30-to-90-minute budget amendment is permitted.")


def previous(target, *, preserve=False):
    import json

    path = target / ("executable-manifest-" + PREVIOUS + ".json")
    try:
        raw = (path if path.exists() else target / "executable-manifest.json").read_bytes()
    except OSError:
        raise KnowledgeError("The accepted previous executable artifact is unavailable.") from None
    if digest(raw) != PREVIOUS:
        raise KnowledgeError("The accepted previous executable artifact is missing or changed.")
    value = json.loads(raw)
    if digest(canonical(value)) != PREVIOUS:
        raise KnowledgeError("The accepted previous executable artifact is missing or changed.")
    if not path.exists():
        if not preserve:
            raise KnowledgeError("Preserve the accepted executable before proposing an amendment.")
        _write(path, raw)
    return value


def validate(value, prior, historical):
    check_limits(value["limits"], value.get("resource_budget_amendment"))
    original = LIMITS | {"wall_time_minutes": 30}
    if canonical(prior["limits"]) != canonical(original) or canonical(
        historical["limits"]
    ) != canonical(original):
        raise KnowledgeError("The amendment does not match the accepted original resource limits.")
    changed_metadata = {
        "contract",
        "base_revision",
        "limits",
        "implementation",
        "changed_authorization_dependencies",
        "implementation_dependency_changes",
    }
    for key, expected in prior.items():
        if key not in changed_metadata and canonical(value.get(key)) != canonical(expected):
            raise KnowledgeError(
                "A non-budget execution dependency changed outside this amendment."
            )
