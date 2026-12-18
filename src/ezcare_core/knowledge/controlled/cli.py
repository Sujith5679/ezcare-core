"""Local owner CLI for E discovery, review and dry-run indexing."""

import asyncio
import json
import sqlite3
from pathlib import Path

from .. import quality
from ..pipeline import _bounded
from ..registry import KnowledgeError
from .contracts import (
    CATEGORIES,
    COLLECTIONS,
    JURISDICTIONS,
    LANGUAGES,
    TOPICS,
    Gap,
    Item,
    Limits,
    from_retrieval,
)
from .fixtures import FIXTURES
from .local import audit_patient_education, audited_snapshot, catalogue
from .policy import EXACT_REPLAY, TOPIC_ITEMS, capability
from .store import REASONS, Store
from .worker_client import run_worker
from .workflow import Execution, execute


def _budget(parser):
    default = Limits()
    for key in (
        "requests",
        "sources",
        "candidates",
        "artifact_bytes",
        "storage_bytes",
        "transitions",
    ):
        parser.add_argument(f"--{key.replace('_', '-')}", type=int, default=getattr(default, key))
    for key in ("parse_seconds", "processing_seconds", "deadline_seconds"):
        parser.add_argument(f"--{key.replace('_', '-')}", type=float, default=getattr(default, key))


def add_command(commands):
    group = commands.add_parser(
        "acquisition", help="Run the offline candidate acquisition and review workflow."
    )
    actions = group.add_subparsers(dest="action", required=True)
    for name in ("run", "replay", "fixture"):
        parser = actions.add_parser(name)
        if name == "run":
            parser.add_argument("--topic", choices=TOPICS[:-1], required=True)
            parser.add_argument("--category", choices=CATEGORIES, default="topic")
            parser.add_argument("--collection", choices=COLLECTIONS, required=True)
            parser.add_argument("--language", choices=LANGUAGES, default="en")
            parser.add_argument("--jurisdiction", choices=JURISDICTIONS, default="international")
            parser.add_argument("--d-receipt", type=Path)
        elif name == "replay":
            parser.add_argument("document", choices=sorted(EXACT_REPLAY))
        else:
            parser.add_argument("scenario", choices=FIXTURES)
        parser.add_argument("--resume", action="store_true")
        _budget(parser)
    inspect = actions.add_parser("inspect")
    inspect.add_argument("id")
    inspect.add_argument("--preview", action="store_true")
    actions.add_parser("inventory")
    gap = actions.add_parser("gap")
    gap.add_argument("id")
    review = actions.add_parser("review")
    review.add_argument("id")
    review.add_argument(
        "decision",
        choices=("approve-offline-review", "approve-index-plan", "rejected", "quarantined"),
    )
    review.add_argument("--reason", choices=sorted(REASONS), required=True)
    review.add_argument("--owner-confirmed", action="store_true")
    plan = actions.add_parser("plan")
    plan.add_argument("id")
    for name in ("inspect", "inventory", "gap", "review", "plan"):
        actions.choices[name].add_argument("--fixture", action="store_true")
    promote = actions.add_parser("fixture-index")
    promote.add_argument("id")
    promote.add_argument("decision", choices=("promote", "rollback"))
    promote.add_argument("--owner-confirmed", action="store_true")
    maintenance = actions.add_parser("maintenance")
    maintenance.add_argument("document", choices=sorted(EXACT_REPLAY))
    sim = actions.add_parser("fixture-maintenance")
    sim.add_argument("id")
    sim.add_argument(
        "signal", choices=("withdrawal", "superseded", "correction_notice", "license_changed")
    )
    sim.add_argument("--owner-confirmed", action="store_true")
    source = actions.add_parser("source-policy")
    source.add_argument("--topic", choices=TOPICS[:-1], required=True)
    actions.add_parser("patient-education-audit")
    actions.add_parser("patient-centric-audit")
    actions.add_parser("patient-centric-plan")
    actions.add_parser(
        "recover-corpus",
        help="Recover permitted local source spans for E1.2; no network or indexing.",
    )
    actions.add_parser(
        "verify-recovery", help="Revalidate current authority and exact E1.2 evidence spans."
    )
    actions.add_parser(
        "finalize-recovery", help="Resume finalization of a complete pinned recovery scan."
    )
    actions.add_parser(
        "recovery-proposals", help="Prepare India-source authorizations from metadata only."
    )
    batch = actions.add_parser(
        "patient-centric-batch", help="Resume the approved E1 government batch; offline by default."
    )
    batch.add_argument(
        "--fetch",
        action="store_true",
        help="Use only the remaining owner-approved exact-request budget.",
    )
    exercise = actions.add_parser("exercise")
    exercise.add_argument("--mode", choices=("fixture", "retained"), required=True)
    actions.add_parser("gateway-fixture")
    phase = actions.add_parser(
        "phase-a",
        help="Isolated Phase A OER expansion; no model training or application activation.",
    )
    phase.add_argument("phase_action", choices=("inventory", "acquire", "stage", "query", "verify"))
    phase.add_argument("--authorization-sha256")
    phase.add_argument("--batch", choices=("001", "002"), default="001")
    phase.add_argument("--query", default="pharmacokinetics absorption")
    phase2 = actions.add_parser("phase-a2", help="Isolated collection-aware diversification.")
    phase2.add_argument(
        "phase_action", choices=("inventory", "acquire", "stage", "query", "verify")
    )
    phase2.add_argument("--authorization-sha256")
    phase2.add_argument("--batch", choices=("001", "002"), default="001")
    phase2.add_argument("--collection", default="medication_references")
    phase2.add_argument("--query", default="aspirin")


def _request(args):
    if args.action == "replay":
        topic = next(key for key, items in TOPIC_ITEMS.items() if args.document in items)
        return Gap(topic, "currency", "medical_references"), args.document, ()
    if args.action == "fixture":
        # Stable fixture taxonomy. Explicit resume exercises multiple synthetic item versions.
        return (
            Gap("fixture-education", "patient_education", "patient_education"),
            None,
            (args.scenario,),
        )
    if args.d_receipt:
        try:
            data = json.loads(_bounded(args.d_receipt, 256 * 1024))
            if (
                not isinstance(data, dict)
                or data.get("version") != "ezcare.knowledge.agentic-retrieval.v1"
            ):
                raise ValueError
        except (ValueError, UnicodeError):
            raise KnowledgeError("Use a bounded versioned synthetic D outcome receipt.") from None
        return (
            from_retrieval(
                data,
                topic=args.topic,
                collection=args.collection,
                language=args.language,
                jurisdiction=args.jurisdiction,
            ),
            None,
            (),
        )
    return (
        Gap(args.topic, args.category, args.collection, args.language, args.jurisdiction),
        None,
        (),
    )


def inspect_approved(root, row, *, mode):
    approved_states = {"eligible_for_offline_review", "approved_for_bounded_offline_indexing"}
    existing_preview = (
        mode == "preview"
        and row["state"] == "duplicate_candidate"
        and row["finding"].get("retained_corpus_duplicate") is True
        and row["finding"].get("a4_eligible") is True
    )
    if row["state"] not in approved_states and not existing_preview:
        raise KnowledgeError("The candidate preview or index proposal is held.")
    if mode == "plan" and row["state"] != "approved_for_bounded_offline_indexing":
        raise KnowledgeError("A bounded index-planning approval is required.")
    result = run_worker(root, Item(**row["item"]), mode=mode, seconds=8.0)
    if result["cleaned_sha256"] != row["finding"].get("cleaned_sha256"):
        raise KnowledgeError("The candidate changed since the approved inspection.")
    return result


def maintenance(root, document):
    topic = next(key for key, items in TOPIC_ITEMS.items() if document in items)
    current = catalogue(root, topic, exact=document)
    source, key, *_ = document.split(":")
    with quality._source(root) as db:
        row = db.execute(
            "select id,status,current_hash from items where source=? and key=?", (source, key)
        ).fetchone()
        versions = (
            list(
                db.execute(
                    "select hash,license,acquired from versions where item=? order by acquired desc limit 2",
                    (row["id"],),
                )
            )
            if row
            else []
        )
    observed = []
    if len(versions) == 2:
        observed.append("retained_version_history")
        if versions[0]["license"] != versions[1]["license"]:
            observed.append("retained_license_change")
        if row["current_hash"] == versions[0]["hash"]:
            observed.append("previous_version_superseded_locally")
    if current:
        item = current[0]
        with audited_snapshot(root) as (_, db, _):
            finding = quality.document_quality(db, document)
        evidence = finding["evidence"]
        if evidence["correction_status"] == "notice_present":
            observed.append("retained_correction_notice")
        if evidence["retraction_status"] in {"retracted", "withdrawn", "notice_present"}:
            observed.append("retained_withdrawal_or_retraction")
        review = (
            "withdrawal_review"
            if item.status == "withdrawn_or_superseded"
            else (
                "rights_review"
                if item.status == "license_restricted"
                else "source_freshness_unverified"
            )
        )
    else:
        review = "withdrawal_or_version_review"
    return {
        "document": document,
        "local_journal_status": row["status"] if row else "unknown",
        "tracked_version": current[0].version if current else None,
        "observed_local_signals": observed,
        "finding": review,
        "publisher_status_live_checked": False,
        "proposed_invalidation_review": review
        in {"withdrawal_review", "withdrawal_or_version_review"},
        "clinical_review": "pending",
    }


def fixture_maintenance(store, identity, signal, *, confirmed):
    if not store.fixture or not confirmed:
        raise KnowledgeError("A confirmed synthetic maintenance exercise is required.")
    row = store.candidate(identity)
    if signal == "withdrawal":
        return store.advance(identity, "withdrawn", signal)
    if signal == "superseded":
        return store.advance(identity, "superseded", signal)
    if signal in {"correction_notice", "license_changed"}:
        return store.advance(
            identity,
            "quarantined",
            signal,
            row["finding"] | {"requires_version_review": signal, "clinical_review": "pending"},
        )
    raise KnowledgeError("Unknown maintenance signal.")


def run(args):
    root = args.data_root.resolve()
    action = args.action
    try:
        if action == "phase-a2":
            from ..diversification import acquisition, continuation, store

            if args.phase_action == "inventory":
                return store.inventory(root)
            if args.phase_action == "acquire":
                return (continuation if args.batch == "002" else acquisition).acquire(
                    root, args.authorization_sha256
                )
            if args.phase_action == "stage":
                return store.stage(root)
            if args.phase_action == "query":
                return store.query(root, args.query, args.collection)
            return store.verify(root)
        if action == "phase-a":
            from .. import phase_a, phase_a_stage

            if args.phase_action == "inventory":
                return phase_a.inventory(root, phase_a_stage.home(root) / "recovery.json")
            if args.phase_action == "acquire":
                return phase_a.acquire(root, args.authorization_sha256, args.batch)
            if args.phase_action == "stage":
                return phase_a_stage.stage(root)
            if args.phase_action == "query":
                return phase_a_stage.query(root, args.query)
            return phase_a_stage.verify(root)
        if action == "recover-corpus":
            from .recovery import complete
            from .recovery import run as recover

            recover(root)
            return complete(root)
        if action == "finalize-recovery":
            from .recovery import complete

            return complete(root)
        if action == "verify-recovery":
            from .recovery import verify

            return verify(root)
        if action == "recovery-proposals":
            from .recovery_proposals import prepare

            return prepare(root)
        if action == "patient-centric-batch":
            from .patient_batch import run as run_batch

            return run_batch(root, fetch_live=args.fetch)
        if action in {"patient-centric-audit", "patient-centric-plan"}:
            from . import patient_centric

            return (
                patient_centric.build(root)
                if action == "patient-centric-audit"
                else (patient_centric.manifest("patient-source-proposals.json"))
            )
        if action == "patient-education-audit":
            return audit_patient_education(root)
        if action == "source-policy":
            return {"sources": capability(args.topic, "en", "international")}
        if action == "maintenance":
            return maintenance(root, args.document)
        if action == "gateway-fixture":
            from .gateway_fixture import exercise

            return {
                "approved_suggestion": asyncio.run(exercise("inspect_retained_catalogue")),
                "unregistered_suggestion": asyncio.run(exercise("activate_index")),
            }
        if action == "exercise":
            from .evaluation import exercise

            return exercise(root, args.mode)
        if action in {"run", "replay", "fixture"}:
            gap, exact, fixture = _request(args)
            limits = Limits(**{key: getattr(args, key) for key in Limits.__dataclass_fields__})
            with Store(root, fixture=bool(fixture), limit=limits.storage_bytes) as store:
                return execute(
                    gap,
                    Execution(
                        root, store, limits, exact=exact, fixture_names=fixture, resume=args.resume
                    ),
                )
        fixture = getattr(args, "fixture", False) or action in {
            "fixture-index",
            "fixture-maintenance",
        }
        with Store(root, fixture=fixture) as store:
            if action == "gap":
                return store.gap(args.id)
            if action == "inventory":
                return {"candidates": store.list_candidates(), "clinical_review": "pending"}
            if action == "review":
                return store.review(
                    args.id, args.decision, args.reason, confirmed=args.owner_confirmed
                )
            if action == "fixture-index":
                return store.fixture_transition(
                    args.id, args.decision, confirmed=args.owner_confirmed
                )
            if action == "fixture-maintenance":
                return fixture_maintenance(
                    store, args.id, args.signal, confirmed=args.owner_confirmed
                )
            row = store.candidate(args.id)
            if action == "inspect":
                result = {"candidate": row, "history": store.history(args.id)}
                if args.preview:
                    result["preview"] = inspect_approved(root, row, mode="preview")["preview"]
                return result
            return store.plan(args.id, inspect_approved(root, row, mode="plan")["layout"])
    except sqlite3.Error:
        raise KnowledgeError("The local E ledger failed or reached its storage budget.") from None
    except TimeoutError:
        raise KnowledgeError("The isolated E artifact inspection timed out.") from None
