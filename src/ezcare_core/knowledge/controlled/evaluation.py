"""Execute offline scenarios against separate local ledgers."""

from collections import Counter
from dataclasses import replace
from threading import Event, Timer
from uuid import uuid4

from ..registry import KnowledgeError, safe_path
from .cli import fixture_maintenance, inspect_approved, maintenance
from .contracts import Gap, Limits, from_retrieval
from .local import audit_patient_education
from .policy import validate_destination
from .store import Store
from .worker_client import run_worker
from .workflow import Execution, execute


def summary(value):
    return {key: value[key] for key in ("gap_id", "coverage", "outcome", "trace", "budget")} | {
        "states": [row["state"] for row in value["candidates"]],
        "findings": [
            {
                key: row["finding"][key]
                for key in (
                    "a4_state",
                    "eligible_sections",
                    "held_sections",
                    "derived_corrections",
                    "duplicate_type",
                    "previous_candidate_version",
                )
                if key in row["finding"]
            }
            for row in value["candidates"]
        ],
    }


def _fixture(root, home):
    limits = Limits()
    gap = Gap("fixture-education", "patient_education", "patient_education")
    runs = {}
    with Store(home, fixture=True) as store:

        def scenario(name, override=limits, **kwargs):
            value = execute(
                gap, Execution(root, store, override, fixture_names=(name,), resume=True, **kwargs)
            )
            runs[name] = summary(value)
            return value

        def interrupted_worker(*args, **kwargs):
            should_cancel = Event()
            timer = Timer(0.15, should_cancel.set)
            timer.start()
            try:
                return run_worker(*args, **(kwargs | {"cancelled": should_cancel.is_set}))
            finally:
                timer.cancel()

        runs["interrupted"] = summary(scenario("eligible", worker=interrupted_worker))
        good = scenario("eligible")["candidates"][0]
        runs["deduplicated_gap"] = summary(
            execute(gap, Execution(root, store, limits, fixture_names=("eligible",)))
        )
        for name in (
            "duplicate",
            "rights",
            "unsafe-xml",
            "archive",
            "executable",
            "integrity",
            "privacy",
            "instruction",
            "withdrawn",
            "correction",
        ):
            scenario(name)
        changed = scenario("changed")["candidates"][0]
        runs["forced_deadline"] = summary(scenario("timeout", replace(limits, parse_seconds=0.06)))
        scenario("timeout")
        blocked = []
        for row in store.list_candidates():
            if row["state"] in {"rights_review_required", "privacy_review_required", "quarantined"}:
                try:
                    inspect_approved(root, row, mode="preview")
                except KnowledgeError:
                    blocked.append(row["state"])
        plans = []
        for row in (good, changed):
            key = row["id"]
            store.review(key, "approve-offline-review", "technical_review", confirmed=True)
            store.review(key, "approve-index-plan", "reviewed_fixture_scope", confirmed=True)
            plans.append(
                store.plan(key, inspect_approved(root, store.candidate(key), mode="plan")["layout"])
            )
        plan, next_plan = plans
        promoted = store.fixture_transition(plan["id"], "promote", confirmed=True)
        store.fixture_transition(next_plan["id"], "promote", confirmed=True)
        rollback = store.fixture_transition(next_plan["id"], "rollback", confirmed=True)
        fixture_maintenance(store, good["id"], "withdrawal", confirmed=True)
        denied = False
        try:
            store.fixture_transition(plan["id"], "promote", confirmed=True)
        except KnowledgeError:
            denied = True
        states = Counter(row["state"] for row in store.list_candidates())
    return {
        "scenarios": runs,
        "candidate_states_after_maintenance": dict(states),
        "preview_denials": blocked,
        "plan": plan,
        "promote": promoted,
        "rollback": rollback,
        "withdrawn_promotion_rejected": denied,
        "fixture_index_only": True,
    }


def _retained(root, home):
    needs = (
        ("patient_education", Gap("glaucoma", "patient_education", "patient_education"), None),
        ("guidelines", Gap("maternal-health", "guideline", "clinical_guidelines"), None),
        (
            "india",
            Gap("hand-hygiene", "jurisdiction", "indian_healthcare", jurisdiction="IN"),
            None,
        ),
        ("hindi", Gap("glaucoma", "language", "patient_education", language="hi"), None),
        ("existing", Gap("nursing-fundamentals", "topic", "medical_references"), None),
        (
            "ranking",
            from_retrieval(
                {
                    "outcome": "insufficient_evidence",
                    "gaps": [{"code": "missing_evidence_aspect"}],
                },
                topic="nursing-fundamentals",
                collection="medical_references",
            ),
            None,
        ),
        (
            "retained_book",
            Gap("nursing-fundamentals", "currency", "medical_references"),
            "ncbi_bookshelf:nbk610445",
        ),
        (
            "retained_chapter",
            Gap("nursing-fundamentals", "currency", "medical_references"),
            "ncbi_bookshelf:nbk610445:ch1",
        ),
    )
    results = {}
    with Store(home) as store:
        for name, gap, exact in needs:
            results[name] = summary(
                execute(gap, Execution(root, store, Limits(), exact=exact, resume=True))
            )
        states = dict(Counter(row["state"] for row in store.list_candidates()))
    return {
        "scenarios": results,
        "candidate_states": states,
        "patient_education_audit": audit_patient_education(root),
        "offline_maintenance": maintenance(root, "nhm:maternal-health-cho-guidance-2022"),
    }


def _endpoints():
    exact = "https://example.test/pinned"
    cases = (
        ("exact_peer", exact, "93.184.216.34", "93.184.216.34", False),
        (
            "off_allowlist",
            "https://other.example.test/pinned",
            "93.184.216.34",
            "93.184.216.34",
            False,
        ),
        ("private", exact, "10.1.1.1", "10.1.1.1", False),
        ("loopback", exact, "127.0.0.1", "127.0.0.1", False),
        ("peer_changed", exact, "93.184.216.34", "93.184.216.35", False),
        ("redirect", exact, "93.184.216.34", "93.184.216.34", True),
    )
    outcomes = {}
    for name, url, address, peer, redirected in cases:
        try:
            validate_destination(url, exact, addresses=[address], peer=peer, redirected=redirected)
            outcomes[name] = "policy_pass"
        except KnowledgeError:
            outcomes[name] = "blocked"
    return outcomes


def exercise(root, mode):
    home = safe_path(root, "corpus", "e-scenarios", mode, uuid4().hex)
    home.mkdir(parents=True, exist_ok=False)
    result = _fixture(root, home) if mode == "fixture" else _retained(root, home)
    return result | {
        "mode": mode,
        "network_policy_probes": _endpoints(),
        "external_requests": 0,
        "new_publisher_downloads": 0,
        "clinical_review": "pending",
    }
