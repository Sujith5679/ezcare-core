"""Bounded, unvalidated synthetic reporting rules. No diagnosis or treatment decisions."""

import re

from ..knowledge.documents import canonical, digest

RULE_VERSION = "synthetic-monitoring-rules.0.6.2.1"
ALGORITHM_REVISION = "phase-d-recovery-1"
CAUTION = "Unverified synthetic patient or caregiver reports only. No clinical recovery or safety is established; absence of flags is not proof of safety."
UNKNOWN = re.compile(
    r"\b(?:unknown|unsure|uncertain|not sure|cannot tell|don't know|no information)\b", re.I
)
NEGATIVE = re.compile(
    r"^(?:synthetic[: -]*)?(?:none(?: reported)?|no(?: new| reported| potential)? (?:side effects?|adverse effects?|concerns?|changes?)|not applicable|n/?a)[.! ]*$",
    re.I,
)
CUES = {
    "reported_deterioration": r"\b(?:worse|worsening|deteriorat\w*|increas\w*|more severe)\b",
    "reported_improvement": r"\b(?:better|improv\w*|less severe|decreas\w*)\b",
    "unchanged_symptoms": r"\b(?:unchanged|same|no change|stable)\b",
    "unresolved_concern": r"\b(?:still concerned|unresolved|not resolved|persists?|continuing concern|not getting better|not improving|has not improved)\b",
}


def matches(text, pattern):
    hits = []
    for m in re.finditer(pattern, text, re.I):
        prefix = text[max(0, m.start() - 45) : m.start()]
        if re.search(
            r"\b(?:not|never|without|deny|denies|no|if|might|could|would)\s+(?:\w+\s+){0,3}$",
            prefix,
            re.I,
        ):
            # "not resolved" and "no change" are themselves explicit reporting cues.
            if m.group().lower() not in {"not resolved", "no change"}:
                continue
        hits.append({"text": m.group(), "start": m.start(), "end": m.end()})
    return hits


def summarize(data):
    observations = sorted(data.get("observations", ()), key=lambda o: (o["recorded_at"], o["id"]))[
        -16:
    ]
    jobs = sorted(data.get("jobs", ()), key=lambda j: (j["due_at"], j["occurrence"]))[-16:]
    timeline, signals = (
        [],
        {k: [] for k in ("worsening", "potential_side_effects", "unresolved_concern")},
    )
    for o in observations:
        reports, statuses = [], set()
        for field, text in sorted(o.get("answers", {}).items()):
            extracted = {k: matches(text, v) for k, v in CUES.items()}
            unknown = bool(UNKNOWN.search(text))
            if field in {"progress", "symptoms"} and not unknown:
                statuses.update(k for k in CUES if k != "unresolved_concern" and extracted[k])
            ref = {
                "observation_id": o["id"],
                "job_id": o["job_id"],
                "field": field,
                "source_reference": "synthetic:checkin:" + o["job_id"],
                "recorded_at": o["recorded_at"],
                "wording": text,
                "origin": o.get("origin", "patient_reported"),
                "verification": "unverified",
            }
            reports.append(
                {
                    **ref,
                    "extracted_cues": extracted,
                    "uncertainty": "reported unknown"
                    if unknown
                    else "Unverified literal report; meaning may be ambiguous.",
                }
            )
            if extracted["reported_deterioration"] and field in {"progress", "symptoms"}:
                signals["worsening"].append({**ref, "spans": extracted["reported_deterioration"]})
            if extracted["unresolved_concern"]:
                signals["unresolved_concern"].append(
                    {**ref, "spans": extracted["unresolved_concern"]}
                )
            negated_effect = re.match(
                r"^(?:synthetic[: -]*)?(?:no\b|den(?:y|ies)\b|without\b|if\b|might\b|could\b)",
                text.strip(),
                re.I,
            )
            if (
                field == "side_effects"
                and not unknown
                and not NEGATIVE.fullmatch(text.strip())
                and not negated_effect
            ):
                signals["potential_side_effects"].append(
                    {
                        **ref,
                        "spans": (),
                        "uncertainty": "Potential effect reported; causality and clinical significance are unknown.",
                    }
                )
        status = (
            next(iter(statuses))
            if len(statuses) == 1 and o["status"] == "completed"
            else "insufficient_information"
        )
        timeline.append(
            {
                "observation_id": o["id"],
                "job_id": o["job_id"],
                "recorded_at": o["recorded_at"],
                "status": o["status"],
                "reported_trend": status,
                "reports": reports,
                "uncertainty": "Conflicting reported trends."
                if len(statuses) > 1
                else "Unverified reported observation only; no clinical conclusion.",
            }
        )
    latest = timeline[-1] if timeline else None
    status = latest["reported_trend"] if latest else "insufficient_information"
    latest_job = next((j for j in jobs if latest and j["id"] == latest["job_id"]), None)
    if any(
        j["state"] in {"missed", "declined", "failed"}
        and (not latest_job or j["due_at"] >= latest_job["due_at"])
        for j in jobs
    ):
        status = "insufficient_information"
    missed, streak, longest = [], [], []
    for j in jobs:
        if j["state"] == "missed":
            streak.append(
                {
                    "job_id": j["id"],
                    "due_at": j["due_at"],
                    "missed_at": j.get("missed_at"),
                    "source_reference": "synthetic:scheduled-checkin:" + j["id"],
                }
            )
            missed.append(j["id"])
            if len(streak) > len(longest):
                longest = list(streak)
        else:
            streak = []
    reasons = {
        "worsening": "Explicit reported worsening requires fictional doctor review.",
        "potential_side_effects": "A potential side effect was reported; causality is unknown.",
        "unresolved_concern": "An explicitly unresolved concern requires fictional review.",
        "repeated_missed": "Two or more successive scheduled check-ins were missed; patient status is unknown.",
    }
    if len(longest) >= 2:
        signals["repeated_missed"] = longest
    findings = []
    for kind, support in signals.items():
        if support:
            findings.append(
                {
                    "kind": kind,
                    "reason": reasons[kind],
                    "support": support,
                    "basis_sha256": digest(canonical(support)),
                    "uncertainty": CAUTION,
                }
            )
    return {
        "contract": "ezcare.recovery-report.0.6.2.1",
        "rule_version": RULE_VERSION,
        "algorithm_revision": ALGORITHM_REVISION,
        "reported_status": status,
        "timeline": timeline,
        "history_truncated": len(data.get("observations", ())) > 16
        or len(data.get("jobs", ())) > 16,
        "missed_job_ids": missed,
        "counts": {
            "completed": sum(o["status"] == "completed" for o in observations),
            "declined": sum(o["status"] == "declined" for o in observations),
            "missed": len(missed),
        },
        "uncertainty": CAUTION,
        "clinical_recovery": "unknown",
        "treatment_changes_enabled": False,
        "findings": findings,
    }


def public_report(data):
    result = summarize(data)
    result.pop("findings")
    return result
