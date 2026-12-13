"""Offline topic-driven recovery over current A4 evidence, never an index activation."""

import json
import re
import sys
import time
from collections import Counter, defaultdict
from html import unescape

from .. import quality
from ..benchmark_corpus import _passages, allowed_sections, audited_snapshot
from ..documents import Section, canonical, content_hash, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path

VERSION = "e1.2-recovery.1"
ASPECTS = {
    "definition": r"\b(?:defined as|characteri[sz]ed by|refers to|is (?:a|an|the|defined)|are (?:a|the))\b",
    "causes": r"\b(?:caus(?:e|es|ed)|etiolog\w*|aetiolog\w*|risk factors?|transmi\w*)\b",
    "symptoms": r"\b(?:symptoms?|signs|manifestations?|presents? with)\b",
    "diagnostic_information": r"\b(?:diagnos\w*|diagnostic criteria|screening|laboratory tests?)\b",
    "general_management": r"\b(?:manag\w*|treat\w*|therap\w*|supportive care)\b",
    "prevention": r"\b(?:prevent\w*|vaccin\w*|hygiene|risk reduction)\b",
    "warning_signs": r"\b(?:warning signs?|red flags?|urgent|emergency|life.threatening|immediate medical)\b",
    "precautions": r"\b(?:precautions?|contraindicat\w*|do not|should not|must not|avoid\w*|caution|not recommended)\b",
    "population": r"\b(?:pregnan\w*|children|childhood|adults?|elderly|infants?|neonat\w*|women|paediatric|pediatric)\b",
}
QUALIFICATION = re.compile(
    r"\b(?:not|no|without|except|only|uncertain|insufficient|limited|contraindicat\w*|caution|however|pregnan\w*|children|adults?|may|might)\b",
    re.I,
)
INDIA = re.compile(r"\bIndia(?:n)?\b", re.I)
POPULATION = re.compile(
    r"\bIndian (?:patients?|participants?|population|adults?|children)|\b(?:patients?|participants?|population)\b.{0,100}\b(?:from|in) India\b",
    re.I,
)
LOCATION = re.compile(
    r"\b(?:conducted|carried out|undertaken|recruited|enrolled)\b.{0,160}\b(?:in|from) India\b",
    re.I,
)
GUIDELINE = re.compile(
    r"\bIndian\b.{0,100}\b(?:guidelines?|consensus|recommendations?)\b|\b(?:guidelines?|consensus)\b.{0,100}\b(?:in|for) India\b",
    re.I,
)
TYPE_ORDER = {
    "guidelines": 0,
    "nursing_textbook": 1,
    "textbook": 1,
    "review_articles": 2,
    "systematic_reviews": 3,
    "meta_analyses": 4,
    "patient_education": 0,
}


def configuration():
    focus = json.loads(
        (PROJECT_ROOT / "data/registry/recovery-focus.json").read_text(encoding="utf-8")
    )
    topics = json.loads(
        (PROJECT_ROOT / "data/registry/medical-topics.json").read_text(encoding="utf-8")
    )["topics"]
    return focus, topics


def term_pattern(terms):
    return re.compile(
        r"(?<!\w)(?:"
        + "|".join(re.escape(t) for t in sorted(terms, key=len, reverse=True))
        + r")(?!\w)",
        re.I,
    )


def composition(kind):
    if kind == "patient_education":
        return "patient_education"
    return (
        "professional_reference"
        if kind in {"guidelines", "nursing_textbook", "textbook"}
        else "biomedical_research"
    )


def units(text):
    return [(m.start(), m.end()) for m in re.finditer(r"[^\n]+(?:\n|$)", text) if m.group().strip()]


def windows(text, pattern, limit=12000):
    """Whole source paragraphs plus neighbours. Never truncate a medical sentence."""
    blocks = units(text)
    seen = set()
    for i, (start, end) in enumerate(blocks):
        if not pattern.search(text[start:end]):
            continue
        lo, hi = blocks[max(0, i - 1)][0], blocks[min(len(blocks) - 1, i + 1)][1]
        if hi - lo <= limit and (lo, hi) not in seen:
            seen.add((lo, hi))
            yield lo, hi


def india_signals(parts, jurisdiction, kind, affiliation=False):
    signals = {
        "author_affiliation": affiliation,
        "study_population": False,
        "study_location": False,
        "guideline_jurisdiction_candidate": False,
        "metadata_jurisdiction_in": jurisdiction == "IN",
        "verified_applicability_to_indian_patients": False,
    }
    refs = []
    for p in parts:
        for key, pattern in (
            ("study_population", POPULATION),
            ("study_location", LOCATION),
            ("guideline_jurisdiction_candidate", GUIDELINE),
        ):
            match = pattern.search(p.text)
            if match and (key != "guideline_jurisdiction_candidate" or kind == "guidelines"):
                signals[key] = True
                refs.append(
                    {
                        "signal": key,
                        "section": p.section,
                        "start": match.start(),
                        "end": match.end(),
                        "sha256": digest(match.group().encode()),
                        "independently_reviewed": False,
                    }
                )
    return signals, refs


def affiliation(raw):
    """Only publisher front-matter affiliation tags, never geographic clinical inference."""
    front = re.search(rb"<front\b[^>]*>.*?</front>", raw, re.S)
    if not front:
        return False
    return any(
        re.search(r"\bIndia\b", unescape(re.sub(r"<[^>]*>", " ", m.group().decode("utf-8"))), re.I)
        for m in re.finditer(rb"<aff\b[^>]*>.*?</aff>", front.group(), re.S)
    )


def candidate(part, result, ref, quality_hash, lo, hi, aspects, focus, signals, context):
    text = part.text[lo:hi]
    qualifiers, section_hash = context
    identity = digest(
        canonical([part.document, part.version, part.section, lo, hi, digest(text.encode())])
    )
    kind = part.evidence_type
    ancestors = []
    parent = result["normalized_structure"][part.section - 1]["parent"]
    while parent:
        ancestors.append(parent)
        parent = result["normalized_structure"][parent - 1]["parent"]
    return {
        "id": identity,
        "document": part.document,
        "version": part.version,
        "section": part.section,
        "start": lo,
        "end": hi,
        "offset_basis": "a4_cleaned_section_unicode_characters",
        "text": text,
        "sha256": digest(text.encode()),
        "section_sha256": section_hash,
        "source": ref,
        "quality_sha256": quality_hash,
        "quality_pipeline": quality.VERSION,
        "original_content_sha256": result["original_content_sha256"],
        "cleaned_content_sha256": result["cleaned_content_sha256"],
        "license": result["evidence"]["license"],
        "license_url": result["evidence"]["license_url"],
        "source_url": result["source_url"],
        "publisher": result["source_publisher"],
        "attribution": result["evidence"].get("attribution"),
        "jurisdiction": result["evidence"]["jurisdiction"],
        "publication_type": kind,
        "composition": composition(kind),
        "role": part.role,
        "clinical_review": "pending",
        "focus": focus,
        "aspects": aspects,
        "independently_reviewed_aspects": [],
        "qualifications": qualifiers,
        "required_source_context": {
            "section": part.section,
            "start": 0,
            "end": len(part.text),
            "ancestor_sections": ancestors,
            "qualification_context_outside_excerpt": any(
                q["start"] < lo or q["end"] > hi for q in qualifiers
            ),
            "policy": "revalidate_and_open_eligible_section_with_ancestor_context_before_future_use",
        },
        "india_signals": signals,
        "rank": [
            TYPE_ORDER.get(kind, 8),
            0
            if any(
                v for k, v in signals.items() if k != "verified_applicability_to_indian_patients"
            )
            else 1,
            0 if part.role in {"body", "introduction"} else 1,
            len(text),
            identity,
        ],
    }


def choose(pools, limits):
    selected = {}
    for focus, aspects in sorted(pools.items()):
        docs = defaultdict(set)
        best = {}
        for aspect, rows in aspects.items():
            for row in rows:
                docs[row["document"]].add(aspect)
                best[row["document"]] = min(best.get(row["document"], row["rank"]), row["rank"])
        chosen, covered = set(), set()
        while docs and len(chosen) < limits["documents_per_focus"]:
            key = min(docs, key=lambda d: (-len(docs[d] - covered), best[d], d))
            chosen.add(key)
            covered.update(docs.pop(key))
        for aspect, rows in sorted(aspects.items()):
            seen = set()
            for row in sorted(rows, key=lambda r: r["rank"]):
                if row["document"] not in chosen or row["document"] in seen:
                    continue
                seen.add(row["document"])
                value = selected.setdefault(
                    row["id"],
                    {k: v for k, v in row.items() if k not in {"focus", "aspects", "rank"}}
                    | {"mappings": []},
                )
                value["mappings"].append(
                    {
                        "focus": focus,
                        "aspect": aspect,
                        "status": "automated_candidate",
                        "independently_reviewed": False,
                    }
                )
                if len(seen) >= limits["candidates_per_aspect"]:
                    break
    return deduplicate(list(selected.values()))


def deduplicate(rows):
    unique = {}
    for row in sorted(rows, key=lambda r: r["id"]):
        key = (
            row["sha256"],
            row["section_sha256"],
            row["license"],
            row.get("jurisdiction"),
            digest(canonical(row.get("required_source_context"))),
        )
        if key in unique:
            prior = unique[key]
            prior["alternate_provenance"].append(
                {
                    k: row[k]
                    for k in (
                        "document",
                        "version",
                        "section",
                        "start",
                        "end",
                        "source",
                        "quality_sha256",
                    )
                }
            )
            for mapping in row["mappings"]:
                if mapping not in prior["mappings"]:
                    prior["mappings"].append(mapping)
        else:
            row.setdefault("alternate_provenance", [])
            unique[key] = row
    return sorted(unique.values(), key=lambda r: r["id"])


def verify(root):
    """Revalidate authority and every selected source span, including privacy and qualifiers."""
    home = safe_path(root, "corpus", "recovery-e1.2")
    receipt = json.loads(safe_path(home, "results.json").read_text(encoding="utf-8"))
    for name, pin in receipt["artifacts"].items():
        data = safe_path(home, name).read_bytes()
        if len(data) != pin["bytes"] or digest(data) != pin["sha256"]:
            raise KnowledgeError("A recovery artifact failed its exact output pin.")
    evidence = [
        json.loads(line) for line in safe_path(home, "evidence.jsonl").read_bytes().splitlines()
    ]
    loaded = {}
    with audited_snapshot(root) as (authority, db, current):
        if authority != receipt["a4_authority"]:
            raise KnowledgeError("Recovery authority is stale; no evidence may be opened.")
        expanded = []
        for row in evidence:
            expanded.append(row)
            expanded.extend(row | alternate for alternate in row.get("alternate_provenance", []))
        for row in expanded:
            key = row["document"]
            result = quality.document_quality(db, key)
            allowed = allowed_sections(result)
            if (
                not allowed
                or current.get(key) != row["source"]
                or result["reference"] != row["source"]
                or digest(canonical(result)) != row["quality_sha256"]
                or row["clinical_review"] != "pending"
                or row["independently_reviewed_aspects"]
                or row["section"] not in allowed
            ):
                raise KnowledgeError("Recovery source eligibility changed; source access denied.")
            if key not in loaded:
                parts = list(_passages(root, current[key], result, allowed))
                loaded[key] = {p.section: p.text for p in parts}
                quality._file(root, current[key]["raw_path"], current[key]["raw_hash"])
            text = loaded[key].get(row["section"])
            if (
                text is None
                or not 0 <= row["start"] < row["end"] <= len(text)
                or text[row["start"] : row["end"]] != row["text"]
                or digest(row["text"].encode()) != row["sha256"]
                or digest(text.encode()) != row["section_sha256"]
            ):
                raise KnowledgeError(
                    "A recovery source span no longer reproduces its exact section."
                )
            for qualifier in row["qualifications"]:
                if (
                    digest(text[qualifier["start"] : qualifier["end"]].encode())
                    != qualifier["sha256"]
                ):
                    raise KnowledgeError("A source qualification no longer reproduces.")
    return {
        "state": "verified_pending_review",
        "documents": len({row["document"] for row in evidence}),
        "checked_source_versions": len(loaded),
        "evidence_spans": len(evidence),
        "clinical_approval": False,
        "publisher_requests": 0,
        "new_index_rows": 0,
    }


def complete(root):
    """Resume finalization from a pinned scan without repeating the full-corpus pass."""
    start = time.perf_counter()
    verify(root)
    home = safe_path(root, "corpus", "recovery-e1.2")
    receipt = json.loads(safe_path(home, "results.json").read_text(encoding="utf-8"))
    evidence = deduplicate(
        [json.loads(line) for line in safe_path(home, "evidence.jsonl").read_bytes().splitlines()]
    )
    topics = json.loads(safe_path(home, "topics.json").read_text(encoding="utf-8"))
    selected = json.loads(safe_path(home, "selected-corpus.json").read_text(encoding="utf-8"))
    india = json.loads(safe_path(home, "india.json").read_text(encoding="utf-8"))
    with audited_snapshot(root) as (authority, db, current):
        if authority != receipt["a4_authority"]:
            raise KnowledgeError("Recovery authority changed during finalization.")
        for row in evidence:
            result = quality.document_quality(db, row["document"])
            if current.get(row["document"]) != row["source"] or not allowed_sections(result):
                raise KnowledgeError("A selected source changed during finalization.")
            row["published_on"] = result["evidence"].get("published_on")
            row["revised_on"] = result["evidence"].get("revised_on")
            row["source_status_live_refreshed"] = False
        for item in india:
            if not item["signals"]["author_affiliation"]:
                continue
            result = quality.document_quality(db, item["document"])
            if current.get(item["document"]) != item["source"] or not allowed_sections(result):
                raise KnowledgeError("An India inventory source changed during finalization.")
            raw = quality._file(root, item["source"]["raw_path"], item["source"]["raw_hash"])
            front = re.search(rb"<front\b[^>]*>.*?</front>", raw, re.S)
            refs = []
            if front:
                for match in re.finditer(rb"<aff\b[^>]*>.*?</aff>", front.group(), re.S):
                    if re.search(
                        r"\bIndia\b",
                        unescape(re.sub(r"<[^>]*>", " ", match.group().decode("utf-8"))),
                        re.I,
                    ):
                        refs.append(
                            {
                                "start_byte": front.start() + match.start(),
                                "end_byte": front.start() + match.end(),
                                "sha256": digest(match.group()),
                                "scope": "publisher_front_affiliation_country_only",
                            }
                        )
            item["affiliation_source_ranges"] = refs
    selected_ids = {row["document"] for row in evidence}
    selected["documents"] = [
        row for row in selected["documents"] if row["document"] in selected_ids
    ]
    for topic in topics:
        rows = [row for row in evidence if any(m["focus"] == topic["id"] for m in row["mappings"])]
        topic["selected_documents"] = len({row["document"] for row in rows})
        topic["evidence_spans"] = len(rows)
        topic["aspects"] = {
            aspect: [
                row["id"]
                for row in rows
                if any(m["focus"] == topic["id"] and m["aspect"] == aspect for m in row["mappings"])
            ]
            for aspect in ASPECTS
        }
        topic["missing_candidate_aspects"] = [
            aspect for aspect, spans in topic["aspects"].items() if not spans
        ]
        topic["composition"] = dict(Counter(row["composition"] for row in rows))
    outputs = {
        "evidence.jsonl": b"".join(canonical(row) + b"\n" for row in evidence),
        "topics.json": canonical(topics),
        "selected-corpus.json": canonical(selected),
        "india.json": canonical(india),
    }
    receipt.update(
        selected_documents=len(selected_ids),
        selected_evidence_spans=len(evidence),
        exact_duplicate_candidates_merged=sum(len(row["alternate_provenance"]) for row in evidence),
        selected_type_counts=dict(
            Counter(row["publication_type"] for row in selected["documents"])
        ),
        selected_composition=dict(Counter(row["composition"] for row in selected["documents"])),
        warning_candidates=sum(
            any(m["aspect"] == "warning_signs" for m in row["mappings"]) for row in evidence
        ),
        precaution_candidates=sum(
            any(m["aspect"] == "precautions" for m in row["mappings"]) for row in evidence
        ),
        finalization_seconds=round(time.perf_counter() - start, 3),
        base_revision="f1016fd",
    )
    for name, data in outputs.items():
        receipt["artifacts"][name] = {"sha256": digest(data), "bytes": len(data)}
    receipt["generated_artifact_bytes"] = sum(pin["bytes"] for pin in receipt["artifacts"].values())
    if (
        receipt["generated_artifact_bytes"]
        > configuration()[0]["constraints"]["generated_storage_bytes"]
    ):
        raise KnowledgeError("Finalized recovery artifacts exceed their storage cap.")
    for name, data in outputs.items():
        _write(safe_path(home, name), data)
    _write(safe_path(home, "results.json"), canonical(receipt))
    verify(root)
    return receipt


def run(root, *, progress=True):
    started = time.perf_counter()
    focus, topics = configuration()
    limits = focus["constraints"]
    patterns = {f["id"]: term_pattern(f["terms"]) for f in focus["focuses"]}
    catalogue_labels = {t["name"].casefold(): t["id"] for t in topics}
    catalogue_pattern = term_pattern(list(catalogue_labels))
    focus_labels = {term.casefold(): f["id"] for f in focus["focuses"] for term in f["terms"]}
    focus_pattern = term_pattern(list(focus_labels))
    aspect_patterns = {name: re.compile(pattern, re.I) for name, pattern in ASPECTS.items()}
    counts, excluded, reasons, types, primary = (
        Counter(),
        Counter(),
        Counter(),
        Counter(),
        Counter(),
    )
    pools = defaultdict(lambda: defaultdict(list))
    catalogue = defaultdict(set)
    india = []
    audit, body_docs, raw_seen, selected_metadata = [], {}, {}, {}
    with audited_snapshot(root) as (authority, db, current):
        for row in quality._findings(db):
            primary[row["eligibility"]] += 1
            if row["eligibility"] not in {"offline_synthetic_evaluation", "restricted_sections"}:
                continue
            counts["metadata_pool"] += 1
            if progress and counts["metadata_pool"] % 250 == 0:
                print(
                    f"Recovery inspected {counts['metadata_pool']} metadata candidates.",
                    file=sys.stderr,
                    flush=True,
                )
            result = quality._payload(row)
            ref = current.get(row["document_id"])
            if ref != result["reference"] or row["pipeline"] != quality.VERSION:
                excluded["stale_authority"] += 1
                audit.append({"document": row["document_id"], "status": "stale_authority"})
                continue
            allowed = allowed_sections(result)
            if not allowed:
                excluded["secondary_gate"] += 1
                audit.append({"document": row["document_id"], "status": "secondary_gate"})
                continue
            counts["secondary_allowed"] += 1
            local_reject = Counter()
            parts = list(_passages(root, ref, result, allowed, local_reject))
            if not parts:
                excluded.update(local_reject or {"no_permitted_passages": 1})
                audit.append(
                    {
                        "document": row["document_id"],
                        "status": "body_gate",
                        "reasons": dict(local_reject),
                    }
                )
                continue
            doc = quality._get_record(root, ref, {})
            if (
                content_hash(
                    doc["title"], tuple(Section.model_validate(s) for s in doc["sections"])
                )
                != doc["content_sha256"]
            ):
                raise KnowledgeError("Recovery normalized content failed its canonical hash.")
            counts["body_eligible_documents"] += 1
            counts["permitted_sections"] += len(parts)
            counts["permitted_characters"] += sum(len(p.text) for p in parts)
            counts["held_sections_excluded"] += len(result["normalized_structure"]) - len(allowed)
            kind = result["evidence"]["publication_type"]
            types[kind] += 1
            if ref["raw_hash"] not in raw_seen:
                raw = quality._file(root, ref["raw_path"], ref["raw_hash"])
                raw_seen[ref["raw_hash"]] = affiliation(raw)
                counts["verified_raw_bytes"] += len(raw)
            signals, india_refs = india_signals(
                parts, result["evidence"]["jurisdiction"], kind, raw_seen[ref["raw_hash"]]
            )
            mentioned = any(INDIA.search(p.text) for p in parts)
            if mentioned or any(signals.values()):
                india.append(
                    {
                        "document": row["document_id"],
                        "source": ref,
                        "quality_sha256": row["payload_hash"],
                        "publication_type": kind,
                        "signals": signals,
                        "evidence_refs": india_refs,
                        "india_mention_only_is_not_applicability": True,
                        "clinical_review": "pending",
                    }
                )
            audit.append(
                {
                    "document": row["document_id"],
                    "version": ref["source_version"],
                    "quality_sha256": row["payload_hash"],
                    "status": "body_eligible",
                    "sections": len(parts),
                    "type": kind,
                }
            )
            selected_metadata[row["document_id"]] = {
                "source": ref,
                "quality_sha256": row["payload_hash"],
                "catalogue_title": doc["title"],
                "publication_type": kind,
                "composition": composition(kind),
                "jurisdiction": doc["jurisdiction"],
                "license": doc["license_id"],
                "clinical_review": "pending",
            }
            for p in parts:
                for match in catalogue_pattern.finditer(p.text):
                    catalogue[catalogue_labels[match.group().casefold()]].add(p.document)
                matching = {
                    focus_labels[m.group().casefold()] for m in focus_pattern.finditer(p.text)
                }
                context = None
                for name in sorted(matching):
                    pattern = patterns[name]
                    body_docs.setdefault(name, set()).add(p.document)
                    for lo, hi in windows(p.text, pattern, limits["span_characters"]):
                        text = p.text[lo:hi]
                        matched = [a for a, check in aspect_patterns.items() if check.search(text)]
                        if not matched:
                            reasons["topic_window_without_aspect_cue"] += 1
                            continue
                        if context is None:
                            context = (
                                [
                                    {"start": a, "end": b, "sha256": digest(p.text[a:b].encode())}
                                    for a, b in units(p.text)
                                    if QUALIFICATION.search(p.text[a:b])
                                ],
                                digest(p.text.encode()),
                            )
                        value = candidate(
                            p,
                            result,
                            ref,
                            row["payload_hash"],
                            lo,
                            hi,
                            matched,
                            name,
                            signals,
                            context,
                        )
                        for aspect in matched:
                            pool = pools[name][aspect]
                            # Retain bounded best candidates per aspect, preferring distinct documents.
                            previous = next((r for r in pool if r["document"] == p.document), None)
                            if previous is not None:
                                if previous["rank"] <= value["rank"]:
                                    continue
                                pool.remove(previous)
                            pool.append(value)
                            pool.sort(key=lambda r: r["rank"])
                            del pool[limits["pool_per_aspect"] :]
            if progress and counts["metadata_pool"] % 1000 == 0:
                print(
                    f"Recovery checked {counts['metadata_pool']} metadata candidates; {counts['body_eligible_documents']} permitted bodies.",
                    file=sys.stderr,
                    flush=True,
                )
        evidence = choose(pools, limits)
        selected_ids = sorted({r["document"] for r in evidence})
        topic_rows = []
        for f in focus["focuses"]:
            rows = [r for r in evidence if any(m["focus"] == f["id"] for m in r["mappings"])]
            aspects = {
                a: [
                    r["id"]
                    for r in rows
                    if any(m["focus"] == f["id"] and m["aspect"] == a for m in r["mappings"])
                ]
                for a in ASPECTS
            }
            topic_rows.append(
                f
                | {
                    "permitted_matching_documents": len(body_docs.get(f["id"], set())),
                    "selected_documents": len({r["document"] for r in rows}),
                    "evidence_spans": len(rows),
                    "aspects": aspects,
                    "independently_reviewed_aspects": [],
                    "missing_candidate_aspects": [a for a, refs in aspects.items() if not refs],
                    "composition": dict(Counter(r["composition"] for r in rows)),
                }
            )
        receipt = {
            "version": VERSION,
            "focus_manifest_sha256": digest(canonical(focus)),
            "a4_authority": authority,
            "counts": dict(counts),
            "primary_states": dict(primary),
            "secondary_and_body_exclusions": dict(excluded),
            "selection_exclusions": dict(reasons),
            "eligible_pool_composition": dict(types),
            "selected_documents": len(selected_ids),
            "selected_evidence_spans": len(evidence),
            "selected_type_counts": dict(
                Counter(selected_metadata[d]["publication_type"] for d in selected_ids)
            ),
            "selected_composition": dict(
                Counter(selected_metadata[d]["composition"] for d in selected_ids)
            ),
            "topics_with_candidates": sum(bool(t["evidence_spans"]) for t in topic_rows),
            "warning_candidates": sum(
                any(m["aspect"] == "warning_signs" for m in r["mappings"]) for r in evidence
            ),
            "precaution_candidates": sum(
                any(m["aspect"] == "precautions" for m in r["mappings"]) for r in evidence
            ),
            "india_inventory_documents": len(india),
            "india_signal_counts": {
                key: sum(r["signals"][key] for r in india)
                for key in (
                    "author_affiliation",
                    "study_population",
                    "study_location",
                    "guideline_jurisdiction_candidate",
                    "metadata_jurisdiction_in",
                    "verified_applicability_to_indian_patients",
                )
            },
            "clinical_review": "pending",
            "independently_reviewed_coverage": 0,
            "publisher_requests": 0,
            "embeddings": 0,
            "new_index_rows": 0,
            "processing_seconds": round(time.perf_counter() - started, 3),
        }
    home = safe_path(root, "corpus", "recovery-e1.2")
    home.mkdir(parents=True, exist_ok=True)
    outputs = {
        "audit.jsonl": b"".join(canonical(r) + b"\n" for r in audit),
        "evidence.jsonl": b"".join(canonical(r) + b"\n" for r in evidence),
        "topics.json": canonical(topic_rows),
        "india.json": canonical(india),
        "catalogue.json": canonical(
            [
                {
                    "topic": t["id"],
                    "permitted_matching_documents": len(catalogue[t["id"]]),
                    "status": "automated_term_candidate_not_reviewed",
                }
                for t in topics
            ]
        ),
        "selected-corpus.json": canonical(
            {
                "version": VERSION,
                "a4_authority": authority["artifact_checksum"],
                "documents": [selected_metadata[d] | {"document": d} for d in selected_ids],
                "status": "proposed_selective_indexing_only",
                "activation_authorized": False,
            }
        ),
    }
    receipt["artifacts"] = {
        name: {"sha256": digest(data), "bytes": len(data)} for name, data in outputs.items()
    }
    receipt["generated_artifact_bytes"] = sum(len(data) for data in outputs.values())
    if receipt["generated_artifact_bytes"] > limits["generated_storage_bytes"]:
        raise KnowledgeError("The bounded recovery output exceeds its storage cap.")
    for name, data in outputs.items():
        _write(safe_path(home, name), data)
    _write(safe_path(home, "results.json"), canonical(receipt))
    return receipt
