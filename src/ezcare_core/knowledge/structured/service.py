"""Deterministic offline candidate lookup, with no answer or model-provider path."""

import json
import time

from ..documents import digest
from ..registry import KnowledgeError
from .authority import Authority, Unavailable
from .contracts import Lookup
from .importer import validate_inputs
from .ranking import rank


def resolve_topic(store, query):
    key = query.casefold().strip()
    focuses = [
        json.loads(row[0]) for row in store.db.execute("select payload from focuses order by id")
    ]
    direct = [
        f
        for f in focuses
        if key in {f["id"].casefold(), "focus:" + f["id"].casefold(), f["name"].casefold()}
    ]
    if len(direct) == 1:
        return direct[0], "exact_focus", []
    topic = store.db.execute(
        "select id from topics where lower(id)=? or lower(name)=?", (key, key)
    ).fetchone()
    if topic:
        equivalent = [
            f
            for f in focuses
            if topic[0] in f["catalogue_links"]
            and f["link_relation"] == "engineering_label_equivalence"
        ]
        if len(equivalent) == 1:
            return equivalent[0], "canonical_catalogue_topic", []
        return None, "unavailable_non_equivalent_or_unpopulated_topic", []
    terms = store.db.execute(
        "select focus,provenance from terms where alias=? and status='verified' and relation='publisher_synonym' order by focus",
        (key,),
    ).fetchall()
    if len(terms) > 1:
        return None, "ambiguous_verified_terminology", []
    if terms:
        return (
            next(f for f in focuses if f["id"] == terms[0][0]),
            "verified_synonym",
            [json.loads(terms[0][1])],
        )
    return None, "unknown_or_unverified_terminology", []


def collections(record):
    values = {record.collection}
    if record.source_type == "guidelines":
        values.add("clinical_guidelines")
    if record.source_type in {"nursing_textbook", "textbook"}:
        values.add("medical_references")
    # Author affiliation and unreviewed country cues grant no Indian applicability.
    return values


class Service:
    def __init__(self, root, store, *, authority=Authority, verify_inputs=validate_inputs):
        self.root, self.store, self.authority, self.verify_inputs = (
            root,
            store,
            authority,
            verify_inputs,
        )

    def lookup(self, request, *, include_text=False):
        request = request if isinstance(request, Lookup) else Lookup.model_validate(request)
        start = time.perf_counter()
        meta = self.store.metadata()
        self.verify_inputs(self.root, meta)
        tick = time.perf_counter()
        focus, route, terminology = resolve_topic(self.store, request.topic)
        timing = {"topic_lookup_ms": (time.perf_counter() - tick) * 1000}
        output = {
            "contract": meta["contract"],
            "mode": "offline_candidate_inspection",
            "topic_resolution": route,
            "clinical_review": "pending",
            "verified_medical_knowledge": False,
            "results": {},
            "missing_aspects": {},
            "diagnostics": [],
            "context_characters": 0,
            "timings_ms": timing,
        }
        if focus is None:
            output.update(outcome=route)
            output["missing_aspects"] = dict.fromkeys(request.aspects, route)
            timing["complete_lookup_ms"] = (time.perf_counter() - start) * 1000
            return output
        output["focus"] = {k: focus[k] for k in ("id", "name", "catalogue_links", "link_relation")}
        tick = time.perf_counter()
        associations = self.store.associations(focus["id"], request.aspects)
        timing["aspect_lookup_ms"] = (time.perf_counter() - tick) * 1000
        emitted, context_keys, resolved = {}, set(), {}
        evidence_ms, authority_ms = 0.0, 0.0
        try:
            with self.authority(self.root, meta["inputs"]["a4"]) as access:
                authority_ms += access.elapsed_ms
                for term in terminology:
                    if term.get(
                        "review_status"
                    ) != "verified_publisher_terminology" or not term.get("reviewer"):
                        raise Unavailable("terminology_review_proof_missing")
                    record, lifecycle, _ = self.store.evidence(term["evidence"])
                    if lifecycle != "current":
                        raise Unavailable("terminology_source_unavailable")
                    if access.inspect(record, 100000)["outcome"] != "source_context_verified":
                        raise Unavailable("terminology_context_unavailable")
                    _, _, allowed, safe = access.load(record.source, record.quality_hash)
                    span = term["source_range"]
                    text = safe.get(term["section"], "")
                    if (
                        term["section"] not in allowed
                        or not 0 <= span[0] < span[1] <= len(text)
                        or digest(text[span[0] : span[1]].encode()) != term["source_range_hash"]
                        or request.topic.casefold() not in text[span[0] : span[1]].casefold()
                    ):
                        raise Unavailable("terminology_source_proof_changed")
                for aspect in request.aspects:
                    choices, rejected = [], []
                    for association, decision in associations:
                        if association.aspect != aspect:
                            continue
                        record, lifecycle, revision = self.store.evidence(association.evidence)
                        if (
                            lifecycle != "current"
                            or decision == "reject"
                            or (request.accepted_only and decision != "accept")
                        ):
                            rejected.append("withdrawn_superseded_or_review_withheld")
                            continue
                        if (
                            (
                                request.sources
                                and not {
                                    record.source.source,
                                    record.source.document_id,
                                }.intersection(request.sources)
                            )
                            or (
                                request.versions
                                and record.source.source_version not in request.versions
                            )
                            or (
                                request.collections
                                and not collections(record).intersection(request.collections)
                            )
                            or record.language != request.language
                        ):
                            rejected.append("source_version_collection_or_language_filter")
                            continue
                        if request.population != "unspecified":
                            rejected.append("population_applicability_unreviewed")
                            continue
                        if request.jurisdiction and request.jurisdiction != record.jurisdiction:
                            rejected.append("jurisdiction_not_established")
                            continue
                        if request.operation not in record.operations:
                            rejected.append("operation_not_permitted")
                            continue
                        priority, dimensions = rank(record, aspect, decision)
                        choices.append(
                            (priority, association, decision, record, revision, dimensions)
                        )
                    rows = []
                    for _, association, decision, record, revision, dimensions in sorted(
                        choices, key=lambda v: v[0]
                    ):
                        tick = time.perf_counter()
                        try:
                            context = resolved.get(record.id)
                            if context is None:
                                context = access.inspect(record, 100000)
                                resolved[record.id] = context
                            if context["outcome"] != "source_context_verified":
                                rejected.append("required_context_unavailable_or_oversize")
                                continue
                            keys = {
                                (
                                    record.source.document_id,
                                    record.source.source_version,
                                    part["section"],
                                    part["sha256"],
                                ): part["end"] - part["start"]
                                for part in context["context"]
                            }
                            cost = sum(
                                value for key, value in keys.items() if key not in context_keys
                            )
                            if output["context_characters"] + cost > request.context_characters:
                                rejected.append("insufficient_context_budget")
                                continue
                            if include_text:
                                full = access.inspect(record, 100000, include_text=True)
                                pool = output.setdefault("source_context", [])
                                for part in full["context"]:
                                    key = (
                                        record.source.document_id,
                                        record.source.source_version,
                                        part["section"],
                                        part["sha256"],
                                    )
                                    if key not in context_keys:
                                        pool.append(
                                            {
                                                "document": record.source.document_id,
                                                "version": record.source.source_version,
                                                **part,
                                                "clinical_review": "pending",
                                            }
                                        )
                            dimensions["qualification_completeness"] = (
                                "required_context_source_verified_not_clinically_reviewed"
                            )
                            rows.append(
                                {
                                    "association": association.id,
                                    "evidence": record.model_dump(mode="json"),
                                    "revision": revision,
                                    "technical_relevance": decision,
                                    "ranking_dimensions": dimensions,
                                    "triage_flags": association.triage_flags,
                                    "resolution": context,
                                }
                            )
                            context_keys.update(keys)
                            output["context_characters"] += cost
                            emitted[record.id] = record
                            if len(rows) >= request.limit:
                                break
                        except Unavailable as error:
                            rejected.append(error.code)
                        finally:
                            evidence_ms += (time.perf_counter() - tick) * 1000
                    output["results"][aspect] = rows
                    if not rows:
                        output["missing_aspects"][aspect] = sorted(set(rejected)) or [
                            "no_candidate_association"
                        ]
                    if rejected:
                        output["diagnostics"].append(
                            {"aspect": aspect, "withheld_reasons": sorted(set(rejected))}
                        )
            # Fresh authority after source resolution. No request-independent authority cache.
            if emitted:
                with self.authority(self.root, meta["inputs"]["a4"]) as final:
                    authority_ms += final.elapsed_ms
                    for record in emitted.values():
                        if final.inspect(record, 100000)["outcome"] != "source_context_verified":
                            raise Unavailable("final_context_revalidation_failed")
        except (KnowledgeError, OSError, ValueError) as error:
            output.update(
                outcome="authority_or_source_unavailable", results={}, context_characters=0
            )
            output.pop("source_context", None)
            output["missing_aspects"] = dict.fromkeys(
                request.aspects, "current_authority_or_source_denied"
            )
            output["diagnostics"] = [
                {
                    "code": error.code
                    if isinstance(error, Unavailable)
                    else "sanitized_source_validation_failure"
                }
            ]
        else:
            output["outcome"] = (
                "candidate_evidence" if emitted else "unavailable_or_insufficient_evidence"
            )
        timing.update(
            authority_verification_ms=authority_ms,
            evidence_resolution_ms=evidence_ms,
            complete_lookup_ms=(time.perf_counter() - start) * 1000,
        )
        return output
