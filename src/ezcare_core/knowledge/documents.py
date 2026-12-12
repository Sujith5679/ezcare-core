"""Small text parsers and the normalized document schema."""

import json
import re
import unicodedata
from datetime import date
from hashlib import sha256
from html.parser import HTMLParser
from io import BytesIO
from typing import Annotated, Literal
from xml.etree import ElementTree as ET

from pydantic import Field, ValidationError
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from pypdf.generic import Destination

from .registry import KnowledgeError, Model

MAX_DOCUMENT_BYTES = 8 * 1024 * 1024
MAX_TEXT = 200_000
HexDigest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


def digest(value: bytes) -> str:
    return sha256(value).hexdigest()


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def clean(value: str) -> str:
    clean_text = unicodedata.normalize("NFC", value)
    return " ".join(clean_text.split())


class Section(Model):
    heading: str | None = Field(default=None, max_length=500)
    level: int = Field(default=0, ge=0, le=6)
    text: str = Field(max_length=MAX_TEXT)


class ParsedText(Model):
    title: str = Field(min_length=1, max_length=500)
    language: str
    sections: tuple[Section, ...] = Field(min_length=1, max_length=500)
    published_on: date | None = None
    revised_on: date | None = None


class RelatedTopic(Model):
    document_id: str
    title: str
    source_url: str


class Document(ParsedText):
    schema_version: Literal[1] = 1
    document_id: str
    source_id: str
    source_version: str
    source_url: str
    publisher: str
    jurisdiction: str
    license_id: str
    policy_url: str
    attribution: str
    audience: str
    synonyms: tuple[str, ...] = ()
    related_topics: tuple[RelatedTopic, ...] = ()
    source_metadata: dict[str, str | list[str]] = Field(default_factory=dict)
    review_status: Literal["pending_clinical_review"] = "pending_clinical_review"
    content_sha256: HexDigest
    source_record_sha256: HexDigest


def content_hash(title: str, sections: tuple[Section, ...]) -> str:
    return digest(canonical([title, [part.model_dump() for part in sections]]))


_HEADING = re.compile(r"h[1-6]")
_IGNORED = {
    "head",
    "script",
    "style",
    "svg",
    "math",
    "template",
    "iframe",
    "object",
    "noscript",
    "nav",
    "footer",
    "form",
}
_BLOCKS = {"p", "li", "br", "div", "tr", "section", "article", "dd", "dt", "blockquote"}


class _HTMLText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.language: str | None = None
        self.heading: str | None = None
        self.level = 0
        self.heading_level = 0
        self.parts: list[str] = []
        self.title = ""
        self.in_title = False
        self.hidden: list[str] = []
        self.sections: list[Section] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title" and self.hidden == ["head"]:
            self.in_title = True
        if tag in _IGNORED:
            self.hidden.append(tag)
        if self.hidden:
            return
        if tag == "html":
            self.language = dict(attrs).get("lang")
        if _HEADING.fullmatch(tag):
            self.flush()
            self.heading_level = int(tag[1])
        elif tag in _BLOCKS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if self.hidden:
            if tag == self.hidden[-1]:
                self.hidden.pop()
            return
        if _HEADING.fullmatch(tag) and self.heading_level:
            self.heading = clean("".join(self.parts)) or None
            self.level = self.heading_level
            self.parts.clear()
            self.heading_level = 0
        elif tag in _BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title += data
        if not self.hidden:
            self.parts.append(data)

    def flush(self) -> None:
        lines = (clean(line) for line in "".join(self.parts).splitlines())
        text = "\n".join(line for line in lines if line)
        if text or self.heading:
            self.sections.append(Section(heading=self.heading, level=self.level, text=text))
        self.parts.clear()
        self.heading = None
        self.level = 0


def _html(value: str) -> _HTMLText:
    parser = _HTMLText()
    parser.feed(value)
    parser.close()
    parser.flush()
    return parser


def html_sections(value: str) -> tuple[Section, ...]:
    return tuple(_html(value).sections)


_XML_DECLARATION = re.compile(r"^\s*<\?xml\s+[^?]*\?>")
_UNSAFE_XML = re.compile(r"<!\s*(?:DOCTYPE|ENTITY)\b", re.I)


def safe_xml(data: bytes, *, publisher_dtd: re.Pattern[str] | None = None) -> ET.Element:
    try:
        value = data.decode("utf-8-sig")
        value = _XML_DECLARATION.sub("", value, count=1).lstrip()
        if publisher_dtd is not None:
            value = publisher_dtd.sub("", value, count=1)
        if _UNSAFE_XML.search(value) or "\x00" in value:
            raise KnowledgeError("XML declarations with DTDs or entities are prohibited.")
        return ET.fromstring(value)
    except (UnicodeError, ET.ParseError, RecursionError):
        raise KnowledgeError("Invalid UTF-8 XML document.") from None


def english(value: str | None) -> bool:
    return value is not None and value.casefold().split("-", 1)[0] in {"en", "english"}


def _pdf(
    data: bytes,
    language: str | None,
    pages: tuple[int, int] | None,
    reviewed_pdf: bool,
    skip_outline: bool = False,
) -> ParsedText:
    reader = PdfReader(BytesIO(data), strict=True)
    if reader.is_encrypted:
        raise KnowledgeError("Encrypted PDFs are outside the text parser scope.")
    root = reader.root_object
    names = root.get("/Names")
    form = root.get("/AcroForm")
    action = root.get("/OpenAction")
    has_form = form is not None
    has_action = action is not None
    if reviewed_pdf:
        if has_form:
            form = form.get_object()
            has_form = bool(form.get("/Fields")) or "/XFA" in form or "/CO" in form or "/AA" in form
        if has_action:
            action = action.get_object()
            has_action = (
                not isinstance(action, dict)
                or set(action) != {"/D", "/S"}
                or action.get("/S") != "/GoTo"
            )
    if (
        has_action
        or "/AA" in root
        or has_form
        or (
            names is not None
            and any(key in names.get_object() for key in ("/JavaScript", "/EmbeddedFiles"))
        )
    ):
        raise KnowledgeError("PDFs with interactive actions or attachments are outside scope.")
    if not 1 <= len(reader.pages) <= 100:
        raise KnowledgeError("PDF page count is outside the text parser limit.")
    if not english(root.get("/Lang", language)):
        raise KnowledgeError("The PDF requires verified English language metadata.")
    page_titles = {}
    for heading in () if reviewed_pdf and skip_outline else reader.outline:
        if isinstance(heading, Destination) and heading.title:
            page = reader.get_destination_page_number(heading)
            if page is not None and page >= 0:
                page_titles.setdefault(page + 1, clean(heading.title))
    sections = []
    for number, page in enumerate(reader.pages, 1):
        if reviewed_pdf:
            if "/AA" in page:
                raise KnowledgeError("PDF page actions are outside the text parser scope.")
            for reference in page.get("/Annots", ()):
                annotation = reference.get_object()
                action = annotation.get("/A")
                if (
                    "/AA" in annotation
                    or annotation.get("/Subtype")
                    in {"/FileAttachment", "/RichMedia", "/Widget", "/Screen", "/Movie", "/Sound"}
                    or (
                        action is not None
                        and (
                            action.get_object().get("/S") not in {"/URI", "/GoTo"}
                            or "/Next" in action.get_object()
                        )
                    )
                ):
                    raise KnowledgeError(
                        "PDF interactive content is outside the text parser scope."
                    )
        if pages is not None and not pages[0] <= number <= pages[1]:
            continue
        stream = page.get_contents()
        if stream is not None and len(stream.get_data()) > MAX_DOCUMENT_BYTES:
            raise KnowledgeError("Decoded PDF page exceeds the text parser limit.")
        text = "\n".join(line for raw in page.extract_text().splitlines() if (line := clean(raw)))
        if text:
            sections.append(
                Section(heading=page_titles.get(number) or f"Page {number}", level=1, text=text)
            )
    if not sections:
        raise KnowledgeError("PDF has no extractable text. OCR is outside scope.")
    return ParsedText(
        title=clean((reader.metadata and reader.metadata.title) or "PDF document"),
        language="en",
        sections=tuple(sections),
    )


def parse_document(
    data: bytes,
    format: str,
    *,
    language: str | None = None,
    reviewed_pdf: bool = False,
    pdf_pages: tuple[int, int] | None = None,
    skip_pdf_outline: bool = False,
) -> ParsedText:
    """Parse an already scoped document. Callers own provenance and rights approval."""
    byte_limit = 12 * 1024**2 if format == "pdf" and reviewed_pdf else MAX_DOCUMENT_BYTES
    if not 0 < len(data) <= byte_limit:
        raise KnowledgeError("Document size is outside the parser limit.")
    try:
        if format == "xml":
            root = safe_xml(data)
            if root.tag != "document":
                raise KnowledgeError("Unsupported XML document shape.")
            parsed = ParsedText(
                title=clean(root.findtext("title", "")),
                language=root.get("language") or language or "",
                sections=tuple(
                    Section(
                        heading=node.get("heading"),
                        level=int(node.get("level", "0")),
                        text=clean("".join(node.itertext())),
                    )
                    for node in root.findall("section")
                ),
                published_on=root.get("published-on"),
                revised_on=root.get("revised-on"),
            )
        elif format == "json":
            parsed = ParsedText.model_validate_json(data)
            parsed = parsed.model_copy(
                update={
                    "title": clean(parsed.title),
                    "sections": tuple(
                        section.model_copy(
                            update={
                                "heading": clean(section.heading) or None
                                if section.heading
                                else None,
                                "text": clean(section.text),
                            }
                        )
                        for section in parsed.sections
                    ),
                }
            )
        elif format == "html":
            html = _html(data.decode("utf-8-sig"))
            title = clean(
                html.title or next((part.heading for part in html.sections if part.heading), "")
            )
            parsed = ParsedText(
                title=title, language=html.language or language or "", sections=tuple(html.sections)
            )
        elif format == "pdf":
            parsed = _pdf(data, language, pdf_pages, reviewed_pdf, skip_pdf_outline)
        else:
            raise KnowledgeError("Unsupported document format.")
        if not english(parsed.language):
            raise KnowledgeError("This dataset parser accepts verified English text only.")
        if (
            not parsed.title
            or not any(part.text for part in parsed.sections)
            or sum(len(part.text) for part in parsed.sections) > MAX_TEXT
        ):
            raise KnowledgeError("Document text is empty or exceeds the parser limit.")
        return parsed.model_copy(update={"language": "en"})
    except KnowledgeError:
        raise
    except (
        ValidationError,
        PyPdfError,
        ValueError,
        AttributeError,
        TypeError,
        KeyError,
        OSError,
        RecursionError,
        OverflowError,
    ):
        raise KnowledgeError("The document is malformed or outside parser limits.") from None
