"""Offline importer for the three checked Open RN Bookshelf PDF editions."""

import json
import re
from collections import Counter

from filelock import FileLock

from ..knowledge.diversification.parsers import permissions, privacy_hold
from ..knowledge.documents import canonical, digest
from ..knowledge.integrated_index import usable_paragraph
from ..knowledge.product_index import write_atomic
from ..knowledge.registry import PROJECT_ROOT
from ..knowledge.selection.execution_manifest import file_hash

EDITIONS = {
    "NBK616982": (
        "mental-health",
        "Nursing: Mental Health and Community Concepts",
        2025,
        "WisTech Open",
        1476,
        "ee48d2c9463ca10af83c665977a36e0712dd99d093af7462c33e839f03e91a5e",
    ),
    "NBK610815": (
        "nursing-fundamentals",
        "Nursing Fundamentals",
        2024,
        "Chippewa Valley Technical College",
        1499,
        "49743bf7d5a83fdf484bdf0d08fd2066fe3b1a431eb5cedf2571548387c3b2a0",
    ),
    "NBK595000": (
        "nursing-pharmacology",
        "Nursing Pharmacology",
        2023,
        "Chippewa Valley Technical College",
        965,
        "31a25bfc83a21292dcd8d49410b352edb7625b175a49a00f10dd19fc3e995b1e",
    ),
}
CREDITS = re.compile(
    r"\b(?:adapted from|reproduced|reprinted|used with permission|all rights reserved|third.party|copyright|creative commons|figure\s+\d|table\s+\d|case stud(?:y|ies)|learning activit(?:y|ies))\b",
    re.I,
)
RUNNING_FOOTER = re.compile(r"(?:^\d+\s+\|\s+.+|^.+\s+\|\s+\d+)$")


def import_pdf(book):
    import pypdfium2 as pdfium
    from pypdf import PdfReader

    folder, title, year, publisher, pages, expected = EDITIONS[book]
    location = (PROJECT_ROOT / "local-data/manual-acquisition").resolve()
    path = (location / folder / f"Bookshelf_{book}.pdf").resolve(strict=True)
    if (
        not path.is_relative_to(location)
        or path.stat().st_size > 180 * 1024**2
        or file_hash(path) != expected
    ):
        raise ValueError("The owner-downloaded PDF does not match the reviewed edition.")
    source_url = f"https://www.ncbi.nlm.nih.gov/books/{book}/"
    generation = digest(canonical(["openrn-bookshelf-prose-v1", book, expected]))
    home = PROJECT_ROOT / "local-data/manual-staging" / generation
    home.mkdir(parents=True, exist_ok=True)
    result_path = home / "results.json"
    journal = home / "normalized.chapters.jsonl"
    with FileLock(home / "import.lock", timeout=0):
        if result_path.is_file():
            result = json.loads(result_path.read_bytes())
            if result["normalized_sha256"] != file_hash(journal):
                raise ValueError("The manual staging journal changed.")
            return result
        with path.open("rb") as raw:
            reader = PdfReader(raw)
            sections = dict(bookmarks(reader, reader.outline))
        records, seen, stats = [], set(), Counter()
        with pdfium.PdfDocument(path) as pdf:
            imprint = page_text(pdf, 3)
            if (
                len(pdf) != pages
                or title.casefold() not in imprint.casefold()
                or publisher not in imprint
                or "Creative Commons Attribution 4.0 International License"
                not in " ".join(imprint.split())
            ):
                raise PermissionError("The document's edition and imprint could not be confirmed.")
            heading = ""
            for index in range(len(pdf)):
                heading = sections.get(index, heading)
                if not re.match(r"^\d+\.\d+\b", heading) or CREDITS.search(heading):
                    stats["outside_prose_scope"] += 1
                    continue
                text = page_text(pdf, index)
                if not text.strip() or CREDITS.search(text) or privacy_hold(text):
                    stats["held_page"] += 1
                    continue
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                if lines and RUNNING_FOOTER.fullmatch(lines[-1]):
                    lines.pop()
                body = " ".join(" ".join(lines).split())
                if (
                    not usable_paragraph(body)
                    or body[:1].islower()
                    or not body.endswith((".", "?", "!"))
                ):
                    stats["ambiguous_or_unsupported_layout"] += 1
                    continue
                checksum = digest(body.encode())
                if checksum in seen:
                    stats["duplicate"] += 1
                    continue
                seen.add(checksum)
                records.append(
                    {
                        "document_id": f"openrn:{book}:p{index + 1}",
                        "title": title + " 2e",
                        "section": heading,
                        "publisher": publisher,
                        "publication_year": year,
                        "source_url": source_url,
                        "pdf_page": index + 1,
                        "rights_source_url": source_url,
                        "rights_locator": "PDF imprint, page 4. Exceptions and credited materials held.",
                        "rights_source_sha256": expected,
                        "raw_sha256": expected,
                        "record_sha256": checksum,
                        "version": expected,
                        "attribution": [f"Open RN, {publisher}"],
                        "license": "cc_by_4_0",
                        "license_urls": ["https://creativecommons.org/licenses/by/4.0/"],
                        "permissions": permissions("cc_by_4_0")
                        | {"fine_tuning": "held", "external_provider_sharing": "held"},
                        "clinical_review": "pending",
                        "training_split_group": f"openrn:{folder}",
                        "training_execution_authorized": False,
                        "sections": [{"heading": heading, "text": body}],
                    }
                )
        temporary = journal.with_suffix(".tmp")
        with temporary.open("wb") as target:
            for record in records:
                target.write(canonical(record) + b"\n")
        temporary.replace(journal)
        result = {
            "generation": generation,
            "source_url": source_url,
            "raw_sha256": expected,
            "pages": pages,
            "staged_pages": len(records),
            "dispositions": dict(stats),
            "normalized_sha256": file_hash(journal),
            "application_activation": False,
            "training_cleared": 0,
        }
        write_atomic(result_path, result)
        return result


def bookmarks(reader, outline):
    for item in outline:
        if isinstance(item, list):
            yield from bookmarks(reader, item)
        else:
            yield reader.get_destination_page_number(item), item.title


def page_text(pdf, index):
    page = pdf[index]
    try:
        text = page.get_textpage()
        try:
            return text.get_text_bounded()
        finally:
            text.close()
    finally:
        page.close()
