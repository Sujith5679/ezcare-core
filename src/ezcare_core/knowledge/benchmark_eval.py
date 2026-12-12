"""Independent local relevance anchors and exact lexical evaluation."""

import math
import re
import time
from collections import Counter, defaultdict

from .benchmark_chunks import WORD, _sentence_units
from .documents import digest

TOPICS = (
    ("hypertension", "high blood pressure", r"hypertension|high blood pressure"),
    ("diabetes", "high blood sugar", r"diabetes|hyperglyc[ae]mia|blood glucose"),
    (
        "kidney-disease",
        "kidney problems over time",
        r"chronic kidney disease|renal impairment|nephropathy",
    ),
    ("asthma", "airway symptoms and wheezing", r"asthma|wheezing"),
    ("copd", "long-term trouble breathing", r"chronic obstructive pulmonary disease|COPD"),
    (
        "stroke",
        "a stroke or an interruption of blood flow to the brain",
        r"stroke|cerebral infarction",
    ),
    (
        "heart-failure",
        "a weak heart that struggles to pump",
        r"heart failure|ventricular dysfunction",
    ),
    ("osteoarthritis", "wear-and-tear joint pain", r"osteoarthritis"),
    ("osteoporosis", "brittle bones and fracture risk", r"osteoporosis|fragility fracture"),
    ("anemia", "too few red blood cells", r"an[ae]mia|low h[ae]moglobin"),
    ("iron", "low iron levels", r"iron deficiency|iron status"),
    ("depression", "persistent low mood", r"depression|depressive disorder"),
    ("sleep-apnea", "breathing pauses during sleep", r"sleep apn[oe]*a|sleep-disordered breathing"),
    ("pneumonia", "a lung infection", r"pneumonia"),
    ("tuberculosis", "TB", r"tuberculosis"),
    ("sepsis", "a serious reaction to an infection", r"sepsis|septic shock"),
    ("obesity", "health effects of excess weight", r"obesity|overweight"),
    ("hearing", "hearing difficulty", r"hearing loss|hearing impairment"),
    ("dementia", "memory and thinking difficulties", r"dementia|Alzheimer(?:'s)? disease"),
    ("migraine", "repeated severe headaches", r"migraine"),
    ("epilepsy", "repeated seizures", r"epilepsy|epileptic seizure"),
    ("glaucoma", "eye pressure and damage to vision", r"glaucoma|intraocular pressure"),
    ("cataract", "clouding of the eye lens", r"cataracts?"),
    ("cancer", "cancer detection and screening", r"cancer screening|tumou?r detection"),
    ("vaccination", "vaccines and preventing illness", r"vaccination|immunization|immunisation"),
    ("rehab", "recovery exercises and rehabilitation", r"rehabilitation|physiotherapy"),
    ("pregnancy", "health during pregnancy", r"pregnancy|pregnant women|gestational"),
    (
        "maternal",
        "health of mothers around childbirth",
        r"maternal health|postpartum|maternal outcomes",
    ),
    (
        "falls",
        "older adults falling and getting hurt",
        r"fall prevention|risk of falls|fall-related",
    ),
    (
        "arthritis",
        "joint swelling and inflammation",
        r"rheumatoid arthritis|inflammatory arthritis",
    ),
    ("thrombosis", "blood clots in the veins", r"venous thromboembolism|deep vein thrombosis"),
    ("vitamin-d", "vitamin D and bone health", r"vitamin D|cholecalciferol"),
    ("dysphagia", "trouble swallowing", r"dysphagia|swallowing difficulty"),
    ("constipation", "difficulty passing stools", r"constipation"),
    ("diarrhea", "frequent loose stools", r"diarrh[oe]*a"),
    ("malnutrition", "not getting enough nutrients", r"malnutrition|undernutrition"),
    ("dengue", "dengue fever caused by mosquito bites", r"dengue"),
    ("india", "health research from India", r"India|Indian population"),
    ("pain", "long-lasting pain", r"chronic pain|persistent pain"),
    ("antibiotic", "medicines used for bacterial infections", r"antibiotics?|antimicrobials?"),
)
ASPECT = {
    "concept": r".",
    "definition": r"\b(?:defined|defined as|refers to|characteri[sz]ed by|is a|is an|is the)\b",
    "research": r"\b(?:participants?|evidence|review|outcomes?|results?|observed|assess(?:ed|ment)?|stud(?:y|ies))\b",
    "warning": r"\b(?:not recommended|should not|contraindicat\w*|may not|caution|warning|avoid|adverse effects?)\b",
    "population": r"\b(?:older adults|children|pregnant|postpartum|India|patients aged|adolescents?|women|men|adult patients)\b",
    "qualification": r"\b(?:however|uncertain|limitation|insufficient|did not|no evidence|not associated|conflict\w*)\b",
}
QUERY = (
    ("patient_language", "concept", "Can you find information about {plain}?"),
    (
        "biomedical",
        "definition",
        "Find a passage defining or describing the clinical concept of {term}.",
    ),
    ("biomedical", "research", "Find study evidence or outcomes about {term}."),
    (
        "warning",
        "warning",
        "Find a warning, contraindication, or advice to avoid something in evidence about {term}.",
    ),
    (
        "population",
        "population",
        "Find evidence about {term} that names the population or applicability.",
    ),
    (
        "negation_or_uncertainty",
        "qualification",
        "Find an explicit qualification, negative result, or uncertainty in research about {term}.",
    ),
)
MULTILINGUAL = {
    "hypertension": "उच्च रक्तचाप के बारे में जानकारी खोजें।",
    "diabetes": "मधुमेह और रक्त शर्करा के बारे में जानकारी खोजें।",
    "kidney-disease": "लंबे समय तक रहने वाली गुर्दे की बीमारी पर जानकारी खोजें।",
    "asthma": "सांस लेने में तकलीफ और अस्थमा के बारे में जानकारी खोजें।",
    "stroke": "स्ट्रोक के बारे में स्वास्थ्य जानकारी खोजें।",
    "depression": "लंबे समय तक उदासी और अवसाद पर जानकारी खोजें।",
    "anemia": "खून की कमी के बारे में जानकारी खोजें।",
    "dengue": "डेंगू बुखार के बारे में जानकारी खोजें।",
}
TOPIC_EXPRESSION = re.compile(
    r"\b(?:"
    + "|".join(f"(?P<t{i}>{pattern})" for i, (_, _, pattern) in enumerate(TOPICS))
    + r")\b",
    re.I,
)
# The named group identifies the nominal source topic.
ASPECT_PATTERNS = {
    key: re.compile(value, re.I) for key, value in ASPECT.items() if key != "concept"
}


def _partition(value, seed):
    return "held_out" if int(digest(f"{seed}:{value}".encode())[:8], 16) % 5 == 0 else "development"


def _evidence(passages, seed, families=None):
    families = families or {}
    eligible = defaultdict(dict)
    negatives = defaultdict(dict)
    for p in passages:
        assigned = _partition(families.get(p.document, p.document), seed)
        for start, end in _sentence_units(p.text, 0, len(p.text)):
            text = p.text[start:end]
            if not 35 <= len(text.strip()) <= 480:
                continue
            topics = {int(match.lastgroup[1:]) for match in TOPIC_EXPRESSION.finditer(text)}
            if not topics:
                continue
            record = {
                "document_id": p.document,
                "source_version": p.version,
                "section": p.section,
                "start": start,
                "end": end,
                "provenance": "model_independent_lexical_anchor",
            }
            aspects = {"concept", *(key for key, rx in ASPECT_PATTERNS.items() if rx.search(text))}
            for topic in topics:
                for aspect in aspects:
                    key = (topic, aspect, assigned)
                    pool = eligible[key]
                    if len(pool) < 12 and p.document not in pool:
                        pool[p.document] = {
                            **record,
                            "grade": 1 if aspect == "concept" else 2,
                            "aspect": aspect,
                        }
                for aspect in ASPECT.keys() - aspects:
                    key = (topic, aspect, assigned)
                    pool = negatives[key]
                    if len(pool) < 5 and p.document not in pool:
                        pool[p.document] = {
                            **record,
                            "reason": "topic_present_required_anchor_absent",
                        }
    return eligible, negatives


def query_set(passages, seed, families=None):
    eligible, negatives = _evidence(passages, seed, families)
    queries = []
    for i, (topic, plain, _) in enumerate(TOPICS):
        split = _partition(topic, seed)
        term = topic.replace("-", " ")
        for category, aspect, template in QUERY:
            clauses = list(eligible[(i, aspect, split)].values())
            population = "india" if topic == "india" else category
            negatives_for_query = [
                value
                for doc, value in negatives[(i, aspect, split)].items()
                if doc not in eligible[(i, aspect, split)]
            ]
            queries.append(
                {
                    "id": f"{topic}-{aspect}",
                    "text": template.format(plain=plain, term=term),
                    "split": split,
                    "category": population,
                    "topic": topic,
                    "required_aspects": [aspect],
                    "sufficiency": "known_positive" if clauses else "unjudged",
                    "judgments": clauses,
                    "hard_negatives": negatives_for_query,
                    "label_method": "heuristic_source_linked",
                }
            )
        if topic in MULTILINGUAL:
            clauses = list(eligible[(i, "concept", split)].values())
            queries.append(
                {
                    "id": f"{topic}-hi",
                    "text": MULTILINGUAL[topic],
                    "split": split,
                    "category": "patient_language_hi",
                    "topic": topic,
                    "required_aspects": ["concept"],
                    "sufficiency": "known_positive" if clauses else "unjudged",
                    "judgments": clauses,
                    "hard_negatives": [],
                    "label_method": "heuristic_source_linked",
                }
            )
    for i, j in (
        (0, 1),
        (2, 6),
        (3, 4),
        (5, 6),
        (7, 8),
        (10, 35),
        (11, 14),
        (16, 28),
        (18, 11),
        (20, 5),
        (21, 22),
        (23, 24),
    ):
        left, right = TOPICS[i][0], TOPICS[j][0]
        split = _partition(f"comparison:{left}:{right}", seed)
        refs = [
            dict(row, aspect=topic)
            for n, topic in ((i, left), (j, right))
            for row in eligible[(n, "research", split)].values()
        ]
        enough = {row["aspect"] for row in refs} == {left, right} and len(
            {r["document_id"] for r in refs}
        ) > 1
        queries.append(
            {
                "id": f"compare-{left}-{right}",
                "text": f"Find separate research passages about {left.replace('-', ' ')} and {right.replace('-', ' ')}.",
                "split": split,
                "category": "multi_evidence",
                "topic": left,
                "required_aspects": [left, right],
                "sufficiency": "known_positive" if enough else "unjudged",
                "judgments": refs if enough else [],
                "hard_negatives": [],
                "label_method": "heuristic_source_linked",
            }
        )
    for index in range(12):
        # Deliberately fictional queries provide an abstention/irrelevance probe without medical claims.
        marker = f"EZCARE-SYNTHETIC-CONTROL-{index:02d}"
        queries.append(
            {
                "id": f"control-{index}",
                "text": f"Find an evidence passage for the fictional benchmark label {marker}.",
                "split": "held_out" if index % 3 == 0 else "development",
                "category": "insufficient_synthetic" if index < 6 else "held_fixture",
                "topic": "synthetic",
                "required_aspects": [],
                "sufficiency": "none_by_construction",
                "judgments": [],
                "hard_negatives": [],
                "label_method": "constructed_control",
            }
        )
    return queries


def verify_queries(queries, passages):
    lookup = {(p.document, p.section): p for p in passages}
    seen = set()
    documents = defaultdict(set)
    for query in queries:
        if query["id"] in seen or query["split"] not in {"development", "held_out"}:
            raise ValueError("Invalid query split or duplicate query identity.")
        seen.add(query["id"])
        if query["sufficiency"] == "known_positive" and not query["judgments"]:
            raise ValueError("A positive query must have a source anchor.")
        for row in [*query["judgments"], *query["hard_negatives"]]:
            p = lookup.get((row["document_id"], row["section"]))
            if (
                not p
                or p.version != row["source_version"]
                or not 0 <= row["start"] < row["end"] <= len(p.text)
            ):
                raise ValueError("A relevance anchor falls outside eligible evidence.")
            documents[query["split"]].add(p.document)
    if documents["development"] & documents["held_out"]:
        raise ValueError("Judged document IDs overlap the development and held-out splits.")
    return {key: len(value) for key, value in documents.items()}


class BM25:
    def __init__(self, chunks):
        self.postings = defaultdict(list)
        self.lengths = []
        for i, chunk in enumerate(chunks):
            words = Counter(WORD.findall(chunk.text.casefold()))
            self.lengths.append(sum(words.values()))
            for word, count in words.items():
                self.postings[word].append((i, count))
        self.average = sum(self.lengths) / max(1, len(self.lengths))

    def search(self, text, k=20):
        scores = defaultdict(float)
        for word in sorted(set(WORD.findall(text.casefold()))):
            hits = self.postings.get(word, ())
            weight = math.log(1 + (len(self.lengths) - len(hits) + 0.5) / (len(hits) + 0.5))
            for i, f in hits:
                scores[i] += (
                    weight
                    * f
                    * 2.2
                    / (f + 1.2 * (0.25 + 0.75 * self.lengths[i] / max(1, self.average)))
                )
        return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:k]


def _matches(chunk, row, parent=False):
    return (
        chunk.document == row["document_id"]
        and chunk.section == row["section"]
        and (chunk.parent_start if parent else chunk.start) <= row["start"]
        and (chunk.parent_end if parent else chunk.end) >= row["end"]
    )


def metrics(query, ranked, *, cutoffs=(1, 3, 5, 10, 20)):
    labels = query["judgments"]
    if not labels or query["sufficiency"] != "known_positive":
        return {"results_returned": len(ranked), "unjudged_returned": int(bool(ranked))}
    result = {}
    relevant_docs = {r["document_id"] for r in labels}
    relevant_sections = {(r["document_id"], r["section"]) for r in labels}
    credited = {}
    hit_ranks = []
    tracked = set()
    for rank, chunk in enumerate(ranked, 1):
        matching = {i for i, row in enumerate(labels) if _matches(chunk, row)}
        fresh = matching - tracked
        if fresh:
            credited[rank] = max(labels[i]["grade"] for i in fresh)
            hit_ranks.append(rank)
            tracked.update(fresh)
    for k in cutoffs:
        top = ranked[:k]
        covered = {i for i, row in enumerate(labels) if any(_matches(c, row) for c in top)}
        result[f"passage_recall@{k}"] = len(covered) / len(labels)
        result[f"document_recall@{k}"] = len({c.document for c in top} & relevant_docs) / len(
            relevant_docs
        )
        result[f"section_recall@{k}"] = len(
            {(c.document, c.section) for c in top} & relevant_sections
        ) / len(relevant_sections)
        if k in {5, 10} or (100 in cutoffs and k >= 20):
            result[f"precision@{k}"] = sum(i <= k for i in credited) / k
            gain = sum(
                (2**grade - 1) / math.log2(rank + 1)
                for rank, grade in credited.items()
                if rank <= k
            )
            ideal = sum(
                (2**grade - 1) / math.log2(rank + 1)
                for rank, grade in enumerate(
                    sorted((row["grade"] for row in labels), reverse=True)[:k], 1
                )
            )
            result[f"ndcg@{k}"] = gain / ideal if ideal else 0
    top = ranked[:10]
    aspects = set(query["required_aspects"])
    child_aspects = {row["aspect"] for row in labels if any(_matches(c, row) for c in top)}
    parent_aspects = {row["aspect"] for row in labels if any(_matches(c, row, True) for c in top)}
    result["aspect_coverage@10"] = len(aspects & child_aspects) / max(1, len(aspects))
    result["parent_aspect_coverage@10"] = len(aspects & parent_aspects) / max(1, len(aspects))
    result["multi_document_hit@10"] = int(
        len({r["document_id"] for r in labels if any(_matches(c, r) for c in top)}) >= 2
    )
    result["hard_negative_hit@10"] = int(
        any(_matches(c, r) for c in top for r in query["hard_negatives"])
    )
    result["parent_extra_characters@10"] = sum(
        c.parent_end - c.parent_start - (c.end - c.start) for c in top
    )
    result["section_redundancy@10"] = (
        1 - len({(c.document, c.section) for c in top}) / max(1, len(top)) if top else 0
    )
    result["mrr"] = 1 / hit_ranks[0] if hit_ranks else 0
    result["hit_rate@20"] = int(bool(hit_ranks) and hit_ranks[0] <= 20)
    return result


def evaluate(chunks, queries, search, *, extended=False):
    rows = []
    for q in queries:
        tick = time.perf_counter()
        found = list(search(q["text"]))
        ms = (time.perf_counter() - tick) * 1_000
        ranked = [chunks[i] for i, _ in found]
        rows.append(
            {
                "id": q["id"],
                "category": q["category"],
                "sufficiency": q["sufficiency"],
                "latency_ms": ms,
                "metrics": metrics(q, ranked, cutoffs=(5, 10, 20, 50, 100))
                if extended
                else metrics(q, ranked),
                "score_top": found[0][1] if found else None,
                "retrieved": [c.locator() for c in ranked[: 50 if extended else 20]],
            }
        )
    keys = defaultdict(list)
    categories = defaultdict(lambda: defaultdict(list))
    for row in rows:
        for key, val in row["metrics"].items():
            keys[key].append(val)
            categories[row["category"]][key].append(val)

    def mean(values):
        return {key: round(sum(v) / len(v), 6) for key, v in values.items()}

    latencies = sorted(row["latency_ms"] for row in rows)
    return {
        "queries": len(rows),
        "judged_queries": sum(row["sufficiency"] == "known_positive" for row in rows),
        "query_coverage": dict(Counter(row["sufficiency"] for row in rows)),
        "latency_p50_ms": latencies[(len(latencies) - 1) // 2] if latencies else None,
        "latency_p95_ms": latencies[math.ceil(0.95 * len(latencies)) - 1] if latencies else None,
        "metrics": mean(keys),
        "category_metrics": {name: mean(values) for name, values in categories.items()},
        "rows": rows,
    }
