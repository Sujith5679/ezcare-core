"""Command-line entry points for A4 quality checks and derived corrections."""

import asyncio
import re

from . import quality
from .registry import KnowledgeError

COMMANDS = {
    "clean-corpus",
    "clean-document",
    "clean-source",
    "resume-cleaning",
    "audit-corpus",
    "validate-cleaned-corpus",
    "duplicate-candidates",
    "show-quality",
    "visual-fidelity",
    "clean-diff",
    "terminology-mappings",
    "fidelity-sample",
    "reconcile-publisher-status",
    "investigate-findings",
}
WRITE = {"clean-corpus", "clean-document", "clean-source", "resume-cleaning", "audit-corpus"}


def add_commands(subcommands):
    for name in sorted(COMMANDS):
        command = subcommands.add_parser(name)
        if name == "clean-source":
            command.add_argument("source")
        if name in {"clean-document", "show-quality", "visual-fidelity", "clean-diff"}:
            command.add_argument("document_id")
        if name == "terminology-mappings":
            command.add_argument("document_id", nargs="?")
        if name == "clean-diff":
            command.add_argument("--include-text", action="store_true")
        if name == "validate-cleaned-corpus":
            command.add_argument("--rehash", action="store_true")
        if name == "fidelity-sample":
            command.add_argument(
                "--limit", type=int, choices=range(1, 61), default=24, metavar="1..60"
            )
        if name == "reconcile-publisher-status":
            command.add_argument("document_ids", nargs="+")
        if name == "visual-fidelity":
            command.add_argument("--table", type=int, choices=range(1, 101), metavar="1..100")
        if name == "investigate-findings":
            command.add_argument("--scan-boilerplate", action="store_true")
        if name == "terminology-mappings":
            command.add_argument("--orpha", metavar="ORPHA:123")
        if name in WRITE:
            command.add_argument(
                "--batch-size", type=int, choices=range(1, 257), default=64, metavar="1..256"
            )
            command.add_argument(
                "--workers", type=int, choices=range(1, 9), default=4, metavar="1..8"
            )
            command.add_argument(
                "--limit", type=int, choices=range(0, 50_001), default=0, metavar="0..50000"
            )
            command.add_argument("--skip-summary", action="store_true")
        if name == "duplicate-candidates":
            command.add_argument(
                "--limit", type=int, choices=range(1, 251), default=25, metavar="1..250"
            )


def run_command(options):
    root = options.data_root.resolve()
    command = options.command
    if command == "reconcile-publisher-status" and (
        not 1 <= len(options.document_ids) <= 8
        or len({value.casefold() for value in options.document_ids}) != len(options.document_ids)
        or any(
            not re.fullmatch(r"pubmed_central:(?i:pmc)[1-9][0-9]{0,15}", value)
            for value in options.document_ids
        )
    ):
        raise KnowledgeError("Select one to eight distinct accepted PMC document IDs.")
    with quality._index(root) as db, quality._source(root) as source:
        if command in WRITE:
            result = quality.run_batch(
                root,
                db,
                source,
                selected_source=getattr(options, "source", None),
                selected_document=getattr(options, "document_id", None),
                batch=options.batch_size,
                limit=options.limit,
                workers=options.workers,
            )
            if not options.skip_summary:
                result["summary"] = quality.reports(root, db, source)
            return result
        identity = getattr(options, "document_id", None)
        if command == "reconcile-publisher-status":
            from .quality_status import check_status

            result = asyncio.run(check_status(root, source, options.document_ids))
            quality._store_report(root, "review_required", "publisher_status.json", result)
            return result
        if command == "terminology-mappings" and not identity:
            if options.orpha:
                return quality.orpha_mapping(root, source, options.orpha)
            return {"releases": quality._check_terms(root, source)}
        if command == "validate-cleaned-corpus":
            from .quality_review import validate

            return validate(root, db, source, rehash=options.rehash)
        if command == "fidelity-sample":
            from .quality_review import audit_sample

            return audit_sample(root, db, options.limit)
        if command == "investigate-findings":
            from .quality_review import investigate_findings

            return investigate_findings(root, db, source, scan_boilerplate=options.scan_boilerplate)
        if command == "duplicate-candidates":
            from .quality_review import duplicate_report

            return duplicate_report(root, db, options.limit)
        if not identity:
            raise KnowledgeError("A stable document identifier is required.")
        result = quality.document_quality(db, identity)
        if command == "visual-fidelity":
            if options.table:
                from .quality_review import inspect_table

                return inspect_table(root, result, options.table)
            return {
                k: result[k]
                for k in ("reference", "visual_classification", "source_analysis", "section_holds")
            }
        if command == "clean-diff":
            return quality.differences(root, result, include_text=options.include_text)
        if command == "terminology-mappings":
            return {"document_id": identity, **result["terminology"]}
        return result
