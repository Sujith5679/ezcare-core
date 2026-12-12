"""Separate transactional candidate and gap ledger, with fixture-only index activation."""

import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime

from filelock import FileLock

from ..documents import canonical, digest
from ..registry import KnowledgeError, safe_path

SCHEMA = """
create table if not exists gaps(
 id text primary key, request text not null, priority text not null,
 coverage text default 'unassessed', discovery text default 'pending',
 acquisition text default 'pending', review text default 'pending',
 resolution text default 'open', visits integer not null default 1
);
create table if not exists candidates(
 id text primary key, item text not null, state text not null,
 finding text not null default '{}', offline_review integer not null default 0
);
create table if not exists gap_items(
 gap_id text references gaps(id), candidate_id text references candidates(id),
 primary key(gap_id,candidate_id)
);
create table if not exists events(
 seq integer primary key, candidate_id text references candidates(id),
 old_state text, new_state text not null, actor text not null,
 reason text not null, created text not null
);
create table if not exists plans(
 id text primary key, candidate_id text references candidates(id),
 payload text not null, status text not null, previous text
);
create table if not exists fixture_active(
 singleton integer primary key check(singleton=1), plan text references plans(id)
);
pragma user_version = 1;
"""
TERMINAL = {
    "rights_review_required",
    "eligible_for_offline_review",
    "quality_review_required",
    "privacy_review_required",
    "duplicate_candidate",
    "quarantined",
    "rejected",
    "withdrawn",
    "superseded",
    "approved_for_bounded_offline_indexing",
}
EDGES = {
    "discovered": {
        "rights_review_required",
        "approved_for_acquisition",
        "withdrawn",
        "quality_review_required",
        "privacy_review_required",
    },
    "approved_for_acquisition": {"acquired", "quarantined", "withdrawn"},
    "acquired": {"normalized", "quarantined", "withdrawn"},
    "normalized": TERMINAL - {"approved_for_bounded_offline_indexing", "rejected"},
    "eligible_for_offline_review": {
        "approved_for_bounded_offline_indexing",
        "quarantined",
        "rejected",
        "withdrawn",
        "superseded",
    },
    "approved_for_bounded_offline_indexing": {"quarantined", "rejected", "withdrawn", "superseded"},
    **{
        state: {"rejected", "quarantined", "withdrawn", "superseded"}
        for state in (
            "rights_review_required",
            "quality_review_required",
            "privacy_review_required",
            "duplicate_candidate",
        )
    },
}
REASONS = frozenset(
    {
        "rights_unresolved",
        "retained_scope_restricted",
        "integrity_failure",
        "reviewed_fixture_scope",
        "technical_review",
        "out_of_scope",
        "duplicate",
        "withdrawal",
        "superseded",
        "correction_notice",
        "license_changed",
    }
)


def _json(value):
    return canonical(value).decode()


def _now():
    return datetime.now(UTC).isoformat()


class Store:
    def __init__(self, root, *, fixture=False, limit=2 * 1024**2):
        self.fixture = fixture
        self.limit = limit
        self.home = safe_path(
            root, "corpus", "acquisition-e-fixture" if fixture else "acquisition-e"
        )
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = safe_path(self.home, "review.sqlite3")
        self.lock = FileLock(safe_path(self.home, "review.lock"), timeout=0)
        self.lock.acquire()
        try:
            self.db = sqlite3.connect(self.path, timeout=1)
            self.db.row_factory = sqlite3.Row
            self.db.execute("pragma foreign_keys = on")
            version = self.db.execute("pragma user_version").fetchone()[0]
            if version not in (0, 1) or self.path.stat().st_size > limit:
                raise KnowledgeError(
                    "The isolated E ledger is outside its version or storage budget."
                )
            size = self.db.execute("pragma page_size").fetchone()[0]
            self.db.execute(f"pragma max_page_count = {limit // size}")
            if not version:
                self.db.executescript(SCHEMA)
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            self.lock.release()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            self.db.close()
        finally:
            self.lock.release()

    def ensure_gap(self, gap, *, resume=False):
        with self.db:
            row = self.db.execute("select * from gaps where id=?", (gap.id,)).fetchone()
            if row:
                self.db.execute("update gaps set visits=visits+1 where id=?", (gap.id,))
                if resume:
                    self.db.execute("update gaps set acquisition='pending' where id=?", (gap.id,))
            else:
                self.db.execute(
                    "insert into gaps(id,request,priority) values (?,?,?)",
                    (gap.id, _json(asdict(gap)), gap.priority),
                )
        return bool(row)

    def gap(self, identity):
        row = self.db.execute("select * from gaps where id=?", (identity,)).fetchone()
        if row is None:
            raise KnowledgeError("Unknown E gap identifier.")
        return dict(row) | {"request": json.loads(row["request"])}

    def status(self, gap, *, coverage=None, acquisition=None, discovery=None, resolution=None):
        with self.db:
            self.db.execute(
                """update gaps set coverage=coalesce(?,coverage), acquisition=coalesce(?,acquisition),
                  discovery=coalesce(?,discovery),resolution=coalesce(?,resolution) where id=?""",
                (coverage, acquisition, discovery, resolution, gap),
            )

    def register(self, gap, item):
        if bool(item.fixture) != self.fixture:
            raise KnowledgeError("Candidate and ledger origins must match.")
        with self.db:
            result = self.db.execute(
                "insert or ignore into candidates(id,item,state) values (?,?,'discovered')",
                (item.id, _json(asdict(item))),
            )
            self.db.execute("insert or ignore into gap_items values (?,?)", (gap, item.id))
            if result.rowcount:
                self._event(item.id, None, "discovered", "workflow", "exact_local_identity")
        return self.candidate(item.id)

    def candidate(self, identity):
        row = self.db.execute("select * from candidates where id=?", (identity,)).fetchone()
        if not row:
            raise KnowledgeError("Unknown E candidate identifier.")
        return dict(row) | {"item": json.loads(row["item"]), "finding": json.loads(row["finding"])}

    def _event(self, identity, old, new, actor, reason):
        self.db.execute(
            "insert into events(candidate_id,old_state,new_state,actor,reason,created) values (?,?,?,?,?,?)",
            (identity, old, new, actor, reason, _now()),
        )

    def _change(self, row, state, actor, reason, finding=None):
        old, key = row["state"], row["id"]
        if state not in EDGES.get(old, ()):
            raise KnowledgeError("The requested candidate transition is outside its review policy.")
        result = self.db.execute(
            """update candidates set state=?, finding=coalesce(?,finding)
               where id=? and state=?""",
            (state, _json(finding) if finding is not None else None, key, old),
        )
        if result.rowcount != 1:
            raise KnowledgeError("The candidate changed during this decision.")
        self._event(key, old, state, actor, reason)
        if state in {"withdrawn", "superseded", "rejected", "quarantined"}:
            self.db.execute("update plans set status='invalidated' where candidate_id=?", (key,))
            self.db.execute(
                "delete from fixture_active where plan in (select id from plans where candidate_id=?)",
                (key,),
            )

    def advance(self, identity, state, reason, finding=None):
        with self.db:
            row = self.candidate(identity)
            self._change(row, state, "workflow", reason, finding)
        return self.candidate(identity)

    def review(self, identity, decision, reason, *, confirmed=False):
        if not confirmed or reason not in REASONS:
            raise KnowledgeError(
                "An explicit local owner decision and a registered review note are required."
            )
        with self.db:
            row = self.candidate(identity)
            if decision == "approve-offline-review":
                if row["state"] != "eligible_for_offline_review" or not row["finding"].get(
                    "a4_eligible"
                ):
                    raise KnowledgeError(
                        "Current licensing and A4 findings block the offline review."
                    )
                self.db.execute("update candidates set offline_review=1 where id=?", (identity,))
                self._event(identity, row["state"], row["state"], "local_owner", reason)
            elif decision == "approve-index-plan":
                if not (
                    self.fixture
                    and row["offline_review"]
                    and row["finding"].get("a4_eligible")
                    and row["finding"].get("fixture_verified")
                ):
                    raise KnowledgeError(
                        "Index planning requires a reviewed eligible synthetic fixture."
                    )
                self._change(row, "approved_for_bounded_offline_indexing", "local_owner", reason)
            elif decision in {"rejected", "quarantined"}:
                self._change(row, decision, "local_owner", reason)
            else:
                raise KnowledgeError("Unknown local E review decision.")
            self.db.execute(
                "update gaps set review=? where id in (select gap_id from gap_items where candidate_id=?)",
                (decision, identity),
            )
        return self.candidate(identity)

    def history(self, identity):
        self.candidate(identity)
        return [
            dict(row)
            for row in self.db.execute(
                "select seq,old_state,new_state,actor,reason,created from events where candidate_id=? order by seq",
                (identity,),
            )
        ]

    def list_candidates(self):
        return [
            self.candidate(row[0])
            for row in self.db.execute("select id from candidates order by id")
        ]

    def plan(self, identity, layout):
        if not self.fixture or not layout.get("synthetic") or not layout.get("children"):
            raise KnowledgeError("E only materializes an index proposal in the synthetic ledger.")
        with self.db:
            row = self.candidate(identity)
            if row["state"] != "approved_for_bounded_offline_indexing":
                raise KnowledgeError("An approved bounded index-planning decision is required.")
            payload = {
                "schema_version": 1,
                "mode": "synthetic_plan_only",
                "candidate": identity,
                "document": row["item"]["document"],
                "version": row["item"]["version"],
                "cleaned_sha256": row["finding"]["cleaned_sha256"],
                "layout": layout,
                "collection_delta": {"patient_education": 1},
                "activation_target": "fixture_ledger",
            }
            plan_id = digest(canonical(payload))
            self.db.execute(
                "insert or ignore into plans(id,candidate_id,payload,status) values (?,?,?,'proposed')",
                (plan_id, identity, _json(payload)),
            )
        return {"id": plan_id, **payload}

    def fixture_transition(self, plan, action, *, confirmed=False):
        if not self.fixture or not confirmed or action not in {"promote", "rollback"}:
            raise KnowledgeError("This action is confined to confirmed synthetic index exercises.")
        with self.db:
            row = self.db.execute("select * from plans where id=?", (plan,)).fetchone()
            if not row or row["status"] == "invalidated":
                raise KnowledgeError("The fixture manifest is unavailable.")
            active = self.db.execute(
                "select plan from fixture_active where singleton = 1"
            ).fetchone()
            current = active[0] if active else None
            if action == "promote":
                if row["status"] != "proposed" or self.candidate(row["candidate_id"])["state"] != (
                    "approved_for_bounded_offline_indexing"
                ):
                    raise KnowledgeError(
                        "Current candidate authorization blocks fixture promotion."
                    )
                self.db.execute(
                    "update plans set status='promoted',previous=? where id=?", (current, plan)
                )
                target = plan
            else:
                if current != plan or row["status"] != "promoted":
                    raise KnowledgeError("Only the current fixture plan can roll back.")
                target = row["previous"]
                if target:
                    prior = self.db.execute("select * from plans where id=?", (target,)).fetchone()
                    if (
                        not prior
                        or prior["status"] == "invalidated"
                        or self.candidate(prior["candidate_id"])["state"]
                        != "approved_for_bounded_offline_indexing"
                    ):
                        raise KnowledgeError("Rollback cannot restore an ineligible candidate.")
                self.db.execute("update plans set status='rolled_back' where id=?", (plan,))
            self.db.execute("delete from fixture_active")
            if target:
                self.db.execute("insert into fixture_active values(1,?)", (target,))
        return {"action": action, "active_fixture_manifest": target}
