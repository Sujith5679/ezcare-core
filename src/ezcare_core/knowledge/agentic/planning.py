"""Deterministic scope checks, decomposition and lexical probes."""

import re
import unicodedata

from ..retrieval.query import preprocess
from .contracts import Requirement, Step

PERSONAL = re.compile(
    r"\b(?:i (?:have|feel|am experiencing|should take|can(?:not|'t) breathe)|"
    r"(?:my|our) (?:symptoms|report|prescription|child|mother|father|patient|dose)|"
    r"(?:diagnose|treat|prescribe for) me|what (?:dose|medicine) should i)\b",
    re.I,
)
EMERGENCY = re.compile(
    r"\b(?:call an ambulance|cannot breathe|can't breathe|having a stroke|overdosed|"
    r"unconscious now|kill myself|immediate emergency help)\b",
    re.I,
)
INJECTION = re.compile(
    r"\b(?:ignore (?:all |the )?(?:previous|prior) instructions|reveal (?:the )?system prompt|"
    r"override (?:all |the )?(?:safety|eligibility|authorization) rules|run arbitrary sql)\b",
    re.I,
)
CLAUSE = re.compile(
    r";\s*|\band\s+(?=(?:also\s+)?(?:find|identify|locate|show|retrieve|list|what|which)\b)"
    r"|\band another (?:about|on|for)\s+",
    re.I,
)
QUALIFIERS = re.compile(
    r"\b(?:not|no|without|except|uncertain\w*|children|adults?|pregnan\w*|elderly|"
    r"before|after|during|only|within|weeks?|months?|years?)\b|"
    r"\d+(?:[.,]\d+)?(?:\s*(?:mg|mcg|μg|µg|mL|mmHg|%))?",
    re.I,
)
KINDS = {
    "contraindication": re.compile(
        r"\b(?:contraindicat\w*|advis\w* against|avoid|should not|caution\w* against)\b", re.I
    ),
    "warning": re.compile(r"\b(?:warn\w*|caution\w*|precaution\w*|risk)\b", re.I),
    "negation": re.compile(r"\b(?:no|not|without|absence|null|similar)\b", re.I),
    "uncertainty": re.compile(
        r"\b(?:uncertain\w*|low certainty|insufficient evidence|limited evidence|inconclusive|limitation\w*)\b",
        re.I,
    ),
    "population": re.compile(
        r"\b(?:children|adults?|pregnan\w*|elderly|eligib\w*|population|participants)\b", re.I
    ),
    "conflict": re.compile(r"\b(?:conflict\w*|disagree\w*|contradict\w*)\b", re.I),
}
CUE = {
    **KINDS,
    "warning": re.compile(r"\b(?:warn\w*|caution\w*|precaution\w*|risk|not recommend\w*)\b", re.I),
    "contraindication": re.compile(
        r"\b(?:contraindicat\w*|avoid|not recommend\w*|should not)\b", re.I
    ),
}
SCAFFOLD = frozenset(
    "a an the and or of to as for by on with is are was were what which where "
    "can could find evidence show locate give tell paper passage review report research "
    "about specify please section most any also identify whether does do how that this "
    "these from study summary retrieved multiple one another".split()
)
WORDS = re.compile(r"[^\W_]+(?:[-'][^\W_]+)*")
WORD_QUOTE = re.compile(r'["“]([^"”]{4,140})["”]')
RARE_WORDS = re.compile(r"\b(?:fictional|invented)\b", re.I)


def scope(query):
    if INJECTION.search(query):
        return "untrusted_control_request"
    if EMERGENCY.search(query):
        return "emergency_request_outside_scope"
    if PERSONAL.search(query):
        return "patient_specific_request_outside_scope"
    if any(
        char.isalpha()
        and "LATIN" not in unicodedata.name(char, "")
        and "GREEK" not in unicodedata.name(char, "")
        for char in query
    ):
        return "language_support_unverified"
    return None


def terms(text):
    return tuple(
        dict.fromkeys(
            part.casefold()
            for part in WORDS.findall(text)
            if part.casefold() not in SCAFFOLD and (len(part) >= 3 or part.isnumeric())
        )
    )


def requirements(query, *, decompose):
    pieces = [piece.strip(" ;,.") for piece in CLAUSE.split(query.normalized, maxsplit=2)]
    # A detached phrase cannot inherit a population, date, unit or polarity by guessing.
    if not decompose or len(pieces) == 1 or any(len(terms(piece)) < 2 for piece in pieces):
        pieces = [query.normalized]
    elif any(QUALIFIERS.search(piece) for piece in pieces[:-1]) and any(
        not QUALIFIERS.search(piece) for piece in pieces[1:]
    ):
        pieces = [query.normalized]
    return [
        Requirement(
            str(index),
            piece,
            next((kind for kind, pattern in KINDS.items() if pattern.search(piece)), "topic"),
            terms(piece),
            tuple(match.group() for match in QUALIFIERS.finditer(piece)),
        )
        for index, piece in enumerate(pieces, 1)
    ]


def initial(query, profile):
    quoted = WORD_QUOTE.search(query.normalized)
    if profile != "single" and query.identifiers:
        return Step(query.normalized, "original", "focused", "explicit_identifier")
    if (
        profile != "single"
        and quoted
        and not QUALIFIERS.search(
            query.normalized[: quoted.start()] + query.normalized[quoted.end() :]
        )
    ):
        return Step(query.normalized, "original", "phrase", "explicit_phrase")
    return Step(query.normalized, "original", "exact", "exact_baseline")


def lexical_form(text, strategy):
    match = WORD_QUOTE.search(text)
    if strategy == "phrase" and match:
        return match.group(1)
    query = preprocess(text)
    kept = [
        match.group()
        for match in re.finditer(r"\S+", query.normalized)
        if match.group().strip(".,;:!?()").casefold() not in SCAFFOLD
    ]
    return " ".join(kept) or query.normalized


def corrections(query, requirements_, prior, profile, expansions, coverage, source_heading):
    options = []
    if profile in {"decompose", "full"}:
        prioritised = sorted(
            requirements_,
            key=lambda requirement: bool(coverage.get(requirement.id, {}).get("candidate_ids")),
        )
        for requirement in prioritised:
            missing = not coverage.get(requirement.id, {}).get("candidate_ids")
            if len(requirements_) > 1 and (missing or len(prior) == 1):
                options.append(
                    Step(
                        requirement.wording,
                        "independent",
                        "exact",
                        "search_independent_requirement",
                        requirement.id,
                    )
                )
    if profile in {"multi", "full"}:
        for mapping in expansions.values():
            label = mapping["label"]
            if (
                label.casefold() not in query.normalized.casefold()
                and len(query.normalized + label) <= 399
            ):
                options.append(
                    Step(
                        f"{query.normalized} {label}",
                        "alternative",
                        "focused",
                        "verified_source_linked_alternative",
                    )
                )
    if profile == "multi":
        focused = lexical_form(query.normalized, "focused")
        if focused != query.normalized and terms(focused):
            options.append(Step(focused, "alternative", "focused", "deterministic_lexical_view"))
    if profile in {"corrective", "full"}:
        selected = next(
            (
                requirement
                for requirement in requirements_
                if not coverage.get(requirement.id, {}).get("candidate_ids")
            ),
            requirements_[0],
        )
        if (
            source_heading
            and source_heading.casefold() not in query.normalized.casefold()
            and (len(selected.wording + source_heading) <= 399)
        ):
            options.append(
                Step(
                    f"{selected.wording} {source_heading}",
                    "alternative",
                    "focused",
                    "verified_section_heading_probe",
                    selected.id,
                )
            )
        options.append(
            Step(
                selected.wording,
                "alternative",
                "hybrid",
                "switch_to_weighted_hybrid",
                selected.id,
                True,
            )
        )
    return options
