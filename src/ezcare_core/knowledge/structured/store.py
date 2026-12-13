"""Small local candidate registry and append-only technical review history."""

import json
import sqlite3
from datetime import UTC, datetime

from filelock import FileLock

from ..documents import canonical, digest
from ..registry import KnowledgeError, safe_path
from .contracts import ASPECTS, Association, Evidence, Terminology

SCHEMA = """
create table if not exists meta(key text primary key, payload text not null);
create table if not exists topics(id text primary key, name text not null, payload text not null);
create table if not exists focuses(id text primary key, name text not null, payload text not null);
create table if not exists evidence(id text primary key, document text not null, version text not null,
 collection text not null, language text not null, payload text not null, sha text not null,
 lifecycle text not null default 'current');
create table if not exists associations(id text primary key, evidence text not null references evidence(id),
 focus text not null references focuses(id), aspect text not null, payload text not null, sha text not null,
 decision text not null default 'pending');
create index if not exists lookup on associations(focus,aspect,decision);
create table if not exists reviews(seq integer primary key, association text not null references associations(id),
 evidence_sha text not null, decision text not null, reason text not null, actor text not null, created text not null);
create table if not exists terms(alias text not null, focus text not null references focuses(id),
 relation text not null, status text not null, provenance text not null, primary key(alias,focus));
create table if not exists lifecycle_events(seq integer primary key, evidence text not null references evidence(id),
 state text not null, reason text not null, created text not null);
pragma user_version=1;
"""
REASONS = {
    "direct_source_relevance",
    "wrong_topic",
    "aspect_not_supported",
    "population_mismatch",
    "context_missing",
    "uncertain_scope",
    "source_withdrawn",
    "source_superseded",
}


def encode(value):
    return canonical(value).decode()


class Store:
    def __init__(self, root, *, writable=False):
        self.root, self.writable = root, writable
        self.home = safe_path(root, "corpus", "structured-e2")
        self.path = safe_path(self.home, "knowledge.sqlite3")
        self.lock = FileLock(safe_path(self.home, "knowledge.lock"), timeout=0)

    def __enter__(self):
        if self.writable:
            self.home.mkdir(parents=True, exist_ok=True)
            self.lock.acquire()
        try:
            self.db = sqlite3.connect(
                self.path if self.writable else self.path.as_uri() + "?mode=ro",
                uri=not self.writable,
            )
            self.db.row_factory = sqlite3.Row
            self.db.execute("pragma foreign_keys=on")
            version = self.db.execute("pragma user_version").fetchone()[0]
            if version not in (0, 1):
                raise KnowledgeError("Unsupported structured registry version.")
            if self.writable:
                self.db.executescript(SCHEMA)
                size = self.db.execute("pragma page_size").fetchone()[0]
                self.db.execute(f"pragma max_page_count={64 * 1024**2 // size}")
            else:
                if version != 1:
                    raise KnowledgeError("Build the versioned structured registry first.")
                self.db.execute("pragma query_only=on")
            self.db.execute("begin")
            return self
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            if self.writable:
                self.lock.release()
            raise

    def __exit__(self, kind, *_):
        try:
            if kind is None and self.writable:
                self.db.commit()
            else:
                self.db.rollback()
            self.db.close()
        finally:
            if self.writable:
                self.lock.release()

    def metadata(self):
        row = self.db.execute("select payload from meta where key='import'").fetchone()
        if not row:
            raise KnowledgeError("The structured registry is incomplete.")
        return json.loads(row[0])

    def initialize(self, meta, topics, focuses, records, associations):
        existing = self.db.execute("select payload from meta where key='import'").fetchone()
        if existing:
            if json.loads(existing[0]) != meta:
                raise KnowledgeError(
                    "Changed imports require a separately reviewed registry version."
                )
            return False
        self.db.executemany(
            "insert into topics values(?,?,?)", [(t["id"], t["name"], encode(t)) for t in topics]
        )
        self.db.executemany(
            "insert into focuses values(?,?,?)", [(f["id"], f["name"], encode(f)) for f in focuses]
        )
        for record in records:
            payload = canonical(record.model_dump(mode="json"))
            self.db.execute(
                "insert into evidence(id,document,version,collection,language,payload,sha) values(?,?,?,?,?,?,?)",
                (
                    record.id,
                    record.source.document_id,
                    record.source.source_version,
                    record.collection,
                    record.language,
                    payload.decode(),
                    digest(payload),
                ),
            )
        for association in associations:
            payload = canonical(association.model_dump(mode="json"))
            self.db.execute(
                "insert into associations(id,evidence,focus,aspect,payload,sha) values(?,?,?,?,?,?)",
                (
                    association.id,
                    association.evidence,
                    association.focus,
                    association.aspect,
                    payload.decode(),
                    digest(payload),
                ),
            )
        self.db.execute("insert into meta values('import',?)", (encode(meta),))
        return True

    def evidence(self, identity):
        row = self.db.execute("select * from evidence where id=?", (identity,)).fetchone()
        if row is None or digest(row["payload"].encode()) != row["sha"]:
            raise KnowledgeError("Missing or corrupt structured evidence pointer.")
        record = Evidence.model_validate_json(row["payload"])
        if (
            record.id != row["id"]
            or record.source.document_id != row["document"]
            or record.source.source_version != row["version"]
            or record.collection != row["collection"]
            or record.language != row["language"]
        ):
            raise KnowledgeError("The structured source pointer and lookup index disagree.")
        return record, row["lifecycle"], row["sha"]

    def associations(self, focus, aspects):
        values = []
        for row in self.db.execute(
            "select * from associations where focus=? order by id", (focus,)
        ):
            if row["aspect"] not in aspects:
                continue
            if digest(row["payload"].encode()) != row["sha"]:
                raise KnowledgeError("A structured association failed integrity verification.")
            association = Association.model_validate_json(row["payload"])
            if (association.id, association.evidence, association.focus, association.aspect) != (
                row["id"],
                row["evidence"],
                row["focus"],
                row["aspect"],
            ):
                raise KnowledgeError("The structured association and lookup index disagree.")
            if row["decision"] != "pending":
                receipt = self.db.execute(
                    "select evidence_sha,decision from reviews where association=? order by seq desc limit 1",
                    (association.id,),
                ).fetchone()
                _, _, current_revision = self.evidence(association.evidence)
                if (
                    receipt is None
                    or receipt[0] != current_revision
                    or receipt[1] != row["decision"]
                ):
                    raise KnowledgeError(
                        "Technical review status lacks a current bound review receipt."
                    )
            values.append((association, row["decision"]))
        return values

    def review(self, identity, decision, reason, revision, *, confirmed=False):
        if (
            not self.writable
            or not confirmed
            or decision not in {"accept", "reject", "uncertain", "context-required"}
            or reason not in REASONS
        ):
            raise KnowledgeError(
                "An explicit owner technical decision and finite review reason are required."
            )
        compatible = {
            "accept": {"direct_source_relevance"},
            "reject": {"wrong_topic", "aspect_not_supported", "population_mismatch"},
            "uncertain": {"uncertain_scope"},
            "context-required": {"context_missing", "population_mismatch", "uncertain_scope"},
        }
        if reason not in compatible[decision]:
            raise KnowledgeError(
                "The review reason does not support the requested technical decision."
            )
        row = self.db.execute(
            "select evidence from associations where id=?", (identity,)
        ).fetchone()
        if row is None:
            raise KnowledgeError("Unknown association.")
        _, lifecycle, actual = self.evidence(row[0])
        if actual != revision or lifecycle != "current":
            raise KnowledgeError(
                "The technical review refers to a stale or unavailable evidence revision."
            )
        self.db.execute(
            "insert into reviews(association,evidence_sha,decision,reason,actor,created) values(?,?,?,?,?,?)",
            (identity, revision, decision, reason, "local_owner", datetime.now(UTC).isoformat()),
        )
        self.db.execute("update associations set decision=? where id=?", (decision, identity))
        return {
            "association": identity,
            "technical_decision": decision,
            "clinical_review": "pending",
        }

    def invalidate(self, identity, state, reason, *, confirmed=False):
        if (
            not self.writable
            or not confirmed
            or state not in {"withdrawn", "superseded"}
            or reason not in REASONS
        ):
            raise KnowledgeError("Explicit owner invalidation with a finite reason is required.")
        self.evidence(identity)
        self.db.execute("update evidence set lifecycle=? where id=?", (state, identity))
        self.db.execute(
            "insert into lifecycle_events(evidence,state,reason,created) values(?,?,?,?)",
            (identity, state, reason, datetime.now(UTC).isoformat()),
        )
        return {"evidence": identity, "state": state, "clinical_review": "pending"}

    def queue(self):
        rows, cache = [], {}
        for focus in self.db.execute("select id from focuses order by id"):
            for association, decision in self.associations(focus[0], ASPECTS):
                if association.evidence not in cache:
                    cache[association.evidence] = self.evidence(association.evidence)
                _, lifecycle, revision = cache[association.evidence]
                rows.append(
                    {
                        "id": association.id,
                        "evidence": association.evidence,
                        "focus": association.focus,
                        "aspect": association.aspect,
                        "decision": decision,
                        "revision": revision,
                        "lifecycle": lifecycle,
                        "triage_flags": association.triage_flags,
                        "clinical_review": "pending",
                    }
                )
        return sorted(
            rows,
            key=lambda r: (
                r["aspect"] not in {"warning_signs", "precautions"},
                r["focus"],
                r["aspect"],
                r["id"],
            ),
        )

    def terminology(self, value, *, confirmed=False):
        value = value if isinstance(value, Terminology) else Terminology.model_validate(value)
        if not self.writable or (
            value.status == "verified"
            and (
                not confirmed
                or not value.reviewer
                or value.review_status != "verified_publisher_terminology"
            )
        ):
            raise KnowledgeError(
                "Verified terminology requires explicit source-linked owner review."
            )
        self.evidence(value.evidence)
        self.db.execute(
            "insert or replace into terms values(?,?,?,?,?)",
            (
                value.alias.casefold().strip(),
                value.focus,
                value.relation,
                value.status,
                encode(value.model_dump(mode="json")),
            ),
        )
