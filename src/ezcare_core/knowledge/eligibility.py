"""Shared, operation-specific reference policy. No permission grant or clinical approval."""

from dataclasses import dataclass
from typing import Literal

from .structured.authority import Unavailable

POLICY = "ezcare.evidence-eligibility.e3.1"
Mode = Literal["offline_candidate", "technical", "clinical"]
LICENSES = {"cc0_1_0", "cc_by_1_0", "cc_by_2_0", "cc_by_3_0", "cc_by_4_0"}
COLLECTIONS = (
    "patient_education",
    "clinical_guidelines",
    "medical_references",
    "biomedical_research",
    "indian_healthcare",
    "medical_terminology",
    "medication_knowledge",
)


def collections(record):
    expected = {
        "patient_education": "patient_education",
        "guidelines": "professional_reference",
        "clinical_practice_guideline": "professional_reference",
        "nursing_textbook": "professional_reference",
        "textbook": "professional_reference",
        "review_articles": "biomedical_research",
        "systematic_reviews": "biomedical_research",
        "meta_analyses": "biomedical_research",
    }.get(record.source_type)
    if expected is None or record.collection != expected:
        return set()
    values = {record.collection}
    if record.source_type in {"guidelines", "clinical_practice_guideline"}:
        values.add("clinical_guidelines")
    if record.source_type in {"nursing_textbook", "textbook"}:
        values.add("medical_references")
    # Affiliation, an engineering topic alias or a country keyword confers no membership.
    return values


@dataclass(frozen=True)
class Scope:
    operation: str = "lookup"
    mode: Mode = "offline_candidate"
    collections: tuple[str, ...] = ()
    jurisdiction: str | None = None
    population: str = "unspecified"


def permit(record, decision, lifecycle, scope=Scope()):
    """Check policy before source access; source authority remains an independent requirement."""
    if scope.operation not in {"lookup", "source_context", "index_plan"}:
        raise Unavailable("operation_not_authorized_real_embedding_and_activation_disabled")
    if scope.mode not in {"offline_candidate", "technical", "clinical"}:
        raise Unavailable("unknown_review_mode")
    if scope.mode == "clinical":
        raise Unavailable("clinical_authorization_unavailable")
    if lifecycle != "current" or decision == "reject":
        raise Unavailable("withdrawn_superseded_or_rejected")
    if decision not in {"pending", "accept", "uncertain", "context-required"}:
        raise Unavailable("unknown_technical_review_state")
    if scope.mode == "technical" and decision != "accept":
        raise Unavailable("technical_acceptance_required")
    operation = "offline_lookup" if scope.operation == "lookup" else "source_context_inspection"
    if operation not in record.operations or record.license not in LICENSES:
        raise Unavailable("license_or_operation_not_permitted")
    if not record.attribution.strip() or not record.publisher.strip() or not record.license_url:
        raise Unavailable("attribution_or_rights_provenance_missing")
    if record.clinical_review != "pending":
        raise Unavailable("clinical_review_contract_mismatch")
    memberships = collections(record)
    if not memberships or (
        scope.collections and not set(scope.collections).intersection(memberships)
    ):
        raise Unavailable("collection_unavailable")
    if scope.jurisdiction and scope.jurisdiction != record.jurisdiction:
        raise Unavailable("jurisdiction_not_established")
    if scope.population != "unspecified":
        raise Unavailable("population_applicability_unreviewed")


class Eligibility:
    """Request-scoped source authority is injected and never cached across requests."""

    def __init__(self, authority):
        self.authority = authority

    def check(
        self, record, decision="pending", lifecycle="current", *, scope=Scope(), budget=100000
    ):
        permit(record, decision, lifecycle, scope)
        result = self.authority.inspect(record, budget)
        if result["outcome"] != "source_context_verified":
            raise Unavailable("required_context_unavailable_or_oversize")
        return result
