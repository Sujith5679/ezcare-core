"""Literal bounded prescription-text extraction. No inferred schedule, arithmetic or advice."""

import re

from .contracts import Extract, Prescription, PrescriptionLine
from .reference import FORM, STRENGTH, form_name, resolve

MARKER = re.compile(r"^\s*SYNTHETIC\s+(?:RX|PRESCRIPTION)\s*:\s*", re.I)
PATTERNS = {
    "strength": STRENGTH,
    "form": FORM,
    "dispense_quantity": re.compile(
        r"\b(?:qty|quantity)\s*[:=]?\s*(\d+(?:\.\d+)?(?:\s*(?:tablets?|capsules?|ml))?)", re.I
    ),
    "dose_quantity": re.compile(
        r"(?<![\w./-])(?:take\s+)?(\d+(?:\.\d+)?(?:\s*[-/]\s*\d+(?:\.\d+)?)?\s*(?:tablets?|capsules?))\b",
        re.I,
    ),
    "frequency": re.compile(
        r"\b(?:once daily|twice daily|three times daily|every\s+\d+\s+hours|\d+\s*-\s*\d+\s*-\s*\d+)\b",
        re.I,
    ),
    "duration": re.compile(r"\b(?:for|x)\s*(\d+\s*(?:days?|weeks?|months?))\b", re.I),
    "abbreviation": re.compile(
        r"\b(?:OD|OS|OU|BD|BID|TID|TDS|QID|QDS|HS|SOS|PRN|AC|PC|STAT|PO|QD|QOD|IU|U)\b", re.I
    ),
}


def parse(text, records):
    marker = MARKER.match(text)
    if marker is None:
        return None
    lines = [s for s in text[marker.end() :].splitlines() if s.strip()]
    if not 1 <= len(lines) <= 6 or any(len(line) > 500 for line in lines):
        raise ValueError(
            "Use one to six synthetic prescription lines, at most 500 characters each."
        )
    results = []
    for raw in lines:
        extracts, covered, warnings = [], [], []
        for field, pattern in PATTERNS.items():
            for match in pattern.finditer(raw):
                start, end = match.span(1 if match.lastindex else 0)
                # Dispensing quantity is distinct from the written per-administration quantity.
                if field == "dose_quantity" and any(
                    e.field == "dispense_quantity" and e.start <= start < e.end for e in extracts
                ):
                    continue
                extracts.append(Extract(field=field, text=raw[start:end], start=start, end=end))
                covered.append(match.span())
        prefix = re.match(r"^\s*(?:\d+[.)]\s*)?(?:(?:tab\.?|tablet|cap\.?|capsule)\s+)?", raw, re.I)
        start = prefix.end()
        boundary = min(
            (e.start for e in extracts if e.field != "form" and e.start >= start), default=len(raw)
        )
        name_end = boundary
        while name_end > start and raw[name_end - 1] in " ,;:-":
            name_end -= 1
        if name_end > start:
            extracts.append(
                Extract(field="name", text=raw[start:name_end], start=start, end=name_end)
            )
            covered.append((0, name_end))
        else:
            warnings.append("Medicine name could not be extracted reliably.")
        for field in (
            "strength",
            "form",
            "dose_quantity",
            "dispense_quantity",
            "frequency",
            "duration",
        ):
            count = sum(e.field == field for e in extracts)
            if field == "form":
                count = len({form_name(e.text) for e in extracts if e.field == "form"})
            if count > 1:
                warnings.append(
                    f"Multiple {field.replace('_', ' ')} values: do not choose or combine them."
                )
        if any(
            e.field == "dose_quantity" and re.search(r"\d\s*[-/]\s*\d", e.text) for e in extracts
        ):
            warnings.append(
                "Fractional or range quantity is copied only; no amount was calculated or selected."
            )
        if any(e.field == "abbreviation" for e in extracts):
            warnings.append(
                "Abbreviations are copied only; no permitted verified glossary expansion is available. Confirm their meaning with the prescriber/pharmacist."
            )
        if any(
            e.field == "frequency" and re.fullmatch(r"\d+\s*-\s*\d+\s*-\s*\d+", e.text)
            for e in extracts
        ):
            warnings.append(
                "Numeric schedule notation is not interpreted as a dose or time of day."
            )
        for field in ("dose_quantity", "frequency", "duration"):
            if not any(e.field == field for e in extracts):
                warnings.append(
                    f"Written {field.replace('_', ' ')} is missing or unclear; nothing was inferred."
                )
        remaining = list(raw)
        for first, last in covered:
            remaining[first:last] = " " * (last - first)
        unparsed = " ".join("".join(remaining).strip(" ,;:.-").split())
        if unparsed:
            warnings.append(
                "Unparsed wording remains part of the source instructions; do not discard qualifications or guess its meaning."
            )
        results.append(
            PrescriptionLine(
                raw=raw,
                extracts=tuple(sorted(extracts, key=lambda e: e.start)),
                resolution=resolve(raw, records),
                uncertainties=tuple(warnings),
                unparsed=unparsed,
            )
        )
    return Prescription(lines=tuple(results))
