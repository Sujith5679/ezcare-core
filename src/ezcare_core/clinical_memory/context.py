"""Deterministic bounded selection over already authorized, profile-filtered facts."""

import re
from collections import defaultdict
from datetime import UTC, datetime

from .contracts import ContextItem, MemoryFact, PatientContext

GENERAL = {"demographics", "medical_history", "allergies", "current_medications", "risk_factors"}


def build_context(profile, records, symptoms="", *, now=None):
    now = now or datetime.now(UTC)
    facts = [MemoryFact.model_validate(r) for r in records]
    if any(
        str(f.profile_id) != profile["id"] or f.consent_epoch != profile["consent_epoch"]
        for f in facts
    ):
        raise ValueError("Profile/consent filtering must precede context selection.")
    values = defaultdict(set)
    for fact in facts:
        values[(fact.category, fact.key)].add(fact.value.casefold().strip())
    tokens = set(re.findall(r"[a-z]{3,30}", symptoms.casefold()))
    relevant = [f for f in facts if f.category in GENERAL or tokens.intersection(f.tags)]
    # Known conflicts are always represented before lower-priority longitudinal details.
    relevant.sort(
        key=lambda f: (
            len(values[(f.category, f.key)]) == 1,
            f.category not in GENERAL,
            -f.recorded_at.timestamp(),
            str(f.fact_id),
        )
    )
    selected, used = [], 0
    for fact in relevant:
        size = len(fact.model_dump_json())
        if len(selected) >= 20 or used + size > 12_000:
            break
        selected.append(
            ContextItem(
                fact=fact,
                stale=bool(fact.review_after and fact.review_after <= now),
                conflicting=len(values[(fact.category, fact.key)]) > 1,
                source_unavailable=bool(fact.source_expires_at and fact.source_expires_at <= now),
            )
        )
        used += size
    return PatientContext(
        profile_id=profile["id"],
        revision=profile["revision"],
        consent_epoch=profile["consent_epoch"],
        items=selected,
        missing=sorted(
            GENERAL
            - {
                i.fact.category
                for i in selected
                if not i.stale
                and not i.conflicting
                and not i.source_unavailable
                and i.fact.origin != "ai_inference"
                and i.fact.uncertainty != "unknown"
            }
        ),
        truncated=len(selected) < len(relevant),
    )
