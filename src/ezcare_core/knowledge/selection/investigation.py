"""All-association source-linked findings, never automatic relevance decisions."""

import json
import re
from collections import Counter

from ..documents import canonical
from ..eligibility import Eligibility, Scope
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from ..structured.authority import Authority
from ..structured.importer import validate_inputs
from ..structured.store import Store

SIGNALS = {
    "medication_or_adverse_effect_context": r"\b(?:adverse (?:events?|effects?)|side.effects?|dos(?:e|age)|drug|tablet|contraindicat\w*)\b",
    "study_or_service_setting": r"\b(?:cohort|trial|predict\w*|emergency physicians?|workforce|institution|healthcare workers?)\b",
    "population_restriction": r"\b(?:adults?|children|paediatric|pediatric|pregnan\w*|immunosuppres\w*|dialysis)\b",
    "negation": r"\b(?:not|never|without|except|no)\b",
    "uncertainty": r"\b(?:may|might|uncertain\w*|limited evidence|insufficient)\b",
    "foreign_guidance_context": r"\b(?:Canadian|Philippin\w*|United States|United Kingdom|NHS|CDC)\b",
}


def proposals():
    output = []
    for name in ("structured/e2-proposed-judgments.json", "selection/e3-proposed-judgments.json"):
        path = PROJECT_ROOT / "data/evaluation" / name
        if path.exists():
            output.extend(json.loads(path.read_bytes())["cases"])
    return output


def investigate(root):
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        queue = store.queue()
        annotations = {row["association"]: row for row in proposals()}
        rows, sources, cache = [], {}, {}
        with Authority(root, meta["inputs"]["a4"]) as access:
            for row in queue:
                record, lifecycle, revision = store.evidence(row["evidence"])
                context = Eligibility(access).check(
                    record, row["decision"], lifecycle, scope=Scope(operation="source_context")
                )
                doc, _, _, safe = access.load(record.source, record.quality_hash)
                key = record.id
                if key not in cache:
                    text = safe[record.section][record.start : record.end]
                    cache[key] = sorted(
                        name for name, pattern in SIGNALS.items() if re.search(pattern, text, re.I)
                    )
                finding = {
                    **row,
                    "source": record.source.model_dump(mode="json"),
                    "section": record.section,
                    "start": record.start,
                    "end": record.end,
                    "span_sha256": record.span_hash,
                    "automated_signals": cache[key],
                    "source_context": context["outcome"],
                    "context_characters": context["required_characters"],
                    "semantic_relevance": "not_automatically_adjudicated",
                    "jurisdiction": record.jurisdiction,
                    "india_applicability": "unassessed",
                }
                annotation = annotations.get(row["id"])
                if annotation:
                    if (
                        annotation["evidence_revision"] != revision
                        or annotation["span_hash"] != record.span_hash
                        or annotation["document"] != record.source.document_id
                        or annotation["source_version"] != record.source.source_version
                    ):
                        raise KnowledgeError("A source-inspection proposal has stale provenance.")
                    finding["agent_proposal"] = annotation
                rows.append(finding)
                sources[record.source.document_id] = {
                    "id": record.source.document_id,
                    "version": record.source.source_version,
                    "title": doc["title"],
                    "publisher": record.publisher,
                    "content_hash": record.cleaned_content_hash,
                    "section_hashes": sorted(record.context.section_hashes.values()),
                    "source_url": record.source_url,
                    "identifiers": doc.get("identifiers", {}),
                }
        with Authority(root, meta["inputs"]["a4"]) as final:
            for identity in cache:
                record, lifecycle, _ = store.evidence(identity)
                Eligibility(final).check(
                    record, lifecycle=lifecycle, scope=Scope(operation="source_context")
                )
        result = {
            "contract": "ezcare.selection-investigation.e3.1",
            "base_revision": "11b2135",
            "counts": {
                "associations": len(rows),
                "source_documents": len(sources),
                "safety_associations": sum(
                    r["aspect"] in {"warning_signs", "precautions"} for r in rows
                ),
                "safety_spans": len(
                    {r["evidence"] for r in rows if r["aspect"] in {"warning_signs", "precautions"}}
                ),
                "automated_signals": dict(Counter(s for r in rows for s in r["automated_signals"])),
                "agent_proposals": dict(
                    Counter(
                        r["agent_proposal"]["proposed_technical_decision"]
                        for r in rows
                        if "agent_proposal" in r
                    )
                ),
                "owner_decisions": dict(Counter(r["decision"] for r in rows)),
                "clinical_approvals": 0,
            },
            "proposal_suite_is_ground_truth": False,
            "associations": rows,
            "sources": sorted(sources.values(), key=lambda r: r["id"]),
            "review_requirements": [
                "direct topic and aspect relevance",
                "incidental mentions and medication-specific statements",
                "population, clinical setting, jurisdiction and applicability",
                "complete negation, uncertainty and qualification context",
                "owner technical decision separate from qualified clinical review",
            ],
        }
        home = safe_path(root, "corpus", "selection-e3")
        home.mkdir(parents=True, exist_ok=True)
        _write(home / "investigation.json", canonical(result))
        return result["counts"]


def additional_inspection(root, limit=12):
    """Transient source excerpts for an agent review; not saved as a new medical text corpus."""
    existing = {row["evidence"] for row in proposals()}
    with Store(root) as store:
        meta = store.metadata()
        validate_inputs(root, meta)
        views = set()
        output = []
        with Authority(root, meta["inputs"]["a4"]) as access:
            for row in store.queue():
                if (
                    row["aspect"] not in {"warning_signs", "precautions"}
                    or row["evidence"] in existing
                    or row["focus"] in views
                ):
                    continue
                r, lifecycle, revision = store.evidence(row["evidence"])
                Eligibility(access).check(
                    r, row["decision"], lifecycle, scope=Scope(operation="source_context")
                )
                doc, _, _, safe = access.load(r.source, r.quality_hash)
                output.append(
                    {
                        "focus": row["focus"],
                        "association": row["id"],
                        "evidence": r.id,
                        "aspect": row["aspect"],
                        "document": r.source.document_id,
                        "source_version": r.source.source_version,
                        "section": r.section,
                        "start": r.start,
                        "end": r.end,
                        "span_hash": r.span_hash,
                        "evidence_revision": revision,
                        "title": doc["title"],
                        "section_opening": safe[r.section][:450],
                        "source_excerpt": safe[r.section][r.start : r.end][:1900],
                    }
                )
                existing.add(r.id)
                views.add(row["focus"])
                if len(output) >= limit:
                    break
        return output
