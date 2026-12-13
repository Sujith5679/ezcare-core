"""Local owner CLI. No request-serving API, clinical review or generation endpoint."""

import json
import sqlite3
from collections import Counter

from pydantic import ValidationError

from ..registry import PROJECT_ROOT, KnowledgeError
from .authority import Authority
from .contracts import ASPECTS, Lookup
from .importer import build, validate_inputs
from .service import Service
from .store import REASONS, Store


def add_command(commands):
    group = commands.add_parser(
        "structured", help="Inspect source-linked E2 knowledge candidates offline."
    )
    actions = group.add_subparsers(dest="structured_action", required=True)
    for name in ("build", "stats", "evaluate", "benchmark"):
        actions.add_parser(name)
    lookup = actions.add_parser("lookup")
    lookup.add_argument("topic")
    lookup.add_argument("--aspect", choices=ASPECTS, action="append")
    lookup.add_argument("--source", "--document", dest="source", action="append", default=[])
    lookup.add_argument("--version", action="append", default=[])
    lookup.add_argument(
        "--collection",
        choices=(
            "professional_reference",
            "biomedical_research",
            "patient_education",
            "clinical_guidelines",
            "medical_references",
            "indian_healthcare",
            "medication_knowledge",
        ),
        action="append",
        default=[],
    )
    lookup.add_argument("--language", choices=("en", "hi", "ta"), default="en")
    lookup.add_argument("--jurisdiction")
    lookup.add_argument(
        "--population",
        choices=("unspecified", "adult", "child", "pregnancy", "older"),
        default="unspecified",
    )
    lookup.add_argument("--context-characters", type=int, default=32000)
    lookup.add_argument("--limit", type=int, default=3)
    lookup.add_argument("--accepted-only", action="store_true")
    lookup.add_argument(
        "--context",
        action="store_true",
        help="Include only currently permitted original source context.",
    )
    queue = actions.add_parser("queue")
    queue.add_argument("--limit", type=int, default=25)
    inspect = actions.add_parser("inspect")
    inspect.add_argument("id")
    inspect.add_argument("--context", action="store_true")
    review = actions.add_parser("review")
    review.add_argument("id")
    review.add_argument("decision", choices=("accept", "reject", "uncertain", "context-required"))
    review.add_argument("--reason", choices=sorted(REASONS), required=True)
    review.add_argument("--revision", required=True)
    review.add_argument("--owner-confirmed", action="store_true")
    invalidate = actions.add_parser("invalidate")
    invalidate.add_argument("id")
    invalidate.add_argument("state", choices=("withdrawn", "superseded"))
    invalidate.add_argument("--reason", choices=sorted(REASONS), required=True)
    invalidate.add_argument("--owner-confirmed", action="store_true")


def stats(store):
    return {
        "evidence_records": store.db.execute("select count(*) from evidence").fetchone()[0],
        "associations": store.db.execute("select count(*) from associations").fetchone()[0],
        "topics": store.db.execute("select count(*) from topics").fetchone()[0],
        "focus_views": store.db.execute("select count(*) from focuses").fetchone()[0],
        "review_decisions": dict(
            Counter(row[0] for row in store.db.execute("select decision from associations"))
        ),
        "verified_synonyms": store.db.execute(
            "select count(*) from terms where status='verified'"
        ).fetchone()[0],
        "clinical_approvals": 0,
        "answers_generated": 0,
    }


def _run(args):
    root, action = args.data_root.resolve(), args.structured_action
    if action == "build":
        return build(root)
    if action in {"evaluate", "benchmark"}:
        from . import evaluation

        return evaluation.evaluate(root) if action == "evaluate" else evaluation.benchmark(root)
    with Store(root, writable=action in {"review", "invalidate"}) as store:
        if action == "stats":
            return stats(store)
        if action == "queue":
            if not 1 <= args.limit <= 1000:
                raise KnowledgeError("The review queue limit must be between 1 and 1,000.")
            queue = store.queue()
            proposed = json.loads(
                (
                    PROJECT_ROOT / "data/evaluation/structured/e2-proposed-judgments.json"
                ).read_bytes()
            )
            by_id = {case["association"]: case for case in proposed["cases"]}
            for row in queue:
                annotation = by_id.get(row["id"])
                if annotation and annotation["evidence_revision"] == row["revision"]:
                    row["review_proposal"] = {
                        "proposed_decision": annotation["proposed_technical_decision"],
                        "rationale": annotation["rationale"],
                        "adjudication": "pending_owner_review",
                        "author": "agent_source_inspection",
                    }
            return {
                "counts": stats(store),
                "priority": "all_warning_and_precaution_associations_first",
                "queue": queue[: args.limit],
            }
        if action == "lookup":
            request = Lookup(
                topic=args.topic,
                aspects=tuple(args.aspect or ASPECTS),
                sources=tuple(args.source),
                versions=tuple(args.version),
                collections=tuple(args.collection),
                language=args.language,
                population=args.population,
                jurisdiction=args.jurisdiction,
                context_characters=args.context_characters,
                limit=args.limit,
                accepted_only=args.accepted_only,
            )
            return Service(root, store).lookup(request, include_text=args.context)
        if action == "invalidate":
            return store.invalidate(
                args.id, args.state, args.reason, confirmed=args.owner_confirmed
            )
        identity = args.id
        if action == "review":
            row = store.db.execute(
                "select evidence from associations where id=?", (identity,)
            ).fetchone()
            if row is None:
                raise KnowledgeError("Unknown association.")
            identity = row[0]
        record, lifecycle, revision = store.evidence(identity)
        if lifecycle != "current":
            raise KnowledgeError("The evidence pointer is withdrawn or superseded.")
        meta = store.metadata()
        validate_inputs(root, meta)
        with Authority(root, meta["inputs"]["a4"]) as authority:
            context = authority.inspect(
                record, 100000, include_text=action == "inspect" and args.context
            )
        if action == "review":
            if args.decision == "accept" and context["outcome"] != "source_context_verified":
                raise KnowledgeError(
                    "Technical acceptance requires currently resolvable source context."
                )
            return store.review(
                args.id, args.decision, args.reason, args.revision, confirmed=args.owner_confirmed
            )
        return {
            "record": record.model_dump(mode="json"),
            "revision": revision,
            "resolution": context,
            "technical_review": "per_association",
            "clinical_review": "pending",
        }


def run(args):
    try:
        return _run(args)
    except KnowledgeError:
        raise
    except (ValidationError, sqlite3.Error, KeyError, TypeError):
        raise KnowledgeError(
            "The structured registry or request is invalid; build and verify the local E2 registry."
        ) from None
