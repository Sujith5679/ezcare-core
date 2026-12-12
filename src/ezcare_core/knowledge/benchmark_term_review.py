"""Coverage probe for exact licensed nomenclature on the same B1.1 sample."""

import json
from collections import defaultdict
from pathlib import Path

from . import benchmark as b1
from . import benchmark_completion as completion
from . import benchmark_extended as ext
from . import benchmark_targeted as target
from . import quality
from .documents import canonical, digest
from .registry import KnowledgeError, safe_path

PROFILES = ("bm25", "synonyms", "exact_entity")


def active_names(records):
    names = defaultdict(set)
    for record in records:
        preferred = record["name"]
        if preferred.casefold().startswith("obsolete:"):
            continue
        identity = record["orpha_code"], target.words(preferred)
        for value in (preferred, *record["synonyms"]):
            normalized = target.words(value)
            if value.casefold().startswith("obsolete:"):
                continue
            if 2 <= len(normalized.split()) <= 9 or (value.isupper() and 2 <= len(value) <= 8):
                names[normalized].add(identity)
    return {name: next(iter(matches)) for name, matches in names.items() if len(matches) == 1}


def run(root, home, split):
    info, passages, original = completion.sample(root, home)
    independent = completion.source_suite(root, passages, original)
    freeze = ext._load_json(safe_path(home, *completion.FOLDER, "experiment-freeze.json"))
    receipt = freeze["identity"]["terminology"]
    if independent != freeze["new_cases"] or freeze["identity"]["source"] != info["passage_sha256"]:
        raise KnowledgeError("The terminology coverage probe requires the frozen source suite.")
    official = quality._file(root, receipt["path"], receipt["sha256"])
    names = active_names(map(json.loads, official.splitlines()))
    fingerprint = {
        "profiles": list(PROFILES),
        "experiment": freeze["identity"]["new_questions"],
        "nomenclature": receipt,
        "method_sha256": digest(Path(__file__).read_bytes()),
        "aliases": digest(canonical(names)),
    }
    path = safe_path(home, *completion.FOLDER, "terminology-freeze.json")
    if path.exists() and ext._load_json(path) != fingerprint:
        raise KnowledgeError("The terminology coverage probe already has a different freeze.")
    if not path.exists():
        b1._write_json(home, (*completion.FOLDER, path.name), fingerprint)
    cases = (
        independent
        if split == "independent"
        else [c for c in original if c["split"] == "development"]
    )
    chunks, _, integrity = ext._layout(root, completion.options(), passages)
    trial = target.LexicalTrials(chunks, passages, {}, names)
    added = []
    for case in cases:
        _, aliases = trial.terms(case["text"])
        normalized = f" {target.words(case['text'])} "
        extra = [alias for alias in aliases if f" {alias} " not in normalized]
        if extra:
            added.append({"id": case["id"], "additional_aliases": extra})
    report = {
        profile: ext._report(chunks, cases, lambda text, kind=profile: trial.search(text, kind))
        for profile in PROFILES
    }
    b1._write_json(
        home,
        (*completion.FOLDER, f"terminology-{split}.json"),
        {
            "fingerprint": fingerprint,
            "integrity": integrity,
            "questions_with_new_aliases": added,
            "report": report,
            "paired": {
                name: ext._interval(item, report["bm25"])
                for name, item in report.items()
                if name != "bm25"
            },
        },
    )
    return {"split": split, "questions": len(cases), "expanded_queries": len(added)}
