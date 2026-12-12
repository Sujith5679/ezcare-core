"""Bounded ranking comparisons for B1.1 completion."""

import json
import re
from collections import Counter, defaultdict
from types import SimpleNamespace

from . import quality
from .benchmark_chunks import WORD
from .benchmark_eval import BM25
from .benchmark_extended_eval import reciprocal_rank_fusion

PROFILES = (
    "bm25",
    "synonyms",
    "abbreviations",
    "exact_entity",
    "heading",
    "fields",
    "decompose",
    "safety_signal",
    "combined",
    "dense",
    "rrf20",
    "rrf60",
    "rrf100",
    "rerank10",
    "rerank20",
    "rerank50",
)
DEFINITION = re.compile(r"\b([A-Za-z][A-Za-z'-]*(?: [A-Za-z][A-Za-z'-]*){1,10}) \(([A-Z]{2,8})\)")
SAFETY = re.compile(
    r"\b(?:contraindicat\w*|warn\w*|caution|avoid|not recommended|should not)\b", re.I
)
CONTRA = re.compile(r"\b(?:contraindicat\w*|must not|should not (?:be used|use))\b", re.I)
DECOMPOSE = re.compile(
    r"^find one research passage about (.+?) and another about (.+?)[.?]?$", re.I
)


def words(text):
    return " ".join(WORD.findall(text.casefold()))


def abbreviations(passages):
    definitions = defaultdict(dict)
    for p in passages:
        for match in DEFINITION.finditer(p.text):
            phrase, short = match.groups()
            terms = phrase.split()
            for start in range(len(terms)):
                suffix = terms[start:]
                initials = "".join(
                    t[0].upper()
                    for t in suffix
                    if t.lower() not in {"of", "and", "the", "in", "for"}
                )
                if initials == short:
                    long = words(" ".join(suffix))
                    definitions[short].setdefault(
                        long,
                        {
                            "document_id": p.document,
                            "source_version": p.version,
                            "section": p.section,
                            "start": match.end(1) - len(" ".join(suffix)),
                            "end": match.end(),
                        },
                    )
                    break
    return {
        short: next(iter(forms.items())) for short, forms in definitions.items() if len(forms) == 1
    }


def orpha_aliases(root):
    by_name = defaultdict(set)
    release_ref = None
    with quality._source(root) as source:
        for release in quality._check_terms(root, source):
            if release["category"] != "nomenclature":
                continue
            ref = release["reference"]
            path = ref["record_path"]
            expected = source.execute(
                "SELECT hash FROM artifacts WHERE path=?", (path,)
            ).fetchone()[0]
            records = quality._file(root, path, expected).splitlines()
            release_ref = {
                "path": path,
                "sha256": expected,
                "license": "CC BY 4.0",
                "credit": "Orphanet",
            }
            for row in map(json.loads, records):
                preferred = words(row["name"])
                code = row["orpha_code"]
                for value in {preferred, *map(words, row["synonyms"])}:
                    if 2 <= len(value.split()) <= 9:
                        by_name[value].add((code, preferred))
    aliases = {name: next(iter(matches)) for name, matches in by_name.items() if len(matches) == 1}
    return aliases, release_ref


class LexicalTrials:
    def __init__(self, chunks, passages, short_forms, aliases):
        headings = {(p.document, p.version, p.section): p.heading for p in passages}
        self.body = BM25(chunks)
        self.headings = BM25(
            [SimpleNamespace(text=headings[c.document, c.version, c.section]) for c in chunks]
        )
        self.titles = BM25([SimpleNamespace(text=c.title) for c in chunks])
        self.words = [f" {words(c.text)} " for c in chunks]
        self.signals = [(bool(SAFETY.search(c.text)), bool(CONTRA.search(c.text))) for c in chunks]
        self.short_forms = short_forms
        self.aliases = aliases
        forms = defaultdict(list)
        for name, entity in aliases.items():
            forms[entity].append(name)
        self.forms = {entity: tuple(sorted(names)[:6]) for entity, names in forms.items()}

    def terms(self, text):
        normalized = words(text)
        tokens = normalized.split()
        entities = {
            self.aliases[term]
            for i in range(len(tokens))
            for j in range(i + 2, min(i + 10, len(tokens) + 1))
            if (term := " ".join(tokens[i:j])) in self.aliases
        }
        shorts = [word for word in sorted(set(WORD.findall(text))) if word in self.short_forms]
        abbreviations = [self.short_forms[word][0] for word in shorts][:4]
        aliases = sorted({name for entity in entities for name in self.forms[entity]})[:8]
        return abbreviations, aliases

    def search(self, text, profile):
        if profile == "bm25":
            return self.body.search(text, 100)
        short, aliases = self.terms(text)
        combined = profile == "combined"
        additions = [
            *(short if combined or profile == "abbreviations" else ()),
            *(aliases if combined or profile == "synonyms" else ()),
        ]
        query = " ".join((text, *additions)) if additions else text
        ranked = self.body.search(query, 200)
        if (combined or profile == "decompose") and (match := DECOMPOSE.fullmatch(text)):
            first, second = match.groups()
            return reciprocal_rank_fusion(
                self.body.search(first, 100), self.body.search(second, 100)
            )
        if profile in {"heading", "fields", "combined", "exact_entity", "safety_signal"}:
            scores = Counter(dict(ranked))
            if profile in {"heading", "fields", "combined"}:
                for idx, value in self.headings.search(query, 200):
                    scores[idx] += 0.25 * value
            if profile in {"fields", "combined"}:
                for idx, value in self.titles.search(query, 200):
                    scores[idx] += 0.10 * value
            if profile in {"exact_entity", "combined"}:
                exact = tuple(f" {value} " for value in [*short, *aliases])
                for idx in scores:
                    if any(term in self.words[idx] for term in exact):
                        scores[idx] *= 1.35
            if profile in {"safety_signal", "combined"} and SAFETY.search(text):
                signal = int(bool(CONTRA.search(text)))
                for idx in scores:
                    if self.signals[idx][signal]:
                        scores[idx] *= 1.40
            return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))[:100]
        return ranked[:100]
