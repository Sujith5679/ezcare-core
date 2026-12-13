"""Offline source inspection and explicitly invoked medical dataset acquisition."""

import argparse
import asyncio
import json
import sys
from datetime import date
from io import BytesIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import httpx2 as httpx
from filelock import Timeout

from . import benchmark, benchmark_extended, inspection, pilot_cli, quality_cli
from .controlled import cli as controlled_cli
from .corpus_cli import COMMANDS, add_commands, run_command
from .medlineplus import MedlinePlus
from .pipeline import Pipeline
from .registry import APPROVED_ID, CATALOG, PROJECT_ROOT, KnowledgeError, load_registry, safe_path
from .selection import cli as selection_cli
from .selection import execution_cli
from .structured import cli as structured_cli


def fixture_archive(release: date, topics: list[str]) -> bytes:
    """Build a deterministic archive of synthetic test content."""
    out = BytesIO()
    xml = f'<health-topics total="{len(topics)}" date-generated="{release:%m/%d/%Y} 01:02:03">{"".join(topics)}</health-topics>'
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as archive:
        member = ZipInfo(f"mplus_topics_{release}.xml")
        archive.writestr(member, xml.encode(), compress_type=ZIP_DEFLATED)
    return out.getvalue()


class FixtureStream(httpx.AsyncByteStream):
    def __init__(self, content: bytes) -> None:
        self.content = content

    async def __aiter__(self):
        yield self.content


async def _fixture(root: Path) -> dict:
    release = date(2000, 1, 1)
    link = f"/xml/mplus_topics_compressed_{release}.zip"
    archive = fixture_archive(
        release,
        [
            '<health-topic id="1" title="Imaginary Exhibit" language="English" url="https://medlineplus.gov/example.html"><full-summary><h2>Display</h2><p>A fictional blue tile.</p></full-summary></health-topic>',
            '<health-topic id="2" title="Exhibit in another language" language="Spanish" url="https://medlineplus.gov/example.html"><full-summary>Excluded fixture.</full-summary></health-topic>',
            '<health-topic id="3" title="Unapproved fixture" language="English" url="https://medlineplus.gov/example.html"><license>Restricted fixture</license><full-summary>Quarantined fixture.</full-summary></health-topic>',
        ],
    )

    def respond(request: httpx.Request) -> httpx.Response:
        content = (
            f'<a href="{link}">Fixture archive</a>'.encode()
            if str(request.url) == CATALOG
            else archive
        )
        return httpx.Response(200, stream=FixtureStream(content))

    pipeline = Pipeline(
        root, load_registry(), adapter=MedlinePlus(httpx.MockTransport(respond)), fixture=True
    )
    source = pipeline.registry.source(APPROVED_ID)
    entry, downloaded = await pipeline.download(source, release)
    result, processed = pipeline.process(source, entry.version)
    validated = pipeline.validate(source, entry.version)
    return {
        "fixture": True,
        "root": str(pipeline.root),
        "downloaded": downloaded,
        "created_processed_snapshot": processed,
        "documents": len(result.documents),
        "excluded_language": result.excluded_language,
        "quarantined": result.quarantined,
        **validated,
    }


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-root",
        type=Path,
        default=PROJECT_ROOT / "data",
        help="Dataset workspace. Defaults to Core's data directory.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list-sources", help="List registered sources and permissions.")
    commands.add_parser("list-datasets", help="Refresh and display the local dataset inventory.")
    commands.add_parser(
        "fixture", help="Run the offline synthetic ingestion exercise under evaluation/."
    )
    stats = commands.add_parser("stats", help="Show dataset counts and storage figures.")
    stats.add_argument("source", nargs="?")
    for name in ("check-updates", "download", "process", "validate"):
        command = commands.add_parser(name)
        command.add_argument("source")
        if name == "download":
            command.add_argument(
                "--release",
                type=date.fromisoformat,
                help="Select a publisher date from the current catalog.",
            )
        if name in {"process", "validate"}:
            command.add_argument(
                "--version", help="Select a downloaded snapshot version. Defaults to latest."
            )
    add_commands(commands)
    inspection.add_commands(commands)
    quality_cli.add_commands(commands)
    benchmark.add_command(commands)
    benchmark_extended.add_command(commands)
    pilot_cli.add_command(commands)
    controlled_cli.add_command(commands)
    structured_cli.add_command(commands)
    selection_cli.add_command(commands)
    execution_cli.add_command(commands)
    return parser


def _run(args: argparse.Namespace) -> dict | str:
    if args.command == "execution":
        return execution_cli.run(args)
    if args.command == "selection":
        return selection_cli.run(args)
    if args.command == "structured":
        return structured_cli.run(args)
    if args.command == "benchmark":
        return benchmark.run(args)
    if args.command == "benchmark-extended":
        return benchmark_extended.run(args)
    if args.command == "pilot":
        return pilot_cli.run(args)
    if args.command == "acquisition":
        return controlled_cli.run(args)
    if args.command in quality_cli.COMMANDS:
        return quality_cli.run_command(args)
    if args.command in inspection.COMMANDS:
        return inspection.run_command(args)
    if args.command in COMMANDS:
        return run_command(args)
    if args.command == "fixture":
        return asyncio.run(_fixture(args.data_root))
    registry = load_registry()
    pipeline = Pipeline(args.data_root, registry)
    if args.command == "list-sources":
        return registry.model_dump(mode="json")
    if args.command in {"list-datasets", "stats"}:
        report = pipeline.inventory()
        journal = safe_path(pipeline.root, "registry", "corpus.sqlite3")
        if journal.exists():
            expansion = run_command(
                argparse.Namespace(data_root=args.data_root, command="corpus-stats")
            )
            by_source = {entry["source_id"]: entry for entry in expansion["registry_inventory"]}
            for row in report["datasets"]:
                if row["source_id"] == APPROVED_ID:
                    continue
                entry = by_source[row["source_id"]]
                counts = entry["counts"]
                if counts:
                    row.update(
                        acquisition_status="discovered",
                        processing_status="processed" if counts["unique_eligible"] else "pending",
                        document_count=counts["unique_eligible"],
                        raw_bytes=entry["storage"].get("raw_bytes", 0),
                        processed_bytes=entry["storage"].get("processed_bytes", 0),
                        rejected_count=counts["rejected"] + counts["quarantined"],
                        quarantined_count=counts["quarantined"],
                        expansion_counts=counts,
                    )
            report["expansion_summary"] = expansion["summary"]
        if args.command == "stats" and args.source:
            selected = registry.source(args.source)
            report["datasets"] = [
                item for item in report["datasets"] if item["source_id"] == selected.id
            ]
        return report
    source = registry.source(args.source)
    if args.command == "check-updates":
        return asyncio.run(pipeline.updates(source))
    if args.command == "download":
        entry, downloaded = asyncio.run(pipeline.download(source, args.release))
        return {"downloaded": downloaded, **entry.model_dump(mode="json")}
    if args.command == "process":
        result, processed = pipeline.process(source, args.version)
        return {
            "processed": processed,
            "document_count": len(result.documents),
            "rejected_count": result.duplicates + result.quarantined,
            "added_count": len(result.added),
            "modified_count": len(result.modified),
            "withdrawn_count": len(result.withdrawn),
            "withheld_count": len(result.withheld),
            **result.model_dump(
                mode="json", exclude={"documents", "added", "modified", "withdrawn", "withheld"}
            ),
        }
    return pipeline.validate(source, args.version)


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        result = _run(args)
        if isinstance(result, str):
            print(result)
            return 0
        print(json.dumps(result, indent=2))
        if result.get("state") in {"publisher_or_integrity_error", "no_eligible_progress"}:
            return 1
    except KnowledgeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Timeout:
        print(
            "The dataset workspace is busy. Retry when its current operation finishes.",
            file=sys.stderr,
        )
        return 1
    except (OSError, UnicodeError):
        print("The dataset workspace could not be read or written.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print(
            "Acquisition interrupted. Committed decisions remain in the local journal.",
            file=sys.stderr,
        )
        return 130
    return 0
