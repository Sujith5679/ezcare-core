from copy import deepcopy

import pytest

from ezcare_core.knowledge.controlled import patient_centric as pc
from ezcare_core.knowledge.registry import KnowledgeError


def grant():
    return {
        "decision": "approved",
        "operations": {
            "internal_retrieval": {
                "status": "allowed",
                "territories": ["IN"],
                "attribution_required": True,
                "rights_basis": "https://example.test/exact-permission",
            },
        },
    }


@pytest.mark.parametrize("operation", pc.OPERATIONS)
def test_unreviewed_or_unknown_operation_denies(operation):
    policy = grant()
    policy["decision"] = "pending"
    assert not pc.permitted(policy, operation, territory="IN", attribution=True)
    assert not pc.permitted({}, operation, territory="IN", attribution=True)


def test_granted_operation_does_not_authorize_other_uses_or_territories():
    policy = grant()
    assert pc.permitted(policy, "internal_retrieval", territory="IN", attribution=True)
    for operation in (
        "generative_rag",
        "embedding",
        "dataset_redistribution",
        "model_training",
        "unknown",
    ):
        assert not pc.permitted(policy, operation, territory="IN", attribution=True)
    assert not pc.permitted(policy, "internal_retrieval", territory="US", attribution=True)
    assert not pc.permitted(policy, "internal_retrieval", territory="IN")


def test_rights_basis_is_required_even_when_granted():
    policy = grant()
    policy["operations"]["internal_retrieval"]["rights_basis"] = ""
    assert not pc.permitted(policy, "internal_retrieval", territory="IN", attribution=True)


def test_catalogue_has_100_unique_topics_and_three_language_requirements():
    topics = pc.validate_topics(pc.manifest("medical-topics.json")["topics"])
    assert len(topics) == 100
    duplicated = [*topics, deepcopy(topics[0])]
    with pytest.raises(KnowledgeError):
        pc.validate_topics(duplicated)


def test_coverage_counts_exact_urls_and_never_infers_aspects():
    topic = deepcopy(pc.manifest("medical-topics.json")["topics"][0])
    topic["candidate_urls"] = ["https://example.test/exact"]
    record = {
        "source_url": "https://example.test/exact",
        "document_id": "publisher:record",
        "source_version": "v1",
        "language": "en",
        "eligible_current_policy": False,
        "metadata_synonyms": [{"value": "Published alias", "provenance": "publisher_synonym"}],
    }
    matrix = pc.coverage(
        [topic], [record, record | {"source_url": "https://example.test/exact-other"}]
    )
    value = matrix[0]
    assert value["languages"]["en"]["candidate_documents"] == ["publisher:record"]
    assert value["languages"]["en"]["availability"] == "restricted_existing"
    assert not value["languages"]["en"]["verified_aspects"]
    assert value["languages"]["hi"]["availability"] == "no_verified_exact_association"
    assert value["verified_synonyms"] == [
        {"name": "Published alias", "document": "publisher:record", "version": "v1"}
    ]


def test_checked_in_rights_have_no_effective_grants():
    rights = pc.manifest("patient-rights.json")
    for source in rights["source_policies"]:
        for operation in pc.OPERATIONS:
            assert not pc.permitted(source, operation, territory="IN", attribution=True)
    assert len(rights["source_policies"]) == 8


def test_acquisition_proposals_require_additional_authorization():
    proposals = pc.manifest("patient-source-proposals.json")
    assert proposals["approval"] == "pending_separate_owner_authorization"
    assert set(proposals["queues"]) == {
        "rights_decision",
        "source_activation",
        "live_acquisition",
        "candidate_quality_review",
        "future_indexing",
    }
    assert all(row["acquisition_gate"] for row in proposals["sources"])


def test_nlm_drafts_are_consolidated_without_any_permission_grant():
    letters = pc.manifest("patient-source-proposals.json")["letters"]
    current = [
        r
        for r in letters
        if r["source"].startswith(("medlineplus_", "nlm_")) and r["status"] == "draft_not_sent"
    ]
    assert len(current) == 1 and current[0]["source"] == "nlm_consolidated"
    assert len(current[0]["collections"]) == 3
    assert current[0]["permission_granted"] is False
