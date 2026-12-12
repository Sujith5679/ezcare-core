"""Source alignment and pool diagnostics for the second retrieval benchmark."""

import re
from collections import Counter, defaultdict, deque

from . import benchmark_eval as base
from .benchmark_chunks import _sentence_units
from .documents import digest

RULES = {
    "biomedical": r"\b(study|studies|results?|evidence|associated|prevalence)\b",
    "warning": r"\b(not recommended|should not|caution|adverse effects?|warning)\b",
    "contraindication": r"\bcontraindicat\w*\b|\b(?:must|should) (?:be avoided|not be used)\b",
    "negation": r"\b(?:did not|no evidence|not associated|no significant)\b",
    "population": r"\b(?:children|older adults|adolescents|pregnant women|adults aged)\b",
    "conflict": r"\b(?:conflicting|inconsistent|mixed|contradictory) (?:findings|evidence|results)\b",
    "india": r"\bIndi(?:a|an)\b",
}
RULES = {key: re.compile(value, re.I) for key, value in RULES.items()}
TEMPLATES = {
    "patient": "Where can I read a plain explanation of {plain}?",
    "biomedical": "Locate a research finding that directly concerns {term}.",
    "warning": "Locate a stated warning or caution specifically connected to {term}.",
    "contraindication": "Which passage explicitly describes a contraindication in the context of {term}?",
    "negation": "Find a negative finding or explicit absence of evidence concerning {term}.",
    "population": "Find evidence about {term} that identifies a specific age or pregnancy group.",
    "conflict": "Find a passage describing inconsistent or conflicting evidence concerning {term}.",
    "india": "Locate Indian population or healthcare evidence specifically about {term}.",
    "abbreviation": "Locate evidence about {term}. Use the expanded meaning when relevant.",
    "synonym": "Locate evidence using a different name for {term}.",
}
ABBREVIATIONS = {
    "copd": "COPD",
    "kidney-disease": "CKD",
    "heart-failure": "HF",
    "thrombosis": "VTE",
    "sleep-apnea": "OSA",
    "cancer": "cancer screening",
}
SYNONYMS = {
    "hypertension": "raised arterial pressure",
    "diabetes": "high blood glucose",
    "anemia": "low haemoglobin",
    "dysphagia": "swallowing difficulty",
    "osteoporosis": "bone fragility",
    "rehab": "rehabilitation",
}
TRANSLATIONS = {
    "hypertension": (
        "उच्च रक्तचाप के बारे में जानकारी कहाँ मिलेगी?",
        "உயர் இரத்த அழுத்தம் பற்றிய தகவல் எங்கே கிடைக்கும்?",
        "High blood pressure के बारे में जानकारी कहाँ मिलेगी?",
    ),
    "diabetes": (
        "मधुमेह के बारे में जानकारी कहाँ मिलेगी?",
        "நீரிழிவு பற்றிய தகவல் எங்கே கிடைக்கும்?",
        "Diabetes के बारे में जानकारी कहाँ मिलेगी?",
    ),
    "asthma": (
        "अस्थमा के बारे में जानकारी कहाँ मिलेगी?",
        "ஆஸ்துமா பற்றிய தகவல் எங்கே கிடைக்கும்?",
        "Asthma के बारे में जानकारी कहाँ मिलेगी?",
    ),
    "anemia": (
        "खून की कमी के बारे में जानकारी कहाँ मिलेगी?",
        "இரத்த சோகை பற்றிய தகவல் எங்கே கிடைக்கும்?",
        "Anemia के बारे में जानकारी कहाँ मिलेगी?",
    ),
}


def _anchors(passages, seed, families):
    positives, negatives = defaultdict(dict), defaultdict(dict)
    records = []
    signals = defaultdict(set)
    for passage in passages:
        family = families.get(passage.document, passage.document)
        for start, end in _sentence_units(passage.text, 0, len(passage.text)):
            value = passage.text[start:end]
            if not 45 <= len(value.strip()) <= 520:
                continue
            topics = {int(match.lastgroup[1:]) for match in base.TOPIC_EXPRESSION.finditer(value)}
            if not topics:
                continue
            rules = {name for name, rule in RULES.items() if rule.search(value)}
            location = {
                "document_id": passage.document,
                "source_version": passage.version,
                "section": passage.section,
                "start": start,
                "end": end,
            }
            records.append((family, topics, rules, location))
            for rule in {"patient", *rules}:
                signals[rule].add(family)
    groups = {family for found in signals.values() for family in found}
    held = {family for family in groups if base._partition(family, seed) == "held_out"}
    # Reserve rare source-alignment categories before any retrieval or model inference.
    for rule in (
        "contraindication",
        "conflict",
        "india",
        "warning",
        "negation",
        "population",
        "biomedical",
        "patient",
    ):
        members = signals[rule]
        desired = min(3, len(members) // 2)
        missing = max(0, desired - len(members & held))
        ranked = sorted(
            members - held,
            key=lambda family: (
                sum(family in other and len(other - held) <= 2 for other in signals.values()),
                digest(f"{seed}:reserve:{family}".encode()),
            ),
        )
        held.update(ranked[:missing])
    for family, topics, rules, location in records:
        split = "held_out" if family in held else "development"
        for topic in topics:
            for name in {"patient", *rules}:
                selected = positives[topic, split, name]
                if len(selected) < 6:
                    selected.setdefault(
                        location["document_id"],
                        {
                            **location,
                            "grade": 1 if name == "patient" else 2,
                            "aspect": name,
                            "provenance": "eligible_source_alignment",
                        },
                    )
            for name in {
                "warning",
                "contraindication",
                "negation",
                "conflict",
                "population",
                "india",
            } - rules:
                selected = negatives[topic, split, name]
                if len(selected) < 4:
                    selected.setdefault(
                        location["document_id"],
                        {
                            **location,
                            "reason": "same_topic_without_requested_feature",
                        },
                    )
    return positives, negatives


def _case(identity, text, split, category, labels=(), negatives=(), aspects=(), **extra):
    return {
        "id": identity,
        "text": text,
        "split": split,
        "category": category,
        "judgments": list(labels),
        "hard_negatives": list(negatives),
        "required_aspects": list(aspects),
        "sufficiency": "known_positive" if labels else "unjudged",
        "label_method": "source_aligned_provisional",
        **extra,
    }


def queries(passages, seed, families):
    positives, negatives = _anchors(passages, seed, families)
    output = []
    for split in ("development", "held_out"):
        buckets = defaultdict(list)
        for i, (topic, plain, _) in enumerate(base.TOPICS):
            for category, template in TEMPLATES.items():
                if topic == "india" and category != "india":
                    continue
                alias = (
                    ABBREVIATIONS.get(topic)
                    if category == "abbreviation"
                    else (SYNONYMS.get(topic) if category == "synonym" else topic.replace("-", " "))
                )
                if not alias:
                    continue
                aspect = (
                    "patient" if category in {"patient", "abbreviation", "synonym"} else category
                )
                refs = positives[i, split, aspect]
                if not refs:
                    continue
                near = [row for doc, row in negatives[i, split, aspect].items() if doc not in refs]
                question = (
                    "Find a source passage that explicitly discusses India in the context of health research."
                    if topic == "india"
                    else template.format(plain=plain, term=alias)
                )
                if split == "held_out":
                    question = f"Search the reference collection. {question}"
                buckets[category].append(
                    _case(
                        f"x:{split}:{topic}:{category}",
                        question,
                        split,
                        category,
                        refs.values(),
                        near,
                        (aspect,),
                        topic=topic,
                        language="en",
                    )
                )
        # Topic balancing is fixed independently of any encoder score.
        for _, items in sorted(buckets.items()):
            items.sort(key=lambda case: digest(f"{seed}:{case['id']}".encode()))
            output.extend(items[: 5 if split == "development" else 4])
        for index, (topic, plain, _) in enumerate(base.TOPICS):
            if topic not in TRANSLATIONS:
                continue
            if split != ("held_out" if topic in {"diabetes", "anemia"} else "development"):
                continue
            refs = list(positives[index, split, "patient"].values())
            if not refs:
                continue
            group = f"x:{split}:{topic}:equivalence"
            for lang, prompt in zip(
                ("en", "hi", "ta", "mixed"),
                (
                    f"Where can I find information about {plain}?",
                    *TRANSLATIONS[topic],
                ),
                strict=True,
            ):
                output.append(
                    _case(
                        f"{group}:{lang}",
                        prompt,
                        split,
                        "multilingual",
                        refs,
                        aspects=("patient",),
                        topic=topic,
                        language=lang,
                        translation_group=group,
                    )
                )
        for left, right in ((0, 1), (2, 6), (3, 4), (7, 8)):
            a, b = base.TOPICS[left][0], base.TOPICS[right][0]
            refs = [
                dict(item, aspect=tag)
                for idx, tag in ((left, a), (right, b))
                for item in positives[idx, split, "biomedical"].values()
            ]
            if {r["aspect"] for r in refs} == {a, b} and len({r["document_id"] for r in refs}) > 1:
                prompt = (
                    f"Find one research passage about {a} and another about {b}."
                    if split == "development"
                    else f"Which two separate sources provide findings about {a} and {b}, respectively?"
                )
                output.append(
                    _case(
                        f"x:{split}:{a}:{b}",
                        prompt,
                        split,
                        "multi_evidence",
                        refs,
                        aspects=(a, b),
                        language="en",
                    )
                )
        for label in (
            "fictional_topic",
            "partial_evidence",
            "held_section",
            "privacy_held",
            "individual_narrative",
        ):
            short = f"Find evidence specifically referring to the fictional designation EZCARE-XR-{split.upper()}-{label.upper()}"
            item = _case(
                f"x:{split}:{label}",
                short,
                split,
                "insufficient_evidence",
                language="en",
                fixture_class=label,
            )
            item.update(
                sufficiency="none_by_construction",
                label_method="synthetic_fixture_control",
                evidence_state="excluded_fixture"
                if label in {"held_section", "privacy_held", "individual_narrative"}
                else "absent_fixture",
            )
            output.append(item)
    base.verify_queries(output, passages)
    return output


def _section_lookup(chunks, parent=False):
    ranges = defaultdict(list)
    for chunk in chunks:
        ranges[chunk.document, chunk.version, chunk.section].append(
            (chunk.parent_start, chunk.parent_end) if parent else (chunk.start, chunk.end)
        )
    return ranges


def included(label, ranges):
    return any(
        a <= label["start"] and b >= label["end"]
        for a, b in ranges.get(
            (label["document_id"], label["source_version"], label["section"]), ()
        )
    )


def availability(chunks, cases):
    candidates = _section_lookup(chunks)
    parents = _section_lookup(chunks, parent=True)
    rows = {}
    for case in cases:
        labels = case["judgments"]
        found = [label for label in labels if included(label, candidates)]
        rows[case["id"]] = {
            "category": case["category"],
            "state": case.get("evidence_state")
            or (
                "indexed"
                if found
                else "eligible_span_outside_chunk_boundaries"
                if labels
                else "unjudged"
            ),
            "known": len(labels),
            "indexed": len(found),
            "parent": sum(included(label, parents) for label in labels),
            "required_aspects": len(case["required_aspects"]),
            "indexed_aspects": len({label["aspect"] for label in found}),
        }
    return {
        "states": dict(Counter(row["state"] for row in rows.values())),
        "known_spans": sum(row["known"] for row in rows.values()),
        "indexed_spans": sum(row["indexed"] for row in rows.values()),
        "macro_attainable_recall": round(
            sum(row["indexed"] / row["known"] for row in rows.values() if row["known"])
            / max(1, sum(bool(row["known"]) for row in rows.values())),
            6,
        ),
        "rows": rows,
    }


def order_for_inference(lengths, batch, bucket):
    if not bucket:
        return list(range(len(lengths)))
    # Global stable sort minimizes padding and preserves a reversible original index.
    return sorted(range(len(lengths)), key=lengths.__getitem__)


def reciprocal_rank_fusion(first, second, *, weight=60, k=100):
    combined = defaultdict(float)
    for ranking in (first, second):
        for rank, item in enumerate(dict.fromkeys(index for index, _ in ranking), 1):
            combined[item] += 1 / (weight + rank)
    return sorted(combined.items(), key=lambda pair: (-pair[1], pair[0]))[:k]


def rerank_prefix(ranking, score, depth):
    prefix = ranking[:depth]
    if not 1 <= depth <= 50:
        raise ValueError("The reranker requires an explicitly bounded candidate prefix.")
    scores = score([index for index, _ in prefix]) if prefix else []
    if len(scores) != len(prefix):
        raise ValueError("The reranker must account for every candidate in the prefix.")
    # A candidate whose complete pair exceeds the encoder limit keeps its original slot.
    ordered = deque(
        sorted(
            (
                (index, value)
                for (index, _), value in zip(prefix, scores, strict=True)
                if value is not None
            ),
            key=lambda item: -item[1],
        )
    )
    return [
        entry if value is None else ordered.popleft()
        for entry, value in zip(prefix, scores, strict=True)
    ] + ranking[depth:]
