"""Bounded Gateway selection of source-bound fictional proposals, never free clinical text."""

import asyncio
import json
import re
from typing import Literal
from uuid import uuid4

from ezcare_gateway import (
    CONTRACT_VERSION,
    Gateway,
    GatewayRequest,
    GatewaySettings,
    ProviderResult,
)
from langsmith import tracing_context
from pydantic import Field

from ..documents.analysis import NUMBER
from ..knowledge.answers.contracts import AnswerResult
from ..knowledge.documents import canonical, digest
from .contracts import MODEL, POLICY, CaseFact, Contract, EvidenceLink, FictionalProposal
from .fixtures import CATALOG, TOPIC


class Selection(Contract):
    proposal_ids: tuple[
        Literal["pattern_alpha", "pattern_beta", "mock_panel", "mock_care"], ...
    ] = Field(min_length=4, max_length=4)
    citation_ids: tuple[str, ...] = Field(min_length=4, max_length=4)


class OfflineDraftProvider:
    name = "offline_draft"

    def prepare(self, request, settings):
        async def invoke(_remaining):
            payload = json.loads(request.messages[1].content)
            return ProviderResult(
                {"proposal_ids": list(CATALOG), "citation_ids": payload["citation_ids"]}
            )

        return invoke


def case_facts(intake, memory, reports):
    summary, supporting, conflicting = [], [], []
    for key, fact in intake.facts.items():
        ref = f"intake:{key.value}:turn:{fact.source_turn}"
        summary.append(
            CaseFact(
                label=key.value,
                value=fact.value,
                origin=fact.origin,
                verification="unverified",
                uncertainty=(fact.uncertainty,),
                source_ref=ref,
                original_source=fact.source,
            )
        )
        if fact.value is not None:
            supporting.append(
                EvidenceLink(
                    source_ref=ref,
                    text=fact.value,
                    origin=fact.origin,
                    uncertainty=("Reported/extracted wording; not independently verified.",),
                )
            )
    for item in memory["items"]:
        fact = item["fact"]
        ref = f"memory:{fact['fact_id']}:revision:{fact['revision']}"
        warnings = tuple(
            label
            for flag, label in (
                (item["stale"], "stale"),
                (item["conflicting"], "conflicting"),
                (item["source_unavailable"], "source unavailable"),
                (fact["origin"] == "ai_inference", "AI inference, not a verified fact"),
            )
            if flag
        )
        summary.append(
            CaseFact(
                label=fact["category"],
                value=fact["value"],
                origin=fact["origin"],
                verification=fact["verification"],
                uncertainty=(fact["uncertainty"], *warnings),
                source_ref=ref,
                original_source=fact["source"],
                original_source_ref=fact["source_ref"],
                recorded_at=fact["recorded_at"],
            )
        )
        link = EvidenceLink(
            source_ref=ref,
            text=fact["value"],
            origin=fact["origin"],
            uncertainty=warnings
            or ("Historical information; current applicability needs review.",),
        )
        if item["conflicting"]:
            conflicting.append(link)
        elif not warnings:
            supporting.append(link)
    for review, _ in reports:
        for finding in review.confirmed_findings:
            ref = f"report:{review.document_id}:review:{review.revision}:finding:{finding.finding_index}"
            corrected = any(c.finding_index == finding.finding_index for c in review.corrections)
            text = f"{finding.test_name or 'Unknown test'}: {finding.value or 'Unknown value'} {finding.unit or 'Unknown unit'}; report interval {finding.reference_range or 'unknown'}; {finding.comparison}."
            summary.append(
                CaseFact(
                    label="report_finding",
                    value=text,
                    origin="user_reported_correction" if corrected else "extracted",
                    verification="user_confirmed_transcription_only",
                    uncertainty=(
                        *finding.uncertainty,
                        "No clinical verification; original OCR remains unverified.",
                    ),
                    source_ref=ref,
                )
            )
            if finding.value is not None:
                supporting.append(
                    EvidenceLink(
                        source_ref=ref,
                        text=text,
                        origin="user_confirmed_transcription",
                        uncertainty=("Not clinical verification.",),
                    )
                )
    return tuple(summary[:48]), tuple(supporting[:48]), tuple(conflicting[:48])


class ClinicalDraftAgent:
    enabled = True

    def __init__(self, *, evidence, provider=None):
        self.evidence = evidence
        self.provider = provider
        self.reference_agent = None

    async def generate(self, caller, intake, memory, reports, triage):
        missing = (
            [
                key.value
                for key, fact in intake.facts.items()
                if fact.value is None or fact.origin == "ai_inference"
            ]
            if intake
            else ["complete current intake"]
        )
        if not memory:
            missing.append("explicitly consented active synthetic profile")
        if triage.urgency == "emergency":
            return {"emergency": True}
        missing.extend(
            item
            for item in triage.missing_information
            if item.startswith(("current", "clarify current"))
        )
        if intake and intake.status in {"interrupted", "limit_reached"}:
            missing.append("complete uninterrupted intake")
        if memory:
            for item in memory["items"]:
                if item["fact"]["category"] in {
                    "allergies",
                    "current_medications",
                    "medical_history",
                } and (
                    item["stale"]
                    or item["conflicting"]
                    or item["source_unavailable"]
                    or item["fact"]["origin"] == "ai_inference"
                    or item["fact"]["uncertainty"] == "unknown"
                ):
                    missing.append("clarify historical " + item["fact"]["category"])
        symptom = intake.facts["symptoms"].value if intake else ""
        match = re.search(r"\bSYNTHETIC blue marker\b", symptom or "", re.I)
        if not match or re.search(
            r"\b(?:no|without|denies)\s*$", (symptom or "")[: match.start()], re.I
        ):
            missing.append("explicit fictional-marker-v1 symptom fixture")
        if not any(
            f.test_name == "DemoMarkerA"
            and f.unit == "demoU"
            and re.fullmatch(NUMBER, f.value or "")
            and f.reference_range is not None
            for review, _ in reports
            for f in review.confirmed_findings
        ):
            missing.append("user-confirmed DemoMarkerA synthetic report transcription")
        if missing:
            return {
                "missing": tuple(dict.fromkeys(missing)),
                "uncertainty": (
                    "Draft abstained; required facts/source confirmations are missing or unresolved.",
                ),
            }
        from ..phase_c.runtime import is_live

        live = is_live(self.provider)
        if getattr(self.provider, "name", None) != "offline_draft" and not live:
            return {
                "missing": ("authorized offline draft provider",),
                "uncertainty": ("Live providers remain disabled.",),
            }
        try:
            async with asyncio.timeout(32 if live else 7):
                # Fixed public fictional topic only: no profile, intake or report records.
                grounded = AnswerResult.model_validate(
                    (
                        await self.evidence.answer(
                            caller,
                            {
                                "text": f"Explain all source-defined differential, investigation and care placeholders for the {TOPIC} fictional software fixture, preserving their qualifications."
                                if live
                                else TOPIC
                            },
                        )
                    ).model_dump()
                )
                if not grounded.answer or grounded.safety_outcome != "research_only":
                    raise ValueError("Evidence unavailable")
                statements = {s.text: s for s in grounded.answer.statements}
                if set(statements) != {text for _, text in CATALOG.values()} or any(
                    not ref.citation.span.document.startswith("synthetic:")
                    for ref in grounded.citations
                ):
                    raise ValueError("Unsupported fixture evidence")
                ids = [statements[text].citation_id for _, text in CATALOG.values()]
                request = GatewayRequest(
                    contract_version=CONTRACT_VERSION,
                    request_id=str(uuid4()),
                    task="clinical_draft_select",
                    messages=[
                        {
                            "role": "system",
                            "content": "Return all supplied proposal_ids and all citation_ids in the given order. This is fictional schema assembly only. No clinical inference, free text, prescriptions, instructions or hidden reasoning.",
                        },
                        {
                            "role": "user",
                            "content": json.dumps(
                                {
                                    "case_id": TOPIC,
                                    "proposal_ids": list(CATALOG),
                                    "citation_ids": ids,
                                }
                            ),
                        },
                    ],
                    output_schema=Selection.model_json_schema(),
                )
                expected = request.model_dump()

                def valid(output):
                    try:
                        result = Selection.model_validate(output)
                        return result.proposal_ids == tuple(
                            CATALOG
                        ) and result.citation_ids == tuple(ids)
                    except Exception:
                        return False

                gateway = Gateway(
                    self.provider.settings(POLICY, input_tokens=8192)
                    if live
                    else GatewaySettings(
                        provider="offline_draft",
                        model_id=MODEL,
                        allowed_model_ids={MODEL},
                        policy_version=POLICY,
                        timeout_ms=1500,
                        max_input_tokens=2048,
                        max_output_tokens=512,
                        max_retries=0,
                        require_request_hook=True,
                        require_response_hook=True,
                    ),
                    self.provider,
                    request_hook=lambda r: r.model_dump() == expected,
                    response_hook=lambda r, o: r.model_dump() == expected and valid(o),
                )
                with tracing_context(enabled=False, parent=False):
                    response = await gateway.run(request)
                if response.status != "ok":
                    raise ValueError("Invalid selection")
                summary, support, conflict = case_facts(intake, memory, reports)
                anchors = (
                    "intake:symptoms:turn:" + str(intake.facts["symptoms"].source_turn),
                    next(e.source_ref for e in support if e.source_ref.startswith("report:")),
                )
                proposals = tuple(
                    FictionalProposal(
                        id=key,
                        kind=kind,
                        text=text,
                        citation_id=citation,
                        supporting_refs=anchors,
                        conflicting_refs=tuple(c.source_ref for c in conflict),
                    )
                    for (key, (kind, text)), citation in zip(CATALOG.items(), ids, strict=True)
                )
                reference = None
                generation = None
                if self.reference_agent is not None:
                    candidate = await self.reference_agent.answer(
                        caller, {"text": "Reference: explain drug absorption"}
                    )
                    if candidate.answer:
                        reference = candidate
                        generation = self.reference_agent.retriever.generation
                return {
                    "reference_expires_at": int(
                        self.reference_agent.retriever.permit.check()["expires"]
                    )
                    if reference is not None
                    else None,
                    "educational_reference": reference,
                    "educational_reference_generation": generation,
                    "summary": summary,
                    "support": support,
                    "conflict": conflict,
                    "proposals": proposals,
                    "evidence": grounded,
                    "evidence_sha": digest(canonical(grounded.model_dump(mode="json"))),
                }
        except Exception:
            return {
                "missing": ("valid source-bound fictional evidence and Gateway selection",),
                "uncertainty": (
                    "Draft abstained on unavailable/invalid evidence, provider failure or deadline. No unsupported proposal was retained.",
                ),
            }
