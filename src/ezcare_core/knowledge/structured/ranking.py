"""Aspect-specific technical ordering; no inference of clinical authority or applicability."""

from datetime import date

PROFILES = {
    "definition": {
        "nursing_textbook": 0,
        "textbook": 0,
        "guidelines": 1,
        "review_articles": 2,
        "systematic_reviews": 2,
        "meta_analyses": 3,
    },
    "causes": {
        "systematic_reviews": 0,
        "meta_analyses": 0,
        "guidelines": 1,
        "nursing_textbook": 2,
        "review_articles": 2,
    },
    "symptoms": {
        "guidelines": 0,
        "nursing_textbook": 1,
        "systematic_reviews": 2,
        "review_articles": 2,
    },
    "diagnostic_information": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "meta_analyses": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
    "management": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "meta_analyses": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
    "prevention": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "meta_analyses": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
    "warning_signs": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "meta_analyses": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
    "precautions": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "meta_analyses": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
    "population": {
        "guidelines": 0,
        "systematic_reviews": 1,
        "nursing_textbook": 2,
        "review_articles": 3,
    },
}


def rank(record, aspect, decision, *, today=None, context=None):
    today = today or date.today()
    try:
        observed = date.fromisoformat(record.revised_on or record.published_on or "")
        age = max(0, (today - observed).days)
        currency = "date_present_unverified_currency"
    except ValueError:
        age, currency = 10**6, "date_unknown"
    dimensions = {
        "evidence_type": {
            "value": record.source_type,
            "priority": PROFILES[aspect].get(record.source_type, 4),
        },
        "source_authority": "publisher_provenance_checked_clinical_authority_unassessed",
        "direct_relevance": decision,
        "currency": {"status": currency, "age_days": age},
        "population": record.population_review,
        "jurisdiction": record.jurisdiction,
        "india_applicability": record.india_applicability,
        "qualification_completeness": context or "not_yet_resolved",
        "conflicting_evidence": "not_assessed_preserve_independent_sources",
    }
    key = (
        {"accept": 0, "pending": 1, "context-required": 2, "uncertain": 3, "reject": 9}[decision],
        PROFILES[aspect].get(record.source_type, 4),
        age,
        record.id,
    )
    return key, dimensions
