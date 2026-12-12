"""Conservative query processing and source-scoped expansion."""

import re
import unicodedata
from dataclasses import dataclass

from ..registry import KnowledgeError

IDENTIFIERS = re.compile(r"(?<![\w:])(?:ORPHA:[0-9]{1,8}|(?:MESH:)?D[0-9]{6,9})(?![\w:])", re.I)
ACRONYMS = re.compile(r"\b[A-Z][A-Z0-9]{1,8}\b")
WORDS = re.compile(r"[^\W\d_]+(?:[-'][^\W\d_]+)*")
HINTS = (
    (
        re.compile(r"\b(?:in plain (?:english|language)|explain simply|patient education)\b", re.I),
        "patient_education",
    ),
    (re.compile(r"\b(?:guideline|practice guidance)\b", re.I), "clinical_guidelines"),
    (re.compile(r"\b(?:in india|indian national)\b", re.I), "indian_healthcare"),
    (re.compile(r"\b(?:medication information|drug monograph)\b", re.I), "medication_knowledge"),
)


@dataclass(frozen=True)
class Query:
    original: str
    normalized: str
    identifiers: tuple[str, ...]
    lookups: tuple[str, ...]
    collection_hints: tuple[str, ...]


def preprocess(text):
    if (
        not isinstance(text, str)
        or len(text) > 400
        or any(unicodedata.category(char) in {"Cc", "Cs"} and char not in "\r\n\t" for char in text)
    ):
        raise KnowledgeError(
            "Offline retrieval expects 1 to 400 characters of synthetic query text."
        )
    cleaned = " ".join(unicodedata.normalize("NFC", text).split())
    if not 1 <= len(cleaned) <= 400 or not any(char.isalnum() for char in cleaned):
        raise KnowledgeError(
            "Offline retrieval expects 1 to 400 characters of synthetic query text."
        )
    codes = tuple(
        dict.fromkeys(
            m.group().upper().removeprefix("MESH:") for m in IDENTIFIERS.finditer(cleaned)
        )
    )[:8]
    words = WORDS.findall(cleaned)
    aliases = [*codes, *ACRONYMS.findall(cleaned)]
    if len(words) <= 12 and len(cleaned) <= 120:
        aliases.append(cleaned)
    for length in (4, 3, 2):
        aliases.extend(" ".join(words[i : i + length]) for i in range(len(words) - length + 1))
    return Query(
        text,
        cleaned,
        codes,
        tuple(dict.fromkeys(aliases))[:24],
        tuple(
            dict.fromkeys(collection for pattern, collection in HINTS if pattern.search(cleaned))
        ),
    )


def expansion(reply, *, enabled):
    ambiguous = sorted({match["term"] for match in reply["matches"] if match["term_matches"] > 1})
    scoped = {}
    if enabled:
        for row in reply["matches"]:
            if row["associated"] and row["term_matches"] == 1:
                scoped.setdefault(row["code"], {"matched": row["term"], "label": row["label"]})
    return dict(list(scoped.items())[:8]), ambiguous
