"""E3 preparation CLI. No medical encoder, index uploader or activation command."""

import json
import sqlite3
import time

from pydantic import ValidationError

from ..documents import canonical
from ..pipeline import _write
from ..registry import KnowledgeError, safe_path
from ..structured.authority import Authority
from ..structured.contracts import ASPECTS
from ..structured.importer import validate_inputs
from ..structured.store import Store
from . import evaluation, index, investigation, planning
from .retrieval import OfflineRequest, OfflineRetrieval


def add_command(commands):
    group = commands.add_parser(
        "selection", help="Prepare E3 selection offline; real embeddings remain disabled."
    )
    actions = group.add_subparsers(dest="selection_action", required=True)
    for name in (
        "prepare",
        "investigate",
        "evaluation",
        "validate",
        "summary",
        "fixture",
        "benchmark",
    ):
        actions.add_parser(name)
    lookup = actions.add_parser("lookup")
    lookup.add_argument("topic")
    lookup.add_argument("--query", default="source-linked evidence")
    lookup.add_argument(
        "--path", choices=("structured", "dense", "lexical", "hybrid"), default="structured"
    )
    lookup.add_argument(
        "--mode",
        choices=("offline_candidate", "technical", "clinical"),
        default="offline_candidate",
    )
    lookup.add_argument("--aspect", choices=ASPECTS, action="append")
    lookup.add_argument("--collection", action="append", default=[])


def run(args):
    try:
        root = args.data_root.resolve()
        home = safe_path(root, "corpus", "selection-e3")
        action = args.selection_action
        if action == "prepare":
            return planning.prepare(root)
        if action == "investigate":
            return investigation.investigate(root)
        if action == "evaluation":
            return evaluation.prepare_suite(root)
        if action == "benchmark":
            return evaluation.benchmark(root)
        if action == "fixture":
            started = time.perf_counter()
            result = index.fixture() | {"elapsed_ms": (time.perf_counter() - started) * 1000}
            home.mkdir(parents=True, exist_ok=True)
            _write(home / "synthetic-verification.json", canonical(result))
            return result
        if action == "summary":
            result = json.loads((home / "results.json").read_bytes())
            return {
                k: v for k, v in result.items() if k not in {"designs", "experimental_models"}
            } | {
                "designs": {
                    name: {k: v for k, v in row.items() if not k.endswith("_records")}
                    for name, row in result["designs"].items()
                }
            }
        if action == "validate":
            value = json.loads((home / "manifest.json").read_bytes())
            result = json.loads((home / "results.json").read_bytes())
            validation = planning.validate_manifest(value, result["manifest_sha256"])
            with Store(root) as store:
                meta = store.metadata()
                validate_inputs(root, meta)
                if planning.digest(canonical(store.queue())) != value["review_generation"]:
                    raise KnowledgeError("The E3 review/lifecycle generation changed.")
                with Authority(root, meta["inputs"]["a4"]) as access:
                    for row in value["sources"]:
                        _, _, _, safe = access.load(row["source"], row["quality_hash"])
                        for child in value["children"]:
                            if child["document_id"] == row["source"]["document_id"]:
                                planning.validate_child(child, row["source"], safe)
                                for context in child["required_context"]:
                                    evidence, lifecycle, _ = store.evidence(context["evidence"])
                                    planning.Eligibility(access).check(
                                        evidence,
                                        lifecycle=lifecycle,
                                        scope=planning.Scope(operation="index_plan"),
                                    )
                                    if context["sections"] != evidence.context.section_hashes:
                                        raise KnowledgeError(
                                            "Prepared E3 context dependencies changed."
                                        )
            return validation | {"current_sources": "verified"}
        request = OfflineRequest(
            topic=args.topic,
            query=args.query,
            path=args.path,
            mode=args.mode,
            aspects=tuple(args.aspect)
            if args.aspect
            else OfflineRequest.model_fields["aspects"].default,
            collections=tuple(args.collection),
        )
        with Store(root) as store:
            return OfflineRetrieval(root, store).run(request)
    except (ValidationError, sqlite3.Error, KeyError, TypeError, ValueError):
        raise KnowledgeError("The E3 preparation request or artifact is invalid.") from None
