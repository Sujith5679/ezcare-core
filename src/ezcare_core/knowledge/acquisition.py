"""Bound HTTPS fetches and NLM's official bulk, index and article formats."""

import asyncio
import re
from collections import defaultdict
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET

import httpx2 as httpx

from .corpus import ARTIFACT_LIMIT, BudgetError, Candidate, record
from .documents import ParsedText, Section, _HTMLText, clean, digest, english, safe_xml
from .registry import ATTRIBUTION, KnowledgeError

NLM = "https://medlineplus.gov"
NLM_POLICY = f"{NLM}/about/using/usingcontent/"
GENETICS = "medlineplus_genetics"
TESTS = "medlineplus_medical_tests"
GENETICS_BULK = f"{NLM}/download/ghr-summaries.xml"
GENETICS_INDEX = f"{NLM}/download/TopicIndex.xml"
TESTS_INDEX = f"{NLM}/lab-tests/"
NLM_HOST = "medlineplus.gov"
XML_NS = "http://www.w3.org/XML/1998/namespace"
GENETICS_CATEGORIES = {
    "health-condition-summary": ("conditions", r"/genetics/condition/[a-z0-9-]+/?"),
    "gene-summary": ("genes", r"/genetics/gene/[a-z0-9-]+/?"),
    "chromosome-summary": ("chromosomes", r"/genetics/chromosome/[a-z0-9-]+/?"),
    "mtdna-summary": ("mitochondrial_dna", r"/genetics/chromosome/mitochondrial-dna/?"),
}
EDUCATION = r"/genetics/understanding/[a-z0-9-]+/[a-z0-9-]+/?"
TEST = r"/lab-tests/[a-z0-9-]+/?"
URL_HOSTS = {
    NLM_HOST,
    "www.ebi.ac.uk",
    "pmc-oa-opendata.s3.amazonaws.com",
    "eutils.ncbi.nlm.nih.gov",
    "www.nhm.gov.in",
    "nhm.gov.in",
    "www.icmr.gov.in",
    "stw.icmr.org.in",
    "www.mohfw.gov.in",
    "www.cheb.mohfw.gov.in",
    "ncvbdc.mohfw.gov.in",
    "www.who.int",
    "iris.who.int",
    "cdn.who.int",
    "stacks.cdc.gov",
    "www.cdc.gov",
    "ftp.ncbi.nlm.nih.gov",
    "www.niddk.nih.gov",
    "www.cancer.gov",
    "www.nhlbi.nih.gov",
    "www.nimh.nih.gov",
    "www.niams.nih.gov",
    "www.nei.nih.gov",
    "www.orphadata.com",
}
_VOID = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


class FetchError(KnowledgeError):
    def __init__(self, reason: str, *, retryable: bool = False) -> None:
        self.retryable = retryable
        super().__init__(reason)


def trusted_url(url: str, host: str, pattern: str) -> bool:
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    return (
        parts.scheme == "https"
        and parts.netloc == host
        and not parts.fragment
        and not any(char.isspace() for char in url)
        and bool(re.fullmatch(pattern, parts.path))
    )


def retry_after(value: str | None) -> float:
    if not value:
        return 0
    if value.isascii() and value.isdecimal() and len(value) <= 10:
        return float(value)
    try:
        parsed = parsedate_to_datetime(value)
        return max(0.0, (parsed - datetime.now(UTC)).total_seconds())
    except (ValueError, OverflowError, TypeError):
        return 0


class Fetcher:
    def __init__(
        self,
        client: httpx.AsyncClient,
        *,
        max_bytes: int,
        max_requests: int,
        concurrency: int,
        deadline: float | None = None,
    ) -> None:
        self.client = client
        self.max_bytes = max_bytes
        self.max_requests = max_requests
        self.transferred = self.requests = 0
        self.slots = asyncio.Semaphore(concurrency)
        self.pace = defaultdict(asyncio.Lock)
        self.next_allowed: dict[str, float] = {}
        self.deadline = deadline

    async def _pace(self, host: str) -> None:
        interval = {
            NLM_HOST: 0.5,
            "www.ebi.ac.uk": 0.35,
            "eutils.ncbi.nlm.nih.gov": 0.35,
            "ftp.ncbi.nlm.nih.gov": 1,
            "www.niddk.nih.gov": 0.8,
            "www.cancer.gov": 0.8,
            "www.nhlbi.nih.gov": 0.8,
            "www.nimh.nih.gov": 0.8,
            "www.niams.nih.gov": 0.8,
            "www.nei.nih.gov": 0.8,
            "pmc-oa-opendata.s3.amazonaws.com": 0.075,
        }.get(host, 0.15)
        async with self.pace[host]:
            delay = max(0, self.next_allowed.get(host, 0) - monotonic())
            if delay > 30:
                raise FetchError("publisher_retry_after_exceeds_batch_window", retryable=True)
            await asyncio.sleep(delay)
            self.next_allowed[host] = monotonic() + interval

    async def get(self, url: str, host: str, path: str, *, max_body: int = ARTIFACT_LIMIT) -> bytes:
        if host not in URL_HOSTS or not trusted_url(url, host, path):
            raise FetchError("unapproved_url")
        async with self.slots:
            for attempt in range(3):
                if self.deadline is not None and monotonic() >= self.deadline:
                    raise BudgetError("Configured acquisition time limit reached.")
                await self._pace(host)
                if self.deadline is not None and monotonic() >= self.deadline:
                    raise BudgetError("Configured acquisition time limit reached.")
                if self.requests >= self.max_requests or self.transferred >= self.max_bytes:
                    raise BudgetError("Configured request or transfer limit reached.")
                self.requests += 1
                try:
                    return await self._receive(url, max_body)
                except (httpx.TransportError, TimeoutError):
                    error = FetchError("publisher_transport_error", retryable=True)
                    delay = 2**attempt
                    if attempt < 2:
                        await asyncio.sleep(delay)
                    continue
                except FetchError as exc:
                    error = exc
                    delay = getattr(exc, "delay", 0) or 2**attempt
                if error.retryable:
                    self.next_allowed[host] = max(
                        self.next_allowed.get(host, 0), monotonic() + delay
                    )
                if not error.retryable or attempt == 2 or delay > 30:
                    raise error
            raise error

    async def _receive(self, url: str, max_body: int) -> bytes:
        async with asyncio.timeout(35), self.client.stream("GET", url) as response:
            if response.status_code != 200:
                error = FetchError(
                    f"publisher_http_{response.status_code}",
                    retryable=response.status_code in {408, 429, 500, 502, 503, 504},
                )
                error.delay = retry_after(response.headers.get("Retry-After"))
                raise error
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise FetchError("unexpected_http_compression")
            length = response.headers.get("content-length", "")
            if length and (not length.isdecimal() or len(length) > 10 or int(length) > max_body):
                raise FetchError("publisher_object_too_large")
            body = bytearray()
            async for chunk in response.aiter_raw(chunk_size=64 * 1024):
                self.transferred += len(chunk)
                if self.transferred > self.max_bytes:
                    raise BudgetError("Configured transfer limit reached.")
                if len(body) + len(chunk) > max_body:
                    raise FetchError("publisher_object_too_large")
                body.extend(chunk)
            if not body:
                raise FetchError("empty_publisher_object")
            return bytes(body)


def local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def element_text(node: ET.Element | None) -> str:
    return clean("".join(node.itertext())) if node is not None else ""


def genetics_records(data: bytes):
    root = safe_xml(data)
    if local_name(root.tag) != "summaries" or len(root) > 20_000:
        raise KnowledgeError("Invalid MedlinePlus Genetics bulk root.")
    for node in root:
        source = GENETICS_CATEGORIES.get(local_name(node.tag))
        if source is None:
            raise KnowledgeError("The Genetics bulk collection has an unknown record type.")
        category, path = source
        ns = node.tag[: node.tag.rfind("}") + 1]
        url = element_text(node.find(f"{ns}ghr-page"))
        key = node.get("id", "")
        if (
            not trusted_url(url, NLM_HOST, path)
            or urlsplit(url).query
            or not re.fullmatch(r"[0-9]{1,16}", key)
        ):
            raise KnowledgeError("The Genetics index contains an invalid canonical identity.")
        yield (
            Candidate(
                source=GENETICS,
                directory=f"medlineplus/genetics/{category}",
                category=category,
                key=f"{category}-{key}",
                url=url.rstrip("/") + "/",
                domain="genetics_and_rare_diseases",
            ),
            node,
            ns,
        )


def _paragraphs(nodes: list[ET.Element]) -> str:
    return "\n".join(text for node in nodes if (text := element_text(node)))


def genetics_document(candidate, node, ns):
    if not english(node.get(f"{{{XML_NS}}}lang", "en")):
        raise KnowledgeError("non_english_document")
    title = element_text(node.find(f"{ns}name"))
    symbol = element_text(node.find(f"{ns}gene-symbol"))
    if symbol and symbol.casefold() != title.casefold():
        title = f"{symbol} ({title})"
    sections = []
    flags = set()
    for block in node.findall(f"{ns}text-list/{ns}text"):
        role = element_text(block.find(f"{ns}text-role"))
        body = block.find(f"{ns}html")
        if body is None:
            continue
        if any(local_name(child.tag) in {"img", "figure", "table", "svg"} for child in body.iter()):
            flags.add("non_text_elements_requires_review")
        text = _paragraphs(list(body))
        if text:
            sections.append(
                Section(heading=role.replace("-", " ").title() or None, level=2, text=text)
            )
    # Publisher references are citations. External pages and credited illustrations are never fetched.
    refs = [element_text(child) for child in node.iter() if local_name(child.tag) == "citation"]
    if refs:
        sections.append(Section(heading="References", level=2, text="\n".join(refs)))
    revised = element_text(node.find(f"{ns}reviewed"))
    published = element_text(node.find(f"{ns}published"))
    metadata = {
        "publisher_reviewed": revised,
        "source_record_sha256": digest(ET.tostring(node, encoding="utf-8")),
        "synonyms": [element_text(n) for n in node.findall(f"{ns}synonym-list/{ns}synonym")],
        "controlled_vocabulary": [
            ":".join(filter(None, [key.get("db", ""), element_text(key)]))
            for key in node.findall(f"{ns}db-key-list/{ns}db-key")
        ],
    }
    parsed = ParsedText(
        title=title,
        language="en",
        sections=tuple(sections),
        published_on=published or None,
        revised_on=revised if len(revised) == 10 else None,
    )
    return nlm_record(candidate, parsed, flags=tuple(sorted(flags)), source_metadata=metadata)


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.links.add(urljoin(TESTS_INDEX, href))


def nlm_links(source: str, data: bytes) -> list[Candidate]:
    if source == GENETICS:
        root = safe_xml(data)
        if local_name(root.tag) != "genetics_home_reference_topic_list":
            raise KnowledgeError("Invalid Genetics topic index.")
        urls = {element_text(node) for node in root.iter() if local_name(node.tag) == "url"}
        pattern, category, directory, domain = (
            EDUCATION,
            "educational_content",
            "medlineplus/genetics/educational_content",
            "genetics_and_rare_diseases",
        )
    else:
        index = Links()
        index.feed(data.decode("utf-8"))
        urls = index.links
        pattern, category, directory, domain = (
            TEST,
            "medical_tests",
            "medlineplus/medical_tests",
            "diagnostics_and_laboratory_tests",
        )
    return [
        Candidate(
            source=source,
            directory=directory,
            category=category,
            key="-".join(urlsplit(url).path.strip("/").split("/")[-2:]),
            url=url,
            domain=domain,
        )
        for url in sorted(
            {
                raw.rstrip("/") + "/"
                for raw in urls
                if trusted_url(raw, NLM_HOST, pattern) and not urlsplit(raw).query
            }
        )
    ]


class NlmArticle(HTMLParser):
    """Collect only the NLM article's main text, title and explicit test notice."""

    def __init__(self):
        super().__init__()
        self.text = _HTMLText()
        self.stack: list[tuple[str, str | None]] = []
        self.scope: str | None = None
        self.title: list[str] = []
        self.updated: list[str] = []
        self.lang = None
        self.canonical_url = None
        self.article_seen = False
        self.visual = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = set((attr.get("class") or "").split())
        if tag == "html":
            self.lang = attr.get("lang")
        if tag == "link" and attr.get("rel") == "canonical":
            self.canonical_url = attr.get("href")
        previous = self.scope
        if not previous:
            if tag == "h1":
                self.scope = "title"
            elif attr.get("id") == "lastupdate":
                self.scope = "updated"
            elif "main" in classes or "lt-disclaimer" in classes:
                self.scope = "body"
                self.article_seen = True
        if tag not in _VOID:
            self.stack.append((tag, previous))
            if len(self.stack) > 192:
                raise KnowledgeError("HTML nesting exceeds the parser limit.")
        if self.scope == "body":
            if tag in {"img", "figure", "table", "svg"} or "image-modal" in classes:
                self.visual = True
            self.text.handle_starttag(tag, attrs)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.scope == "body":
            self.text.handle_endtag(tag)
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                self.scope = self.stack[index][1]
                del self.stack[index:]
                break

    def handle_data(self, data):
        if self.scope == "body":
            self.text.handle_data(data)
        elif self.scope == "title":
            self.title.append(data)
        elif self.scope == "updated":
            self.updated.append(data)


def nlm_html(candidate: Candidate, data: bytes):
    article = NlmArticle()
    article.feed(data.decode("utf-8"))
    article.close()
    article.text.flush()
    if not english(article.lang) or not article.article_seen or not article.text.sections:
        raise KnowledgeError("NLM article is missing the expected English content boundary.")
    if article.canonical_url and article.canonical_url.rstrip("/") != candidate.url.rstrip("/"):
        raise KnowledgeError("NLM article canonical URL does not match the official index.")
    raw_date = clean("".join(article.updated))
    revised = None
    if raw_date.startswith("Last updated "):
        try:
            revised = datetime.strptime(raw_date.removeprefix("Last updated "), "%B %d, %Y").date()
        except ValueError:
            pass
    title = clean("".join(article.title))
    parsed = ParsedText(
        title=title, sections=tuple(article.text.sections), language="en", revised_on=revised
    )
    return nlm_record(
        candidate,
        parsed,
        flags=("non_text_elements_requires_review",) if article.visual else (),
        source_metadata={"publisher_revision_label": raw_date},
    )


def nlm_record(candidate, parsed, **details):
    is_test = candidate.source == TESTS
    return record(
        candidate,
        parsed,
        publisher="U.S. National Library of Medicine",
        jurisdiction="US",
        license_id="nlm_us_public_domain_test_information"
        if is_test
        else "nlm_us_public_domain_summaries",
        license_url=NLM_POLICY,
        attribution=ATTRIBUTION,
        redistribution="NLM-authored text; attribute NLM; review rights in destination jurisdictions",
        publication_type="patient_education",
        audience="patients and public",
        **details,
    )
