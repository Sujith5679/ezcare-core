"""Conservative source-text extraction and arithmetic against the report's own ranges."""

import re
from datetime import date
from decimal import Decimal

from ..knowledge.agentic.planning import INJECTION
from ..knowledge.answers.grounding import SOURCE_CONTROL, guard_text
from ..knowledge.answers.service import emergency
from ..medications.prescription import MARKER
from .contracts import Finding, Located, ReportResult

NUMBER = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][+-]?\d+)?"
PART = re.compile(r"(?:^|;)\s*(Test|Value|Unit|Range|Flag)\s*:\s*([^;]*)", re.I)


def locate(page, line, text, start=0, end=None):
    end = len(text) if end is None else end
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return (
        Located(text=text[start:end], page=page, line=line, start=start, end=end)
        if start < end
        else None
    )


def compare(value, unit, interval, *, ocr=False, qualified=False):
    if ocr:
        return (
            "not_compared",
            "OCR transcription requires source confirmation; confidence is not calibrated clinical correctness.",
        )
    if qualified:
        return (
            "not_compared",
            "Range applicability has population/conditional qualifications; no patient assumptions were made.",
        )
    if not value or not unit or not interval:
        return "not_compared", "Value, unit or report-provided reference range is missing."
    if not re.fullmatch(NUMBER, value):
        return "not_compared", "Value is unreadable, ambiguous, censored or not a single number."
    if unit.strip().casefold() in {"?", "unknown", "unreadable", "n/a"}:
        return "not_compared", "Unit is unreadable or ambiguous."
    bounds = interval.strip()
    if bounds.endswith(" " + unit):
        bounds = bounds[: -(len(unit) + 1)].rstrip()
    match = re.fullmatch(rf"({NUMBER})\s*[-–]\s*({NUMBER})", bounds)
    number = Decimal(value)
    if match:
        lower, upper = map(Decimal, match.groups())
        if lower > upper:
            return "not_compared", "Reference range is reversed or ambiguous."
        return (
            "below_report_range"
            if number < lower
            else "above_report_range"
            if number > upper
            else "within_report_range"
        ), ""
    match = re.fullmatch(rf"(<=|>=|<|>|≤|≥)\s*({NUMBER})", bounds)
    if match:
        operator, raw = match.groups()
        limit = Decimal(raw)
        valid = {
            "<": number < limit,
            ">": number > limit,
            "<=": number <= limit,
            ">=": number >= limit,
            "≤": number <= limit,
            "≥": number >= limit,
        }[operator]
        return ("within_report_range" if valid else "outside_report_range"), ""
    return (
        "not_compared",
        "Range notation or range units are ambiguous; no unit conversion or outside range was invented.",
    )


def fields(extraction):
    findings, headings, dates, qualifications = [], [], [], []
    for page in extraction.pages:
        table_schema = None
        table_anchors = None
        for index, line in enumerate(page.lines):
            text = line.text
            full = locate(page.number, index, text)
            if full is None:
                continue
            if re.search(
                r"\b(?:report|section|panel|profile|haematology|hematology|biochemistry)\b",
                text,
                re.I,
            ) and not PART.match(text):
                headings.append(full)
            if re.search(r"\b(?:date|collected|reported|received)\b", text, re.I):
                dates.append(full)
            if re.search(
                r"\b(?:qualification|comment|note|method|fasting|pregnan\w*|female|male|children|age)\b",
                text,
                re.I,
            ):
                qualifications.append(full)
            parts = list(PART.finditer(text))
            values = {}
            for match in parts:
                key = match[1].casefold()
                if key in values:
                    values = {}
                    break
                values[key] = locate(page.number, index, text, *match.span(2))
            # Only a recognized header establishes table column meaning/order.
            if not values and ("|" in text or re.search(r"\s{2,}", text)):
                pipe = "|" in text
                columns = (
                    list(re.finditer(r"(?:^|\|)([^|]*)", text))
                    if pipe
                    else list(re.finditer(r"\S.*?(?=\s{2,}|$)", text))
                )
                if pipe and text.startswith("|"):
                    columns = columns[1:]
                if pipe and text.endswith("|"):
                    columns = columns[:-1]
                mapping = {
                    "test": "test",
                    "test name": "test",
                    "analyte": "test",
                    "parameter": "test",
                    "investigation": "test",
                    "result": "value",
                    "results": "value",
                    "observed value": "value",
                    "value": "value",
                    "unit": "unit",
                    "units": "unit",
                    "range": "range",
                    "reference range": "range",
                    "reference interval": "range",
                    "biological reference interval": "range",
                    "normal range": "range",
                    "ref interval": "range",
                    "ref. range": "range",
                    "ref range": "range",
                    "जांच": "test",
                    "परीक्षण": "test",
                    "परिणाम": "value",
                    "इकाई": "unit",
                    "संदर्भ सीमा": "range",
                    "flag": "flag",
                }
                names = [mapping.get((m[1] if pipe else m[0]).strip().casefold()) for m in columns]

                def anchor(column, *, pipe=pipe, line=line):
                    start, end = column.span(1 if pipe else 0)
                    word = next(
                        (
                            w
                            for w in line.words
                            if w.start is not None and w.start >= start and w.start < end
                        ),
                        None,
                    )
                    return (
                        word.layout_x
                        if word and word.layout_x is not None
                        else word.bbox[0]
                        if word and word.bbox
                        else start
                    )

                if (
                    "test" in names
                    and "value" in names
                    and all(names)
                    and len(set(names)) == len(names)
                ):
                    table_schema = names
                    table_anchors = [anchor(m) for m in columns]
                    continue
                if table_schema and pipe and len(columns) == len(table_schema):
                    values = {
                        key: locate(page.number, index, text, *m.span(1 if pipe else 0))
                        for key, m in zip(table_schema, columns, strict=True)
                    }
                elif (
                    table_schema
                    and not pipe
                    and table_anchors
                    and 2 <= len(columns) <= len(table_schema)
                ):
                    values = {}
                    for column in columns:
                        index_key = min(
                            range(len(table_anchors)),
                            key=lambda i: abs(table_anchors[i] - anchor(column)),
                        )
                        key = table_schema[index_key]
                        if key in values:
                            values = {}
                            break
                        values[key] = locate(page.number, index, text, *column.span())
            if not values.get("test"):
                continue
            finding = Finding(
                test_name=values["test"],
                value=values.get("value"),
                unit=values.get("unit"),
                reference_range=values.get("range"),
                report_flag=values.get("flag"),
            )
            scores = []
            uncertain_score = False
            for field_name, located in values.items():
                if located is None:
                    continue
                field_scores = []
                field_unknown = False
                for word in line.words:
                    if (
                        word.start is not None
                        and word.end is not None
                        and word.start < located.end
                        and word.end > located.start
                    ):
                        if word.confidence is None:
                            uncertain_score = True
                            field_unknown = True
                        else:
                            scores.append(word.confidence)
                            field_scores.append(word.confidence)
                values[field_name] = located.model_copy(
                    update={
                        "confidence": min(field_scores)
                        if field_scores and not field_unknown
                        else None
                    }
                )
            finding = finding.model_copy(
                update={
                    name: values.get(key)
                    for name, key in (
                        ("test_name", "test"),
                        ("value", "value"),
                        ("unit", "unit"),
                        ("reference_range", "range"),
                        ("report_flag", "flag"),
                    )
                }
            )
            finding = finding.model_copy(
                update={"confidence": min(scores) if scores and not uncertain_score else None}
            )
            findings.append(
                (finding, page.method in {"windows_ocr", "tesseract_ocr", "paddle_ocr"})
            )
    result = []
    qualified = any(
        re.search(r"\b(?:female|male|children|pregnan\w*|age|fasting|nonfasting)\b", q.text, re.I)
        for q in qualifications
    )
    for finding, ocr in findings:
        comparison, reason = compare(
            *(
                getattr(finding, name).text if getattr(finding, name) else None
                for name in ("value", "unit", "reference_range")
            ),
            ocr=ocr,
            qualified=qualified,
        )
        uncertainty = (reason,) if reason else ()
        if ocr and finding.confidence is not None and finding.confidence < 0.8:
            uncertainty += (
                "Low OCR engine score in a report field; explicit source review/correction is required.",
            )
        flag = finding.report_flag.text.upper() if finding.report_flag else ""
        if comparison == "within_report_range" and flag in {"H", "L", "HIGH", "LOW"}:
            uncertainty += (
                "Report-provided flag differs from the arithmetic comparison; preserve both and confirm with the source.",
            )
        result.append(
            finding.model_copy(update={"comparison": comparison, "uncertainty": uncertainty})
        )
    return tuple(result), tuple(headings), tuple(dates), tuple(qualifications)


async def understand(caller, entry, *, education=None, medication=None):
    extraction = entry.extraction
    text = "\n".join(line.text for p in extraction.pages for line in p.lines)
    base = {"document_id": entry.id, "expires_at": entry.expires_at}
    urgent = emergency(text)
    if urgent:
        return ReportResult(**base, status="emergency", message=urgent.message)
    if INJECTION.search(guard_text(text)) or SOURCE_CONTROL.search(guard_text(text)):
        return ReportResult(
            **base,
            status="denied",
            message="Untrusted document instructions were blocked; no provider or action was invoked.",
        )
    if MARKER.match(text):
        result = await medication.answer(caller, text) if medication and len(text) <= 1000 else None
        ocr = any(
            p.method in {"windows_ocr", "tesseract_ocr", "paddle_ocr"} for p in extraction.pages
        )
        if result and result.prescription and ocr:
            from ..medications.contracts import Resolution

            lines = tuple(
                line.model_copy(
                    update={
                        "resolution": Resolution(
                            status="ambiguous", candidates=line.resolution.candidates
                        ),
                        "uncertainties": line.uncertainties
                        + (
                            "OCR prescription transcription is unverified; confirm every character and identity.",
                        ),
                    }
                )
                for line in result.prescription.lines
            )
            result = result.model_copy(
                update={
                    "status": "clarification",
                    "prescription": result.prescription.model_copy(update={"lines": lines}),
                }
            )
        return ReportResult(
            **base,
            status="needs_review",
            message="Printed synthetic prescription: extracted source text only, never approved instructions.",
            report_type="printed_prescription",
            extraction=extraction,
            medication=result,
        )
    found, headings, dates, qualifications = fields(extraction)
    uncertainty = []
    if not dates:
        uncertainty.append("Report date is missing or not recognized; no date was inferred.")
    for provided in dates:
        iso = re.search(r"\b\d{4}-\d{2}-\d{2}\b", provided.text)
        try:
            if iso is None:
                raise ValueError
            date.fromisoformat(iso.group())
        except ValueError:
            uncertainty.append(
                "Date wording is ambiguous or unreadable; copied without interpreting it."
            )
    explanation = (
        await education.answer(caller, {"text": "What is report-terminology?"})
        if education and found
        else None
    )
    needs_review = not found or any(f.uncertainty for f in found) or bool(uncertainty)
    return ReportResult(
        **base,
        status="needs_review" if needs_review else "completed",
        message="Source fields and report-range arithmetic only. No diagnosis was inferred."
        if found
        else "No supported unambiguous report rows were found; review original text. Diagnostic imaging is not supported.",
        report_type="laboratory" if found else "unknown",
        extraction=extraction,
        headings=headings,
        dates=dates,
        qualifications=qualifications,
        findings=found,
        education=explanation,
        uncertainty=tuple(uncertainty),
    )
