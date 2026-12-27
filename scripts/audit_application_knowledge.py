"""Read current corpus counts and staging reports without changing acquisition data."""

import json
import sqlite3
from contextlib import closing
from pathlib import Path

from ezcare_core.knowledge.integrated_index import active

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    if not path.is_file():
        return None
    if path.stat().st_size > 2 * 1024**2:
        raise ValueError("Unexpected inventory report size.")
    return json.loads(path.read_bytes())


def main():
    registry = ROOT / "data/registry/corpus.sqlite3"
    with closing(sqlite3.connect(registry.as_uri() + "?mode=ro", uri=True)) as db, db:
        db.execute("begin")
        statuses = dict(db.execute("select status,count(*) from items group by status"))
        licenses = dict(
            db.execute("""
            select v.license,count(*) from versions v join items i
            on i.id=v.item and i.current_hash=v.hash
            where i.status='normalized' group by v.license
        """)
        )
        publications = dict(
            db.execute("""
            select v.publication_type,count(*) from versions v join items i
            on i.id=v.item and i.current_hash=v.hash
            where i.status='normalized' group by v.publication_type
        """)
        )
    home = ROOT / "local-data"
    try:
        _, indexed = active()
    except FileNotFoundError:
        indexed = None
    staged = [
        result
        for path in (home / "pretraining-education-001").glob("*/result.json")
        if (result := read(path)) is not None
    ]
    wiki = read(home / "manual-acquisition/wikipedia/normalized/20261201/results.json")
    print(
        json.dumps(
            {
                "registry_statuses": statuses,
                "current_normalized_by_license": licenses,
                "current_normalized_by_publication_type": publications,
                "active_acquired_index": {
                    k: indexed[k] for k in ("documents", "passages", "vectors", "generation")
                }
                if indexed
                else None,
                "pretraining_staging": staged,
                "wikipedia_snapshot_counts": {
                    k: v for k, v in (wiki or {}).items() if type(v) is int
                },
                "training_clearance_granted_by_audit": 0,
                "notes": "Candidate and document counts use registry states; license metadata does not grant use or training clearance.",
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
