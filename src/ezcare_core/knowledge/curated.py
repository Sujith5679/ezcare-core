"""Manifest-only acquisition for individually reviewed publisher items."""

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import urlsplit

from pydantic import Field, ValidationError

from .acquisition import FetchError, NlmArticle, trusted_url
from .corpus import Candidate, quarantine, record
from .documents import HexDigest, ParsedText, digest, english, parse_document
from .registry import GOVERNMENT_TEXT, PROJECT_ROOT, KnowledgeError, Model, component
from .research import PRIVATE_PATIENT_MARKER


@dataclass(frozen=True)
class CuratedPolicy:
    hosts: frozenset[str]
    categories: frozenset[str]
    licenses: frozenset[str]


POLICIES = {
    **{
        key: CuratedPolicy(
            frozenset({urlsplit(official).hostname}),
            frozenset(
                {"patient_education", "diseases", "diagnostic_information", "disease_reference"}
            ),
            frozenset({f"{key}_agency_text"}),
        )
        for key, (official, _, _) in GOVERNMENT_TEXT.items()
    },
    "icmr_treatment_workflows": CuratedPolicy(
        frozenset({"www.icmr.gov.in", "stw.icmr.org.in"}),
        frozenset({"treatment_workflows"}),
        frozenset({"india_attributed_faithful", "india_item_permission"}),
    ),
    "icmr_clinical_guidelines": CuratedPolicy(
        frozenset({"www.icmr.gov.in"}),
        frozenset({"clinical_guidelines"}),
        frozenset({"india_attributed_faithful", "india_item_permission"}),
    ),
    "mohfw": CuratedPolicy(
        frozenset({"www.mohfw.gov.in", "www.cheb.mohfw.gov.in"}),
        frozenset({"guidelines", "public_health"}),
        frozenset({"india_attributed_faithful", "india_free_distribution"}),
    ),
    "nhm": CuratedPolicy(
        frozenset({"www.nhm.gov.in", "nhm.gov.in"}),
        frozenset({"guidelines", "health_programmes"}),
        frozenset({"india_attributed_faithful", "india_free_distribution"}),
    ),
    "ncvbdc": CuratedPolicy(
        frozenset({"ncvbdc.mohfw.gov.in"}),
        frozenset({"disease_guidelines", "prevention"}),
        frozenset({"india_attributed_faithful", "india_item_permission"}),
    ),
    "who": CuratedPolicy(
        frozenset({"www.who.int", "iris.who.int", "cdn.who.int"}),
        frozenset({"clinical_guidelines", "disease_reference", "public_health"}),
        frozenset({"cc_by_nc_sa_3_0_igo", "cc_by_3_0_igo"}),
    ),
    "cdc": CuratedPolicy(
        frozenset({"stacks.cdc.gov", "www.cdc.gov"}),
        frozenset({"disease_reference", "prevention", "public_health"}),
        frozenset({"us_public_domain_cdc"}),
    ),
}


class CuratedItem(Model):
    source: str
    key: str
    category: str
    domain: str
    title: str
    publisher: str
    audience: str
    jurisdiction: str
    publication_type: str
    published_on: date | None = None
    revised_on: date | None = None
    url: str
    download_url: str
    rights_url: str
    rights_evidence: str = Field(min_length=15)
    license_id: str
    redistribution: str
    format: str
    sha256: HexDigest
    html_scope: str | None = None
    pdf_first_page: int = Field(default=1, ge=1, le=100)
    pdf_last_page: int | None = Field(default=None, ge=1, le=100)
    skip_pdf_outline: bool = False
    keep_raw: bool = True
    visual_review: bool = True
    identifiers: dict[str, str] = Field(default_factory=dict)
    publisher_revision_label: str = ""

    def candidate(self) -> Candidate:
        root = self.source.split("_")[0] if self.source.startswith("icmr_") else self.source
        if self.source in GOVERNMENT_TEXT:
            root = GOVERNMENT_TEXT[self.source][2]
        directory = f"{root}/{self.category}"
        if self.license_id in {"cc_by_nc_sa_3_0_igo", "india_free_distribution"}:
            directory += f"/{self.license_id}"
        return Candidate(
            source=self.source,
            directory=directory,
            category=self.category,
            key=self.key,
            url=self.url,
            identifiers=self.identifiers,
            domain=self.domain,
        )


def check_item(item: CuratedItem) -> CuratedItem:
    policy = POLICIES.get(item.source)
    component(item.key)
    component(item.domain)
    if (
        policy is None
        or item.category not in policy.categories
        or item.license_id not in policy.licenses
        or not item.redistribution
        or item.format not in {"pdf", "html"}
        or (item.format == "html" and not item.html_scope)
        or (item.pdf_last_page is not None and item.pdf_last_page < item.pdf_first_page)
    ):
        raise KnowledgeError(
            "The curated manifest entry is outside its registered rights or extraction scope."
        )
    for url in (item.url, item.download_url, item.rights_url):
        parsed = urlsplit(url)
        if parsed.hostname not in policy.hosts or not trusted_url(
            url, parsed.hostname, r"/[A-Za-z0-9/_\-.%]*"
        ):
            raise KnowledgeError("A curated manifest URL is outside its approved publisher.")
    path = urlsplit(item.download_url).path
    official_who_bitstream = item.source == "who" and re.fullmatch(
        r"/server/api/core/bitstreams/[a-f0-9-]{36}/content", path
    )
    if item.format == "pdf" and not path.lower().endswith(".pdf") and not official_who_bitstream:
        raise KnowledgeError("The curated item must point to the reviewed PDF.")
    if item.source in GOVERNMENT_TEXT and (
        item.format != "html"
        or item.keep_raw
        or item.rights_url != GOVERNMENT_TEXT[item.source][1]
        or item.url != item.download_url
        or urlsplit(item.url).query
    ):
        raise KnowledgeError(
            "Agency cohorts permit exact reviewed text and provenance receipts only."
        )
    return item


def load_manifest() -> tuple[CuratedItem, ...]:
    import json

    try:
        path = PROJECT_ROOT / "data" / "registry" / "curated-items.json"
        payload = json.loads(path.read_bytes())
        if payload["schema_version"] != 1 or len(payload["items"]) > 10_000:
            raise ValueError
        entries = tuple(check_item(CuratedItem.model_validate(entry)) for entry in payload["items"])
        if len(entries) != len({(item.source, item.key) for item in entries}):
            raise ValueError
        return entries
    except (OSError, ValueError, KeyError, TypeError, ValidationError):
        raise KnowledgeError("The tracked curated manifest failed validation.") from None


class ScopedArticle(NlmArticle):
    def __init__(self, selector: str, *, agency_text=False):
        super().__init__()
        self.selector = selector
        self.agency_text = agency_text
        self.skipped = []

    def handle_starttag(self, tag, attrs):
        from .acquisition import _VOID

        if self.agency_text and (
            self.skipped or tag in {"figure", "picture", "svg", "video", "audio"}
        ):
            if tag not in _VOID:
                self.skipped.append(tag)
            return
        attr = dict(attrs)
        classes = (attr.get("class") or "").split()
        # The checked manifest pins the original response and the extraction container.
        scoped = self.selector in classes or attr.get("id") == self.selector
        translated = [(key, value) for key, value in attrs if key != "class"]
        translated.append(("class", "main" if scoped else ""))
        super().handle_starttag(tag, translated)

    def handle_endtag(self, tag):
        if self.skipped:
            if tag == self.skipped[-1]:
                self.skipped.pop()
            return
        super().handle_endtag(tag)

    def handle_data(self, data):
        if not self.skipped:
            super().handle_data(data)


def curated_document(item: CuratedItem, data: bytes):
    if digest(data) != item.sha256:
        raise KnowledgeError("reviewed_publisher_artifact_changed")
    if item.format == "pdf":
        if not data.startswith(b"%PDF-"):
            raise KnowledgeError("The reviewed publisher object is not a PDF.")
        parsed = parse_document(
            data,
            "pdf",
            language="en",
            reviewed_pdf=True,
            pdf_pages=(item.pdf_first_page, item.pdf_last_page or 100),
            skip_pdf_outline=item.skip_pdf_outline,
        )
    else:
        agency = item.source in GOVERNMENT_TEXT
        article = ScopedArticle(item.html_scope, agency_text=agency)
        article.feed(data.decode("utf-8"))
        article.close()
        article.text.flush()
        if not article.article_seen or (
            agency
            and (
                (article.lang is not None and not english(article.lang))
                or not any(part.text for part in article.text.sections)
                or (
                    article.canonical_url
                    and article.canonical_url.rstrip("/") != item.url.rstrip("/")
                )
            )
        ):
            raise KnowledgeError("reviewed_publisher_html_scope_missing")
        parsed = ParsedText(title=item.title, language="en", sections=tuple(article.text.sections))
    if any(
        PRIVATE_PATIENT_MARKER.search(value)
        for value in (item.title, *(part.text for part in parsed.sections))
    ):
        raise KnowledgeError("suspected_identifiable_patient_information")
    parsed = ParsedText(
        title=item.title,
        language=parsed.language,
        sections=parsed.sections,
        published_on=item.published_on,
        revised_on=item.revised_on,
    )
    return record(
        item.candidate(),
        parsed,
        publisher=item.publisher,
        audience=item.audience,
        jurisdiction=item.jurisdiction,
        publication_type=item.publication_type,
        license_id=item.license_id,
        license_url=item.rights_url,
        redistribution=item.redistribution,
        attribution=f"{item.publisher}. {item.title}. {item.url}",
        flags=(("visual_or_table_fidelity_requires_review",) if item.visual_review else ())
        + (("publisher_outline_unavailable",) if item.skip_pdf_outline else ()),
        source_metadata={
            "rights_evidence": item.rights_evidence,
            "download_url": item.download_url,
            "source_record_sha256": item.sha256,
            "raw_preservation": "exact" if item.keep_raw else "integrity_receipt_only",
            "publisher_revision_label": item.publisher_revision_label,
        },
    )


async def acquire_curated(corpus, fetch, options, source, limit):
    manifest = {item.key: item for item in load_manifest() if item.source == source}
    if not manifest:
        raise KnowledgeError("This source has no eligible entries in the reviewed manifest.")
    corpus.discover(item.candidate() for item in manifest.values())
    statuses = ("failed",) if options.command == "retry" else ("pending",)
    if options.command == "retry" and getattr(options, "include_quarantine", False):
        statuses += ("quarantined",)
    if options.command == "update-corpus":
        statuses = ("pending", "normalized", "quarantined", "rejected")
    rows = corpus.entries(source, options.category, options.domain, limit, statuses)
    for row in rows:
        if row["key"] not in manifest:
            corpus.transition(row, "withdrawn", "absent_from_reviewed_item_manifest")
            continue
        item = manifest[row["key"]]
        candidate = item.candidate()
        url = urlsplit(item.download_url)
        try:
            data = await fetch.get(
                item.download_url, url.hostname, re.escape(url.path), max_body=12 * 1024**2
            )
        except FetchError as exc:
            corpus.transition(row, "failed" if exc.retryable else "rejected", str(exc))
            continue
        try:
            document = curated_document(item, data)
        except (KnowledgeError, UnicodeError, ValidationError) as exc:
            reason = str(exc)
            if reason not in {
                "reviewed_publisher_artifact_changed",
                "suspected_identifiable_patient_information",
            }:
                reason = "curated_extraction_or_integrity_failed"
            quarantine(corpus, row, candidate, data, reason)
            continue
        if item.keep_raw:
            raw = corpus.artifact(candidate.directory, "raw", item.format, data)
        else:
            raw = corpus.artifact(
                candidate.directory, "manifests", "json", item.model_dump_json().encode()
            )
        corpus.accept(row, document, raw, candidate.directory)
    return len(rows)
