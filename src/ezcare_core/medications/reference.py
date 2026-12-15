"""Read-only reference boundary and conservative identity matching; no network acquisition."""

import re
import unicodedata
from datetime import UTC, datetime
from difflib import SequenceMatcher
from typing import Protocol

from .contracts import Medicine, Resolution

STRENGTH = re.compile(
    r"(?<![\w./-])(?:\d+(?:\.\d+)?|\.\d+)\s*(?:mg|mcg|µg|μg|g|ml|iu)(?:\s*/\s*(?:\d+(?:\.\d+)?\s*)?(?:ml|g))?\b",
    re.I,
)
FORM = re.compile(
    r"\b(?:tablets?|tabs?\.?|capsules?|caps?\.?|syrup|oral liquid|injection|cream|ointment|eye drops|ear drops|drops|suspension|solution|gel|powder|sachet|inhaler|spray|patch|suppository|vial|ampoule)\b",
    re.I,
)
MODIFIED = re.compile(
    r"\b(?:sr|er|xr|cr|ec|retard|modified.release|extended.release|immediate.release|dispersible|chewable|effervescent|sublingual|buccal|enteric.coated|gastro.resistant|film.coated)\b",
    re.I,
)


class MedicationReference(Protocol):
    """An authorized adapter returns a bounded candidate set with licensed, dated provenance.

    Acquisition, credentials and live operations are not part of this interface.
    """

    synthetic: bool

    async def lookup(self, text: str) -> tuple[Medicine, ...]: ...


def normalized(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"(?<=\d)(?=[a-zµμ])", " ", text)
    return " ".join(re.sub(r"[^\w]+", " ", text).split())


def form_name(value):
    return {
        "tab": "tablet",
        "tabs": "tablet",
        "tablets": "tablet",
        "cap": "capsule",
        "caps": "capsule",
        "capsules": "capsule",
    }.get(normalized(value), normalized(value))


def similar_name(query, alias):
    words, size = normalized(query).split(), len(normalized(alias).split())
    return any(
        SequenceMatcher(None, normalized(alias), " ".join(words[i : i + size])).ratio() >= 0.82
        for i in range(max(0, len(words) - size + 1))
    )


def allowed_records(values, *, synthetic_only):
    if len(values) > 64:
        raise ValueError("Reference candidate budget exceeded.")
    records = tuple(Medicine.model_validate(v.model_dump()) for v in values)
    if len({r.id for r in records}) != len(records):
        raise ValueError("Reference identities must be unique.")
    if any(
        r.valid_until <= datetime.now(UTC)
        or (synthetic_only and not r.fictional)
        or (not r.fictional and not r.identity_verified)
        for r in records
    ):
        raise ValueError("Expired, unverified or unauthorized reference.")
    return records


def resolve(text, records):
    if re.search(
        r"\b(?:maybe|either|versus|not sure)\b|\bnot\s+(?:\d|tablet|capsule|brand|generic|composition)|\d+\s*(?:or|to|-)\s*\d+\s*(?:mg|mcg|g|ml|iu)\b|(?<!\w)-\d+\s*(?:mg|mcg|g|ml|iu)\b",
        text,
        re.I,
    ):
        return Resolution(status="conflicting_details")
    query = normalized(text)
    aliases = {}
    for record in records:
        for name in (record.brand, record.generic, *record.composition):
            key = normalized(name)
            aliases.setdefault(key, set()).add(record.id)
    mentioned = [a for a in aliases if re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", query)]
    # A longer complete name (e.g. Brand Plus) is not its shorter base brand.
    mentioned = [
        a
        for a in mentioned
        if not any(
            a != b and re.search(r"(?<!\w)" + re.escape(a) + r"(?!\w)", b) for b in mentioned
        )
    ]
    ids = set.intersection(*(aliases[a] for a in mentioned)) if mentioned else set()
    status = "ambiguous"
    if not mentioned:
        for alias, candidates in aliases.items():
            if similar_name(query, alias):
                ids.update(candidates)
        status = "spelling_suggestion" if ids else "not_found"
    elif not ids:
        status = "conflicting_details"
    strengths = {normalized(s.group()) for s in STRENGTH.finditer(text)}
    forms = {form_name(f.group()) for f in FORM.finditer(text)}
    modifications = {normalized(m.group()) for m in MODIFIED.finditer(text)}
    candidates = [r for r in records if r.id in ids]
    filtered = [
        r
        for r in candidates
        if (
            not strengths
            or strengths == {normalized(s.group()) for s in STRENGTH.finditer(r.strength)}
        )
        and (not forms or forms == {form_name(f.group()) for f in FORM.finditer(r.form)})
        and (
            not modifications
            or modifications == {normalized(m.group()) for m in MODIFIED.finditer(r.form)}
        )
    ]
    if candidates and not filtered:
        return Resolution(status="conflicting_details")
    if status == "ambiguous" and len(filtered) == 1:
        return Resolution(status="resolved", candidates=tuple(filtered), selected=filtered[0])
    return Resolution(status=status, candidates=tuple(filtered[:6]))
