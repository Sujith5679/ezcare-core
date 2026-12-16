"""User-reviewed transcription, separate from original OCR and clinical verification."""

import re
from typing import Literal

from pydantic import Field

from ..api.schemas import Input
from .analysis import compare, fields
from .contracts import ConfirmedReportFinding, ReportReview


class ReviewChange(Input):
    source_sha256: str = Field(min_length=64, max_length=64)
    expected_revision: int = Field(strict=True, ge=0, le=64)
    action: Literal["correct", "confirm"]
    finding_index: int | None = Field(default=None, ge=0, le=99)
    field: Literal["test_name", "value", "unit", "reference_range", "report_flag"] | None = None
    replacement: str | None = Field(default=None, max_length=200)
    confirm_indices: tuple[int, ...] = Field(default=(), max_length=100)


def reviewed(entry):
    findings, _, _, qualifications = fields(entry.extraction)
    confirmed = []
    for index in sorted(entry.confirmed):
        finding = findings[index]
        values = {
            key: getattr(finding, key).text if getattr(finding, key) else None
            for key in ("test_name", "value", "unit", "reference_range", "report_flag")
        }
        for correction in entry.corrections:
            if correction.finding_index == index:
                values[correction.field] = correction.replacement
        unreadable_flag = bool(
            values["report_flag"]
            and re.search(
                r"\b(?:unreadable|illegible|unknown|uncertain)\b",
                values["report_flag"],
                re.I,
            )
        )
        if unreadable_flag:
            values["value"] = None
        comparison, reason = compare(
            values["value"],
            values["unit"],
            values["reference_range"],
            qualified=any(
                re.search(
                    r"\b(?:female|male|children|pregnan\w*|age|fasting)\b",
                    q.text,
                    re.I,
                )
                for q in qualifications
            ),
        )
        if unreadable_flag or values["test_name"] is None:
            comparison = "not_compared"
            reason = "Report identity/value is unreadable or uncertain; confirmation does not supply a missing value."
        confirmed.append(
            ConfirmedReportFinding(
                finding_index=index,
                **values,
                comparison=comparison,
                uncertainty=(reason,) if reason else (),
            )
        )
    return ReportReview(
        document_id=entry.id,
        source_sha256=entry.extraction.sha256,
        revision=entry.review_revision,
        corrections=tuple(entry.corrections),
        confirmed_findings=tuple(confirmed),
    )
