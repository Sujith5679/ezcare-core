"""First-party government HTML adapters for E's exact, owner-approved batch.

Rights conflicts stop normalization. This module grants no operational AI rights.
"""

import json
import re
import sqlite3
from contextlib import closing
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

from ..documents import ParsedText, digest, html_sections
from ..registry import KnowledgeError, safe_path
from .licenses import identify

PUBLISHERS = {
    "sa_health": ("www.sahealth.sa.gov.au", "Government of South Australia — SA Health", "AU"),
    "health_new_zealand": ("www.healthnz.govt.nz", "Health New Zealand | Te Whatu Ora", "NZ"),
}
VOID = {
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
EXCLUDED = {
    "script",
    "style",
    "nav",
    "footer",
    "form",
    "button",
    "svg",
    "iframe",
    "object",
    "noscript",
    "template",
}
ASPECTS = {
    "definition": r"about|overview|what is|what are",
    "causes": r"cause|spread|risk factor",
    "symptoms": r"symptom|signs",
    "diagnostic_information": r"diagnos|test",
    "management_prevention": r"prevent|treat|manag|self.care",
    "warning_signs": r"warning|urgent|emergency|when to|seek|call",
    "precautions": r"precaution|contraindicat|do not|must not|avoid|not recommended",
    "population": r"child|infant|bab|pregnan|elder|older|adult",
}


def official(source, url):
    if source not in PUBLISHERS:
        raise KnowledgeError("The government source is unregistered.")
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != PUBLISHERS[source][0]
        or parts.fragment
        or parts.query
        or "\\" in url
        or any(c.isspace() for c in url)
    ):
        raise KnowledgeError("The publication identity is not an exact first-party HTTPS URL.")
    return url


class Page(HTMLParser):
    """Retain a single publisher article boundary and its source character offsets."""

    def __init__(self, raw, source):
        super().__init__(convert_charrefs=True)
        if len(raw) > 2 * 1024**2:
            raise KnowledgeError("The HTML exceeds the government response cap.")
        self.text = raw.decode("utf-8-sig", errors="strict")
        self.source, self.meta, self.links = source, {}, []
        self.rights_declarations = []
        self.language = None
        self.stack, self.starts, self.scopes = [], [], []
        self.tags_seen = 0
        self.lines = [0]
        self.lines.extend(match.end() for match in re.finditer("\n", self.text))
        self.feed(self.text)
        self.close()

    def source_offset(self):
        line, column = self.getpos()
        return self.lines[line - 1] + column

    def handle_starttag(self, tag, attrs):
        self.tags_seen += 1
        if self.tags_seen > 50_000 or len(self.stack) > 128:
            raise KnowledgeError("The publisher HTML exceeds the bounded structural parser scope.")
        attrs = dict(attrs)
        if tag == "html":
            self.language = attrs.get("lang")
        if tag == "meta":
            key = attrs.get("name", attrs.get("property", "")).lower()
            self.meta[key] = attrs.get("content", "")
            if key in {"dcterms.rights", "dc.rights", "copyright", "license"}:
                self.rights_declarations.append(attrs.get("content", ""))
        if tag in {"a", "link"} and (
            "license" in attrs.get("rel", "").split()
            or attrs.get("href", "").startswith("https://creativecommons.org/licenses/")
        ):
            self.rights_declarations.append(attrs.get("href", ""))
        if tag in {"a", "link"} and attrs.get("href"):
            self.links.append((attrs.get("rel", ""), attrs["href"]))
        if tag not in VOID:
            self.stack.append(tag)
            selected = (
                self.source == "sa_health"
                and tag == "section"
                and "main-content" in attrs.get("class", "").split()
            ) or (self.source == "health_new_zealand" and tag == "main")
            self.starts.append(self.source_offset() if selected else None)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if tag not in self.stack:
            return
        index = len(self.stack) - 1 - self.stack[::-1].index(tag)
        start = self.starts[index]
        if start is not None:
            self.scopes.append((start, self.source_offset() + len(f"</{tag}>")))
        del self.stack[index:]
        del self.starts[index:]

    def article(self):
        if len(self.scopes) != 1:
            raise KnowledgeError("A unique first-party article boundary is required.")
        start, end = self.scopes[0]
        value = self.text[start:end]
        # These are verified website controls, never medical paragraphs or warnings.
        for tag in EXCLUDED:
            value = re.sub(rf"<{tag}\b[^>]*>.*?</{tag}\s*>", "", value, flags=re.I | re.S)
        return value, start, end


def describe(raw, source, url, policy):
    official(source, url)
    page = Page(raw, source)
    canonicals = [urljoin(url, link) for rel, link in page.links if rel == "canonical"]
    if len(set(canonicals)) > 1:
        raise KnowledgeError("The publisher returned conflicting canonical identities.")
    for value in canonicals:
        official(source, value)
    declaration = page.meta.get("dcterms.rights", "")
    holder = page.meta.get("dcterms.rightsholder", "")
    item_license, identity_state = identify(page.rights_declarations)
    conflict = (
        item_license not in {None, "cc_by_4_0"} or identity_state == "conflicting_item_declarations"
    )
    owners = (
        ("south australia",)
        if source == "sa_health"
        else ("health new zealand", "new zealand crown")
    )
    third_party = bool(holder and not any(name in holder.casefold() for name in owners))
    unknown_terms = identity_state == "unrecognized_item_terms"
    valid_policy = (
        policy.get("verified_first_party_cc_by_4_0") is True
        and policy.get("sha256")
        and policy.get("url")
    )
    rights = (
        "item_license_conflict"
        if conflict
        else "unrecognized_item_terms"
        if unknown_terms
        else "third_party_rights_hold"
        if third_party
        else "policy_unverified"
        if not valid_policy
        else "first_party_scope_checked"
    )
    return page, {
        "source": source,
        "url": url,
        "canonical_url": canonicals[0] if canonicals else url,
        "raw_sha256": digest(raw),
        "rights": rights,
        "item_rights_declaration": declaration,
        "item_rights_declarations": page.rights_declarations,
        "item_license_identity": item_license,
        "item_license_identity_state": identity_state,
        "rights_holder": holder,
        "policy_evidence": policy,
        "publisher": PUBLISHERS[source][1],
        "jurisdiction": PUBLISHERS[source][2],
        "title": page.meta.get("dcterms.title", page.meta.get("title", "")),
        "published_on": page.meta.get("dcterms.created"),
        "revised_on": page.meta.get("dcterms.modified"),
        "clinical_review": "pending",
    }


def normalize(raw, source, url, policy):
    page, evidence = describe(raw, source, url, policy)
    if evidence["rights"] != "first_party_scope_checked":
        raise KnowledgeError("Item-specific rights prevent medical text normalization.")
    article, start, end = page.article()
    if re.search(
        r"copyright (?:of|by)|©|reproduced (?:by|with)|used with permission|third.party content",
        article,
        re.I,
    ):
        raise KnowledgeError("The article needs third-party ownership review.")
    sections = html_sections(article)
    title = next((s.heading for s in sections if s.level == 1 and s.heading), None)
    if not title:
        raise KnowledgeError("The medical publication title is missing.")
    sections = tuple(s for s in sections if s.text or (s.heading and s.level != 1))
    metadata = page.meta
    language = metadata.get("dcterms.language", page.language or "unknown")
    if language != "en" and not re.search(r"(?:^|[; ])en(?:-AU|-NZ)?$", language):
        raise KnowledgeError("Translation provenance requires separate language review.")
    parsed = ParsedText(
        title=title,
        language="en",
        sections=sections,
        published_on=date.fromisoformat(metadata["dcterms.created"])
        if metadata.get("dcterms.created")
        else None,
        revised_on=date.fromisoformat(metadata["dcterms.modified"])
        if metadata.get("dcterms.modified")
        else None,
    )
    # Excluded image bytes are not licensed. Their presence can also make text incomplete.
    visual = bool(re.search(r"<(?:img|table|video|canvas)\b", article, re.I))
    evidence.update(
        article_start=start,
        article_end=end,
        offset_unit="decoded_utf8_characters",
        visual_sections=list(range(1, len(sections) + 1)) if visual else [],
        jurisdiction_restriction="foreign_guidance_not_authorized_for_India; numbers_and_wording_preserved",
        removed_scope="website_navigation_and_controls; no medical paraphrasing",
    )
    original = page.text[start:end]
    headings = list(re.finditer(r"<h[1-6]\b[^>]*>.*?</h[1-6]\s*>", original, re.I | re.S))
    ranges = []
    for index, section in enumerate(sections, 1):
        matches = [
            (i, m)
            for i, m in enumerate(headings)
            if any(s.heading == section.heading for s in html_sections(m.group()))
        ]
        if len(matches) == 1:
            i, match = matches[0]
            ranges.append(
                {
                    "section_id": index,
                    "start": start + match.start(),
                    "end": start
                    + (headings[i + 1].start() if i + 1 < len(headings) else len(original)),
                }
            )
    evidence["section_source_ranges"] = ranges
    return parsed, evidence


def discover(raw, source, catalogue_url):
    official(source, catalogue_url)
    page = Page(raw, source)
    links = set()
    for _, link in page.links:
        target = urljoin(catalogue_url, link)
        try:
            official(source, target)
        except KnowledgeError:
            continue
        if (source == "sa_health" and "/conditions/" in target.lower()) or (
            source == "health_new_zealand" and "/health-topics/conditions-treatments/" in target
        ):
            links.add(target)
    return sorted(links)


def aspect_candidates(parsed, evidence):
    """Heading/phrase matches are candidates, never independently reviewed coverage."""
    output = []
    for index, section in enumerate(parsed.sections, 1):
        heading = section.heading or ""
        for aspect, pattern in ASPECTS.items():
            match = re.search(pattern, heading if aspect != "precautions" else section.text, re.I)
            if match:
                span = next(
                    (
                        r
                        for r in evidence.get("section_source_ranges", [])
                        if r["section_id"] == index
                    ),
                    None,
                )
                output.append(
                    {
                        "aspect": aspect,
                        "section_id": index,
                        "section_start": 0,
                        "section_end": len(section.text),
                        "source_start": span["start"] if span else None,
                        "source_end": span["end"] if span else None,
                        "source_offset_scope": "exact_source_html_section"
                        if span
                        else "alignment_unavailable",
                        "status": "automatically_identified_aspect_candidate",
                        "independently_reviewed": False,
                    }
                )
    return output


def inspect_staged(root, item):
    """Called in E's existing read-only, network-denied worker, before normalization."""
    from ..benchmark_corpus import allowed_sections
    from ..corpus import Candidate, record
    from ..quality_rules import assess

    if item.source not in PUBLISHERS or item.fixture or item.license != "cc_by_4_0":
        raise KnowledgeError("The staged government candidate is outside this adapter.")
    path = safe_path(root, "registry", "corpus.sqlite3")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        row = db.execute(
            "select cursor from discovery where key=?", ("e1-intake:" + item.id,)
        ).fetchone()
    if not row:
        raise KnowledgeError("The staged exact artifact receipt is missing.")
    stage = json.loads(row[0])
    candidate = Candidate.model_validate(stage["candidate"])
    if item.document != f"{candidate.source}:{candidate.key}" or candidate.source != item.source:
        raise KnowledgeError("The staged candidate identity differs from the request.")
    manifest = json.loads(safe_path(root, "registry", "patient-government-batch.json").read_text())
    if not any(
        p["source"] == item.source
        and p["role"] == "content"
        and p.get("canonical_url", p["url"]) == candidate.url
        for p in manifest["pages"]
    ):
        raise KnowledgeError("The staged publication lacks an exact batch pin.")
    raw = safe_path(root, *stage["raw_path"].split("/")).read_bytes()
    if digest(raw) != item.version or len(raw) != item.bytes_to_verify:
        raise KnowledgeError("The staged raw artifact failed integrity verification.")
    parsed, evidence = normalize(raw, item.source, candidate.url, stage["policy"])
    doc = record(
        candidate,
        parsed,
        publisher=evidence["publisher"],
        jurisdiction=evidence["jurisdiction"],
        license_id="cc_by_4_0",
        license_url="https://creativecommons.org/licenses/by/4.0/",
        redistribution="First-party text only; excluded media and third-party works omitted",
        attribution=f"{evidence['publisher']}; {candidate.url}; CC BY 4.0; navigation removed",
        audience="public",
        publication_type="patient_education",
        source_metadata={
            "raw_sha256": item.version,
            "jurisdiction_restriction": evidence["jurisdiction_restriction"],
        },
    )
    analysis = {
        "format": "government_first_party_html",
        "visual_sections": evidence["visual_sections"],
        "source_headings": [s.heading for s in parsed.sections if s.heading],
    }
    result = assess(doc.model_dump(mode="json"), analysis)
    return {
        "record": doc.model_dump(mode="json"),
        "quality": result,
        "a4_eligible": bool(allowed_sections(result)),
        "evidence": evidence,
        "aspects": aspect_candidates(parsed, evidence),
        "clinical_review": "pending",
    }
