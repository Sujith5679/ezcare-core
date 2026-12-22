"""E2/C/D retrieval over the unchanged E3.1 index, with live E5 query encoding."""

import json
import time
from dataclasses import replace

from ..agentic.planning import scope
from ..benchmark_artifacts import pins, reranker_pin, verify_model
from ..benchmark_dense import PROFILES, DenseEncoder
from ..documents import canonical, digest
from ..eligibility import Eligibility, Scope
from ..evaluation.adapter import COMPARISON_COLLECTIONS, EvaluationAccess
from ..evaluation.authorization import proposal
from ..evaluation.comparisons import configuration, planned_queries
from ..evaluation.contracts import Span
from ..evaluation.encoding import checked
from ..evaluation.execution import evidence_hits, run_case
from ..evaluation.history import E31, original
from ..evaluation.preflight import verify_database
from ..evaluation.profiling import Profile
from ..registry import KnowledgeError
from ..retrieval.query import preprocess
from ..retrieval.reranker import MiniLM
from ..selection.execution_manifest import file_hash, runtime_identity
from ..selection.execution_staging import config_id
from ..selection.retrieval import OfflineRequest, OfflineRetrieval
from ..structured.authority import Authority, Unavailable
from ..structured.store import Store
from .contracts import Citation, Context, Evidence, Request, Response

REFERENCE = "c49407f6bee79b71e4ed77cf69b6343db08426c84c7cd930f65ccc81af0c3a62"
RERANK_FAILURES = {"reranking_timeout", "reranking_unavailable", "reranker_overlength"}


def load_reference(root):
    """Completed E4 is provenance, not authority to execute new requests."""
    manifest = proposal(root, REFERENCE)
    folder = root / "corpus/evaluation-e4" / ("results-" + REFERENCE + "-engineering6")
    completed = json.loads((folder / "completion.json").read_bytes())
    if (
        digest(canonical(manifest)) != REFERENCE
        or completed["status"] != "passed"
        or completed["whole_run_verified"] is not True
        or completed["counts"]["successful"] != 54
        or completed["counts"]["failed"] != 0
        or completed["checkpoint_sha256"] != file_hash(folder / "results.sqlite3")
    ):
        raise KnowledgeError("Completed E4 provenance is unavailable.")
    return manifest


class RequestAuthority(Authority):
    """Memoize verified loads only inside one immutable authority snapshot.

    Each new/final Authority still opens fresh SQLite snapshots and verifies the
    global A4 hash. No permissions, source bytes or results persist between requests.
    """

    def __init__(self, *args):
        super().__init__(*args)
        self.verified = {}

    def load(self, source, quality_hash):
        ref = source.model_dump() if hasattr(source, "model_dump") else source
        if self.current.get(ref["document_id"]) != ref:
            raise Unavailable("withdrawn_superseded_or_stale_source")
        key = (digest(canonical(ref)), quality_hash)
        if key not in self.verified:
            self.verified[key] = super().load(source, quality_hash)
        return self.verified[key]


class ModelUnavailable(Exception):
    pass


class Models:
    """Freeze verified local model instances for this isolated worker's lifetime."""

    def __init__(
        self,
        root,
        reference,
        *,
        encoder_factory=DenseEncoder,
        scorer_factory=MiniLM,
        artifact_verifier=verify_model,
        runtime_verifier=runtime_identity,
    ):
        self.root, self.reference = root, reference
        self.encoder_factory, self.scorer_factory = encoder_factory, scorer_factory
        self.artifact_verifier, self.runtime_verifier = artifact_verifier, runtime_verifier
        self.encoder = self.scorer = None
        self.runtime_checked = self.encoder_checked = self.scorer_checked = False

    def runtime(self):
        if not self.runtime_checked:
            self.contracts()
            if self.runtime_verifier() != self.reference["runtime"]:
                raise KnowledgeError("Pinned local model runtime changed.")
            self.runtime_checked = True

    def contracts(self):
        model = self.reference["models"]["bge_small"]
        if (
            model["artifact"] != pins()["bge_small"]
            or model["profile"] != PROFILES["bge_small"]
            or self.reference["reranker"] != reranker_pin()
        ):
            raise KnowledgeError("Selected model/query profile differs from the indexed reference.")

    def vector(self, query, cache):
        if query in cache:
            return cache[query]
        self.runtime()
        artifact = self.reference["models"]["bge_small"]["artifact"]
        if self.encoder is None:
            self.contracts()
            self.artifact_verifier(self.root, "bge_small", artifact, weights=True)
            try:
                self.encoder = self.encoder_factory(
                    self.root, "bge_small", 4, execution="reference"
                )
            except (ImportError, OSError, RuntimeError):
                raise ModelUnavailable from None
        try:
            values = self.encoder.encode([(query, "")], "query").tolist()
        except (ImportError, OSError, RuntimeError):
            self.encoder.release()
            self.encoder = None
            self.encoder_checked = False
            raise ModelUnavailable from None
        if len(values) != 1:
            raise KnowledgeError("Query encoder returned an invalid batch.")
        vector = checked(values[0], 384)
        if not self.encoder_checked:
            self.artifact_verifier(self.root, "bge_small", artifact, weights=True)
            self.encoder_checked = True
        cache[query] = vector
        return vector

    def rerank(self, query, texts, seconds):
        self.runtime()
        if len(texts) > 20:
            raise KnowledgeError("Reranking pair limit exceeded.")
        if self.scorer is None:
            self.contracts()
            self.artifact_verifier(
                self.root, "minilm_reranker", self.reference["reranker"], weights=True
            )
            self.scorer = self.scorer_factory(self.root, 4)
        try:
            scores = self.scorer(query, texts, min(seconds, 20))
        except (TimeoutError, KnowledgeError, OSError):
            self.scorer.close()
            self.scorer = None
            self.scorer_checked = False
            raise
        if not self.scorer_checked:
            self.artifact_verifier(
                self.root, "minilm_reranker", self.reference["reranker"], weights=True
            )
            self.scorer_checked = True
        return scores

    def close(self):
        if self.encoder:
            self.encoder.release()
        if self.scorer:
            self.scorer.close()
        self.encoder = self.scorer = None


class Access(EvaluationAccess):
    """Reuse E4's scoped read-only transport, with E5 host permission/deadline semantics."""

    def __init__(self, root, reference, request, deadline):
        self.root, self.manifest, self.request = root, reference, request
        self.receipt = {"deadline_epoch": deadline}
        self.profile = Profile()
        self.embedding_space = config_id(E31)
        self.read_scope = None

    def permission(self):
        if time.time() >= self.receipt["deadline_epoch"]:
            raise TimeoutError

    def generation(self):
        with Store(self.root) as store:
            if store.metadata()["inputs"]["a4"] != self.manifest["source_authority"]["a4"]:
                raise KnowledgeError("Source authority generation changed.")
        return super().generation()

    def verify_request(self, q):
        self.permission()
        request = self.request
        if (
            q.topic != "focus:" + request.topic
            or q.query not in self.wordings
            or q.allowed_sources != request.allowed_sources
            or q.aspects != request.aspects
            or q.context_characters != request.context_characters
            or q.limit != request.limit
            or q.collections != COMPARISON_COLLECTIONS
            or q.mode != "offline_candidate"
            or q.source
            or q.version
        ):
            raise KnowledgeError("Request escaped the authorized E5 scope.")
        old = original(self.root)
        permitted = {s["source"]["document_id"] for s in self.manifest["source_identities"]}
        if not set(q.allowed_sources).issubset(permitted):
            raise KnowledgeError("Requested sources are outside the existing index.")
        children = {c["chunk_id"]: c for c in old["children"]}
        self.read_scope = {
            "focus": request.topic,
            "aspects": q.aspects,
            "associations": {
                b["association"]
                for b in old["bindings"]
                if b["focus"] == request.topic
                and b["aspect"] in q.aspects
                and children[b["child"]]["document_id"] in q.allowed_sources
            },
        }
        return old


def context_item(part):
    span = Span(
        document=part["document"],
        version=part["version"],
        section=part["section"],
        start=part["start"],
        end=part["end"],
        sha256=part["sha256"],
    )
    return Context(id=digest(canonical(span.model_dump())), span=span, text=part["text"])


class Backend:
    def __init__(self, root, *, reference=None, models=None):
        self.root = root
        self.reference = reference if reference is not None else load_reference(root)
        self.models = models if models is not None else Models(root, self.reference)

    def retrieve(self, request, deadline):
        request = Request.model_validate(request)
        tick = time.perf_counter()
        query = preprocess(request.query)
        reason = scope(query.normalized)
        if reason:
            return Response(outcome="unsupported_scope", warnings=(reason,))
        proof_started = time.perf_counter()
        verify_database(self.root, self.reference)
        initial_proof_ms = (time.perf_counter() - proof_started) * 1000
        method = {"hybrid": "rrf", "dense": "dense_exact"}.get(request.method, request.method)
        access = Access(self.root, self.reference, request, deadline)
        access.wordings = planned_queries(query.normalized, method)
        vectors, contexts, warnings = {}, {}, []
        attempts = 0
        with Store(self.root) as store:
            access.generation()

            def search(wording, selected):
                nonlocal attempts
                access.permission()
                attempts += 1
                if attempts > 3:
                    raise KnowledgeError("Retrieval attempt limit exceeded.")
                actual = selected
                if actual not in {"structured", "lexical"}:
                    try:
                        self.models.vector(wording, vectors)
                    except ModelUnavailable:
                        warnings.append("query_encoder_unavailable_lexical_fallback")
                        actual = "lexical"
                config = replace(
                    configuration(actual, access.embedding_space),
                    dense_depth=100,
                    lexical_depth=100,
                    top_k=100,
                    rerank_depth=20 if request.rerank else 0,
                    rerank_seconds=min(20, max(0.05, deadline - time.time())),
                )
                reader = OfflineRetrieval(
                    self.root,
                    store,
                    authority=RequestAuthority,
                    evaluation_access=access,
                    retrieval_config=config,
                    embedding=lambda q, space: self.models.vector(q, vectors),
                    read=access.read,
                    scorer=self.models.rerank,
                )
                result = reader.run(
                    OfflineRequest(
                        topic="focus:" + request.topic,
                        query=wording,
                        path="structured"
                        if actual == "structured"
                        else "lexical"
                        if actual == "lexical"
                        else "dense"
                        if actual == "dense_exact"
                        else "hybrid",
                        aspects=request.aspects,
                        allowed_sources=request.allowed_sources,
                        collections=COMPARISON_COLLECTIONS,
                        limit=request.limit,
                        context_characters=request.context_characters,
                    )
                )
                access.permission()
                payload = result.get("results", {})
                # C retains its verified fused order when optional reranking fails.
                if isinstance(payload, dict) and any(
                    d.get("code") in RERANK_FAILURES for d in payload.get("diagnostics", [])
                ):
                    warnings.append("reranker_unavailable_fused_order_retained")
                    result = result | {
                        "results": payload
                        | {
                            "diagnostics": [
                                d
                                for d in payload["diagnostics"]
                                if d.get("code") not in RERANK_FAILURES
                            ]
                        }
                    }
                for part in result.get("source_context", []):
                    if part["end"] > part["start"]:
                        item = context_item(part)
                        if item.id in contexts and contexts[item.id] != item:
                            raise KnowledgeError("Context bytes changed within the request.")
                        contexts[item.id] = item
                access.generation()
                return result, evidence_hits(result, store)

            try:
                result = run_case(
                    {"query": query.normalized},
                    method,
                    search,
                    limit=request.limit,
                    budget=request.context_characters,
                )
                if result["outcome"] not in {
                    "candidate_evidence",
                    "missing_evidence",
                    "context_limited",
                }:
                    return Response(
                        outcome="unavailable", warnings=("source_integrity_or_retrieval_failure",)
                    )
                items, used = [], {}
                with RequestAuthority(self.root, store.metadata()["inputs"]["a4"]) as final:
                    for key in dict.fromkeys(h.evidence for h in result["hits"]):
                        hits = [h for h in result["hits"] if h.evidence == key]
                        record, lifecycle, _ = store.evidence(key)
                        Eligibility(final).check(
                            record,
                            lifecycle=lifecycle,
                            scope=Scope(collections=COMPARISON_COLLECTIONS),
                        )
                        ids = []
                        for span in dict.fromkeys(s for h in hits for s in h.context_spans):
                            identity = digest(canonical(span.model_dump()))
                            if identity not in contexts:
                                raise KnowledgeError("Required evidence context disappeared.")
                            ids.append(identity)
                            used[identity] = contexts[identity]
                        citation = Citation(
                            span=Span(
                                document=record.source.document_id,
                                version=record.source.source_version,
                                section=record.section,
                                start=record.start,
                                end=record.end,
                                sha256=record.span_hash,
                            ),
                            url=record.source_url,
                            publisher=record.publisher,
                            license=record.license,
                            license_url=record.license_url,
                            attribution=record.attribution,
                            jurisdiction=record.jurisdiction,
                            published_on=record.published_on,
                            revised_on=record.revised_on,
                        )
                        items.append(
                            Evidence(
                                id=key,
                                citation=citation,
                                matched_spans=tuple(dict.fromkeys(h.span for h in hits)),
                                context_ids=tuple(ids),
                            )
                        )
                access.generation()
                proof_started = time.perf_counter()
                verify_database(self.root, self.reference)
                final_proof_ms = (time.perf_counter() - proof_started) * 1000
                access.permission()
                return Response(
                    outcome=result["outcome"],
                    evidence=tuple(items),
                    context=tuple(used.values()),
                    warnings=tuple(dict.fromkeys(warnings)),
                    attempts=attempts,
                    generation=self.reference["review_generation"],
                    index=E31,
                    source_reference=REFERENCE,
                    timings_ms={
                        "retrieval_total": (time.perf_counter() - tick) * 1000,
                        "database_initial_proof": initial_proof_ms,
                        "database_final_proof": final_proof_ms,
                        **{k: v["inclusive_ms"] for k, v in access.profile.report().items()},
                    },
                )
            finally:
                vectors.clear()
                contexts.clear()

    def close(self):
        self.models.close()
