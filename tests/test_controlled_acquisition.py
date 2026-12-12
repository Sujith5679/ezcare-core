import asyncio
from dataclasses import replace
from time import perf_counter

import pytest
from ezcare_gateway import ProviderResult

from ezcare_core.knowledge.controlled import cli, gateway_fixture, workflow
from ezcare_core.knowledge.controlled.cli import fixture_maintenance, inspect_approved
from ezcare_core.knowledge.controlled.contracts import Gap, Limits, from_retrieval
from ezcare_core.knowledge.controlled.fixtures import details
from ezcare_core.knowledge.controlled.policy import capability, validate_destination
from ezcare_core.knowledge.controlled.store import Store
from ezcare_core.knowledge.controlled.worker import guard, inspect
from ezcare_core.knowledge.controlled.worker_client import Interrupted, run_worker
from ezcare_core.knowledge.registry import KnowledgeError

TOPIC = Gap("fixture-education", "patient_education", "patient_education")
URL = "https://example.test/exact"
PEER = "93.184.216.34"


def fixture_run(root, store, name, *, worker=None, limits=None, resume=True):
    def inspect_fixture(root, item, **_kwargs):
        return inspect(root, item)

    return workflow.execute(
        TOPIC,
        workflow.Execution(
            root,
            store,
            limits or Limits(),
            fixture_names=(name,),
            resume=resume,
            worker=worker or inspect_fixture,
        ),
    )


def test_d_gap_keeps_only_allowlisted_metadata(tmp_path):
    payload = {
        "outcome": "insufficient_evidence",
        "request_id": "private-person-id",
        "query": "private-query-text",
        "evidence": [{"text": "private-report-text"}],
        "gaps": [{"code": "unavailable_collection", "raw": "private-gap-context"}],
    }
    req = from_retrieval(payload, topic="glaucoma", collection="patient_education")
    assert req.category == "collection"
    with Store(tmp_path) as store:
        assert store.ensure_gap(req) is False
        assert store.ensure_gap(req) is True
        assert store.gap(req.id)["visits"] == 2
        assert "private-" not in str(store.gap(req.id))
    with pytest.raises(KnowledgeError):
        from_retrieval(payload, topic="raw private question", collection="patient_education")


def test_language_stop_from_d_is_retained_as_a_taxonomy_signal():
    req = from_retrieval(
        {"outcome": "unsupported_scope", "gaps": [], "stop_reason": "language_support_unverified"},
        topic="glaucoma",
        collection="patient_education",
        language="ta",
    )
    assert (req.category, req.signal) == ("language", "language_support_unverified")


def test_source_policy_carries_retained_authority_only():
    rows = capability("nursing-fundamentals", "en", "international")
    by_name = {row["source"]: row for row in rows}
    assert by_name["ncbi_bookshelf"]["registry_enabled"]
    assert by_name["ahrq"]["disposition"] == "global_permission_unresolved"
    assert all(row["live_requests_authorized"] == 0 for row in rows)


@pytest.mark.parametrize(
    ("url", "answers", "peer", "redirected"),
    [
        ("https://other.example.test/exact", [PEER], PEER, False),
        (URL, ["10.0.0.1"], "10.0.0.1", False),
        (URL, ["127.0.0.1"], "127.0.0.1", False),
        (URL, ["::1"], "::1", False),
        (URL, ["169.254.169.254"], "169.254.169.254", False),
        (URL, [PEER, "127.0.0.1"], PEER, False),
        (URL, [PEER], "93.184.216.35", False),
        (URL, [PEER], PEER, True),
        ("http://example.test/exact", [PEER], PEER, False),
        ("https://user@example.test/exact", [PEER], PEER, False),
        ("https://example.test/exact#fragment", [PEER], PEER, False),
    ],
)
def test_offline_destination_rejects_untrusted_address_or_route(url, answers, peer, redirected):
    with pytest.raises(KnowledgeError):
        validate_destination(url, URL, addresses=answers, peer=peer, redirected=redirected)


def test_pinned_public_destination_is_only_a_policy_decision():
    assert validate_destination(URL, URL, addresses=[PEER], peer=PEER) is None
    with pytest.raises(KnowledgeError):
        validate_destination(
            "https://10.0.0.1/exact", "https://10.0.0.1/exact", addresses=[PEER], peer=PEER
        )


def test_worker_audit_policy_refuses_network_subprocess_and_writes():
    for event in ("socket.__new__", "socket.getaddrinfo", "subprocess.Popen"):
        with pytest.raises(PermissionError):
            guard(event, ())
    with pytest.raises(PermissionError):
        guard("open", ("synthetic.txt", "w", 1))


@pytest.mark.parametrize(
    ("name", "state"),
    [
        ("eligible", "eligible_for_offline_review"),
        ("rights", "rights_review_required"),
        ("unsafe-xml", "quarantined"),
        ("archive", "quarantined"),
        ("executable", "quarantined"),
        ("integrity", "quarantined"),
        ("privacy", "privacy_review_required"),
        ("instruction", "quarantined"),
        ("withdrawn", "withdrawn"),
        ("correction", "quality_review_required"),
    ],
)
def test_fixture_graph_states_and_preview_boundary(tmp_path, name, state):
    with Store(tmp_path, fixture=True) as store:
        outcome = fixture_run(tmp_path, store, name)
        row = outcome["candidates"][0]
        assert row["state"] == state
        assert outcome["budget"]["live_requests"] == outcome["budget"]["downloaded_bytes"] == 0
        if state == "eligible_for_offline_review":
            assert row["finding"]["quality_pipeline"] == "a4.1"
            assert row["finding"]["clinical_review"] == "pending"
        else:
            with pytest.raises(KnowledgeError):
                inspect_approved(tmp_path, row, mode="preview")
        if name in {"rights", "withdrawn"}:
            assert outcome["budget"]["artifact_bytes"] == 0


def test_confirmed_review_cannot_override_unverified_rights(tmp_path):
    with Store(tmp_path, fixture=True) as store:
        row = fixture_run(tmp_path, store, "rights")["candidates"][0]
        with pytest.raises(KnowledgeError):
            store.review(row["id"], "approve-offline-review", "technical_review", confirmed=True)
        assert store.candidate(row["id"])["state"] == "rights_review_required"


def test_retained_preview_needs_current_eligible_canonical_duplicate(tmp_path, monkeypatch):
    candidate = replace(details("eligible")[0], source="ncbi_bookshelf", fixture="")
    evidence = {
        "a4_eligible": True,
        "retained_corpus_duplicate": True,
        "cleaned_sha256": "verified",
    }
    row = {
        "state": "duplicate_candidate",
        "item": {key: getattr(candidate, key) for key in candidate.__dataclass_fields__},
        "finding": evidence,
    }
    monkeypatch.setattr(
        cli, "run_worker", lambda *_a, **_k: {"cleaned_sha256": "verified", "preview": "eligible"}
    )
    assert inspect_approved(tmp_path, row, mode="preview")["preview"] == "eligible"
    with pytest.raises(KnowledgeError):
        inspect_approved(
            tmp_path, row | {"finding": evidence | {"a4_eligible": False}}, mode="preview"
        )
    with pytest.raises(KnowledgeError):
        inspect_approved(tmp_path, row, mode="plan")


def test_confirmed_index_plan_is_synthetic_only_and_revocable(tmp_path):
    with Store(tmp_path, fixture=True) as store:
        old = fixture_run(tmp_path, store, "eligible")["candidates"][0]
        new = fixture_run(tmp_path, store, "changed")["candidates"][0]
        assert new["finding"]["previous_candidate_version"] == old["id"]
        with pytest.raises(KnowledgeError):
            store.review(old["id"], "approve-offline-review", "technical_review")
        plans = []
        for row in (old, new):
            identity = row["id"]
            store.review(identity, "approve-offline-review", "technical_review", confirmed=True)
            store.review(identity, "approve-index-plan", "reviewed_fixture_scope", confirmed=True)
            layout = inspect(tmp_path, details(row["item"]["fixture"])[0], "plan")["layout"]
            assert layout["generated_vectors"] == 0
            plans.append(store.plan(identity, layout)["id"])
        for plan in plans:
            store.fixture_transition(plan, "promote", confirmed=True)
        assert (
            store.fixture_transition(plans[1], "rollback", confirmed=True)[
                "active_fixture_manifest"
            ]
            == plans[0]
        )
        fixture_maintenance(store, old["id"], "withdrawal", confirmed=True)
        with pytest.raises(KnowledgeError):
            store.fixture_transition(plans[0], "promote", confirmed=True)
        assert store.history(old["id"])[-1]["new_state"] == "withdrawn"
    with Store(tmp_path) as retained:
        assert not retained.list_candidates()
        with pytest.raises(KnowledgeError):
            retained.fixture_transition(plans[0], "promote", confirmed=True)


def test_duplicate_paths_spend_no_second_intake(tmp_path):
    with Store(tmp_path, fixture=True) as store:
        first = fixture_run(tmp_path, store, "eligible")["candidates"][0]
        repeated = fixture_run(tmp_path, store, "eligible", resume=False)
        assert repeated["outcome"] == "duplicate_gap" and repeated["budget"]["artifact_bytes"] == 0
        duplicate = fixture_run(tmp_path, store, "duplicate")["candidates"][0]
        assert duplicate["finding"]["candidate"] == first["id"]
        assert duplicate["finding"]["duplicate_type"] == "exact_content"


def test_cancellation_keeps_checkpoint_and_resumes_without_duplicate_events(tmp_path):
    def interrupted(*_args, **_kwargs):
        raise Interrupted

    with Store(tmp_path, fixture=True) as store:
        stopped = fixture_run(tmp_path, store, "eligible", worker=interrupted)
        assert stopped["outcome"] == "cancelled_resumable"
        row = stopped["candidates"][0]
        assert row["state"] == "approved_for_acquisition"
        resumed = fixture_run(tmp_path, store, "eligible")["candidates"][0]
        assert resumed["id"] == row["id"] and resumed["state"] == "eligible_for_offline_review"
        assert sum(event["new_state"] == "discovered" for event in store.history(row["id"])) == 1


def test_byte_and_graph_budgets_block_before_parser(tmp_path):
    def unexpected(*_args, **_kwargs):
        pytest.fail("The parser was invoked after the request budget was exhausted.")

    with Store(tmp_path, fixture=True) as store:
        for limit in (replace(Limits(), artifact_bytes=5), replace(Limits(), transitions=2)):
            stopped = fixture_run(tmp_path, store, "eligible", worker=unexpected, limits=limit)
            assert stopped["outcome"] == "budget_exhausted_resumable"
            assert stopped["budget"]["artifact_bytes"] == 0


def test_real_isolated_worker_timeout_keeps_result_unpublished(tmp_path):
    started = perf_counter()
    with pytest.raises(TimeoutError):
        run_worker(tmp_path, details("timeout")[0], seconds=0.05)
    assert perf_counter() - started < 2.0


def test_existing_coverage_avoids_discovery_and_no_model_controls_it(tmp_path, monkeypatch):
    item = replace(
        details("eligible")[0],
        document="ncbi_bookshelf:nbk610445",
        source="ncbi_bookshelf",
        fixture="",
        kind="nursing_textbook",
    )
    monkeypatch.setattr(workflow, "catalogue", lambda *_: [item])
    gap = from_retrieval(
        {"outcome": "insufficient_evidence", "gaps": [{"code": "missing_evidence_aspect"}]},
        topic="nursing-fundamentals",
        collection="medical_references",
    )
    with Store(tmp_path) as store:
        value = workflow.execute(gap, workflow.Execution(tmp_path, store, Limits()))
        assert value["outcome"] == "ranking_or_scope_review_required"
        assert value["budget"]["artifact_bytes"] == 0
        assert not store.list_candidates()


def test_gateway_fixture_accepts_only_guarded_non_authorizing_suggestions():
    class Provider:
        name = "offline_acquisition"
        calls = []

        def prepare(self, request, config):
            self.calls.append(request)
            assert request.contract_version == "0.1"
            assert not request.context
            assert config.require_request_hook and config.require_response_hook
            assert config.max_retries == 0

            async def result(_budget):
                return ProviderResult({"action": "activate_index"})

            return result

    provider = Provider()
    assert not asyncio.run(gateway_fixture.exercise("activate_index", provider))["accepted"]
    assert not provider.calls
    result = asyncio.run(gateway_fixture.exercise("inspect_retained_catalogue", provider))
    assert not result["accepted"] and result["authorized_operations"] == 0
    assert len(provider.calls) == 1
