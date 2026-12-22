"""Literal official-directory facts, with unknown coordinates/clinical credentials."""

import re
from html.parser import HTMLParser

from ..knowledge.documents import digest
from .adapters import clean
from .contracts import Listing, Source

DIRECTORY = "https://health.delhi.gov.in/health/delhi-govt-hospital-0"


class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        elif tag in {"th", "td"} and self.row is not None:
            self.cell = []

    def handle_data(self, value):
        if self.cell is not None:
            self.cell.append(value)

    def handle_endtag(self, tag):
        if tag in {"th", "td"} and self.cell is not None:
            self.row.append(clean(" ".join(self.cell)))
            self.cell = None
        elif tag == "tr" and self.row is not None:
            if len(self.rows) >= 256:
                raise ValueError("Official directory row bound")
            self.rows.append(self.row)
            self.row = None


def official_html_records(raw, retrieved_at):
    if len(raw) > 2 * 1024**2:
        raise ValueError("Official directory size bound")
    parser = Rows()
    parser.feed(raw.decode("utf-8-sig"))
    columns, result = None, []
    source = Source(
        id="delhi-directory:" + digest(raw)[:16],
        url=DIRECTORY,
        retrieved_at=retrieved_at,
        attribution="Delhi Health & Family Welfare public hospital directory",
        license="Public directory facts; downstream reuse rights unreviewed",
        license_url=DIRECTORY,
        origin="official",
    )
    for row in parser.rows:
        if any("NAME OF HOSPITAL" in cell.upper() for cell in row):
            columns = {
                "name": next(i for i, c in enumerate(row) if "NAME OF HOSPITAL" in c.upper()),
                "address": next((i for i, c in enumerate(row) if "ADDRESS" in c.upper()), -1),
                "phone": next((i for i, c in enumerate(row) if "CONTACT" in c.upper()), -1),
            }
            continue
        if not columns or not row or max(columns.values()) >= len(row):
            continue
        name = row[columns["name"]]
        if not re.search(r"\bhospital\b", name, re.I):
            continue
        address = row[columns["address"]] if columns["address"] >= 0 else None
        phone = row[columns["phone"]] if columns["phone"] >= 0 else None
        phone = phone if phone and re.search(r"\d{5}", phone) else None
        if any(r.name == name and r.address == address for r in result):
            continue
        result.append(
            Listing(
                id="delhi:" + digest((name + (address or "")).encode())[:20],
                kind="hospital",
                name=name,
                address=address or None,
                phone=phone,
                sources=(source,),
                field_sources={
                    k: (source.id,)
                    for k, v in {"name": name, "address": address, "phone": phone}.items()
                    if v
                },
                uncertainty=(
                    "Directory currency is unverified; confirm contact details with the source.",
                    "Coordinates and distance are unknown; inclusion does not confirm the requested radius.",
                ),
            )
        )
        if len(result) >= 64:
            break
    if not result:
        raise ValueError("Official directory header/layout unsupported")
    return result
