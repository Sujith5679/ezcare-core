"""Phase A: bounded publisher OER intake and isolated, rights-filtered staging.

The owner CLI only. No application activation, embeddings, training or live LLMs.
"""

import argparse
import json
import sqlite3
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from .controlled.network import BatchFetch
from .documents import canonical, digest
from .registry import PROJECT_ROOT, KnowledgeError

MANIFEST = PROJECT_ROOT / "docs/knowledge/phase-a-oer-001.json"
APPROVED = "701c6c4a563e73f725b3c2d46b1586464bf525a5fecf20fd4c1f17f0519bb8a5"
CONTINUATION = "726cecb927772c68853077905bc659347dd1a0856f257a655bf3dc879d45d89f"


def manifest(batch="001"):
    path = MANIFEST if batch == "001" else PROJECT_ROOT / "docs/knowledge/phase-a-oer-002.json"
    value = json.loads(path.read_text(encoding="utf-8"))
    if batch not in {"001", "002"} or digest(canonical(value)) != (
        APPROVED if batch == "001" else CONTINUATION
    ):
        raise KnowledgeError("Changed Phase A destinations/budgets require new authorization.")
    return value


def acquire(root, authorization, batch="001"):
    from .oer import rights

    value = manifest(batch)
    pin = APPROVED if batch == "001" else CONTINUATION
    if authorization != pin:
        raise KnowledgeError("The exact owner-approved Phase A manifest digest is required.")
    fetch = BatchFetch(root, value, allow_network=True)
    timer = fetch.home / "authorization.json"
    if not timer.exists():
        fetch.write_report(
            timer,
            canonical(
                {
                    "manifest_sha256": pin,
                    "authority": "owner_explicit_bounded_batch_reply",
                    "issued_at": datetime.now(UTC).isoformat(),
                    "expires_epoch": time.time() + value["limits"]["deadline_seconds"],
                }
            ),
        )
    until = json.loads(timer.read_text(encoding="utf-8"))["expires_epoch"]
    robots = {}
    stopped = set()
    book_rights = {}
    if batch == "002":
        prior = BatchFetch(root, manifest(), allow_network=False)
        cached = {p["url"]: p for p in prior.receipt["pages"]}
        for proof in value["prior_policy_bodies"]:
            row = cached.get(proof["url"])
            if not row or row.get("sha256") != proof["sha256"]:
                raise KnowledgeError("Continuation rights/robots proof changed.")
            _, body = prior.get(proof["url"])
            if body is None:
                raise KnowledgeError("Missing retained policy body.")
            if proof["url"].endswith("/robots.txt"):
                rules = RobotFileParser()
                rules.parse(body.decode("utf-8-sig").splitlines())
                robots[urlsplit(proof["url"]).hostname] = rules
            else:
                book = next(b for b in value["books"] if b["url"] == proof["url"])
                book_rights[book["id"]] = rights(body)["rights_state"]
    outcomes = []
    for page in value["pages"]:
        host = urlsplit(page["url"]).hostname
        if time.time() >= until:
            outcomes.append({"url": page["url"], "state": "authorization_deadline_expired"})
            break
        if host in stopped:
            outcomes.append({"url": page["url"], "state": "publisher_held"})
            continue
        if page["role"] != "robots":
            rules = robots.get(host)
            if rules is None or not rules.can_fetch("EzCare-Research", page["url"]):
                outcomes.append({"url": page["url"], "state": "robots_disallow_or_unverified"})
                continue
        if (
            page["role"] in {"content", "oer_export"}
            and book_rights.get(page.get("book")) != "permitted_text_scope_with_conditions"
        ):
            outcomes.append({"url": page["url"], "state": "book_rights_held"})
            continue
        row, body = fetch.get(page["url"])
        outcomes.append(
            {
                "url": page["url"],
                "state": row["state"],
                "status": row.get("status"),
                "sha256": row.get("sha256"),
            }
        )
        if page["role"] == "robots" and body:
            rules = RobotFileParser()
            rules.parse(body.decode("utf-8-sig").splitlines())
            robots[host] = rules
        elif page["role"] == "policy" and body:
            book_rights[page["book"]] = rights(body)["rights_state"]
        if row.get("status") in {401, 403, 429}:
            stopped.add(host)
    result = {
        "batch": value["id"],
        "manifest_sha256": pin,
        "outcomes": outcomes,
        "requests": fetch.receipt["requests"],
        "charged_transfer_bytes": fetch.receipt["transferred"],
        "observed_body_bytes": sum(p.get("bytes", 0) for p in fetch.receipt["pages"]),
        "cost_inr": 0,
        "clinical_use_enabled": False,
    }
    fetch.write_report(fetch.home / "acquisition.json", canonical(result))
    return result


def inventory(root, output):
    """Metadata queries and small authority pins; reuse completed A3/A4 audits."""
    if output.exists():
        retained = json.loads(output.read_text(encoding="utf-8"))
        for relative, pin in retained["historical_pins"].items():
            if digest((PROJECT_ROOT / relative).read_bytes()) != pin["sha256"]:
                raise KnowledgeError("Historical recovery baseline changed; do not replace it.")
        return {
            "scope": "retained_metadata_recovery_reused",
            "pins": len(retained["historical_pins"]),
            "historical_publications": retained["historical_publications"],
        }
    journal = root / "registry/corpus.sqlite3"
    with sqlite3.connect(journal.resolve().as_uri() + "?mode=ro", uri=True) as db:
        states = [
            dict(source=s, state=t, count=n)
            for s, t, n in db.execute(
                "select source,status,count(*) from items group by source,status"
            )
        ]
        versions = db.execute("select count(*) from versions").fetchone()[0]
        chapters = db.execute("select count(*) from book_chapters").fetchone()[0]
    files = [
        PROJECT_ROOT / "docs/CONSTITUTION.md",
        root / "registry/sources.json",
        root / "registry/books.json",
        root / "registry/snapshots.json",
        root / "corpus/manifests/active.json",
    ]
    for folder in ("selection-e3", "selection-e31", "evaluation-e4"):
        home = root / "corpus" / folder
        files.extend(p for p in home.glob("*.json") if p.stat().st_size <= 8 * 1024**2)
        files.extend(p for p in home.glob("*vector*") if p.is_file())
    pins = {
        p.relative_to(PROJECT_ROOT).as_posix(): {
            "sha256": digest(p.read_bytes()),
            "bytes": p.stat().st_size,
        }
        for p in sorted(set(files))
        if p.exists()
    }
    report = {
        "scope": "metadata_only_existing_audits_reused",
        "journal_states": states,
        "journal_versions": versions,
        "separate_chapter_rows": chapters,
        "historical_publications": 31998,
        "historical_normalized_records": 32018,
        "target_publications": 50000,
        "remaining_before_this_batch": 18002,
        "warning": "Chapter counts are not additional publications; inventory.json is a legacy adapter snapshot, not the canonical expansion count.",
        "historical_pins": pins,
        "created_at": datetime.now(UTC).isoformat(),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(canonical(report))
    return {k: v for k, v in report.items() if k != "historical_pins"} | {"pins": len(pins)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("inventory", "acquire", "stage", "query", "verify"))
    parser.add_argument("--authorization-sha256")
    parser.add_argument("--batch", choices=("001", "002"), default="001")
    parser.add_argument("--root", type=Path, default=PROJECT_ROOT / "data")
    parser.add_argument("--query", default="pharmacokinetics absorption")
    args = parser.parse_args()
    home = args.root / "corpus/phase-a-oer-001"
    if args.action == "inventory":
        result = inventory(args.root, home / "recovery.json")
    elif args.action == "acquire":
        result = acquire(args.root, args.authorization_sha256, args.batch)
    else:
        from .phase_a_stage import query, stage, verify

        result = (
            stage(args.root)
            if args.action == "stage"
            else query(args.root, args.query)
            if args.action == "query"
            else verify(args.root)
        )
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
