"""Local acquisition journal and immutable artifacts for expanded collections."""

import json
import shutil
import sqlite3
from contextlib import closing, contextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic
from typing import Literal

from filelock import FileLock
from pydantic import Field, ValidationError

from .documents import HexDigest, ParsedText, canonical, content_hash, digest
from .pipeline import _bounded, _write
from .registry import KnowledgeError, Model, safe_path

MIB = 1024**2
ARTIFACT_LIMIT = 16 * MIB
MIN_FREE = 64 * MIB


class Candidate(Model):
    source: str
    directory: str
    category: str
    key: str
    url: str
    domain: str | None = None
    identifiers: dict[str, str] = Field(default_factory=dict)
    metadata: dict[str, str] = Field(default_factory=dict)


class Record(ParsedText):
    schema_version: Literal[2] = 2
    document_id: str
    source_id: str
    category: str
    source_url: str
    publisher: str
    jurisdiction: str
    license_id: str
    license_url: str
    redistribution: str
    attribution: str
    audience: str
    publication_type: str
    medical_domains: tuple[str, ...] = ()
    authors: tuple[str, ...] = ()
    identifiers: dict[str, str] = Field(default_factory=dict)
    source_metadata: dict[str, str | list[str]] = Field(default_factory=dict)
    correction_status: str = "unknown"
    retraction_status: str = "unknown"
    expression_of_concern_status: str = "unknown"
    clinical_review: Literal["pending"] = "pending"
    source_review: Literal["scope_and_rights_checked"] = "scope_and_rights_checked"
    processing_status: Literal["normalized"] = "normalized"
    flags: tuple[str, ...] = ()
    content_sha256: HexDigest


def record(candidate: Candidate, parsed: ParsedText, **metadata) -> Record:
    return Record(
        **parsed.model_dump(),
        document_id=f"{candidate.source}:{candidate.key}",
        source_id=candidate.source,
        category=candidate.category,
        source_url=candidate.url,
        medical_domains=(candidate.domain,) if candidate.domain else (),
        identifiers=candidate.identifiers,
        content_sha256=content_hash(parsed.title, parsed.sections),
        **metadata,
    )


def _now() -> str:
    return datetime.now(UTC).isoformat()


SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, category TEXT NOT NULL,
    domain TEXT, key TEXT NOT NULL, candidate TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', reason TEXT,
    downloaded INTEGER NOT NULL DEFAULT 0, current_hash TEXT,
    checked TEXT, UNIQUE (source, key)
);
CREATE INDEX IF NOT EXISTS queue ON items(source, status, category, domain, id);
CREATE TABLE IF NOT EXISTS artifacts (
    path TEXT PRIMARY KEY, hash TEXT NOT NULL, size INTEGER NOT NULL, kind TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS versions (
    item INTEGER NOT NULL REFERENCES items(id), hash TEXT NOT NULL,
    raw_path TEXT NOT NULL REFERENCES artifacts(path),
    record_path TEXT NOT NULL REFERENCES artifacts(path),
    content_hash TEXT NOT NULL, acquired TEXT NOT NULL, license TEXT NOT NULL,
    publication_type TEXT NOT NULL, published TEXT, audience TEXT NOT NULL,
    PRIMARY KEY (item, hash)
);
CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, item INTEGER NOT NULL REFERENCES items(id));
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY, item INTEGER NOT NULL REFERENCES items(id),
    status TEXT NOT NULL, reason TEXT, recorded TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discovery (key TEXT PRIMARY KEY, cursor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS research_topics (
    item INTEGER NOT NULL REFERENCES items(id), domain TEXT NOT NULL,
    PRIMARY KEY (item, domain)
);
CREATE TABLE IF NOT EXISTS verified_artifacts (
    path TEXT PRIMARY KEY REFERENCES artifacts(path), hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS book_chapters (
    item INTEGER NOT NULL, version TEXT NOT NULL, ordinal INTEGER NOT NULL,
    document_id TEXT NOT NULL, raw_path TEXT NOT NULL REFERENCES artifacts(path),
    record_path TEXT NOT NULL REFERENCES artifacts(path),
    PRIMARY KEY(item,version,document_id),
    FOREIGN KEY(item,version) REFERENCES versions(item,hash)
);
CREATE TABLE IF NOT EXISTS terminology_releases (
    source TEXT NOT NULL, category TEXT NOT NULL, hash TEXT NOT NULL,
    raw_path TEXT NOT NULL REFERENCES artifacts(path),
    record_path TEXT NOT NULL REFERENCES artifacts(path),
    manifest_path TEXT NOT NULL REFERENCES artifacts(path),
    records INTEGER NOT NULL, relationships INTEGER NOT NULL, acquired TEXT NOT NULL,
    PRIMARY KEY(source,category,hash)
);
"""


class Corpus:
    def __init__(self, root: Path, storage_limit: int) -> None:
        self.root = root.resolve()
        self.storage_limit = storage_limit
        db_path = safe_path(self.root, "registry", "corpus.sqlite3")
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = FileLock(safe_path(self.root, "registry", "corpus.lock"), timeout=0)
        self.db_path = db_path
        self.artifact_guard = None

    def __enter__(self):
        self.lock.acquire()
        try:
            self.db = sqlite3.connect(self.db_path)
            self.db.row_factory = sqlite3.Row
            self.db.execute("PRAGMA foreign_keys=ON")
            self.db.executescript(SCHEMA)
            self.in_batch = False
            self.stored_bytes = self.db.execute(
                "SELECT coalesce(sum(size),0) FROM artifacts"
            ).fetchone()[0]
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            self.lock.release()
            raise
        return self

    def __exit__(self, *_):
        self.db.close()
        self.lock.release()

    @contextmanager
    def write_batch(self):
        self.in_batch = True
        original_size = self.stored_bytes
        try:
            with self.db:
                yield
        except BaseException:
            self.stored_bytes = original_size
            raise
        finally:
            self.in_batch = False

    def _transaction(self):
        return nullcontext() if self.in_batch else self.db

    def discover(self, candidates, *, downloaded=False, progress=None) -> int:
        page = tuple(candidates)
        with self._transaction():
            self.db.executemany(
                """INSERT OR IGNORE INTO research_topics
                SELECT id,? FROM items WHERE source=? AND key=? AND ? IS NOT NULL""",
                (
                    (c.domain, c.source, c.key, c.domain)
                    for c in page
                    if c.source in {"pubmed_central", "europe_pmc"}
                ),
            )
            added = self.db.executemany(
                "INSERT OR IGNORE INTO items(source,category,domain,key,candidate,downloaded) VALUES(?,?,?,?,?,?)",
                (
                    (c.source, c.category, c.domain, c.key, c.model_dump_json(), downloaded)
                    for c in page
                ),
            ).rowcount
            self.db.executemany(
                """UPDATE items SET candidate=json_set(candidate,'$.metadata',json(?)),
                downloaded=max(downloaded,?) WHERE source=? AND key=? AND status!='normalized'""",
                ((canonical(c.metadata).decode(), downloaded, c.source, c.key) for c in page),
            )
            if progress:
                self.db.execute("INSERT OR REPLACE INTO discovery VALUES(?,?)", progress)
        return added

    def entries(
        self, source, category, domain, limit, statuses, *, after=0, balanced=False, reason=None
    ):
        bindings = ",".join("?" for _ in statuses)
        scores = (
            """LEFT JOIN (SELECT domain,count(*) documents FROM items
            WHERE source IN ('pubmed_central','europe_pmc') AND status='normalized'
            GROUP BY domain) score ON score.domain=i.domain"""
            if balanced
            else ""
        )
        order = "coalesce(score.documents,0),i.id" if balanced else "i.id"
        return self.db.execute(
            f"""SELECT i.* FROM items i {scores} WHERE i.source=? AND i.status IN ({bindings})
            AND (? IS NULL OR i.category=?) AND (? IS NULL OR i.domain=?)
            AND (? IS NULL OR i.reason=?) AND i.id>?
            ORDER BY {order} LIMIT ?""",
            (source, *statuses, category, category, domain, domain, reason, reason, after, limit),
        ).fetchall()

    def item(self, candidate):
        return self.db.execute(
            "SELECT * FROM items WHERE source=? AND key=?", (candidate.source, candidate.key)
        ).fetchone()

    def cursor(self, key: str) -> str | None:
        row = self.db.execute("SELECT cursor FROM discovery WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def save_cursor(self, key: str, cursor: str) -> None:
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO discovery VALUES(?,?)", (key, cursor))

    def artifact(self, directory: str, kind: str, extension: str, data: bytes) -> str:
        if len(data) > ARTIFACT_LIMIT:
            raise KnowledgeError("A corpus artifact exceeds its per-object size limit.")
        hash_value = digest(data)
        parts = (
            "datasets",
            *directory.split("/"),
            kind,
            hash_value[:2],
            f"{hash_value}.{extension}",
        )
        path = safe_path(self.root, *parts)
        relative = "/".join(parts)
        existing = self.db.execute("SELECT 1 FROM artifacts WHERE path=?", (relative,)).fetchone()
        if existing is None:
            guard = (
                self.artifact_guard(relative, len(data)) if self.artifact_guard else nullcontext()
            )
            with guard:
                self.check_space(len(data))
                if path.exists():
                    if digest(_bounded(path, ARTIFACT_LIMIT)) != hash_value:
                        raise KnowledgeError("An interrupted acquisition left an invalid artifact.")
                else:
                    _write(path, data)
                with self._transaction():
                    self.db.execute(
                        "INSERT INTO artifacts VALUES(?,?,?,?)",
                        (relative, hash_value, len(data), kind),
                    )
            self.stored_bytes += len(data)
        return relative

    def check_space(self, size: int = 0) -> None:
        if self.stored_bytes + size > self.storage_limit:
            raise BudgetError("Configured corpus storage limit reached.")
        if shutil.disk_usage(self.root).free < MIN_FREE + size:
            raise BudgetError("Free disk space is below the acquisition reserve.")

    def transition(self, item, status: str, reason: str | None = None, *, downloaded=False) -> None:
        with self._transaction():
            self.db.execute(
                """UPDATE items SET status=?, reason=?, checked=?, downloaded=max(downloaded,?)
                WHERE id=?""",
                (status, reason, _now(), downloaded, item["id"]),
            )
            self.db.execute(
                "INSERT INTO events(item,status,reason,recorded) VALUES(?,?,?,?)",
                (item["id"], status, reason, _now()),
            )

    def owners(self, aliases: dict[str, str], url: str, content: str | None = None) -> set[int]:
        keys = _aliases(aliases, url, content)
        binds = ",".join("?" for _ in keys)
        return {
            row[0]
            for row in self.db.execute(f"SELECT item FROM aliases WHERE alias IN ({binds})", keys)
        }

    def accept(self, item, doc: Record, raw_path: str, directory: str) -> None:
        owners = self.owners(doc.identifiers, doc.source_url, doc.content_sha256) - {item["id"]}
        if owners:
            status = "quarantined" if len(owners) > 1 else "duplicate"
            self.transition(
                item,
                status,
                "conflicting_identity" if len(owners) > 1 else "existing_identity_or_content",
                downloaded=True,
            )
            return
        data = canonical(doc.model_dump(mode="json")) + b"\n"
        path = self.artifact(directory, "processed", "jsonl", data)
        # An updated publisher object remains versioned even if extracted text is unchanged.
        version = digest(
            canonical([raw_path, path, doc.source_metadata.get("source_record_sha256")])
        )
        if item["status"] == "normalized":
            if item["current_hash"] == version:
                self.db.execute("UPDATE items SET checked=? WHERE id=?", (_now(), item["id"]))
                if not self.in_batch:
                    self.db.commit()
                return
            if doc.source_id == "medlineplus_genetics":
                prior = self.db.execute(
                    "SELECT record_path FROM versions WHERE item=? AND hash=?",
                    (item["id"], item["current_hash"]),
                ).fetchone()
                if prior and prior[0] == path:
                    self.db.execute("UPDATE items SET checked=? WHERE id=?", (_now(), item["id"]))
                    if not self.in_batch:
                        self.db.commit()
                    return
        with self._transaction():
            self.db.execute(
                "INSERT OR IGNORE INTO versions VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    item["id"],
                    version,
                    raw_path,
                    path,
                    doc.content_sha256,
                    _now(),
                    doc.license_id,
                    doc.publication_type,
                    str(doc.published_on) if doc.published_on else None,
                    doc.audience,
                ),
            )
            self.db.executemany(
                "INSERT OR IGNORE INTO aliases VALUES(?,?)",
                (
                    (key, item["id"])
                    for key in _aliases(doc.identifiers, doc.source_url, doc.content_sha256)
                ),
            )
            self.db.execute(
                """UPDATE items SET status='normalized', reason=NULL, downloaded=1,
                current_hash=?, checked=? WHERE id=?""",
                (version, _now(), item["id"]),
            )
            self.db.execute(
                "INSERT INTO events(item,status,reason,recorded) VALUES(?,?,?,?)",
                (
                    item["id"],
                    "normalized",
                    "updated" if item["current_hash"] != version and item["current_hash"] else None,
                    _now(),
                ),
            )

    def report(self) -> dict:
        def counts(query):
            return [dict(row) for row in self.db.execute(query)]

        return {
            "schema_version": 2,
            "generated_at": _now(),
            "sources": counts("""SELECT source, count(*) AS discovered, sum(downloaded) AS downloaded,
                sum(current_hash IS NOT NULL OR reason='existing_identity_or_content') AS normalized,
                sum(status='normalized') AS unique_eligible, sum(status='duplicate') AS duplicates,
                sum(status='quarantined') AS quarantined, sum(status='rejected') AS rejected,
                sum(status='failed') AS failed, sum(status='pending') AS pending_acquisition,
                sum(status='withdrawn') AS withdrawn, sum(status='normalized') AS pending_clinical_review,
                0 AS clinically_reviewed, 0 AS clinically_approved FROM items GROUP BY source"""),
            "coverage": counts("""SELECT i.source,i.category,coalesce(i.domain,'unclassified') AS domain,
                v.publication_type, v.audience, substr(v.published,1,4) AS publication_year,
                count(*) AS documents FROM items i JOIN versions v ON i.id=v.item AND i.current_hash=v.hash
                WHERE i.status='normalized' GROUP BY 1,2,3,4,5,6"""),
            "secondary_research_topics": counts("""SELECT t.domain,count(*) AS documents
                FROM research_topics t JOIN items i ON i.id=t.item WHERE i.status='normalized'
                AND t.domain!=i.domain GROUP BY t.domain"""),
            "book_chapters": counts("""SELECT i.source,count(*) AS chapters FROM book_chapters c
                JOIN items i ON i.id=c.item AND i.current_hash=c.version
                WHERE i.status='normalized' GROUP BY i.source"""),
            "terminology": counts("""SELECT * FROM terminology_releases r
                WHERE r.acquired=(SELECT max(n.acquired) FROM terminology_releases n
                WHERE n.source=r.source AND n.category=r.category) ORDER BY source,category"""),
            "licensing": counts("""SELECT i.source,v.license,count(*) AS documents FROM items i
                JOIN versions v ON i.id=v.item AND i.current_hash=v.hash WHERE i.status='normalized' GROUP BY 1,2"""),
            "reasons": counts("""SELECT source,status,reason,count(*) AS documents FROM items
                WHERE reason IS NOT NULL GROUP BY 1,2,3"""),
            "storage": counts("""SELECT substr(path,10,instr(substr(path,10),'/')-1) AS publisher,
                kind,count(*) AS files,sum(size) AS bytes FROM artifacts GROUP BY 1,2"""),
            "artifact_bytes": self.stored_bytes,
            "journal_bytes": self.db_path.stat().st_size,
            "version_count": self.db.execute("SELECT count(*) FROM versions").fetchone()[0],
            "free_disk_bytes": shutil.disk_usage(self.root).free,
        }

    def source_storage(self, directory: str) -> dict:
        rows = self.db.execute(
            "SELECT kind,sum(size) FROM artifacts WHERE substr(path,1,?)=? GROUP BY kind",
            (len(f"datasets/{directory}/"), f"datasets/{directory}/"),
        )
        return {f"{kind}_bytes": size for kind, size in rows}

    def validate(self, *, incremental=False) -> dict:
        start = monotonic()
        checked = 0
        predicate = (
            "WHERE NOT EXISTS (SELECT 1 FROM verified_artifacts v WHERE v.path=a.path AND v.hash=a.hash)"
            if incremental
            else ""
        )
        for row in self.db.execute(f"SELECT a.* FROM artifacts a {predicate} ORDER BY a.path"):
            data = _bounded(safe_path(self.root, *row["path"].split("/")), ARTIFACT_LIMIT)
            if len(data) != row["size"] or digest(data) != row["hash"]:
                raise KnowledgeError("A corpus artifact failed integrity verification.")
            if row["kind"] == "processed" and row["path"].startswith("datasets/orphadata/"):
                from .terminology import validate_terminology_artifact

                try:
                    validate_terminology_artifact(row["path"], data)
                except ValidationError:
                    raise KnowledgeError(
                        "A structured terminology artifact has invalid records."
                    ) from None
            elif row["kind"] == "processed":
                try:
                    doc = Record.model_validate_json(data)
                    if content_hash(doc.title, doc.sections) != doc.content_sha256:
                        raise KnowledgeError(
                            "A normalized corpus document failed content verification."
                        )
                except ValidationError:
                    raise KnowledgeError(
                        "A normalized corpus document failed schema verification."
                    ) from None
            checked += 1
            self.db.execute(
                "INSERT OR REPLACE INTO verified_artifacts VALUES(?,?)", (row["path"], row["hash"])
            )
        with closing(self.db.execute("PRAGMA foreign_key_check")) as check:
            if check.fetchone() is not None:
                raise KnowledgeError("The corpus journal failed its relationship check.")
        orphan = self.db.execute("""SELECT 1 FROM items i LEFT JOIN versions v
            ON i.id=v.item AND i.current_hash=v.hash WHERE i.status='normalized' AND v.item IS NULL LIMIT 1""").fetchone()
        if orphan:
            raise KnowledgeError("An eligible record is missing its current immutable version.")
        self.db.commit()
        return {"artifacts_validated": checked, "validation_seconds": round(monotonic() - start, 3)}


def _aliases(ids: dict[str, str], url: str, content: str | None) -> list[str]:
    canonical_url = url.rstrip("/").casefold()
    keys = [f"url:{canonical_url}"]
    keys.extend(
        f"{key}:{value.strip().casefold()}"
        for key, value in ids.items()
        if key in {"doi", "pmid", "pmcid", "isbn", "nbk"}
    )
    if content is not None:
        keys.append(f"text:{content}")
    return keys


class BudgetError(KnowledgeError):
    """The explicit batch budget was exhausted."""


def quarantine(corpus, item, candidate, data, reason) -> None:
    if data is not None:
        marker = {
            "source": candidate.source,
            "identity": candidate.key,
            "reason": reason,
            "source_sha256": digest(data),
        }
        corpus.artifact(candidate.directory, "quarantine", "json", canonical(marker))
    corpus.transition(item, "quarantined", reason, downloaded=data is not None)


def write_report(root: Path, kind: str, name: str, report: dict) -> None:
    path = safe_path(root, "reports", kind, f"{name}.json")
    _write(path, (json.dumps(report, indent=2, ensure_ascii=False) + "\n").encode())
