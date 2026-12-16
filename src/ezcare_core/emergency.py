"""Deterministic public safety interruption, independent of models, auth and storage.

Prototype rules adapt published warning signs; they have no independent clinical review.
Only narrowly scoped explicit absence negates a match. Ambiguity escalates.
"""

import re
import unicodedata

from pydantic import BaseModel, ConfigDict

GUIDANCE = (
    "If this is happening now, call 112 in India or your local emergency number elsewhere. "
    "Do not wait for a chat reply. EzCare cannot contact emergency services for you."
)


class EmergencySignal(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    rule_id: str
    reason: str
    matched_text: str
    start: int
    end: int
    evidence_url: str
    source_ref: str = "current_message"


RULES = (
    (
        "airway",
        r"(?:can't|can not|cannot|unable to) breathe|(?:not|stopped) breathing|(?:trouble|difficulty) breathing|shortness of breath|struggling (?:to|for) breath(?:e)?",
        "Possible breathing emergency reported.",
        "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/",
    ),
    (
        "chest",
        r"chest (?:pain|pressure|tightness|hurts|aching)|pain in (?:my|the|their) chest",
        "Chest warning sign reported.",
        "https://www.nhs.uk/conditions/heart-attack/symptoms/",
    ),
    (
        "consciousness",
        r"unconscious|unresponsive|(?:having|ongoing) (?:a )?seizure",
        "Loss of responsiveness or ongoing seizure reported.",
        "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/",
    ),
    (
        "bleeding",
        r"(?:heavy|severe|uncontrolled) bleeding|bleeding (?:heavily|won't stop)",
        "Uncontrolled bleeding reported.",
        "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/",
    ),
    (
        "neurological",
        r"face droop(?:ing)?|slurred speech|sudden (?:one.sided (?:weakness|numbness)|(?:arm|leg|facial) weakness)|cannot (?:raise|lift) (?:my |one |the )?arm",
        "A sudden neurological warning sign is reported; transient signs still need escalation.",
        "https://www.nhs.uk/conditions/stroke/symptoms/",
    ),
    (
        "allergic_airway",
        r"(?:throat|tongue|lips?) (?:is |are )?(?:suddenly )?sw(?:ollen|elling)|swelling (?:of|in) (?:my |the )?(?:throat|tongue)|throat (?:is )?closing",
        "Possible airway swelling reported.",
        "https://www.nhs.uk/conditions/anaphylaxis/",
    ),
    (
        "poisoning",
        r"overdose|choking",
        "Poisoning or choking warning sign reported.",
        "https://www.nhs.uk/nhs-services/urgent-and-emergency-care-services/when-to-call-999/",
    ),
)
NEGATION = re.compile(
    r"(?:\bno|\bdenies|\bwithout|\bdo not have|\bdon't have|\bdoes not have|\bdoesn't have)\s+(?:any\s+)?$",
    re.I,
)


def screen(text: str) -> tuple[EmergencySignal, ...]:
    # Use original offsets for source provenance. Normalization only changes matching;
    # matching against the original text avoids inventing source positions.
    original = text[:60000]
    offsets = []
    normalized = []
    for index, char in enumerate(original):
        piece = unicodedata.normalize("NFKC", char).replace("’", "'")
        normalized.append(piece)
        offsets.extend([index] * len(piece))
    text = "".join(normalized)
    result = []
    for rule_id, pattern, reason, evidence in RULES:
        for match in re.finditer(r"\b(?:" + pattern + r")\b", text, re.I):
            prefix = re.split(r"[.;\n]|\bbut\b", text[: match.start()], flags=re.I)[-1]
            # "Not breathing" is itself a red flag, never an absence of a symptom.
            if not match[0].casefold().startswith(
                ("not breathing", "stopped breathing")
            ) and NEGATION.search(prefix):
                continue
            start, end = offsets[match.start()], offsets[match.end() - 1] + 1
            result.append(
                EmergencySignal(
                    rule_id=rule_id,
                    reason=reason,
                    matched_text=original[start:end],
                    start=start,
                    end=end,
                    evidence_url=evidence,
                )
            )
            if len(result) == 12:
                return tuple(result)
    return tuple(result)


def contextual_screen(text: str, symptoms: str = "", location: str = ""):
    signals = screen(text)
    if signals:
        return signals
    pain = re.search(r"\bpain\b", symptoms, re.I)
    chest = re.search(r"\bchest\b", location, re.I)
    if (
        pain
        and chest
        and not NEGATION.search(symptoms[: pain.start()])
        and not re.search(
            r"\b(?:not|no|without)\s+(?:in\s+)?(?:my\s+|the\s+)?chest\b", location, re.I
        )
    ):
        return (
            EmergencySignal(
                rule_id="combined_chest_warning",
                reason="Reported current pain and a chest location form a warning across intake turns.",
                matched_text=location,
                start=0,
                end=len(location),
                source_ref="intake:current_symptoms+location",
                evidence_url="https://www.nhs.uk/conditions/heart-attack/symptoms/",
            ),
        )
    return ()
