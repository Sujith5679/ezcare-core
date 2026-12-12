"""Bounded scholarly discovery and item-licensed NLM or Europe PMC full text."""

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from hashlib import md5
from urllib.parse import parse_qs, urlencode, urlsplit

from pydantic import ValidationError

from .acquisition import XML_NS, FetchError, element_text, local_name
from .corpus import BudgetError, Candidate, quarantine, record
from .documents import ParsedText, Section, english, safe_xml
from .registry import KnowledgeError

PMC = "pubmed_central"
EUROPE = "europe_pmc"
EBI = "www.ebi.ac.uk"
CLOUD = "pmc-oa-opendata.s3.amazonaws.com"
EUTILS = "eutils.ncbi.nlm.nih.gov"
EUROPE_PATH = "/europepmc/webservices/rest"
PMCID = r"PMC[1-9][0-9]{0,10}"
DOI = r"10\.[0-9]{4,9}/[^\s<>]{1,240}"
CC = re.compile(
    r"https?://creativecommons\.org/(licenses/by/(?:[1-4]\.0)(?:/[a-z]{2})?|publicdomain/zero/1\.0)/?(?:legalcode|deed(?:\.[a-z-]+)?)?/?"
)
JATS_DTD = re.compile(
    r'^<!DOCTYPE\s+article\s+PUBLIC\s+"-//(?:NLM|NISO)//DTD (?:JATS \([^"<>\[\]]{1,70}\) |NCBI )?'
    r'(?:Journal Archiving and Interchange|Journal Publishing|Article Authoring) DTD [^"<>\[\]]{1,75}//EN"\s+'
    r'"(?:https?://jats\.nlm\.nih\.gov/[^"<>\[\]]{1,140}/)?(?:JATS-)?(?:archivearticle|journalpublishing|articleauthoring)[0-9A-Za-z_.-]*\.dtd"\s*>\s*',
    re.ASCII,
)
DOMAINS = {
    "general_medicine": '"primary care" OR "family medicine"',
    "internal_medicine": '"internal medicine" OR "multimorbidity"',
    "cardiology": '"heart failure" OR hypertension OR "coronary artery disease"',
    "neurology": "stroke OR migraine OR epilepsy",
    "endocrinology": "diabetes OR hypothyroidism OR obesity",
    "gastroenterology": '"inflammatory bowel disease" OR cirrhosis OR reflux',
    "pulmonology": 'asthma OR "chronic obstructive pulmonary disease"',
    "nephrology": '"chronic kidney disease" OR dialysis',
    "urology": '"kidney stones" OR incontinence',
    "dermatology": "eczema OR psoriasis OR acne",
    "haematology": "anemia OR haemophilia OR thrombosis",
    "oncology": '"cancer survivorship" OR "cancer screening"',
    "immunology": '"allergic rhinitis" OR immunodeficiency',
    "rheumatology": '"rheumatoid arthritis" OR lupus',
    "infectious_diseases": '"infectious disease epidemiology" OR "infection prevention"',
    "genetics_and_rare_diseases": '"rare disease" OR "genetic counseling"',
    "paediatrics": '"childhood obesity" OR "child health"',
    "obstetrics_and_gynaecology": '"maternal health" OR endometriosis',
    "geriatrics": 'frailty OR "geriatric assessment"',
    "mental_health": 'depression OR anxiety OR "mental health"',
    "orthopaedics": "osteoarthritis OR fracture",
    "ophthalmology": "cataract OR glaucoma OR retinopathy",
    "ent": '"hearing loss" OR sinusitis OR tinnitus',
    "nutrition": "nutrition OR malnutrition",
    "diagnostics_and_laboratory_tests": '"diagnostic accuracy" OR "laboratory testing"',
    "preventive_medicine": '"preventive care" OR "disease prevention"',
    "public_health": '"population health" OR "health equity"',
    "emergency_medicine": '"emergency department" OR "emergency medicine"',
    "rehabilitation": "rehabilitation OR physiotherapy",
    "indian_healthcare": 'India OR Indian OR "National Health Mission"',
}
TYPES = {
    "guidelines": ('"practice guideline" OR guideline', {"practice guideline", "guideline"}),
    "systematic_reviews": ('"systematic review"', {"systematic review"}),
    "meta_analyses": ('"meta-analysis"', {"meta analysis"}),
    "review_articles": ("review", {"review"}),
}
DEFAULT_CATEGORIES = ("systematic_reviews", "meta_analyses", "guidelines", "review_articles")
UNSAFE_SCOPE = re.compile(
    r"\b(case report|case series|gain.of.function|reverse genetics|genetic engineering|"
    r"viral vector engineering|virus rescue|pathogen engineering|"
    r"viral evolution experiment|viral genome synthesis|synthetic virology)\b",
    re.I,
)
UNSAFE_STATUS = re.compile(r"retract|withdraw|expression.of.concern|(^|[-_ ])eoc($|[-_ ])", re.I)
EVIDENCE_LIMIT = 2**21
PRIVATE_PATIENT_MARKER = re.compile(
    r"\b(?:patient(?:'s)? (?:full name|phone|e-mail|address)|hospital (?:patient |record )?number|"
    r"medical record number|patient identifier)\s*:\s*(?!not\b|redacted\b|withheld\b|none\b)\S",
    re.I,
)
PATIENT_IDENTIFIER_TAGS = {"patient-name", "patient-id", "patient-address", "medical-record-number"}
ESR_LIMIT = 10_000
PMC_TITLE_TYPES = {
    "systematic_reviews": '"systematic review"[title]',
    "meta_analyses": '"meta-analysis"[title] OR "meta analysis"[title]',
    "guidelines": '"practice guideline"[title] OR "clinical guideline"[title] OR "consensus guideline"[title]',
    "review_articles": '"review"[title]',
}
PMC_TITLE_EXCLUSIONS = re.compile(r"\b(?:protocol|preprint|corrigendum|erratum)\b", re.I)


class InvalidResearch(KnowledgeError):
    """A precise, sanitized reason for withholding a scholarly record."""


class Ineligible(KnowledgeError):
    """A publisher status, license or scope gate excludes the record."""


@dataclass(frozen=True)
class PageResult:
    advanced: bool
    results: int
    added: int
    hits: int | None = None


def identifiers(data) -> dict[str, str]:
    result = {}
    for key, pattern in (("pmcid", PMCID), ("pmid", r"[1-9][0-9]{0,10}"), ("doi", DOI)):
        value = data.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            value = str(value)
        if isinstance(value, str) and re.fullmatch(pattern, value, re.I):
            result[key] = value.upper() if key == "pmcid" else value.casefold()
    return result


def _classification(values) -> str | None:
    normalized = {value.lower().replace("-", " ") for value in values if isinstance(value, str)}
    for category, (_, types) in TYPES.items():
        if types & normalized:
            return category
    return None


def _publication_relations(values) -> tuple[bool, bool]:
    kinds = [str(item.get("type", "")) for item in values if isinstance(item, dict)]
    return any(UNSAFE_STATUS.search(kind) for kind in kinds), any(
        re.search(r"correct|errat", kind, re.I) for kind in kinds
    )


def discovery_candidate(source, category, domain, article):
    ids = identifiers(article)
    title = article.get("title", "")
    types = article.get("pubTypeList", {}).get("pubType", [])
    published = article.get("firstPublicationDate", "")
    notice, corrected = _publication_relations(
        article.get("commentCorrectionList", {}).get("commentCorrection", [])
    )
    if "pmcid" not in ids or article.get("source") != "MED" or article.get("isOpenAccess") != "Y":
        return None
    pmcid = ids["pmcid"]
    if source == PMC:
        url = f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/"
    else:
        url = f"https://europepmc.org/articles/{pmcid}"
    classification = _classification(types) or category
    reason = ""
    if notice or any(UNSAFE_STATUS.search(kind) for kind in types):
        reason = "retraction_withdrawal_or_expression_of_concern"
    elif any("preprint" in kind.lower() for kind in types) or UNSAFE_SCOPE.search(title):
        reason = "outside_scholarly_scope"
    elif _classification(types) is None:
        reason = "unverified_publication_type"
    return Candidate(
        source=source,
        directory=f"{source}/{classification}",
        category=classification,
        domain=domain,
        key=pmcid.lower(),
        url=url,
        identifiers=ids,
        metadata={
            "discovery_date": published,
            "correction": "notice_present" if corrected else "unknown",
            "discovery_rejection": reason,
        },
    )


async def _next_page(corpus, fetch, source, category, domain, page_size, *, refresh=False):
    if source == PMC and not refresh:
        return await _pmc_search_page(corpus, fetch, category, domain, page_size)
    key = f"scholarly:cc-by-cc0:{source}:{category}:{domain}:{page_size}"
    cursor = "*" if refresh else corpus.cursor(key) or "*"
    if cursor == "exhausted":
        return PageResult(False, 0, 0)
    query = (
        f"OPEN_ACCESS:Y AND SRC:MED AND LANG:eng AND PUB_TYPE:({TYPES[category][0]}) "
        f'AND TITLE_ABS:({DOMAINS[domain]}) AND (LICENSE:"CC BY" OR LICENSE:"CC0") '
        'NOT PUB_TYPE:("preprint" OR "case reports")'
    )
    params = urlencode(
        {
            "query": query,
            "format": "json",
            "resultType": "core",
            "pageSize": page_size,
            "cursorMark": cursor,
            **({"sort": "FIRST_PDATE_D desc"} if refresh else {}),
        }
    )
    raw = await fetch.get(
        f"https://{EBI}{EUROPE_PATH}/search?{params}",
        EBI,
        f"{EUROPE_PATH}/search",
        max_body=4 * 2**20,
    )
    try:
        page = json.loads(raw)
        results = page["resultList"]["result"]
        next_cursor = page.get("nextCursorMark")
        if (
            not isinstance(results, list)
            or len(results) > page_size
            or (next_cursor and (not isinstance(next_cursor, str) or len(next_cursor) > 1024))
        ):
            raise ValueError
        candidates = [
            c
            for source_article in results
            if (c := discovery_candidate(source, category, domain, source_article))
        ]
    except (KeyError, AttributeError, TypeError, ValueError, ValidationError):
        raise KnowledgeError("The official scholarly discovery response is malformed.") from None
    advanced = bool(results and next_cursor and next_cursor != cursor)
    added = corpus.discover(
        candidates,
        progress=None if refresh else (key, next_cursor if advanced else "exhausted"),
    )
    return PageResult(advanced, len(results), added, page.get("hitCount"))


async def _ncbi_json(fetch, endpoint, **params):
    path = f"/entrez/eutils/{endpoint}.fcgi"
    query = urlencode({"db": "pmc", "retmode": "json", "tool": "ezcare-core-knowledge", **params})
    data = await fetch.get(
        f"https://{EUTILS}{path}?{query}", EUTILS, re.escape(path), max_body=2**21
    )
    try:
        return json.loads(data)
    except (ValueError, UnicodeError):
        raise InvalidResearch("malformed_ncbi_discovery_json") from None


def _pmc_summary_candidate(uid, item, category, domain):
    if (
        not isinstance(item, dict)
        or item.get("uid") != uid
        or not isinstance(item.get("title"), str)
    ):
        return None
    ids = identifiers(
        {
            value.get("idtype"): value.get("value")
            for value in item.get("articleids", [])
            if isinstance(value, dict)
        }
    )
    pmcid = f"PMC{uid}"
    if ids.get("pmcid") != pmcid:
        return None
    title = item["title"]
    reason = ""
    if UNSAFE_STATUS.search(title):
        reason = "retraction_withdrawal_or_expression_of_concern"
    elif UNSAFE_SCOPE.search(title) or PMC_TITLE_EXCLUSIONS.search(title):
        reason = "outside_scholarly_scope"
    online = ""
    if isinstance(value := item.get("epubdate"), str):
        try:
            online = datetime.strptime(value, "%Y %b %d").date().isoformat()
        except ValueError:
            pass
    return Candidate(
        source=PMC,
        directory=f"{PMC}/{category}",
        category=category,
        domain=domain,
        key=pmcid.lower(),
        url=f"https://pmc.ncbi.nlm.nih.gov/articles/{pmcid}/",
        identifiers=ids,
        metadata={
            "discovery_date": online,
            "discovery_rejection": reason,
            "discovery_service": "ncbi_esearch_esummary",
        },
    )


async def _pmc_search_page(corpus, fetch, category, domain, page_size):
    key = f"esearch:cc-by-cc0:{category}:{domain}:{page_size}"
    saved = corpus.cursor(key)
    if saved == "exhausted":
        return PageResult(False, 0, 0)
    partitions = json.loads(saved) if saved else [["1990-01-01", date.today().isoformat(), 0]]
    scope = "title" if domain == "indian_healthcare" else "title/abstract"
    vocabulary = " OR ".join(f"{term.strip()}[{scope}]" for term in DOMAINS[domain].split(" OR "))
    while partitions:
        lower, upper, offset = partitions[0]
        term = (
            '("cc by license"[filter] OR "cc0 license"[filter]) AND open_access[filter] '
            f"AND english[language] AND ({PMC_TITLE_TYPES[category]}) AND ({vocabulary}) "
            f"AND {lower.replace('-', '/')}:{upper.replace('-', '/')}[pdat] "
            'NOT ("case report"[title] OR "study protocol"[title] OR "retracted publication"[Publication Type])'
        )
        payload = await _ncbi_json(fetch, "esearch", term=term, retstart=offset, retmax=page_size)
        try:
            found = payload["esearchresult"]
            hits, ids = int(found["count"]), found["idlist"]
            if (
                not isinstance(ids, list)
                or len(ids) > page_size
                or any(
                    not isinstance(uid, str) or not re.fullmatch(r"[1-9][0-9]{0,10}", uid)
                    for uid in ids
                )
            ):
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise InvalidResearch("invalid_pmc_esearch_page") from None
        if hits > ESR_LIMIT:
            first, last = date.fromisoformat(lower), date.fromisoformat(upper)
            if first == last:
                raise InvalidResearch("pmc_esearch_single_day_exceeds_limit")
            middle = first + (last - first) // 2
            partitions[:1] = [
                [(middle + timedelta(days=1)).isoformat(), upper, 0],
                [lower, middle.isoformat(), 0],
            ]
            corpus.save_cursor(key, json.dumps(partitions))
            continue
        if not ids:
            if hits > offset:
                raise InvalidResearch("incomplete_pmc_esearch_page")
            partitions.pop(0)
            corpus.save_cursor(key, json.dumps(partitions) if partitions else "exhausted")
            continue
        summary = await _ncbi_json(fetch, "esummary", id=",".join(ids))
        try:
            rows = summary["result"]
            if not isinstance(rows, dict) or set(rows.get("uids", [])) != set(ids):
                raise ValueError
            candidates = [_pmc_summary_candidate(uid, rows[uid], category, domain) for uid in ids]
        except (KeyError, TypeError, ValueError):
            raise InvalidResearch("invalid_pmc_esummary_page") from None
        if offset + len(ids) < hits:
            partitions[0][2] += len(ids)
        else:
            partitions.pop(0)
        added = corpus.discover(
            (candidate for candidate in candidates if candidate),
            progress=(key, json.dumps(partitions) if partitions else "exhausted"),
        )
        return PageResult(bool(partitions), len(ids), added, hits)
    return PageResult(False, 0, 0)


def _newest_version(data: bytes, pmcid: str) -> int:
    try:
        listing = safe_xml(data)
    except KnowledgeError:
        raise InvalidResearch("malformed_pmc_cloud_listing") from None
    if (
        local_name(listing.tag) != "ListBucketResult"
        or listing.findtext("{*}IsTruncated") != "false"
    ):
        raise InvalidResearch("incomplete_pmc_cloud_listing")
    versions = []
    for name in listing.findall("{*}CommonPrefixes/{*}Prefix"):
        match = re.fullmatch(rf"{pmcid}\.([1-9][0-9]{{0,6}})/", name.text or "")
        if match:
            versions.append(int(match[1]))
    if not versions:
        raise Ineligible("pmc_cloud_full_text_unavailable")
    return max(versions)


async def _cloud_metadata(candidate, fetch):
    pmcid = candidate.identifiers["pmcid"]
    params = urlencode({"list-type": 2, "prefix": f"{pmcid}.", "delimiter": "/"})
    listing = await fetch.get(f"https://{CLOUD}/?{params}", CLOUD, "/", max_body=512 * 1024)
    version = _newest_version(listing, pmcid)
    name = f"{pmcid}.{version}"
    meta_path = f"/metadata/{name}.json"
    raw_meta = await fetch.get(
        f"https://{CLOUD}{meta_path}", CLOUD, re.escape(meta_path), max_body=256 * 1024
    )
    try:
        meta = json.loads(raw_meta)
    except (ValueError, UnicodeError):
        raise InvalidResearch("malformed_pmc_cloud_metadata") from None
    required = {
        "pmcid",
        "version",
        "is_retracted",
        "is_pmc_openaccess",
        "is_manuscript",
        "is_historical_ocr",
        "license_code",
    }
    if not isinstance(meta, dict) or not required <= meta.keys():
        raise InvalidResearch("missing_pmc_cloud_metadata")
    if (
        meta["pmcid"] != pmcid
        or meta["version"] != version
        or any(
            candidate.identifiers.get(key, value) != value
            for key, value in identifiers(meta).items()
        )
    ):
        raise InvalidResearch("pmc_cloud_identity_mismatch")
    return name, version, meta_path, raw_meta, meta


async def _cloud_xml(candidate, fetch):
    name, version, meta_path, raw_meta, meta = await _cloud_metadata(candidate, fetch)
    if meta["is_retracted"] is True:
        raise Ineligible("retraction_withdrawal_or_expression_of_concern")
    if not (
        meta["is_pmc_openaccess"] is True
        and meta["is_manuscript"] is False
        and meta["is_historical_ocr"] is False
        and meta["is_retracted"] is False
    ):
        raise Ineligible("pmc_cloud_item_not_version_of_record")
    if meta["license_code"] not in ("CC BY", "CC0"):
        raise Ineligible("incompatible_or_unresolved_cloud_license")
    if meta.get("xml_url") is None:
        raise Ineligible("pmc_cloud_full_text_unavailable")
    try:
        obj = urlsplit(meta["xml_url"])
        checksum = parse_qs(obj.query, strict_parsing=True).get("md5", [])
        if (
            obj.scheme != "s3"
            or obj.netloc != "pmc-oa-opendata"
            or obj.path != f"/{name}/{name}.xml"
            or obj.fragment
            or len(checksum) != 1
            or not re.fullmatch(r"[a-fA-F0-9]{32}", checksum[0])
        ):
            raise ValueError
    except (TypeError, AttributeError, ValueError):
        raise InvalidResearch("invalid_pmc_cloud_xml_pointer") from None
    url = f"https://{CLOUD}{obj.path}"
    data = await fetch.get(url, CLOUD, re.escape(obj.path), max_body=EVIDENCE_LIMIT)
    if md5(data, usedforsecurity=False).hexdigest() != checksum[0].lower():
        raise InvalidResearch("pmc_cloud_checksum_mismatch")
    return (
        data,
        raw_meta,
        {
            "publisher_version": str(version),
            "cloud_license": meta["license_code"],
            "version_metadata_url": f"https://{CLOUD}{meta_path}",
            "full_text_url": url,
        },
    )


def _jats_license(front):
    permissions = front.findall("permissions")
    licences = [node for group in permissions for node in group.findall("license")]
    if not licences:
        raise Ineligible("missing_jats_item_license")
    urls = []
    for node in licences:
        href = node.get("{http://www.w3.org/1999/xlink}href") or node.get("href")
        ali = [
            element_text(child)
            for child in node.findall("{http://www.niso.org/schemas/ali/1.0/}license_ref")
        ]
        links = [
            child.get("{http://www.w3.org/1999/xlink}href", "")
            for child in node.findall(".//ext-link")
        ]
        cc_links = [link for link in links if urlsplit(link).hostname == "creativecommons.org"]
        declared = ([href] if href else []) + ali + cc_links
        if not declared:
            raise Ineligible("missing_jats_item_license")
        urls.extend(declared)
    matches = [CC.fullmatch(url) for url in urls]
    if any(match is None for match in matches) or len({match[1] for match in matches}) != 1:
        raise Ineligible("incompatible_or_unresolved_jats_license")
    path = matches[0][1]
    license_id = (
        "cc0_1_0"
        if path.startswith("publicdomain")
        else "cc_by_" + path.removeprefix("licenses/by/").replace(".", "_").replace("/", "_")
    )
    return license_id, f"https://creativecommons.org/{path}/"


def _extract_sections(root, front):
    flags = set()
    if any(
        node.tag in {"fig", "graphic", "media", "supplementary-material", "boxed-text"}
        for node in root.iter()
    ):
        flags.add("non_text_elements_requires_review")

    def extract(parent, level):
        if level > 16:
            raise InvalidResearch("jats_section_depth_limit")
        heading = element_text(parent.find("title")) or None
        lines = []
        for node in parent:
            if node.tag in {"p", "disp-quote", "list", "def-list"}:
                lines.append(element_text(node))
            elif node.tag == "table-wrap":
                caption = element_text(node.find("caption"))
                footnotes = element_text(node.find("table-wrap-foot"))
                rows = [
                    " | ".join(element_text(cell) for cell in row) for row in node.findall(".//tr")
                ]
                lines.extend([caption, *rows, footnotes])
                flags.add("table_layout_requires_review")
            elif node.tag not in {"title", "sec"}:
                flags.add("unextracted_body_element_requires_review")
        if level and heading and UNSAFE_SCOPE.search(heading):
            raise Ineligible("outside_scholarly_scope")
        text = "\n".join(line for line in lines if line)
        if text or heading:
            yield Section(heading=heading, level=min(6, level), text=text)
        for section in parent.findall("sec"):
            yield from extract(section, level + 1)

    abstracts = [
        Section(
            heading="Abstract",
            level=1,
            text="\n".join(filter(None, (element_text(child) for child in node))),
        )
        for node in front.findall("abstract")
        if node.get("abstract-type") not in {"graphical", "toc"}
    ]
    body = root.find("body")
    if body is None:
        raise Ineligible("jats_full_text_missing")
    sections = list(extract(body, 0))
    if not any(section.text for section in sections):
        raise Ineligible("jats_full_text_missing")
    citations = [element_text(node) for node in root.findall("back/ref-list/ref")]
    if citations:
        sections.append(Section(heading="References", level=1, text="\n".join(citations)))
    return (*abstracts, *sections), tuple(sorted(flags))


def jats_document(candidate, data: bytes, metadata: dict):
    try:
        root = safe_xml(data, publisher_dtd=JATS_DTD)
    except KnowledgeError as exc:
        reason = "unsupported_or_unsafe_jats_dtd" if "DTD" in str(exc) else "malformed_jats_xml"
        raise InvalidResearch(reason) from None
    if root.tag != "article" or not english(root.get(f"{{{XML_NS}}}lang", "en")):
        raise Ineligible("unsupported_jats_article_or_language")
    article_type = root.get("article-type", "").lower()
    if UNSAFE_STATUS.search(article_type) or article_type in {
        "correction",
        "addendum",
        "editorial",
        "preprint",
        "letter",
        "case-report",
    }:
        raise Ineligible("ineligible_jats_publication_type")
    front = root.find("front/article-meta")
    if front is None:
        raise InvalidResearch("missing_jats_article_metadata")
    relations = [
        node.get("related-article-type", "") for node in front.findall(".//related-article")
    ]
    if any(UNSAFE_STATUS.search(value) for value in relations):
        raise Ineligible("retraction_withdrawal_or_expression_of_concern")
    title = element_text(front.find("title-group/article-title"))
    if UNSAFE_SCOPE.search(title):
        raise Ineligible("outside_scholarly_scope")
    license_id, license_url = _jats_license(front)
    nested_licences = [
        node
        for container in (root.find("body"), root.find("back"))
        if container is not None
        for node in container.iter("license")
    ]
    if nested_licences:
        raise Ineligible("separately_licensed_jats_components_require_review")
    if metadata.get("cloud_license", "").startswith("CC") and (
        metadata["cloud_license"] == "CC0"
    ) != license_id.startswith("cc0"):
        raise Ineligible("conflicting_cloud_and_item_licenses")
    raw_ids = {}
    for node in front.findall("article-id"):
        kind = node.get("pub-id-type", "")
        if kind in {"pmc", "pmcid", "doi", "pmid"}:
            value = element_text(node)
            if kind in {"pmc", "pmcid"}:
                raw_ids["pmcid"] = ("PMC" + value) if value.isdecimal() else value
            else:
                raw_ids[kind] = value
    text_ids = identifiers(raw_ids)
    for key, value in candidate.identifiers.items():
        if text_ids.get(key, value) != value:
            raise InvalidResearch("jats_identity_mismatch")
    if "pmcid" not in text_ids and not {"doi", "pmid"}.intersection(
        text_ids.keys() & candidate.identifiers.keys()
    ):
        raise InvalidResearch("missing_corroborating_jats_identity")
    authors = tuple(
        name
        for node in front.findall("contrib-group/contrib")
        if node.get("contrib-type") == "author"
        and (
            name := " ".join(
                filter(
                    None,
                    [
                        element_text(node.find("name/given-names")),
                        element_text(node.find("name/surname")),
                        element_text(node.find("collab")),
                    ],
                )
            )
        )
    )
    sections, flags = _extract_sections(root, front)
    if any(
        node.tag in PATIENT_IDENTIFIER_TAGS or node.get("content-type") in PATIENT_IDENTIFIER_TAGS
        for node in root.iter()
    ) or any(PRIVATE_PATIENT_MARKER.search(section.text) for section in sections):
        raise Ineligible("suspected_identifiable_patient_information")
    dates = publication_dates(root)
    published = dates.get("online", candidate.metadata.get("discovery_date", ""))
    parsed = ParsedText(
        title=title,
        sections=sections,
        language="en",
        published_on=published if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published) else None,
    )
    journal = element_text(root.find("front/journal-meta/journal-title-group/journal-title"))
    publisher = element_text(root.find("front/journal-meta/publisher/publisher-name"))
    correction = (
        "notice_present"
        if candidate.metadata.get("correction") == "notice_present"
        or any(re.search(r"correct|errat", value, re.I) for value in relations)
        else "unknown"
    )
    enrich = candidate.model_copy(update={"identifiers": text_ids | candidate.identifiers})
    return record(
        enrich,
        parsed,
        license_id=license_id,
        license_url=license_url,
        publisher=publisher or journal or "Publisher identified in source article",
        jurisdiction="international",
        attribution=f"{'; '.join(authors) or publisher or journal}. {title}. {candidate.url}",
        redistribution="CC0 dedication with provenance retained"
        if license_id.startswith("cc0")
        else "CC BY attribution and license notice required; separate third-party rights apply",
        publication_type=candidate.category,
        audience="clinicians and researchers",
        authors=authors,
        source_metadata=metadata
        | {"journal": journal, "article_type": article_type, "related_article_types": relations}
        | {f"{kind}_publication_date": value for kind, value in dates.items()},
        correction_status=correction,
        retraction_status="not_flagged_by_access_service"
        if metadata.get("cloud_license")
        else "unknown",
        flags=flags,
    )


def publication_dates(root) -> dict[str, str]:
    dates = {}
    for node in root.findall("front/article-meta/pub-date"):
        kind = node.get("publication-format") or node.get("pub-type")
        year = node.findtext("year", "")
        month = node.findtext("month", "")
        day = node.findtext("day", "")
        if not year.isdecimal() or not month.isdecimal():
            continue
        try:
            value = date(int(year), int(month), int(day) if day.isdecimal() else 1)
        except ValueError:
            continue
        if kind in {"electronic", "epub"} and day.isdecimal():
            dates.setdefault("online", value.isoformat())
        elif kind in {"print", "ppub", "collection", "epub-ppub"}:
            dates.setdefault(
                "issue", value.isoformat() if day.isdecimal() else value.isoformat()[:7]
            )
    return dates


async def acquire_research(corpus, fetch, options, source, limit):
    categories = (options.category,) if options.category else DEFAULT_CATEGORIES
    if any(category not in TYPES for category in categories) or (
        options.domain and options.domain not in DOMAINS
    ):
        raise KnowledgeError(
            "Choose a supported research category and a controlled medical domain."
        )
    domains = (options.domain,) if options.domain else tuple(DOMAINS)
    retrying = options.command == "retry"
    legacy_only = getattr(options, "legacy_quarantine_only", False)
    statuses = ("quarantined",) if legacy_only else ("failed",) if retrying else ("pending",)
    if retrying and not legacy_only and getattr(options, "include_quarantine", False):
        statuses += ("quarantined",)
    refreshing = options.command == "update-corpus"
    if refreshing:
        statuses = ("normalized", "pending", "withdrawn")
    processed = 0
    pages = 0
    discovery = discovery_order(corpus, categories, domains)
    refresh_key = f"refresh:{source}:{options.category or 'all'}:{options.domain or 'all'}"
    after = int(corpus.cursor(refresh_key) or 0) if refreshing else 0
    if refreshing:
        await _next_page(corpus, fetch, source, categories[0], domains[0], 50, refresh=True)

    async def process(row) -> Callable[[], None]:
        candidate = Candidate.model_validate_json(row["candidate"])
        rejection = candidate.metadata.get("discovery_rejection")
        if rejection:
            status = (
                "withdrawn" if row["current_hash"] and "retraction" in rejection else "rejected"
            )
            return lambda: corpus.transition(row, status, rejection)
        owners = corpus.owners(candidate.identifiers, candidate.url) - {row["id"]}
        if owners:
            return lambda: corpus.transition(
                row,
                "duplicate" if len(owners) == 1 else "quarantined",
                "existing_or_conflicting_publication_identifier",
            )
        data = None
        try:
            if source == PMC:
                data, metadata_raw, metadata = await _cloud_xml(candidate, fetch)
            else:
                full_path = f"{EUROPE_PATH}/{candidate.identifiers['pmcid']}/fullTextXML"
                url = f"https://{EBI}{full_path}"
                data = await fetch.get(url, EBI, re.escape(full_path), max_body=EVIDENCE_LIMIT)
                metadata_raw, metadata = None, {"full_text_url": url}
            document = jats_document(candidate, data, metadata)
        except Ineligible as exc:
            reason = str(exc)
            withdrawn = row["current_hash"] and reason in {
                "retraction_withdrawal_or_expression_of_concern",
                "pmc_cloud_full_text_unavailable",
            }
            return lambda: corpus.transition(
                row, "withdrawn" if withdrawn else "rejected", reason, downloaded=data is not None
            )
        except FetchError as exc:
            status, reason = ("failed" if exc.retryable else "rejected"), str(exc)
            return lambda: corpus.transition(row, status, reason)
        except (InvalidResearch, UnicodeError, ValidationError) as exc:
            reason = (
                str(exc)
                if isinstance(exc, InvalidResearch)
                else "normalized_research_schema_invalid"
            )
            return lambda: quarantine(corpus, row, candidate, data, reason)

        def persist():
            directory = candidate.directory
            doc = document
            if metadata_raw:
                meta_path = corpus.artifact(directory, "manifests", "json", metadata_raw)
                doc = doc.model_copy(
                    update={
                        "source_metadata": doc.source_metadata
                        | {"publisher_metadata_artifact": meta_path}
                    }
                )
            raw = corpus.artifact(directory, "raw", "xml", data)
            corpus.accept(row, doc, raw, directory)

        return persist

    while processed < limit:
        corpus.check_space()
        pending = corpus.entries(
            source,
            options.category,
            options.domain,
            min(options.batch_size, limit - processed),
            statuses,
            after=after,
            balanced=not (retrying or refreshing),
            reason="invalid_research_source_or_content" if legacy_only else None,
        )
        if pending:
            results = await asyncio.gather(
                *(process(row) for row in pending), return_exceptions=True
            )
            interrupted = None
            with corpus.write_batch():
                for result in results:
                    if isinstance(result, BaseException):
                        interrupted = interrupted or result
                        continue
                    try:
                        result()
                    except BudgetError as exc:
                        interrupted = exc
                        break
            if interrupted:
                raise interrupted
            processed += len(pending)
            if retrying:
                after = pending[-1]["id"]
            if refreshing:
                after = pending[-1]["id"]
                corpus.save_cursor(refresh_key, str(after))
            continue
        if refreshing:
            corpus.save_cursor(refresh_key, "0")
        if (
            getattr(options, "queue_only", False)
            or options.command in {"retry", "update-corpus"}
            or not discovery
            or pages >= 4 + limit // 10
        ):
            break
        category, domain = discovery.pop(0)
        page = await _next_page(corpus, fetch, source, category, domain, 50)
        if page.advanced:
            discovery.append((category, domain))
        pages += 1
    return processed


def discovery_order(corpus, categories=DEFAULT_CATEGORIES, domains=None):
    scores = dict(
        corpus.db.execute("""SELECT domain,count(*) FROM items
        WHERE source IN ('pubmed_central','europe_pmc') AND status='normalized' GROUP BY domain""")
    )
    selected = sorted(
        DOMAINS if domains is None else domains,
        key=lambda domain: (scores.get(domain, 0), domain != "indian_healthcare", domain),
    )
    return [(category, domain) for domain in selected for category in categories]


async def discover_research(
    corpus, fetch, source, pages, category=None, domain=None, *, page_size=100
):
    if (category and category not in TYPES) or (domain and domain not in DOMAINS):
        raise KnowledgeError(
            "Choose a supported research category and a controlled medical domain."
        )
    routes = discovery_order(
        corpus, (category,) if category else DEFAULT_CATEGORIES, (domain,) if domain else None
    )
    key = f"research-route:{source}:{category or 'all'}:{domain or 'all'}"
    offset = int(corpus.cursor(key) or 0) % len(routes)
    queue = routes[offset:] + routes[:offset]
    report = {"pages": 0, "results": 0, "new_candidates": 0, "largest_reported_cohort": 0}
    while queue and report["pages"] < pages:
        corpus.check_space()
        current_category, current_domain = queue.pop(0)
        page = await _next_page(corpus, fetch, source, current_category, current_domain, page_size)
        corpus.save_cursor(
            key, str((routes.index((current_category, current_domain)) + 1) % len(routes))
        )
        if page.results:
            report["pages"] += 1
            report["results"] += page.results
            report["new_candidates"] += page.added
            if isinstance(page.hits, int):
                report["largest_reported_cohort"] = max(
                    report["largest_reported_cohort"], page.hits
                )
        if page.advanced and page.results:
            queue.append((current_category, current_domain))
    return report
