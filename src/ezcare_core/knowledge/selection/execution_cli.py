"""Local E3.1 owner tool. Every medical side effect requires exact separate approval."""

import json
import sqlite3

from pydantic import ValidationError

from ..registry import KnowledgeError
from . import execution, execution_db, execution_fixtures, execution_manifest, execution_staging


def add_command(commands):
    group = commands.add_parser(
        "execution", help="E3.1 offline executor; approval is never inherited from E3."
    )
    actions = group.add_subparsers(dest="execution_action", required=True)
    for name in ("prepare", "fixtures", "leakage", "status"):
        actions.add_parser(name)
    initialize = actions.add_parser("initialize")
    initialize.add_argument("--apply-budget-amendment", action="store_true")
    for name in ("validate", "authorize", "embed", "stage", "activate", "rollback", "smoke"):
        command = actions.add_parser(name)
        command.add_argument("--manifest-sha", required=True)
        if name == "authorize":
            command.add_argument(
                "--scope", choices=execution_manifest.SCOPES, action="append", required=True
            )
            command.add_argument("--owner-confirmed", action="store_true")


def run(args):
    root = args.data_root.resolve()
    action = args.execution_action
    try:
        if action == "prepare":
            return execution_manifest.prepare(root)
        if action == "fixtures":
            return execution_fixtures.run(root)
        if action == "leakage":
            return execution_fixtures.leakage_review(root)
        if action == "initialize":
            return {
                "database": execution_db.DATABASE,
                "migration_receipts": execution_db.initialize(
                    apply_budget_amendment=getattr(args, "apply_budget_amendment", False)
                ),
                "medical_vectors": 0,
            }
        if action == "status":
            report = json.loads(
                (execution_manifest.home(root) / "executable-report.json").read_bytes()
            )
            report["authorization"] = (
                "approved_receipt_present"
                if execution.approval_path(root, report["manifest_sha256"]).exists()
                else "not_approved"
            )
            return report
        checksum = args.manifest_sha
        if action == "validate":
            value, _ = execution_manifest.validate(root, checksum)
            return {
                "manifest_sha256": checksum,
                "source_documents": len(value["sources"]),
                "children": len(value["children"]),
                "limits": value["limits"],
                "authorization": "separate_explicit_approval_required",
            }
        if action == "authorize":
            return execution.authorize(
                root, checksum, args.scope, owner_confirmed=args.owner_confirmed
            )
        if action == "embed":
            return execution.execute(root, checksum)
        if action == "stage":
            return execution_staging.stage(root, checksum)
        if action in {"activate", "rollback"}:
            return execution_staging.activate(root, checksum, rollback=action == "rollback")
        return execution_staging.smoke(root, checksum)
    except KnowledgeError:
        raise
    except (KeyError, TypeError, ValueError, ValidationError, sqlite3.Error):
        raise KnowledgeError(
            "The executor request/checkpoint is invalid; supplied content was suppressed."
        ) from None
