"""Acquire the official versioned Health Topics archive and select permitted fields."""

import asyncio
import re
import stat
from datetime import date, datetime
from html import escape
from html.parser import HTMLParser
from io import BytesIO
from urllib.parse import urljoin
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile
from zlib import error as CompressionError

import httpx2 as httpx
from pydantic import ValidationError

from .documents import (
    Document,
    RelatedTopic,
    canonical,
    clean,
    content_hash,
    digest,
    english,
    html_sections,
    safe_xml,
)
from .registry import ATTRIBUTION, CATALOG, KnowledgeError, Source

MAX_ARCHIVE = 12 * 1024 * 1024
MAX_XML = 50 * 1024 * 1024
MAX_INDEX = 512 * 1024
MAX_TOPICS = 5_000
NORMALIZER_VERSION = 1
_ZIP_URL = re.compile(
    r"https://medlineplus\.gov/xml/mplus_topics_compressed_(\d{4}-\d{2}-\d{2})\.zip"
)
_TOPIC_URL = re.compile(r"https://medlineplus\.gov/[A-Za-z0-9_-]+\.html")
_TOPIC_ID = re.compile(r"[0-9]{1,15}")
_DTD = re.compile(
    r"^<!DOCTYPE\s+health-topics\s+PUBLIC\s+(['\"])-//NLM//DTD health-topics //EN\1"
    r"\s+(['\"])https://medlineplus\.gov/xml/mplus_topics\.dtd\2\s*>"
)
_RESTRICTED = re.compile(
    r"©|\b(?:all rights reserved|used (?:with|by) permission|licensed (?:content|material)|copyright\s+(?:\d{4}|notice))\b",
    re.I,
)
_SCOPED_FIELDS = frozenset(
    {"full-summary", "also-called", "related-topic", "group", "see-reference"}
)
_RIGHTS_FIELDS = frozenset({"license", "copyright", "rights", "rights-holder", "restrictions"})


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.archives: dict[date, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        link = dict(attrs).get("href") if tag == "a" else None
        if not link or any(char.isspace() for char in link):
            return
        url = urljoin(CATALOG, link)
        if match := _ZIP_URL.fullmatch(url):
            try:
                self.archives[date.fromisoformat(match[1])] = url
            except ValueError:
                pass


class MedlinePlus:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def _read(self, url: str, limit: int) -> bytes:
        if url != CATALOG and _ZIP_URL.fullmatch(url) is None:
            raise KnowledgeError("Acquisition attempted an unapproved MedlinePlus URL.")
        try:
            async with (
                asyncio.timeout(45),
                httpx.AsyncClient(
                    timeout=httpx.Timeout(12, connect=8),
                    follow_redirects=False,
                    trust_env=False,
                    transport=self._transport,
                    headers={
                        "Accept-Encoding": "identity",
                        "User-Agent": "EzCare-Core-Knowledge/0.2.2",
                    },
                ) as client,
                client.stream("GET", url) as response,
            ):
                if response.status_code != 200:
                    raise KnowledgeError(f"MedlinePlus returned HTTP {response.status_code}.")
                encoding = response.headers.get("content-encoding", "identity").lower()
                if encoding != "identity":
                    raise KnowledgeError("MedlinePlus returned an unsupported transport encoding.")
                raw_length = response.headers.get("content-length")
                if raw_length is not None and (
                    not re.fullmatch(r"[0-9]{1,10}", raw_length) or int(raw_length) > limit
                ):
                    raise KnowledgeError("MedlinePlus response exceeds the acquisition size limit.")
                data = bytearray()
                async for block in response.aiter_raw(chunk_size=65_536):
                    if len(data) + len(block) > limit:
                        raise KnowledgeError(
                            "MedlinePlus response exceeds the acquisition size limit."
                        )
                    data.extend(block)
                if raw_length is not None and len(data) != int(raw_length):
                    raise KnowledgeError("MedlinePlus response length did not match its header.")
        except (httpx.TimeoutException, TimeoutError):
            raise KnowledgeError("MedlinePlus acquisition timed out.") from None
        except httpx.RequestError:
            raise KnowledgeError("MedlinePlus could not be reached over HTTPS.") from None
        return bytes(data)

    async def releases(self) -> dict[date, str]:
        page = await self._read(CATALOG, MAX_INDEX)
        parser = _Links()
        try:
            parser.feed(page.decode("utf-8-sig"))
            parser.close()
        except ValueError:
            raise KnowledgeError("MedlinePlus returned an invalid catalog.") from None
        if not parser.archives:
            raise KnowledgeError("MedlinePlus catalog contains no supported archive links.")
        return parser.archives

    async def archive(self, url: str) -> bytes:
        if _ZIP_URL.fullmatch(url) is None:
            raise KnowledgeError("The archive URL is outside the approved acquisition scope.")
        return await self._read(url, MAX_ARCHIVE)


def archive_topics(data: bytes, published_on: date) -> list[ET.Element]:
    if not 0 < len(data) <= MAX_ARCHIVE:
        raise KnowledgeError("Archive size is outside the acquisition limit.")
    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) != 1:
                raise KnowledgeError("Expected one publisher XML file in the archive.")
            member = members[0]
            mode = stat.S_IFMT(member.external_attr >> 16)
            if (
                member.orig_filename != f"mplus_topics_{published_on.isoformat()}.xml"
                or member.is_dir()
                or mode not in {0, stat.S_IFREG}
                or member.flag_bits & 1
                or member.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
                or not 0 < member.file_size <= MAX_XML
                or member.file_size > 400 * max(member.compress_size, 1)
            ):
                raise KnowledgeError(
                    "Archive member name, type or size is outside the approved scope."
                )
            with archive.open(member) as stream:
                xml = stream.read(MAX_XML + 1)
            if len(xml) != member.file_size:
                raise KnowledgeError("Archive member length is inconsistent.")
    except KnowledgeError:
        raise
    except (BadZipFile, RuntimeError, OSError, EOFError, ValueError, CompressionError):
        raise KnowledgeError("The downloaded archive failed integrity validation.") from None

    root = safe_xml(xml, publisher_dtd=_DTD)
    generated = root.get("date-generated") or root.get("dategenerated") or ""
    try:
        date_matches = (
            datetime.strptime(generated.split(" ", 1)[0], "%m/%d/%Y").date() == published_on
        )
    except ValueError:
        date_matches = False
    if (
        root.tag != "health-topics"
        or not date_matches
        or not 0 < len(root) <= MAX_TOPICS
        or root.get("total") != str(len(root))
        or any(node.tag != "health-topic" for node in root)
    ):
        raise KnowledgeError(
            "The XML snapshot date, document count or schema does not match the publisher archive."
        )
    return list(root)


def record_key(topic: ET.Element) -> tuple[str, str]:
    upstream_id = topic.get("id", "")
    if not _TOPIC_ID.fullmatch(upstream_id):
        raise KnowledgeError("Topic identifier is missing or malformed.")
    fields = [
        ET.tostring(child, encoding="unicode").rstrip()
        for child in topic
        if child.tag in _SCOPED_FIELDS | _RIGHTS_FIELDS
    ]
    metadata = {
        name: topic.get(name) for name in ("id", "title", "url", "language", "date-created")
    }
    return upstream_id, digest(
        canonical(
            [
                NORMALIZER_VERSION,
                metadata,
                fields,
                sorted(_RIGHTS_FIELDS.intersection(topic.attrib)),
            ]
        )
    )


def eligible_language(topic: ET.Element) -> bool:
    return english(topic.get("language"))


def normalize(
    topic: ET.Element, source: Source, version: str, upstream_id: str, fingerprint: str
) -> Document:
    url = topic.get("url", "")
    if not _TOPIC_URL.fullmatch(url) or not eligible_language(topic):
        raise KnowledgeError("Topic URL or language is outside the approved scope.")
    summary = topic.find("full-summary")
    if summary is None or len(topic.findall("full-summary")) != 1:
        raise KnowledgeError("Topic is missing a single publisher summary.")
    summary_text = "".join(summary.itertext())
    if (
        any(node.tag in _RIGHTS_FIELDS for node in topic)
        or _RIGHTS_FIELDS.intersection(topic.attrib)
        or any(node.tag in _RIGHTS_FIELDS for node in summary.iter())
        or _RESTRICTED.search(summary_text)
    ):
        raise KnowledgeError("A rights notice requires manual review.")
    if len(summary_text) > 200_000:
        raise KnowledgeError("Topic summary exceeds the text limit.")
    markup = summary.text or ""
    if len(summary):
        markup = escape(markup) + "".join(
            ET.tostring(child, encoding="unicode", method="html") for child in summary
        )
    try:
        sections = html_sections(markup)
        if not any(section.text for section in sections):
            raise KnowledgeError("Topic summary has no extractable text.")
        title = clean(topic.get("title", ""))
        aliases = tuple(
            dict.fromkeys(
                alias
                for node in topic
                if node.tag in {"also-called", "see-reference"}
                if (alias := clean("".join(node.itertext())))
            )
        )
        related = tuple(
            RelatedTopic(
                document_id=f"{source.id}:{node.get('id')}",
                title=clean("".join(node.itertext())),
                source_url=node.get("url"),
            )
            for node in topic.findall("related-topic")
            if _TOPIC_ID.fullmatch(node.get("id", "")) and _TOPIC_URL.fullmatch(node.get("url", ""))
        )
        created = topic.get("date-created")
        return Document(
            document_id=f"{source.id}:{upstream_id}",
            source_id=source.id,
            source_version=version,
            title=title,
            sections=sections,
            language="en",
            source_url=url,
            publisher=source.publisher,
            published_on=datetime.strptime(created, "%m/%d/%Y").date() if created else None,
            jurisdiction=source.jurisdiction,
            license_id=source.license_id,
            policy_url=source.policy_url,
            attribution=ATTRIBUTION,
            audience=source.audience,
            synonyms=aliases,
            related_topics=related,
            source_record_sha256=fingerprint,
            content_sha256=content_hash(title, sections),
            source_metadata={
                "upstream_id": upstream_id,
                "groups": [clean(node.text or "") for node in topic.findall("group")],
            },
        )
    except ValidationError:
        raise KnowledgeError("Topic fields fail normalized document validation.") from None
    except ValueError as exc:
        if isinstance(exc, KnowledgeError):
            raise
        raise KnowledgeError("Topic publication metadata is malformed.") from None
