"""Exact reviewed LitArch packages, with independently addressable BITS chapters."""

import gzip
import json
import re
import tarfile
from io import BytesIO
from pathlib import PurePosixPath

from pydantic import Field, ValidationError

from .acquisition import FetchError, element_text, trusted_url
from .corpus import MIB, Candidate, quarantine, record
from .documents import HexDigest, ParsedText, Section, canonical, digest, safe_xml
from .registry import PROJECT_ROOT, KnowledgeError, Model
from .research import PRIVATE_PATIENT_MARKER

HOST = "ftp.ncbi.nlm.nih.gov"
PATH = r"/pub/litarch/[0-9a-f]{2}/[0-9a-f]{2}/[A-Za-z0-9_.-]+_NBK[1-9][0-9]+\.tar\.gz"
SOURCES = {"ncbi_bookshelf", "ahrq"}
BOOK_DTD = re.compile(
    r'^<!DOCTYPE\s+(?:book|book-part-wrapper)\s+(?:PUBLIC\s+"-//(?:NLM|NISO|NCBI)//DTD [^"<>\[\]]{1,125}//EN"\s+|SYSTEM\s+)'
    r'"(?:https?://jats\.nlm\.nih\.gov/[^"<> \[\]]{1,150}/)?(?:bits|book)[A-Za-z0-9._-]*\.dtd"\s*>\s*',
    re.I,
)


class BookItem(Model):
    source: str
    accession: str = Field(pattern=r"^NBK[1-9][0-9]{1,10}$")
    title: str = Field(min_length=1, max_length=500)
    edition: str
    publisher: str
    category: str
    domain: str
    publication_type: str
    audience: str
    download_url: str
    sha256: HexDigest
    license_id: str
    rights_evidence: str
    limit_mib: int = Field(default=16, ge=1, le=64)
    published_on: str | None = None

    @property
    def url(self):
        return f"https://www.ncbi.nlm.nih.gov/books/{self.accession}/"

    def candidate(self):
        return Candidate(
            source=self.source,
            category=self.category,
            domain=self.domain,
            directory=f"{self.source}/{self.category}",
            key=self.accession.lower(),
            url=self.url,
            identifiers={"nbk": self.accession},
        )


def load_books():
    try:
        raw = json.loads((PROJECT_ROOT / "data/registry/books.json").read_bytes())
        items = [BookItem.model_validate(row) for row in raw["items"]]
        if (
            raw["schema_version"] != 1
            or len(items) > 100
            or len(items) != len({b.accession for b in items})
        ):
            raise ValueError
        for b in items:
            if (
                b.source not in SOURCES
                or not trusted_url(b.download_url, HOST, PATH)
                or not b.download_url.endswith(f"_{b.accession}.tar.gz")
                or b.license_id not in {"cc_by_4_0", "cc0_1_0"}
                or b.category
                not in {
                    "textbooks",
                    "reference_books",
                    "clinical_guidelines",
                    "evidence_reports",
                    "guidelines",
                }
                or not b.rights_evidence
            ):
                raise ValueError
        return items
    except (OSError, ValueError, TypeError, KeyError, ValidationError):
        raise KnowledgeError("The reviewed Bookshelf manifest failed validation.") from None


class Expanded:
    def __init__(self, stream, maximum):
        self.stream, self.remaining = stream, maximum

    def read(self, size):
        data = self.stream.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise KnowledgeError("The publisher archive exceeds the expanded size limit.")
        return data


def archive_members(data, suffixes, *, expanded=144 * MIB, max_member=16 * MIB):
    seen = set()
    try:
        with gzip.GzipFile(fileobj=BytesIO(data)) as gz:
            with tarfile.open(fileobj=Expanded(gz, expanded), mode="r|") as archive:
                for member in archive:
                    path = PurePosixPath(member.name)
                    if (
                        path.is_absolute()
                        or ".." in path.parts
                        or "\\" in member.name
                        or len(member.name) > 260
                        or member.name in seen
                        or len(seen) >= 4_000
                        or (not member.isfile() and not member.isdir())
                    ):
                        raise KnowledgeError("Unsafe publisher archive member.")
                    seen.add(member.name)
                    if member.isfile() and path.suffix.lower() in suffixes:
                        if not 0 < member.size <= max_member:
                            raise KnowledgeError("Publisher archive member exceeds its size limit.")
                        file = archive.extractfile(member)
                        if file is None:
                            raise KnowledgeError("Publisher archive member has no data.")
                        yield member.name, file.read()
    except (tarfile.TarError, EOFError, OSError):
        raise KnowledgeError("Invalid publisher archive.") from None


def _book_title(node):
    paths = (
        "book-part-meta/title-group/title",
        "book-meta/book-title-group/book-title",
        "book-meta/title-group/title",
        "front/book-meta/book-title-group/book-title",
    )
    return next((value for path in paths if (value := element_text(node.find(path)))), "")


def _sections(node, depth=1):
    if depth > 15:
        raise KnowledgeError("Book chapter exceeds the section depth limit.")
    title = element_text(node.find("title"))
    content = []
    children = []
    for child in node:
        if child.tag in {"p", "list", "def-list", "disp-quote", "abstract", "label"}:
            content.append(element_text(child))
        elif child.tag in {"sec", "body", "book-body", "ref-list", "back", "boxed-text"}:
            children.append(child)
        elif child.tag == "table-wrap":
            content.append(element_text(child.find("caption")))
            content.extend(
                " | ".join(element_text(cell) for cell in row) for row in child.findall(".//tr")
            )
            content.append(element_text(child.find("table-wrap-foot")))
        elif child.tag == "ref":
            content.append(element_text(child))
    text = "\n".join(filter(None, content))
    if text or title:
        yield Section(heading=title[:500] or None, level=min(6, depth), text=text)
    for child in children:
        yield from _sections(child, depth + (child.tag in {"sec", "ref-list"}))


def _license(meta, item):
    permissions = tuple(meta.iter("permissions"))
    notes = " ".join(element_text(value) for value in permissions).casefold()
    hrefs = {
        href
        for node in permissions
        for child in node.iter()
        for key, href in child.attrib.items()
        if key.rsplit("}", 1)[-1] == "href" and "creativecommons.org/" in href.lower()
    }
    if any(re.search(r"/(?:by-(?:nc|nd|sa)|zero/[^1])", href, re.I) for href in hrefs):
        raise KnowledgeError("book_rights_conflict")
    if item.license_id == "cc_by_4_0":
        return any(
            re.fullmatch(r"https?://creativecommons\.org/licenses/by/4\.0/?", href)
            for href in hrefs
        ) or bool(re.search(r"(?:cc by 4\.0|creative commons attribution 4\.0)", notes))
    return any(
        re.fullmatch(r"https?://creativecommons\.org/publicdomain/zero/1\.0/?", href)
        for href in hrefs
    )


def _reading_order(row):
    name, _, root = row
    section = {"front": 0, "body": 1, "back": 2}.get(root.get("from-where"), 1)
    return (section, re.sub(r"\d+", lambda match: f"{int(match[0]):08d}", name.casefold()))


def book_records(item, data):
    if digest(data) != item.sha256:
        raise KnowledgeError("reviewed_bookshelf_archive_changed")
    parsed = []
    for name, xml in archive_members(data, {".nxml", ".xml"}):
        root = safe_xml(xml, publisher_dtd=BOOK_DTD)
        if root.tag not in {"book", "book-part-wrapper", "book-part"}:
            continue
        parsed.append((name, xml, root))
    if not parsed:
        raise KnowledgeError("bookshelf_archive_has_no_supported_xml")
    if not any(_license(root, item) for _, _, root in parsed):
        raise KnowledgeError("book_item_license_unconfirmed_in_package")
    candidate = item.candidate()
    evidence = item.rights_evidence
    rights_url = (
        "https://creativecommons.org/licenses/by/4.0/"
        if item.license_id == "cc_by_4_0"
        else "https://creativecommons.org/publicdomain/zero/1.0/"
    )
    authors = tuple(
        dict.fromkeys(
            name
            for _, _, root in parsed
            for author in root.findall("./book-meta/contrib-group/contrib")
            if (
                name := element_text(author.find("string-name"))
                or " ".join(
                    filter(
                        None,
                        [
                            element_text(author.find("name/given-names")),
                            element_text(author.find("name/surname")),
                        ],
                    )
                )
            )
        )
    )

    def make(identity, title, sections, **metadata):
        return record(
            identity,
            ParsedText(
                title=title[:500], sections=sections, language="en", published_on=item.published_on
            ),
            publisher=item.publisher,
            jurisdiction="international",
            license_id=item.license_id,
            license_url=rights_url,
            redistribution="Preserve source attribution and item-level rights; third-party figures excluded",
            attribution=f"{'; '.join(authors) or item.publisher}. {item.title}. {item.url}",
            audience=item.audience,
            publication_type=item.publication_type,
            authors=authors,
            source_metadata={
                "edition": item.edition,
                "rights_evidence": evidence,
                "source_record_sha256": item.sha256,
                **metadata,
            },
        )

    chapters = []
    excluded = []
    for name, xml, root in sorted(parsed, key=_reading_order):
        parts = [root] if root.tag == "book-part" else root.findall("book-part")
        if root.tag == "book":
            parts = root.findall("./book-body/book-part") or parts or [root]
        for p in parts:
            title = _book_title(p)
            body = p.find("body")
            if body is None:
                body = p.find("book-body")
            if not title or body is None:
                continue
            if list(p.iter("permissions")) and not _license(p, item):
                excluded.append(name)
                continue
            if PRIVATE_PATIENT_MARKER.search(element_text(body)):
                excluded.append(name)
                continue
            sections = tuple(_sections(body)) + tuple(
                section for node in p.findall("back") for section in _sections(node)
            )
            if not sections:
                continue
            stem = PurePosixPath(name).stem.casefold()
            child_key = (
                stem
                if re.fullmatch(r"[a-z0-9_.-]{1,100}", stem)
                else digest((name + title).encode())[:20]
            )
            part_id = p.get("id", "")
            if len(parts) > 1:
                child_key += "-" + digest((part_id + title).encode())[:10]
            child = candidate.model_copy(
                update={"key": f"{candidate.key}:{child_key}", "identifiers": {}}
            )
            document = make(
                child,
                title,
                sections,
                parent_document_id=f"{item.source}:{candidate.key}",
                source_xml_member=name,
                chapter_label=element_text(p.find("book-part-meta/label")),
            )
            chapters.append((document, xml))
    if not chapters or len({doc.document_id for doc, _ in chapters}) != len(chapters):
        raise KnowledgeError("bookshelf_chapter_identity_or_text_invalid")
    parent = make(
        candidate,
        item.title,
        (Section(heading="Contents", level=1, text="\n".join(doc.title for doc, _ in chapters)),),
        record_kind="book",
        chapter_count=str(len(chapters)),
        catalogue_route="NLM LitArch OA",
        withheld_chapter_members=excluded,
    )
    return parent, chapters


async def acquire_books(corpus, fetch, options, source, limit):
    manifest = {book.accession.lower(): book for book in load_books() if book.source == source}
    corpus.discover(book.candidate() for book in manifest.values())
    states = ("failed", "quarantined") if options.command == "retry" else ("pending",)
    rows = corpus.entries(source, options.category, options.domain, limit, states)
    for row in rows:
        item = manifest.get(row["key"])
        if item is None:
            continue
        candidate = item.candidate()
        if corpus.owners(candidate.identifiers, candidate.url):
            corpus.transition(row, "duplicate", "existing_book_identity")
            continue
        data = None
        try:
            data = await fetch.get(item.download_url, HOST, PATH, max_body=item.limit_mib * MIB)
            document, chapters = book_records(item, data)
        except FetchError as exc:
            corpus.transition(row, "failed" if exc.retryable else "rejected", str(exc))
            continue
        except (KnowledgeError, ValidationError, UnicodeError) as exc:
            reason = str(exc) if isinstance(exc, KnowledgeError) else "invalid_bookshelf_schema"
            quarantine(corpus, row, candidate, data, reason)
            continue
        with corpus.write_batch():
            receipt = corpus.artifact(
                candidate.directory, "manifests", "json", canonical(item.model_dump(mode="json"))
            )
            corpus.accept(row, document, receipt, candidate.directory)
            accepted = corpus.item(candidate)
            if accepted["status"] != "normalized":
                continue
            for index, (chapter, xml) in enumerate(chapters, 1):
                raw = corpus.artifact(candidate.directory, "raw", "xml", xml)
                path = corpus.artifact(
                    candidate.directory,
                    "processed",
                    "jsonl",
                    canonical(chapter.model_dump(mode="json")) + b"\n",
                )
                corpus.db.execute(
                    "INSERT INTO book_chapters VALUES(?,?,?,?,?,?)",
                    (row["id"], accepted["current_hash"], index, chapter.document_id, raw, path),
                )
    return len(rows)
