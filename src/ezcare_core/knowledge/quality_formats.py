"""Source-grounded structure for the offline A4 audit."""

import re
from collections import Counter
from io import BytesIO
from xml.etree.ElementTree import tostring

from pypdf import PdfReader

from .books import BOOK_DTD
from .documents import clean, safe_xml
from .medlineplus import record_key
from .registry import KnowledgeError
from .research import JATS_DTD, element_text, publication_dates

XML_BODY = {"body", "book-body", "abstract", "sec", "ref-list", "app", "app-group", "boxed-text"}
XML_BLOCK = {
    "p",
    "list",
    "list-item",
    "def-list",
    "fig",
    "fig-group",
    "table-wrap",
    "ref",
    "fn",
    "fn-group",
    "disp-quote",
    "supplementary-material",
    "media",
}
IMAGE = {"fig", "fig-group", "graphic", "inline-graphic", "supplementary-material", "media"}
VISUAL_LINK = re.compile(
    r"\b(?:fig(?:ure)?|diagram|image|algorithm|supplement(?:ary)?)\s*[. \u00a0]*\d", re.I
)


def local(tag):
    return tag.rsplit("}", 1)[-1]


def _span(node, key):
    value = node.get(key, "1")
    return int(value) if value.isascii() and value.isdecimal() and 0 < len(value) <= 3 else 0


def table_layout(node, *, include_cells=False):
    """Describe the native grid without copying cells into a second corpus."""
    rows = []
    columns = 0
    covered = {}
    complex_table = False
    for grid in node.findall(".//table"):
        if include_cells:
            covered = {}
        grid_rows = (
            [
                (local(part.tag), row)
                for part in grid
                for row in (
                    [part]
                    if local(part.tag) == "tr"
                    else part.findall("tr")
                    if local(part.tag) in {"thead", "tbody", "tfoot"}
                    else []
                )
            ]
            if include_cells
            else (
                [("tr", row) for row in grid.findall("./tr")]
                + [
                    (local(part.tag), row)
                    for part in grid
                    if local(part.tag) in {"thead", "tbody", "tfoot"}
                    for row in part.findall("tr")
                ]
            )
        )
        for index, (group, tr) in enumerate(grid_rows, 1):
            if len(rows) >= 500:
                return {"state": "formatting_required", "rows": len(rows), "layout_capped": True}
            cells = []
            col = 1
            for cell in tr:
                tag = local(cell.tag)
                if tag not in {"th", "td"}:
                    continue
                while covered.get(col, 0) >= index:
                    col += 1
                height, width = _span(cell, "rowspan"), _span(cell, "colspan")
                if not (1 <= height <= 100 and 1 <= width <= 100 and col + width <= 257):
                    return {
                        "state": "formatting_required",
                        "rows": len(rows),
                        "layout_capped": True,
                    }
                complex_table |= height != 1 or width != 1
                if include_cells and any(
                    covered.get(offset, 0) >= index for offset in range(col, col + width)
                ):
                    return {
                        "state": "formatting_required",
                        "rows": len(rows),
                        "layout_conflict": True,
                    }
                cells.append(
                    [
                        col,
                        height,
                        width,
                        tag,
                        group,
                        element_text(cell) if include_cells else None,
                        cell.get("headers") if include_cells else None,
                        cell.get("scope") if include_cells else None,
                    ]
                )
                for offset in range(col, col + width):
                    covered[offset] = index + height - 1
                columns = max(columns, col + width - 1)
                col += width
            rows.append(cells)
    result = {
        "state": "formatting_required" if complex_table or not rows else "structured",
        "rows": len(rows),
        "columns": columns,
        "header_cells": sum(cell[3] == "th" for row in rows for cell in row),
        "caption": node.find("caption") is not None,
        "footnotes": node.find("table-wrap-foot") is not None,
        "coordinates": "JATS/BITS XML row order; spans are 1-based",
    }
    if include_cells:
        result["cells_by_row"] = rows
        result["caption_text"] = element_text(node.find("caption"))
        result["footnote_text"] = element_text(node.find("table-wrap-foot"))
        result["cell_fields"] = [
            "column",
            "row_span",
            "column_span",
            "cell_kind",
            "row_group",
            "text",
            "headers",
            "scope",
        ]
    return result


def _xml_content(root, normalized, *, textbook=False):
    structure = []
    visuals = Counter()
    section_links = {}
    tables = []
    headings = []
    essential = set()
    pending = [(None, "", root)]
    while pending:
        parent, path, node = pending.pop()
        tag = local(node.tag)
        if tag in XML_BODY or tag in XML_BLOCK:
            item = len(structure) + 1
            if item > 1600:
                visuals["layout_inventory_capped"] += 1
                break
            element_id = node.get("id", "")
            structure.append([item, parent, tag, path, element_id[:150]])
            if tag in {"sec", "app", "boxed-text"}:
                heading = element_text(node.find("title"))
                if heading:
                    headings.append([path, heading])
            parent = item
        if tag in IMAGE:
            visuals["graphics"] += 1
            if tag in {"fig", "fig-group"} and node.find("caption") is not None:
                visuals["captions_available"] += 1
        if tag == "table-wrap":
            layout = table_layout(node)
            visuals["tables_" + layout["state"]] += 1
            if len(tables) < 100:
                tables.append({"location": path, **layout})
        if tag == "xref" and node.get("ref-type") in {"fig", "table", "supplementary-material"}:
            target = node.get("rid", "")
            if target and parent is not None:
                section_links.setdefault(parent, set()).add((node.get("ref-type"), target[:150]))
        if tag in {"front", "book-meta", "book-part-meta"}:
            keep = {"article-meta"} if tag == "front" else {"abstract"}
            children = [(i, n) for i, n in enumerate(node, 1) if local(n.tag) in keep]
        elif tag == "article-meta":
            children = [(i, n) for i, n in enumerate(node, 1) if local(n.tag) == "abstract"]
        elif tag in {"table-wrap", "fig", "fig-group"}:
            children = []
        else:
            children = list(enumerate(node, 1))
        pending.extend(
            (parent, f"{path}/{position}", child) for position, child in reversed(children)
        )
    for i, section in enumerate(normalized["sections"], 1):
        text = section["text"]
        if (visuals["graphics"] or visuals["tables_formatting_required"]) and VISUAL_LINK.search(
            text
        ):
            essential.add(i)
    metadata = {}
    if not textbook:
        dates = publication_dates(root)
        source_meta = root.find("front/article-meta")
        metadata["dates"] = dates
        metadata["article_type"] = root.get("article-type")
        if source_meta is not None:
            metadata["methodology_headings"] = [
                h for _, h in headings if re.match(r"^(?:materials and )?methods?\b", h, re.I)
            ][:12]
            metadata["related_article_types"] = list(
                dict.fromkeys(
                    rel.get("related-article-type", "")
                    for rel in source_meta.findall(".//related-article")
                )
            )
            metadata["source_identifiers"] = {
                node.get("pub-id-type"): clean(node.text or "")
                for node in source_meta.findall("article-id")
                if node.get("pub-id-type") in {"doi", "pmid", "pmc", "pmcid"} and node.text
            }
            metadata["mesh_identifiers"] = sorted(
                {
                    node.get("content-id") or node.get("vocab-term-identifier")
                    for node in source_meta.findall(".//kwd")
                    if (node.get("vocab") or node.get("vocab-identifier") or "")
                    .casefold()
                    .find("mesh")
                    >= 0
                    and (node.get("content-id") or node.get("vocab-term-identifier"))
                }
            )[:100]
    return {
        "structure": structure,
        "tables": tables,
        "cross_references": [[key, sorted(value)] for key, value in section_links.items()],
        "source_headings": headings[:100],
        "visual": dict(visuals),
        "visual_sections": sorted(essential),
        "source_metadata": metadata,
    }


def _publisher_dates(root):
    dates = {}
    for node in root.iter():
        label = local(node.tag)
        if label not in {"date", "pub-date", "release-date", "reviewed", "last-reviewed"}:
            continue
        value = clean("".join(node.itertext()))
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            dates.setdefault(label, value)
    return dates


def source_analysis(doc, original, suffix, legacy_topic=None, genetics_node=None):
    """Use only retained source bytes; receipts never grant access to omitted content."""
    source = doc["source_id"]
    if genetics_node is not None:
        fields = _publisher_dates(genetics_node)
        roles = [
            element_text(node) for node in genetics_node.iter() if local(node.tag) == "text-role"
        ]
        return {
            "format": "medlineplus_genetics_xml",
            "source_headings": roles,
            "source_metadata": {"dates": fields},
        }
    if legacy_topic is not None:
        key, _ = record_key(legacy_topic)
        summary = legacy_topic.find("full-summary")
        dates = (
            {"created": legacy_topic.get("date-created")}
            if legacy_topic.get("date-created")
            else {}
        )
        # The approved summary is HTML embedded in XML. Other topic fields are out of scope.
        raw = tostring(summary, encoding="unicode") if summary is not None else ""
        return {
            "format": "medlineplus_xml",
            "source_headings": re.findall(r"<h[1-6][^>]*>([^<]+)</h[1-6]>", raw, re.I),
            "source_metadata": {"topic_id": key, "dates": dates},
        }
    if suffix == ".xml":
        if source in {"pubmed_central", "europe_pmc"}:
            root = safe_xml(original, publisher_dtd=JATS_DTD)
            return {"format": "jats_xml", **_xml_content(root, doc)}
        if source in {"ncbi_bookshelf", "ahrq"}:
            root = safe_xml(original, publisher_dtd=BOOK_DTD)
            return {"format": "bits_xml", **_xml_content(root, doc, textbook=True)}
        root = safe_xml(original)
        return {
            "format": "publisher_xml",
            "source_metadata": {"dates": _publisher_dates(root)},
        }
    if suffix == ".html":
        # The ingest parser already scoped these documents. Avoid republishing navigation or media.
        original.decode("utf-8-sig")
        return {
            "format": "retained_html",
            "source_headings": [
                clean(re.sub(r"<[^>]+>", "", heading))
                for heading in re.findall(
                    r"<h[2-6]\\b[^>]*>(.*?)</h[2-6]>", original.decode("utf-8-sig"), re.I | re.S
                )[:100]
            ],
        }
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(original), strict=True)
        if reader.is_encrypted or len(reader.pages) > 100:
            raise KnowledgeError("PDF is outside the A4 source inspection scope.")
        uncertain, image_pages = [], []
        for page_number, page in enumerate(reader.pages, 1):
            resource = page.get("/Resources")
            resources = resource.get_object() if resource else {}
            if resources.get("/XObject"):
                image_pages.append(page_number)
        for index, section in enumerate(doc["sections"], 1):
            lines = section["text"].splitlines()
            if any(re.search(r"\S {4,}\S", line) for line in lines) or sum(
                len(line) < 22 for line in lines if line.strip()
            ) > max(6, len(lines) // 2):
                uncertain.append(index)
        return {
            "format": "retained_pdf",
            "visual": {"page_count": len(reader.pages), "pages_with_xobjects": len(image_pages)},
            "pdf_review": {"xobject_pages": image_pages, "reading_order_signals": uncertain},
            "visual_sections": uncertain,
        }
    scope = (
        "book_archive_receipt"
        if doc.get("source_metadata", {}).get("record_kind") == "book"
        else "source_receipt"
    )
    return {"format": scope, "source_availability": "approved_normalized_scope_only"}


def visual_category(doc, analysis, section_holds):
    visual = analysis.get("visual", {})
    if analysis.get("parse_error"):
        return "uncertain_or_incomplete"
    if section_holds and analysis["format"] == "retained_pdf":
        return "visual_dependent_pdf"
    if section_holds:
        return "visual_dependent_sections"
    if visual.get("tables_formatting_required"):
        return "table_formatting_required"
    if visual.get("tables_structured"):
        return "extractable_structured_tables"
    if visual.get("captions_available"):
        return "figure_captions_without_figures"
    if visual.get("graphics"):
        return "text_with_supplementary_visuals"
    if visual.get("pages_with_xobjects") or any(
        any(word in flag for word in ("visual", "table", "non_text"))
        for flag in doc.get("flags", ())
    ):
        return "uncertain_or_incomplete"
    return "text_only"
