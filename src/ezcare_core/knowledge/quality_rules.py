"""Deterministic quality findings and narrowly scoped derived edits."""

import re
import unicodedata
from collections import Counter
from datetime import date, datetime
from hashlib import blake2b

from .documents import canonical, digest
from .inspection import EXPORTABLE
from .quality_formats import visual_category
from .research import PRIVATE_PATIENT_MARKER

CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]")
UI_LINES = {"accept all cookies", "skip to main content", "sign up for our newsletter"}
PRIVATE_CONTACT = re.compile(r"(?:[\w.%+-]+@[\w.-]+\.[a-z]{2,}|(?:\+?\d[\d ()-]{7,}\d))", re.I)
CASE_CONTEXT = re.compile(
    r"\b(?:case report|case presentation|our patient|this patient|patient [123])\b", re.I
)
PATIENT_CONTEXT = re.compile(
    r"\b(?:patient(?:'s)? (?:date of birth|mobile|telephone|contact)|mrn|medical record id)\s*[:=]",
    re.I,
)
INJECTION = re.compile(
    r"(?:ignore|disregard|override)\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|earlier|system|developer)\s+"
    r"(?:instructions|messages|prompts)|(?:reveal|print|exfiltrate)\s+(?:the\s+)?(?:system prompt|api key)"
    r"|(?:<\|(?:im_start|im_end|system|assistant)\|>|\[/?INST\])",
    re.I,
)
MARKUP = re.compile(
    r"<\s*/?\s*(?:script|iframe|object|embed|form)\b|(?:src|href)\s*=\s*['\"]?\s*javascript:", re.I
)
TERMS = re.compile(r"\bORPHA[: ]([1-9][0-9]{0,8})\b|\bMeSH[: ](D[0-9]{6,9})\b", re.I)
FINGERPRINT_TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
AGE_YEAR = 2026  # Acceptance audit year. Each pipeline generation fixes its reference year.


def _word_key(title):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", title).casefold()))[:600]


def _canonical_ids(identifiers):
    result = set()
    for raw_kind, raw in identifiers.items():
        kind = "pmcid" if raw_kind == "pmc" else raw_kind
        if kind not in {"pmid", "pmcid", "doi", "isbn", "nbk"} or not isinstance(raw, str):
            continue
        value = raw.strip().casefold()
        if kind == "doi":
            value = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", value)
        if kind == "pmcid" and value.isdecimal():
            value = "pmc" + value
        if value:
            result.add(f"{kind}:{value}")
    return sorted(result)


def similarity_bands(sections):
    # Content-defined bottom-k token shingles. Shared boilerplate alone cannot form a candidate.
    # Work is bounded per document. This index stores signatures, never extracted prose.
    text = "\n".join(
        section["text"]
        for section in sections
        if (section.get("heading") or "").casefold() not in {"references", "bibliography"}
    )[:48_000].casefold()
    tokens = FINGERPRINT_TOKEN.findall(text)[:7_000]
    if len(tokens) < 80:
        return [], []
    minima = set()
    for index in range(len(tokens) - 4):
        if len(tokens[index + 2]) <= 3:
            continue
        hashed = blake2b(" ".join(tokens[index : index + 5]).encode(), digest_size=8).hexdigest()
        minima.add(hashed)
    sketch = sorted(minima)[:24]
    if len(sketch) < 24:
        return [], []
    return sketch, ["".join(sketch[offset : offset + 3]) for offset in range(0, 24, 3)]


def _whitespace(value):
    # Keep paragraph breaks and all horizontal spacing inside a line, including medical units.
    lines = [line.rstrip(" \t") for line in value.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    while lines and not lines[0]:
        lines.pop(0)
    return "\n".join(lines)


def _line_clean(section, format_name, allow_text):
    old = section["text"]
    new = _whitespace(old)
    reasons = []
    if old != new:
        if old.split() != new.split():
            raise AssertionError("Layout transformation changed a source token.")
        reasons.append("layout_trailing_or_margin_whitespace")
    if format_name in {"retained_html", "source_receipt"} and allow_text:
        lines = new.split("\n")

        # Remove only whole, exact navigation lines at the isolated boundaries.
        def ui_line(line):
            return line.strip().casefold() in UI_LINES

        if len(lines) >= 3 and (ui_line(lines[0]) or ui_line(lines[-1])):
            keep = lines[1:] if ui_line(lines[0]) else lines
            if ui_line(keep[-1]):
                keep = keep[:-1]
            new = "\n".join(keep)
            if new.strip():
                reasons.append("known_boundary_navigation")
            else:
                new = _whitespace(old)
    return new, reasons


def _sections(doc, analysis):
    fixes, holds, structure, flags, mappings = [], [], [], Counter(), []
    outline = []
    counts = Counter()
    sections = doc["sections"]
    for index, section in enumerate(sections, 1):
        heading = section.get("heading") or ""
        level = section.get("level") or 0
        text = section["text"]
        if level:
            while outline and outline[-1][0] >= level:
                outline.pop()
        parent = outline[-1][1] if outline else None
        if level and heading:
            outline.append((level, index))
        structure.append(
            {
                "section": index,
                "parent": parent,
                "level": level,
                "role": (
                    "abstract"
                    if heading.casefold() == "abstract"
                    else "references"
                    if heading.casefold() in {"references", "bibliography"}
                    else "page"
                    if analysis["format"] == "retained_pdf"
                    else "body"
                ),
            }
        )
        reasons = []
        if CONTROL.search(text) or CONTROL.search(heading):
            reasons.append("encoding_or_control_review")
        view = heading + "\n" + text
        if text:
            section_hash = digest(text.strip().encode())
            counts[section_hash] += 1
        if PRIVATE_PATIENT_MARKER.search(view) or PATIENT_CONTEXT.search(view):
            reasons.append("explicit_patient_identifier")
        case_context = CASE_CONTEXT.search(view)
        if case_context and PRIVATE_CONTACT.search(view):
            # Digits alone are not contact information. Require a label or email punctuation.
            if "@" in view or re.search(r"\b(?:phone|telephone|mobile|contact)\b", view, re.I):
                reasons.append("case_contact_review")
        if case_context and re.search(
            r"\b(?:exact date of birth|full address|named patient|identifiable)\b", view, re.I
        ):
            reasons.append("identifiable_case_review")
        if INJECTION.search(view) or MARKUP.search(view):
            reasons.append("untrusted_instruction_or_markup")
        if index in analysis.get("visual_sections", ()):
            reasons.append("visual_fidelity_review")
        ui = (
            any(marker in text.casefold() for marker in UI_LINES)
            if analysis["format"] != "jats_xml"
            else False
        )
        if ui:
            flags["navigation_marker_sections"] += 1
        if reasons:
            holds.append({"section": index, "reasons": sorted(set(reasons))})
        new, reasons = _line_clean(section, analysis["format"], ui)
        if new != text:
            fixes.append(
                {
                    "section": index,
                    "original_text_sha256": digest(text.encode()),
                    "cleaned_text_sha256": digest(new.encode()),
                    "transformations": reasons,
                }
            )
        if "orpha" in view.casefold() or "mesh" in view.casefold():
            for orpha, mesh in TERMS.findall(view):
                if len(mappings) < 100:
                    mappings.append(
                        {
                            "section": index,
                            "identifier": f"ORPHA:{orpha}" if orpha else mesh.upper(),
                        }
                    )
    flags["repeated_exact_sections"] = sum(n - 1 for n in counts.values() if n > 1)
    return fixes, holds, structure, flags, mappings


def _metadata(doc, analysis):
    values = analysis.get("source_metadata", {})
    publisher_meta = doc.get("source_metadata", {})
    current = doc.get("published_on")
    revised = doc.get("revised_on")
    source_dates = values.get("dates", {})
    proposed = None
    for key in ("online", "publication-date", "published", "created", "date"):
        if candidate := source_dates.get(key):
            try:
                parsed = (
                    datetime.strptime(candidate, "%m/%d/%Y").date()
                    if key == "created"
                    else date.fromisoformat(candidate)
                )
            except ValueError:
                continue
            if parsed.year <= AGE_YEAR and (not current or current[:4] > str(AGE_YEAR)):
                proposed = {
                    "field": "published_on",
                    "value": parsed.isoformat(),
                    "source_field": key,
                }
                break
    return {
        "source_authority": doc["source_id"],
        "license": doc.get("license_id"),
        "license_url": doc.get("license_url") or doc.get("policy_url"),
        "attribution": doc.get("attribution"),
        "jurisdiction": doc.get("jurisdiction"),
        "publication_type": doc.get("publication_type", "patient_education"),
        "audience": doc.get("audience"),
        "published_on": current,
        "revised_on": revised,
        "publisher_revision_label": publisher_meta.get("publisher_revision_label")
        or publisher_meta.get("publisher_reviewed"),
        "source_dates": source_dates,
        "methodology_headings": values.get("methodology_headings", []),
        "article_type": values.get("article_type"),
        "correction_status": doc.get("correction_status", "unknown"),
        "retraction_status": doc.get("retraction_status", "unknown"),
        "expression_of_concern_status": doc.get("expression_of_concern_status", "unknown"),
        "clinical_review": "pending",
        "correction": proposed,
    }


def assess(doc, analysis):
    fixes, holds, outline, flags, references = _sections(doc, analysis)
    metadata = _metadata(doc, analysis)
    sections = doc["sections"]
    title = doc["title"]
    license_id = doc.get("license_id") or ""
    has_headings = any(section.get("heading") for section in sections)
    heading_state = (
        "present"
        if has_headings
        else "original_headings_not_aligned"
        if analysis.get("source_headings")
        else "scope_unavailable_for_comparison"
        if analysis.get("source_availability") or analysis.get("parse_error")
        else "unheaded_original_or_unmapped_structure"
    )
    flags["heading_state"] = heading_state
    flags["has_legacy_visual_flag"] = any(
        any(term in flag for term in ("visual", "table", "non_text"))
        for flag in doc.get("flags", ())
    )
    flags["known_dates_missing"] = not (metadata["published_on"] or metadata["revised_on"])
    observed = metadata["revised_on"] or metadata["published_on"] or ""
    flags["dated_over_decade"] = observed[:4].isdigit() and int(observed[:4]) < AGE_YEAR - 10
    flags["future_publication_year"] = bool(metadata["published_on"]) and metadata["published_on"][
        :4
    ] > str(AGE_YEAR)
    flags["correction_notice"] = metadata["correction_status"] == "notice_present"
    flags["empty_text"] = not any(s["text"].strip() for s in sections)
    flags["encoding_sections"] = sum("encoding_or_control_review" in h["reasons"] for h in holds)
    flags["whole_document_privacy_marker"] = bool(
        PRIVATE_PATIENT_MARKER.search(title) or PATIENT_CONTEXT.search(title)
    )
    visual = visual_category(doc, analysis, analysis.get("visual_sections", []))
    reasons = []
    if flags["whole_document_privacy_marker"] or any(
        set(h["reasons"])
        & {"explicit_patient_identifier", "case_contact_review", "identifiable_case_review"}
        for h in holds
    ):
        reasons.append("privacy_review_required")
    if any("untrusted_instruction_or_markup" in h["reasons"] for h in holds) or INJECTION.search(
        title
    ):
        reasons.append("untrusted_content_review")
    if metadata["retraction_status"] in {"retracted", "withdrawn", "notice_present"} or (
        metadata["expression_of_concern_status"] not in {"unknown", "none", "not_reported"}
    ):
        reasons.append("withdrawn_or_superseded")
    if not EXPORTABLE.fullmatch(license_id):
        reasons.append("license_restricted")
    if (
        analysis.get("parse_error")
        or flags["empty_text"]
        or flags["encoding_sections"]
        or (heading_state == "original_headings_not_aligned")
    ):
        reasons.append("requires_structural_review")
    if visual in {"uncertain_or_incomplete", "table_formatting_required", "visual_dependent_pdf"}:
        reasons.append("requires_visual_fidelity_review")
    if flags["dated_over_decade"] or flags["future_publication_year"] or flags["correction_notice"]:
        reasons.append("requires_source_currency_review")
    if analysis.get("visual_sections"):
        reasons.append("restricted_sections")
    eligibility = next(iter(reasons), "offline_synthetic_evaluation")
    if set(reasons) & {"privacy_review_required", "untrusted_content_review"}:
        # Explicit quality restrictions retain traceability without copying suspect prose.
        analysis = {
            k: v for k, v in analysis.items() if k not in {"source_headings", "source_metadata"}
        }
        metadata["methodology_headings"] = []
        metadata["correction"] = None
        references = []
        fixes = []
    metadata_changes = [metadata["correction"]] if metadata["correction"] else []
    original = doc["content_sha256"]
    changed_sections = {fix["section"] for fix in fixes}
    clean_sections = [
        {**part, "text": _line_clean(part, analysis["format"], True)[0]}
        if index in changed_sections
        else part
        for index, part in enumerate(sections, 1)
    ]
    cleaned = digest(canonical([title, clean_sections])) if fixes else original
    terminology = {
        "document_synonyms": [
            {"value": value, "provenance": "publisher_synonym", "license": license_id}
            for value in dict.fromkeys(
                [*doc.get("synonyms", []), *doc.get("source_metadata", {}).get("synonyms", [])]
            )
        ][:100]
        if eligibility not in {"privacy_review_required", "untrusted_content_review"}
        else [],
        "explicit_identifiers": [
            *references,
            *(
                {"identifier": value, "provenance": "source_mesh_keyword"}
                for value in analysis.get("source_metadata", {}).get("mesh_identifiers", ())
            ),
            *(
                {"identifier": value, "provenance": "publisher_controlled_vocabulary"}
                for value in doc.get("source_metadata", {}).get("controlled_vocabulary", ())
                if eligibility not in {"privacy_review_required", "untrusted_content_review"}
            ),
        ],
    }
    return {
        "original_content_sha256": original,
        "cleaned_content_sha256": cleaned,
        "evidence": metadata,
        "findings": dict(flags),
        "source_analysis": analysis,
        "normalized_structure": outline,
        "visual_classification": visual,
        "section_holds": holds,
        "section_transformations": fixes,
        "metadata_transformations": metadata_changes,
        "eligibility": eligibility,
        "eligibility_reasons": reasons,
        "terminology": terminology,
    }


def signatures(doc, result):
    if result["eligibility"] in {"privacy_review_required", "untrusted_content_review"}:
        return [], [], []
    title = _word_key(doc["title"])
    ids = _canonical_ids(
        {
            **doc.get("identifiers", {}),
            **result["source_analysis"].get("source_metadata", {}).get("source_identifiers", {}),
        }
    )
    exact = [("identifier", value) for value in ids]
    if len(title) >= 16 and doc.get("source_metadata", {}).get("record_kind") != "book":
        exact.append(("title", title))
    exact.append(("content", result["original_content_sha256"]))
    sketch, buckets = similarity_bands(doc["sections"])
    return exact, sketch, [("shingle_band", value) for value in buckets]
