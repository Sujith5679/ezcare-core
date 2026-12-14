"""Common offline adapter: E2 remains the reference path; C supplies vector/FTS/RRF."""

from dataclasses import asdict
from typing import Annotated, Literal

from pydantic import Field

from ..documents import canonical, digest
from ..eligibility import Eligibility, Scope
from ..registry import KnowledgeError
from ..retrieval.contracts import COLLECTIONS, Config, Request
from ..retrieval.service import RetrievalService
from ..structured.authority import Authority, Unavailable
from ..structured.contracts import ASPECTS, Aspect, Contract, Lookup
from ..structured.importer import validate_inputs
from ..structured.service import Service, resolve_topic
from ..structured.store import Store
from . import execution_db as index


class OfflineRequest(Contract):
    topic: Annotated[str, Field(min_length=1, max_length=120)]
    query: Annotated[str, Field(min_length=1, max_length=1000)] = "source-linked evidence"
    path: Literal["structured", "dense", "lexical", "hybrid"] = "structured"
    mode: Literal["offline_candidate", "technical", "clinical"] = "offline_candidate"
    aspects: tuple[Aspect, ...] = ASPECTS
    collections: tuple[str, ...] = ()
    source: str | None = None
    version: str | None = None
    allowed_sources: tuple[str, ...] = ()
    context_characters: Annotated[int, Field(strict=True, ge=0, le=100000)] = 32000
    limit: Annotated[int, Field(strict=True, ge=1, le=20)] = 3


def review_generation(root):
    with Store(root) as current:
        return digest(canonical(current.queue()))


class OfflineRetrieval:
    def __init__(
        self,
        root,
        store,
        *,
        authority=Authority,
        verify_inputs=validate_inputs,
        synthetic=False,
        embedding=None,
        read=None,
        generation=None,
        approved_manifest=None,
        evaluation_access=None,
        retrieval_config=None,
        scorer=None,
        fusion=None,
    ):
        self.root, self.store, self.authority, self.verify_inputs = (
            root,
            store,
            authority,
            verify_inputs,
        )
        self.synthetic, self.embedding = synthetic, embedding
        self.read = read or (lambda p: index.call("hybrid", [p])[0])
        self.generation = generation or (lambda: review_generation(root))
        self.approved_manifest = approved_manifest
        self.evaluation_access = evaluation_access
        self.retrieval_config, self.scorer, self.fusion = retrieval_config, scorer, fusion

    def run(self, request):
        q = (
            request
            if isinstance(request, OfflineRequest)
            else OfflineRequest.model_validate(request)
        )
        empty = {
            "contract": "ezcare.offline-evidence.e3.1",
            "path": q.path,
            "mode": q.mode,
            "results": {},
            "source_context": [],
            "clinical_review": "pending",
            "answers_generated": 0,
        }
        if (
            set(q.collections) - set(COLLECTIONS)
            or not q.aspects
            or len(set(q.aspects)) != len(q.aspects)
        ):
            return empty | {"outcome": "invalid_scope"}
        if q.mode == "clinical":
            return empty | {"outcome": "clinical_authorization_unavailable"}
        evaluated = None
        if self.evaluation_access is not None:
            # E4 has its own checksum, partition, query and read-only scope approval.
            # This never calls E3.1 require_approval or changes its historical pins.
            evaluated = self.evaluation_access.verify_request(q)
            self.store = self.evaluation_access.scope_store(self.store, q)
        if q.path == "structured":
            kwargs = dict(
                topic=q.topic,
                aspects=q.aspects,
                collections=q.collections,
                sources=q.allowed_sources or ((q.source,) if q.source else ()),
                versions=(q.version,) if q.version else (),
                limit=q.limit,
                context_characters=q.context_characters,
                accepted_only=q.mode == "technical",
            )
            # A terminology-only request is explicit unavailable rather than clinical evidence.
            if "medical_terminology" in q.collections:
                return empty | {"outcome": "verified_topic_terminology_unavailable"}
            return Service(
                self.root, self.store, authority=self.authority, verify_inputs=self.verify_inputs
            ).lookup(
                Lookup(**kwargs),
                include_text=evaluated is not None,
                evidence_limit=q.limit if evaluated is not None else None,
            ) | {"path": "structured", "review_mode": q.mode}
        # No query encoder, real DB staging or activation is wired for medical data in E3.
        docs = [row[0] for row in self.store.db.execute("select distinct document from evidence")]
        generation = self.generation
        embedding_space = "e3-synthetic-384"
        if evaluated is not None:
            embedding_space = self.evaluation_access.embedding_space
            generation = self.evaluation_access.generation
        elif self.approved_manifest:
            from .execution import require_approval
            from .execution_manifest import validate
            from .execution_staging import authority, config_id

            require_approval(self.root, self.approved_manifest, "retrieval_smoke")
            require_approval(self.root, self.approved_manifest, "activate")
            executable, _ = validate(self.root, self.approved_manifest)
            if not any(
                q.query == case["query"]
                and q.topic == case["focus"]
                and list(q.aspects) == case["aspects"]
                for case in executable["smoke_queries"]
            ):
                return empty | {"outcome": "query_outside_approved_smoke_scope"}
            embedding_space = config_id(self.approved_manifest)

            def generation():
                current, _ = validate(self.root, self.approved_manifest, check_runtime=False)
                return authority(current, self.approved_manifest)
        elif not self.synthetic or any(not doc.startswith("synthetic:e3-") for doc in docs):
            return empty | {"outcome": "medical_index_and_real_embeddings_not_authorized"}
        if q.path != "lexical" and self.embedding is None:
            return empty | {"outcome": "synthetic_embedding_unavailable"}
        meta = self.store.metadata()
        self.verify_inputs(self.root, meta)
        focus, route, _ = resolve_topic(self.store, q.topic)
        if focus is None:
            return empty | {"outcome": route}
        associations = self.store.associations(focus["id"], q.aspects)
        context_pool = {}
        bound_records = {}
        resolved_rows = {}
        context_skips = set()
        original_generation = generation()
        try:
            with self.authority(self.root, meta["inputs"]["a4"]) as access:
                scope = Scope(mode=q.mode, collections=q.collections)
                eligible = []
                for association, decision in associations:
                    record, lifecycle, _ = self.store.evidence(association.evidence)
                    if q.allowed_sources and record.source.document_id not in q.allowed_sources:
                        continue
                    try:
                        Eligibility(access).check(
                            record, decision, lifecycle, scope=scope, budget=q.context_characters
                        )
                    except Unavailable as error:
                        if (
                            evaluated is not None
                            and error.code == "required_context_unavailable_or_oversize"
                        ):
                            # Distinguish a valid whole context that exceeds this request's budget
                            # from an unavailable or corrupt source.
                            Eligibility(access).check(record, decision, lifecycle, scope=scope)
                            context_skips.add(record.id)
                        continue
                    eligible.append((association, decision))
                associations = eligible
                permitted_ids = {a.id for a, _ in associations}
                if not permitted_ids:
                    if context_skips:
                        return empty | {
                            "outcome": "context_limited",
                            "context_skipped_units": sorted(context_skips),
                        }
                    raise Unavailable("current_aspect_pool_or_review_denied")

                def metadata(row, *, admitting=False):
                    if row["id"] in resolved_rows:
                        return resolved_rows[row["id"]]
                    matched = []
                    matched_record = None
                    for association, decision in sorted(
                        associations, key=lambda a: (a[0].evidence, a[0].id)
                    ):
                        if association.id not in row.get("association_ids", []):
                            continue
                        r, lifecycle, _ = self.store.evidence(association.evidence)
                        if (
                            r.source.document_id != row["doc"]
                            or r.source.source_version != row["version"]
                            or r.section != row["ordinal"]
                            or r.start >= row["end_at"]
                            or r.end <= row["start_at"]
                        ):
                            continue
                        try:
                            Eligibility(access).check(r, decision, lifecycle, scope=scope)
                        except Unavailable:
                            continue
                        _, _, allowed, safe = access.load(r.source, r.quality_hash)
                        text = safe.get(row["ordinal"], "")
                        if (
                            row["ordinal"] not in allowed
                            or not 0
                            <= row["pstart"]
                            <= row["start_at"]
                            < row["end_at"]
                            <= row["pend"]
                            <= len(text)
                            or text[row["start_at"] : row["end_at"]] != row["body"]
                            or text[row["pstart"] : row["pend"]] != row["parent_text"]
                        ):
                            raise Unavailable("vector_source_slice_mismatch")
                        resolution = access.inspect(r, 100000, include_text=True)
                        parts = {}
                        for part in resolution["context"]:
                            key = (
                                r.source.document_id,
                                r.source.source_version,
                                part["section"],
                                part["sha256"],
                            )
                            parts[key] = {
                                "document": r.source.document_id,
                                "version": r.source.source_version,
                                **part,
                            }
                        if r.id not in bound_records:
                            if evaluated is not None and len(bound_records) >= q.limit:
                                continue
                            cost = sum(
                                len(p["text"]) for k, p in parts.items() if k not in context_pool
                            )
                            if (
                                sum(len(p["text"]) for p in context_pool.values()) + cost
                                > q.context_characters
                            ):
                                if evaluated is None:
                                    raise Unavailable("required_context_budget_insufficient")
                                context_skips.add(r.id)
                                continue
                            context_pool.update(parts)
                            bound_records[r.id] = (r, decision, lifecycle)
                        matched_record = r
                        matched.append(association.id)
                    if not matched:
                        if admitting:
                            return None
                        raise Unavailable("current_aspect_pool_or_review_denied")
                    resolved_rows[row["id"]] = (
                        matched_record.source_url,
                        {
                            "associations": matched,
                            "clinical_review": "pending",
                        },
                    )
                    return resolved_rows[row["id"]]

                def admit(rows, ranking):
                    if [r["id"] for r in rows] != [r.id for r in ranking]:
                        raise Unavailable("ranked_context_identity_changed")
                    selected, order = [], []
                    for row, candidate in zip(rows, ranking, strict=True):
                        if metadata(row, admitting=True) is not None:
                            selected.append(row)
                            order.append(candidate)
                    return selected, order

                def read(payload):
                    response = self.read(
                        payload
                        | {
                            "mode": q.mode,
                            "aspects": q.aspects,
                            "focus": focus["id"],
                            "associations": sorted(permitted_ids),
                        }
                    )
                    if payload["action"] in {"exact", "ann", "lexical", "context"}:
                        for row in response["result"]:
                            bindings = set(row.get("association_ids", []))
                            if not bindings or not bindings.issubset(permitted_ids):
                                raise Unavailable("pre_ranking_association_scope_violation")
                    if payload["action"] == "context" and evaluated is None:
                        # Validate every slice before assembly on the legacy path.
                        for row in response["result"]:
                            metadata(row)
                    return response

                config = self.retrieval_config or Config(
                    embedding_space=embedding_space,
                    dense="off" if q.path == "lexical" else "exact",
                    lexical="off" if q.path == "dense" else "weighted",
                    top_k=q.limit,
                    parent_budget=32000,
                )
                filters = {
                    key: value
                    for key, value in {"source": q.source, "version": q.version}.items()
                    if value
                }
                result = RetrievalService(
                    self.root,
                    embedding=self.embedding,
                    db_read=read,
                    authority=generation,
                    metadata=metadata,
                    scorer=self.scorer,
                    fusion=self.fusion,
                    admit=admit if evaluated is not None else None,
                ).run(Request(q.query, q.collections, filters), config)
            with self.authority(self.root, meta["inputs"]["a4"]) as final:
                for r, decision, lifecycle in bound_records.values():
                    Eligibility(final).check(r, decision, lifecycle, scope=scope)
            if generation() != original_generation:
                raise Unavailable("review_or_lifecycle_generation_changed")
            payload = asdict(result)
            for row in payload["passages"]:
                row.pop("child_text")
            for row in payload["parents"]:
                row.pop("text")
            return empty | {
                "outcome": "candidate_evidence"
                if result.passages
                else "unavailable_or_insufficient_evidence",
                "results": payload,
                "source_context": list(context_pool.values()),
                "context_characters": sum(len(p["text"]) for p in context_pool.values()),
                "context_skipped_units": sorted(context_skips),
            }
        except (KnowledgeError, OSError, ValueError) as error:
            return empty | {
                "outcome": "current_source_review_or_context_unavailable",
                "failure_code": error.code
                if isinstance(error, Unavailable)
                else "retrieval_integrity_or_runtime_failure",
            }
