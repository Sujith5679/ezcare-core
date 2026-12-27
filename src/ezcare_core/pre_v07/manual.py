"""Import owner-supplied publisher exports into private, inactive staging."""

import json
import re
from datetime import date
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from filelock import FileLock

from ..knowledge.diversification.parsers import export_parts, permissions, privacy_hold
from ..knowledge.documents import canonical, digest
from ..knowledge.oer import parse, rights
from ..knowledge.pipeline import _write
from ..knowledge.registry import PROJECT_ROOT, safe_path

PUBLISHERS = {
    **{
        book: (f"https://wtcs.pressbooks.pub/{book}/", "Open RN / WisTech Open")
        for book in ("medterm", "healthalts", "healthpromo", "pharmacology2e")
    },
    "tru-ap-i": ("https://human-anatomy-i.pressbooks.tru.ca/", "Thompson Rivers University"),
    "tru-ap-ii": ("https://human-anatomy-ii.pressbooks.tru.ca/", "Thompson Rivers University"),
    "wdjones": ("https://pressbooks.pub/wdjones/", "William Diehl-Jones"),
}
MAX_EXPORT = 24 * 1024**2


class PublisherLicenseLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "link" and "license" in attrs.get("rel", "").split() and attrs.get("href"):
            self.links.append(attrs["href"])


def publisher_rights(raw, parent=None):
    collector = PublisherLicenseLinks()
    collector.feed(raw.decode("utf-8-sig"))
    additional = "".join(
        f'<a rel="license" href="{escape(link, quote=True)}"></a>' for link in collector.links
    )
    return rights(raw + additional.encode(), parent)


def chapter_structure(raw):
    # Map Pressbooks web markup onto its existing export parser's explicit chapter selector.
    return re.sub(
        rb"""(<(?:article|div|section)\b)(?=[^>]*\bclass=(?:"[^"]*\btype-chapter\b[^"]*"|'[^']*\btype-chapter\b[^']*'))""",
        rb'\1 data-type="chapter"',
        raw,
        count=1,
    )


def checked_file(folder, item, limit):
    name = item["file"]
    if Path(name).name != name or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,100}", name):
        raise ValueError("Use a plain file name in the inbox")
    path = safe_path(folder, name)
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if not data or len(data) > limit or digest(data) != item["sha256"]:
        raise ValueError("File is empty, oversized, or differs from its declared SHA-256")
    return data


def book_records(book, source, catalogue, raw, acquired, *, owner_export=False):
    base, publisher = PUBLISHERS[book]
    xhtml = source == base + "open/download?type=xhtml" or (owner_export and source == base)
    if not xhtml and not re.fullmatch(re.escape(base) + r"chapter/[a-z0-9-]+/", source):
        raise ValueError("Use an exact publisher XHTML export or chapter page")
    parent = publisher_rights(catalogue)
    if (
        parent["rights_state"] != "permitted_text_scope_with_conditions"
        or publisher_rights(raw)["no_ai_clause"]
    ):
        raise PermissionError("Exact publisher rights require review")
    parts = (
        export_parts(raw)
        if xhtml
        else [(raw, 1, urlsplit(source).path.strip("/").rsplit("/", 1)[-1])]
    )
    if not 1 <= len(parts) <= 500:
        raise ValueError("The source does not contain a supported bounded chapter structure")
    admitted, held, seen = [], 0, set()
    for chapter, line, anchor in parts:
        decision = publisher_rights(chapter, parent)
        if decision["rights_state"] != "permitted_text_scope_with_conditions":
            held += 1
            continue
        sections, locations, holds = parse(chapter if xhtml else chapter_structure(chapter))
        usable = [
            section.model_dump()
            for section, location, reasons in zip(sections, locations, holds, strict=True)
            if not reasons and not privacy_hold(section.text)
        ]
        signature = digest(canonical(usable))
        if not usable or signature in seen:
            held += 1
            continue
        seen.add(signature)
        family = f"openrn:{book}" if base.startswith("https://wtcs.") else f"pressbooks:{book}"
        # Both TRU texts inherit the OpenStax/Douglas adaptation ancestry.
        split_family = "anatomy-openstax-derivatives" if book.startswith("tru-ap-") else family
        license_id = decision["license_id"]
        admitted.append(
            {
                "document_id": f"{family}:{anchor}",
                "source_url": base if owner_export else source + "#" + anchor if xhtml else source,
                **(
                    {"export_anchor": anchor, "export_url_status": "unrecorded"}
                    if owner_export
                    else {}
                ),
                "title": usable[0].get("heading") or anchor,
                "publisher": publisher,
                "line": line,
                "version": digest(chapter),
                "record_sha256": signature,
                "raw_sha256": digest(raw),
                "rights_source_url": base,
                "rights_source_sha256": digest(catalogue),
                "training_split_group": split_family,
                "acquired_on": acquired,
                "license": license_id,
                "license_urls": decision["license_urls"],
                "attribution": decision["authors"] or [publisher],
                "permissions": permissions(license_id) | {"external_provider_sharing": "held"},
                "clinical_review": "pending",
                "training_execution_authorized": False,
                "sections": usable,
            }
        )
    return admitted, held


def import_book(folder, *, home=None):
    folder = Path(folder).resolve()
    repo_inbox = PROJECT_ROOT / "local-data/manual-acquisition"
    if home is None and not folder.is_relative_to(repo_inbox.resolve()):
        raise ValueError("Place the manifest and exports under local-data/manual-acquisition")
    with safe_path(folder, "manifest.json").open("rb") as file:
        manifest_bytes = file.read(16_385)
    if len(manifest_bytes) > 16_384:
        raise ValueError("Manifest exceeds its size limit")
    manifest = json.loads(manifest_bytes)
    book = manifest["book"]
    if manifest["schema_version"] != 1 or book not in PUBLISHERS:
        raise ValueError("Unsupported publisher or export type")
    publisher, _ = PUBLISHERS[book]
    export = manifest["export"]["url"]
    if manifest["catalogue"]["url"] != publisher:
        raise ValueError("Use the official publisher catalogue and export URLs")
    if (
        urlsplit(export).scheme != "https"
        or manifest["acquisition"] != "owner_downloaded_with_permission"
    ):
        raise ValueError("Owner-acquired publisher files required")
    acquired = date.fromisoformat(manifest["acquired_on"])
    if acquired > date.today():
        raise ValueError("Acquisition date is in the future")
    catalogue = checked_file(folder, manifest["catalogue"], 2 * 1024**2)
    raw = checked_file(folder, manifest["export"], MAX_EXPORT)
    owner_export = manifest["export"].get("format") == "owner_pressbooks_xhtml"
    if owner_export and (export != publisher or book not in {"medterm", "healthalts"}):
        raise ValueError(
            "This owner export requires its supported edition catalogue as source URL."
        )
    admitted, held = book_records(
        book, export, catalogue, raw, acquired.isoformat(), owner_export=owner_export
    )
    generation = digest(canonical(manifest))
    root = Path(home or PROJECT_ROOT / "local-data/manual-staging") / generation
    root.mkdir(parents=True, exist_ok=True)
    result = {
        "generation": generation,
        "chapters": len(admitted),
        "held_or_duplicate": held,
        "qualified_publications": 0,
        "application_activation": False,
        "training_cleared": 0,
    }
    with FileLock(root / "import.lock"):
        receipt = root / "results.json"
        manifest_path = root / "source-manifest.json"
        normalized = root / "normalized.chapters.jsonl"
        if receipt.is_file():
            if manifest_path.read_bytes() != canonical(manifest) or not normalized.is_file():
                raise ValueError("Existing import receipt is inconsistent")
            return json.loads(receipt.read_bytes())
        _write(manifest_path, canonical(manifest))
        _write(normalized, b"".join(canonical(r) + b"\n" for r in admitted))
        _write(receipt, canonical(result))
    return result
