"""Separately authorized read-only E4 access through the existing E2/C adapter."""

import base64
import json
import time

from ..documents import canonical, digest
from ..registry import KnowledgeError
from ..selection import execution_db
from ..selection.execution_staging import authority, config_id
from ..structured.contracts import ASPECTS
from .authorization import medical_evaluation_gate, require_receipt, validate
from .dataset import query_scope
from .history import E31, original

ACTIONS = {"state", "terms", "exact", "lexical", "context", "assert"}
COMPARISON_COLLECTIONS = ("clinical_guidelines", "biomedical_research", "medical_references")


class CandidateStore:
    """Request-local pre-ranking restriction shared by E2 and C."""

    def __init__(self, store, evidence_ids):
        self.store, self.evidence_ids = store, frozenset(evidence_ids)

    def __getattr__(self, name):
        return getattr(self.store, name)

    def associations(self, *args, **kwargs):
        return [
            (association, decision)
            for association, decision in self.store.associations(*args, **kwargs)
            if association.evidence in self.evidence_ids
        ]


def aspects(kind):
    return {
        "information": ("definition",),
        "warning_signs": ("warning_signs",),
        "precautions": ("precautions",),
        "population": ("population",),
    }.get(kind, ASPECTS)


class EvaluationAccess:
    """The old SQL approval rows describe index provenance, never E4 permission.

    Every new query requires this E4 gate before reaching the existing read-only
    SQL function. There is no authorizer, staging, activation or migration path.
    """

    def __init__(self, root, checksum, phase, question, suite, adjudication, *, method, profile):
        self.root, self.checksum, self.phase_id = root, checksum, phase
        self.question_id, self.suite, self.adjudication = question, suite, adjudication
        self.method, self.profile = method, profile
        self.embedding_space = config_id(E31)
        self.manifest, self.receipt, self.phase = None, None, None
        self.read_scope = None

    def verify_request(self, request):
        self.manifest = self.profile.call(
            "manifest_validation", validate, self.root, self.checksum, profile=self.profile
        )
        self.receipt, self.phase = require_receipt(
            self.root, self.manifest, self.checksum, self.phase_id, "evaluate"
        )
        medical_evaluation_gate(self.adjudication)
        if (
            self.receipt.get("adjudication_sha256") != digest(canonical(self.adjudication))
            or self.adjudication.get("dataset_sha256") != self.manifest["suite_payload_sha256"]
            or self.adjudication.get("generation") != self.manifest["review_generation"]
        ):
            raise KnowledgeError("Independent review is not bound to this E4 evaluation approval.")
        if self.phase["model"] != "bge_small":
            raise KnowledgeError(
                "Model-specific indexing requires its separate reviewed executor and authorization."
            )
        question = query_scope(self.suite, self.question_id, self.phase["partition"])
        planned = {q["id"]: q for q in self.phase["evaluation_questions"]}
        if self.question_id not in planned or planned[self.question_id] != question:
            raise KnowledgeError("Question is outside the exact phase dataset.")
        expected_path = {"dense_exact": "dense", "weighted_hybrid": "hybrid", "rrf": "hybrid"}.get(
            self.method, self.method
        )
        if (
            request.query != question["query"]
            or request.topic != "focus:" + question["focus"]
            or request.path != expected_path
            or request.mode != "offline_candidate"
            or list(request.allowed_sources) != question["allowed_sources"]
            or not request.allowed_sources
            or request.aspects != aspects(question["kind"])
            or request.collections != COMPARISON_COLLECTIONS
            or request.source
            or request.version
            or request.context_characters != 32000
            or request.limit != 20
            or self.method not in self.phase["methods"]
        ):
            raise KnowledgeError("E4 query, partition, candidate scope or condition changed.")
        old = original(self.root)
        sources = {
            s["source"]["document_id"]: s["source"]["source_version"] for s in old["sources"]
        }
        if any(sources.get(doc) != version for doc, version in question["source_versions"].items()):
            raise KnowledgeError(
                "Question source version no longer matches the experimental index."
            )
        children = {c["chunk_id"]: c for c in old["children"]}
        self.read_scope = {
            "focus": question["focus"],
            "aspects": request.aspects,
            "associations": {
                b["association"]
                for b in old["bindings"]
                if b["focus"] == question["focus"]
                and b["aspect"] in request.aspects
                and children[b["child"]]["document_id"] in request.allowed_sources
            },
        }
        return old

    def generation(self):
        # Fresh checks each time; no cached approval or persistent authority lease.
        require_receipt(self.root, self.manifest, self.checksum, self.phase_id, "evaluate")
        self.profile.call(
            "final_validation",
            validate,
            self.root,
            self.checksum,
            check_runtime=False,
            profile=self.profile,
        )
        return self.profile.call("review_generation", authority, original(self.root), E31)

    def scope_store(self, store, request):
        old = original(self.root)
        children = {c["chunk_id"]: c for c in old["children"]}
        evidence = {
            b["evidence"]
            for b in old["bindings"]
            if b["focus"] == request.topic.removeprefix("focus:")
            and b["aspect"] in request.aspects
            and children[b["child"]]["document_id"] in request.allowed_sources
        }
        return CandidateStore(store, evidence)

    def read(self, payload):
        if self.manifest is None or payload.get("action") not in ACTIONS:
            raise KnowledgeError("Only separately authorized E4 index reads are supported.")
        require_receipt(self.root, self.manifest, self.checksum, self.phase_id, "evaluate")
        encoded = base64.b64encode(canonical(payload)).decode()
        if (
            self.read_scope is None
            or payload.get("focus") != self.read_scope["focus"]
            or tuple(payload.get("aspects", ())) != self.read_scope["aspects"]
            or payload.get("mode") != "offline_candidate"
            or payload.get("config") != self.embedding_space
            or tuple(payload.get("collections", ())) != COMPARISON_COLLECTIONS
            or payload.get("source")
            or payload.get("version")
            or not payload.get("associations")
            or not set(payload["associations"]).issubset(self.read_scope["associations"])
        ):
            raise KnowledgeError("SQL read escaped the approved pre-ranking E4 scope.")
        remaining = self.receipt["deadline_epoch"] - time.time()
        if remaining <= 0:
            raise KnowledgeError("E4 evaluation deadline expired.")
        # Materialized CTEs place server timing around the complete SQL function.
        # Client residual includes process/transport overhead, not SQL ranking.
        query = (
            "begin read only;set local role ezcare_e31_read;"
            f"set local statement_timeout={max(1, min(60000, int(remaining * 1000)))};"
            "with started as materialized(select clock_timestamp() tick),"
            "response as materialized(select selection_private.hybrid(convert_from(decode('"
            + encoded
            + "','base64'),'UTF8')::jsonb) value from started) "
            "select jsonb_build_object('response',(select value from response),'server_ms',"
            "extract(epoch from (clock_timestamp()-(select tick from started)))*1000);rollback;"
        )
        stage = {
            "exact": "dense_ranking",
            "lexical": "lexical_ranking",
            "terms": "lexical_ranking",
            "state": "global_authority",
            "context": "source_context",
            "assert": "final_validation",
        }[payload["action"]]
        started = time.perf_counter()
        result = self.profile.call(
            "database_communication", execution_db.sql, query, timeout=remaining
        )
        wall = (time.perf_counter() - started) * 1000
        receipt = json.loads(result)
        server = receipt["server_ms"]
        if not 0 <= server <= wall + 1:
            raise KnowledgeError("Database timing receipt is invalid.")
        # Replace inclusive DB wall cost by disjoint server/residual entries.
        self.profile.rows[-1]["exclusive_ms"] = max(0, wall - server)
        if stage:
            self.profile.rows.append(
                {"stage": stage, "inclusive_ms": server, "exclusive_ms": server, "success": True}
            )
        response = receipt["response"]
        if response.get("manifest") != E31:
            raise KnowledgeError("Read-only E4 index identity changed.")
        require_receipt(self.root, self.manifest, self.checksum, self.phase_id, "evaluate")
        return response

    def query_vector(self, query, space):
        """Read only E4 natural-query receipts; never E3.1 passage vectors."""
        import sqlite3

        from .authorization import home
        from .encoding import checked

        if self.manifest is None or space != self.embedding_space:
            raise KnowledgeError("Natural-query embedding space changed.")
        phase = self.phase["query_vector_phase"]
        folder = home(self.root) / ("queries-" + self.checksum + "-" + phase)
        with sqlite3.connect((folder / "queries.sqlite3").as_uri() + "?mode=ro", uri=True) as db:
            db.execute("pragma query_only=on")
            metadata = db.execute("select payload from meta").fetchall()
            if len(metadata) != 1:
                raise KnowledgeError("Natural-query approval metadata is missing.")
            approved = json.loads(metadata[0][0])
            if (
                approved.get("manifest_sha256") != self.checksum
                or approved.get("phase") != phase
                or approved.get("operation") != "query_embeddings"
            ):
                raise KnowledgeError("Natural-query checkpoint belongs to another approval.")
            row = db.execute(
                "select state,payload from queries where id=?", (self.question_id,)
            ).fetchone()
            if row is None or row[0] != "complete":
                raise KnowledgeError("Approved natural-language query vector is missing.")
            result = json.loads(row[1])
        planned = next(p for p in self.manifest["phases"] if p["id"] == phase)
        item = next((q for q in planned["query_inputs"] if q["id"] == self.question_id), None)
        if (
            not item
            or item["query"] != query
            or result["kind"] != "natural_query"
            or result["identity"] != digest(canonical(item))
            or result["model"] != "bge_small"
            or result.get("vector_sha256") != digest(canonical(result["vector"]))
            or result.get("manifest_sha256") != self.checksum
            or result.get("runtime_sha256") != digest(canonical(self.manifest["runtime"]))
        ):
            raise KnowledgeError(
                "Passage, foreign or stale vector cannot serve as a query embedding."
            )
        return checked(result["vector"], 384)
