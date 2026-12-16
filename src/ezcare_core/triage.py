"""Deterministic synthetic urgency assessment; no diagnosis, treatment or model authority."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .emergency import GUIDANCE, screen
from .intake import IntakeState


class TriageReason(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    rule_id: str
    reason: str
    source_ref: str
    evidence_url: str | None = None


class ReportReference(BaseModel):
    document_id: UUID
    review_revision: int = Field(ge=0, le=64)
    expires_at: int


class TriageResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    contract: Literal["ezcare.triage.0.3.3.1"] = "ezcare.triage.0.3.3.1"
    urgency: Literal["emergency", "urgent_review", "clinical_review", "insufficient_information"]
    message: str
    reasons: tuple[TriageReason, ...] = Field(max_length=32)
    missing_information: tuple[str, ...] = ()
    uncertainty: tuple[str, ...]
    context_used: tuple[str, ...] = Field(default=(), max_length=32)
    report_references: tuple[ReportReference, ...] = Field(default=(), max_length=2)
    memory_profile: UUID | None = None
    memory_revision: int | None = None
    rules_review_status: Literal["prototype_not_clinically_validated"] = (
        "prototype_not_clinically_validated"
    )
    patient_delivery_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False


class TriageAgent:
    enabled = True

    def assess(self, intake: IntakeState | None, *, memory=None, reports=()):
        import re

        reasons = []
        missing = []
        uncertain = [
            "Private synthetic urgency simulation; no independent clinical validation. This cannot rule out an emergency."
        ]
        used = []
        emergency = False
        urgent = False
        if intake is None:
            missing.append("current symptom intake")
        else:
            missing = [key.value for key, fact in intake.facts.items() if fact.value is None]
            for key, fact in intake.facts.items():
                if fact.value is not None:
                    used.append(f"intake:{key.value}:turn:{fact.source_turn}:{fact.origin}")
                    if fact.uncertainty != "unverified" or fact.origin in {
                        "extracted",
                        "ai_inference",
                    }:
                        uncertain.append(f"{key.value} is unverified or requires confirmation.")
            current = [intake.facts[k].value or "" for k in ("symptoms", "associated_symptoms")]
            if intake.observations:
                # Every observation retains its original assertion/source; neither
                # an LLM's chosen field nor an absent/historical symptom can lower
                # a deterministic interruption of the original utterance.
                current = [
                    o.value
                    for o in intake.observations
                    if not o.superseded
                    and o.assertion in {"present", "uncertain"}
                    and o.field in {"symptoms", "associated_symptoms"}
                ]
            for value in current:
                for signal in screen(value):
                    emergency = True
                    reasons.append(
                        TriageReason(
                            rule_id=signal.rule_id,
                            reason=signal.reason,
                            source_ref="intake:current_symptoms",
                            evidence_url=signal.evidence_url,
                        )
                    )
            severity = intake.facts["severity"].value or ""
            progression = intake.facts["progression"].value or ""
            if re.search(r"\bsevere\b", severity, re.I) and not re.search(
                r"\b(?:not|no)\b", severity, re.I
            ):
                urgent = True
                reasons.append(
                    TriageReason(
                        rule_id="reported_severity",
                        reason="Severe symptoms are reported; prototype policy escalates for urgent clinician review.",
                        source_ref=f"intake:severity:turn:{intake.facts['severity'].source_turn}",
                    )
                )
            if re.search(r"\b(?:worsening|getting worse)\b", progression, re.I):
                urgent = True
                reasons.append(
                    TriageReason(
                        rule_id="progression",
                        reason="Worsening symptoms are reported; further clinician review is needed.",
                        source_ref=f"intake:progression:turn:{intake.facts['progression'].source_turn}",
                    )
                )
            if not any(
                f.value
                for key, f in intake.facts.items()
                if key in {"symptoms", "associated_symptoms"}
            ):
                missing.append("current positive symptom description")
            if intake.observations and not any(
                o.assertion == "present" and not o.superseded and o.field == "symptoms"
                for o in intake.observations
            ):
                missing.append(
                    "clarify current symptoms; only absent, uncertain or historical observations available"
                )
        profile = revision = None
        if memory:
            profile = memory["profile_id"]
            revision = memory["revision"]
            missing.extend("memory:" + key for key in memory["missing"])
            if memory["truncated"]:
                uncertain.append(
                    "Authorized memory context was truncated; omitted information remains unknown."
                )
            for item in memory["items"]:
                fact = item["fact"]
                used.append(
                    f"memory:{fact['fact_id']}:revision:{fact['revision']}:{fact['category']}"
                )
                if (
                    item["stale"]
                    or item["conflicting"]
                    or item["source_unavailable"]
                    or fact["origin"] == "ai_inference"
                ):
                    uncertain.append(
                        f"Memory {fact['category']}/{fact['key']} is stale, conflicting, unavailable-source or AI-inferred; do not treat it as confirmed current information."
                    )
                elif fact["category"] in {"allergies", "current_medications"}:
                    reasons.append(
                        TriageReason(
                            rule_id="background_context",
                            reason=f"Authorized {fact['category'].replace('_', ' ')} context is available for clinician review; no drug interaction or treatment inference was generated.",
                            source_ref=f"memory:{fact['fact_id']}:revision:{fact['revision']}",
                        )
                    )
        refs = []
        for review, expires in reports:
            refs.append(
                ReportReference(
                    document_id=review.document_id,
                    review_revision=review.revision,
                    expires_at=expires,
                )
            )
            for finding in review.confirmed_findings:
                used.append(
                    f"report:{review.document_id}:review:{review.revision}:finding:{finding.finding_index}"
                )
                if finding.report_flag and "CRITICAL" in finding.report_flag.upper():
                    urgent = True
                    reasons.append(
                        TriageReason(
                            rule_id="reported_critical_flag",
                            reason="A user-confirmed report transcription contains a critical flag; urgent clinician review is needed. This is not a medically verified threshold.",
                            source_ref=f"report:{review.document_id}:finding:{finding.finding_index}",
                        )
                    )
                elif finding.comparison in {
                    "above_report_range",
                    "below_report_range",
                    "outside_report_range",
                }:
                    reasons.append(
                        TriageReason(
                            rule_id="report_range",
                            reason="A confirmed transcription is outside its own report-provided interval; clinical meaning remains unassessed.",
                            source_ref=f"report:{review.document_id}:finding:{finding.finding_index}",
                        )
                    )
                uncertain.extend(finding.uncertainty)
            uncertain.append(
                "Report confirmation verifies user-reviewed transcription only, not clinical validity."
            )
        if not reasons:
            reasons.append(
                TriageReason(
                    rule_id="no_supported_escalation_rule",
                    reason="No implemented rule established urgency. Absence of a match does not establish low risk.",
                    source_ref="synthetic_policy:0.3.3",
                )
            )
        urgency = (
            "emergency"
            if emergency
            else "urgent_review"
            if urgent
            else "insufficient_information"
            if missing
            else "clinical_review"
        )
        message = (
            GUIDANCE
            if emergency
            else "Urgent clinician review is required in this synthetic scenario. No diagnosis or treatment is generated."
            if urgent
            else "Information is incomplete or uncertain. Complete the missing details and obtain clinician review; do not use this result to rule out an emergency."
            if missing
            else "Clinical review is required. This prototype does not establish safety, a diagnosis or a treatment plan."
        )
        return TriageResult(
            urgency=urgency,
            message=message,
            reasons=tuple(reasons[:32]),
            missing_information=tuple(dict.fromkeys(missing)),
            uncertainty=tuple(dict.fromkeys(uncertain))[:32],
            context_used=tuple(used[:32]),
            report_references=tuple(refs),
            memory_profile=profile,
            memory_revision=revision,
        )
