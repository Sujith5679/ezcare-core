"""Literal report fields and original extraction locations, separate from explanations."""

from typing import Literal
from uuid import UUID

from pydantic import Field, model_validator

from ..knowledge.answers.contracts import AnswerResult
from ..knowledge.structured.contracts import Contract
from ..medications.contracts import MedicationResult


class Word(Contract):
    text: str
    bbox: tuple[float, float, float, float] | None = None


class Line(Contract):
    text: str = Field(max_length=2000)
    words: tuple[Word, ...] = ()


class Page(Contract):
    number: int = Field(ge=1, le=3)
    method: Literal["embedded_pdf_text", "plain_text", "windows_ocr"]
    confidence: float | None = Field(default=None, ge=0, le=1)
    width: int | None = None
    height: int | None = None
    lines: tuple[Line, ...] = Field(max_length=500)


class Extraction(Contract):
    sha256: str
    pages: tuple[Page, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def bounds(self):
        if (
            len({p.number for p in self.pages}) != len(self.pages)
            or sum(len(line.text) for p in self.pages for line in p.lines) > 60000
        ):
            raise ValueError("Document extraction budget exceeded.")
        return self


class Located(Contract):
    text: str
    page: int
    line: int
    start: int
    end: int


class Finding(Contract):
    test_name: Located
    value: Located | None = None
    unit: Located | None = None
    reference_range: Located | None = None
    report_flag: Located | None = None
    comparison: Literal[
        "within_report_range",
        "below_report_range",
        "above_report_range",
        "outside_report_range",
        "not_compared",
    ] = "not_compared"
    uncertainty: tuple[str, ...] = ()


class ReportResult(Contract):
    contract: Literal["ezcare.report.0.2.4.1"] = "ezcare.report.0.2.4.1"
    document_id: UUID
    expires_at: int
    status: Literal["completed", "needs_review", "denied", "unavailable", "emergency"]
    message: str
    report_type: Literal["laboratory", "printed_prescription", "unknown"] = "unknown"
    extraction: Extraction | None = None
    headings: tuple[Located, ...] = ()
    dates: tuple[Located, ...] = ()
    qualifications: tuple[Located, ...] = ()
    findings: tuple[Finding, ...] = Field(default=(), max_length=100)
    education: AnswerResult | None = None
    medication: MedicationResult | None = None
    uncertainty: tuple[str, ...] = ()
    limitations: tuple[str, ...] = (
        "Private synthetic staff sandbox only. No patient or clinical use.",
        "Extracted fields and mathematical report-range comparisons are not diagnoses or treatment recommendations.",
        "OCR text is unverified; unknown confidence is not evidence of correctness. Confirm unreadable fields against the source.",
        "Temporary document only; permanent medical record storage is disabled.",
    )
    patient_delivery_enabled: Literal[False] = False
    clinical_use_enabled: Literal[False] = False

    @model_validator(mode="after")
    def source_binding(self):
        fields = [*self.headings, *self.dates, *self.qualifications]
        for finding in self.findings:
            fields.extend(
                f
                for f in (
                    finding.test_name,
                    finding.value,
                    finding.unit,
                    finding.reference_range,
                    finding.report_flag,
                )
                if f is not None
            )
        if fields and self.extraction is None:
            raise ValueError("Fields require their original extraction.")
        pages = {p.number: p for p in self.extraction.pages} if self.extraction else {}
        for value in fields:
            page = pages.get(value.page)
            if (
                page is None
                or not 0 <= value.line < len(page.lines)
                or not 0 <= value.start < value.end <= len(page.lines[value.line].text)
                or page.lines[value.line].text[value.start : value.end] != value.text
            ):
                raise ValueError("Report field is not literal source text.")
        if self.education:
            AnswerResult.model_validate(self.education.model_dump())
        if self.medication:
            MedicationResult.model_validate(self.medication.model_dump())
        if self.findings and self.extraction:
            from .analysis import fields as extract_fields

            if self.findings != extract_fields(self.extraction)[0]:
                raise ValueError(
                    "Report comparisons must match deterministic source-field analysis."
                )
        if self.status in {"denied", "unavailable", "emergency"} and any(
            (self.extraction, self.findings, self.education, self.medication)
        ):
            raise ValueError("Blocked report results cannot contain document content.")
        return self


class DocumentStatus(Contract):
    id: UUID
    expires_at: int
    state: Literal["processing", "ready", "failed"]
    message: str
    screening: Literal["synthetic_allowlist_only", "verified_scanner"]
