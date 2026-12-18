"""Publisher-scoped Pressbooks text extraction. Media and unclear rights stay held."""

import re
from html.parser import HTMLParser

from .documents import Section, clean
from .registry import KnowledgeError

NO_AI = re.compile(
    r"(?:may not|must not|prohibit\w*|not permitted|without.{0,40}permission).{0,160}(?:train\w*|large language model|generative ai)|(?:large language model|generative ai).{0,160}(?:without.{0,40}permission|prohibit\w*|not permitted)",
    re.I,
)
LICENSE = re.compile(
    r"https?://creativecommons\.org/(?:licenses/([a-z-]+)/([0-9.]+)|publicdomain/(zero)/([0-9.]+))/?$"
)


def is_chapter(tag, attrs):
    return attrs.get("data-type") == "chapter" or (
        tag == "div"
        and "chapter" in attrs.get("class", "").split()
        and attrs.get("id", "").startswith("chapter-")
    )


class Rights(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.licenses, self.text, self.all_licenses = set(), [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and "creativecommons.org/" in a.get("href", ""):
            self.all_licenses.add(a["href"])
        if tag == "a" and "license" in a.get("rel", "").split():
            self.licenses.add(a.get("href", ""))

    def handle_data(self, data):
        self.text.append(data)


def rights(raw, inherit=None):
    p = Rights()
    p.feed(raw.decode("utf-8-sig"))
    wording = clean(" ".join(p.text))
    ids = set()
    for link in p.licenses:
        m = LICENSE.fullmatch(link)
        ids.add(
            "cc_by_4_0"
            if m and (m[1], m[2]) == ("by", "4.0")
            else "cc0_1_0"
            if m and (m[3], m[4]) == ("zero", "1.0")
            else "restricted_or_unknown"
        )
    blocked_ai = bool(NO_AI.search(wording))
    if inherit and not ids and not blocked_ai:
        if all(
            re.fullmatch(
                r"https?://creativecommons\.org/(?:licenses/by/4\.0|publicdomain/zero/1\.0)/?", link
            )
            for link in p.all_licenses
        ):
            return dict(inherit)
    permitted = len(ids) == 1 and ids <= {"cc_by_4_0", "cc0_1_0"} and not blocked_ai
    authors = re.search(
        r"Copyright\s*©\s*(?:[0-9]{4})?\s*by\s+(.{1,400}?)\s+is licensed under", wording
    )
    return {
        "license_id": next(iter(ids)) if len(ids) == 1 else "conflicting_or_unknown",
        "license_urls": sorted(p.licenses),
        "rights_state": "permitted_text_scope_with_conditions"
        if permitted
        else "explicit_ai_restriction"
        if blocked_ai
        else "rights_review_required",
        "authors": [authors[1]] if authors else [],
        "no_ai_clause": blocked_ai,
        "operations": {
            k: "permitted_with_attribution_and_item_exclusions" if permitted else "held"
            for k in ("rag", "fine_tuning", "evaluation", "redistribution")
        },
        "conditions": [
            "attribution",
            "exclude_third_party_and_media",
            "preserve_changes_and_license",
            "no_clinical_approval",
        ],
        "training_execution_authorized": False,
    }


class Pressbook(HTMLParser):
    """Capture explicit chapter sections, keeping heading/numeric/table order and DOM locations."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.root = None
        self.hidden = None
        self.heading = None
        self.heading_level = 0
        self.heading_text = []
        self.parts, self.sections, self.locations, self.reasons = [], [], [], []
        self.current_reasons = set()
        self.current_location = None
        self.table = 0
        self.row, self.cell = [], None
        self.license_links = []

    def flush(self):
        text = "\n".join(line.rstrip() for line in "".join(self.parts).splitlines()).strip()
        if text:
            if len(text) > 200_000 or len(self.sections) >= 500:
                raise KnowledgeError("OER section/document bounds exceeded; no truncation allowed.")
            self.sections.append(Section(heading=self.heading, level=self.heading_level, text=text))
            self.locations.append(self.current_location or {"line": 1, "column": 0, "dom_id": None})
            self.reasons.append(sorted(self.current_reasons))
        self.parts = []
        self.current_reasons = set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        void = tag in {
            "img",
            "br",
            "hr",
            "meta",
            "link",
            "input",
            "source",
            "wbr",
            "area",
            "base",
            "embed",
            "param",
            "track",
            "col",
        }
        if not void:
            self.depth += 1
        if self.depth > 128:
            raise KnowledgeError("OER markup nesting exceeds its bound.")
        if self.root is None and is_chapter(tag, a):
            self.root = self.depth
            self.current_location = {
                "line": self.getpos()[0],
                "column": self.getpos()[1],
                "dom_id": a.get("id"),
            }
        if self.root is None:
            return
        if self.hidden is not None:
            return
        if tag in {
            "script",
            "style",
            "nav",
            "aside",
            "footer",
            "figure",
            "iframe",
            "object",
            "video",
            "audio",
        }:
            if tag in {"figure", "iframe", "video", "audio"}:
                self.current_reasons.add("media_context_requires_review")
            if not void:
                self.hidden = self.depth
            return
        if tag == "img":
            self.current_reasons.add("media_context_requires_review")
            return
        if re.fullmatch("h[1-6]", tag):
            self.flush()
            self.heading_text = []
            self.heading_level = int(tag[1])
            self.current_location = {
                "line": self.getpos()[0],
                "column": self.getpos()[1],
                "dom_id": a.get("id"),
            }
        if tag == "table":
            self.table += 1
            self.parts.append("\n\n")
        if tag == "tr":
            self.row = []
        if tag in {"th", "td"}:
            self.cell = []
            if a.get("rowspan", "1") != "1" or a.get("colspan", "1") != "1":
                self.current_reasons.add("complex_table_layout_review")
        if tag == "a" and "creativecommons.org/" in a.get("href", ""):
            self.license_links.append(a["href"])
            if not re.fullmatch(
                r"https?://creativecommons\.org/(?:licenses/by/4\.0|publicdomain/zero/1\.0)/?",
                a["href"],
            ):
                self.current_reasons.add("section_rights_review")
        if (
            tag in {"p", "ul", "ol", "li", "div", "section", "blockquote", "dt", "dd", "br"}
            and not self.table
        ):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.root is not None and self.hidden is None:
            if re.fullmatch("h[1-6]", tag):
                self.heading = clean("".join(self.heading_text))[:500] or None
                self.heading_text = []
            if tag in {"td", "th"} and self.cell is not None:
                self.row.append(clean("".join(self.cell)))
                self.cell = None
            if tag == "tr":
                self.parts.append(" | ".join(self.row) + "\n")
            if tag == "table":
                self.table = max(0, self.table - 1)
                self.parts.append("\n")
            if tag in {"p", "li", "div", "blockquote"} and not self.table:
                self.parts.append("\n\n")
            if self.depth == self.root:
                self.flush()
                self.root = None
        if self.hidden == self.depth:
            self.hidden = None
        self.depth = max(0, self.depth - 1)

    def handle_data(self, data):
        if self.root is None or self.hidden is not None:
            return
        # HTMLParser does not expose the current tag; headings are captured separately
        # using the stack set by the small wrappers below.
        if self._heading_open:
            self.heading_text.append(data)
        elif self.cell is not None:
            self.cell.append(data)
        elif not self.table:
            self.parts.append(data)

    _heading_open = False

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in {
            "img",
            "br",
            "hr",
            "meta",
            "link",
            "input",
            "source",
            "wbr",
            "area",
            "base",
            "embed",
            "param",
            "track",
            "col",
        }:
            self.handle_endtag(tag)


def parse(raw):
    if len(raw) > 8 * 1024**2:
        raise KnowledgeError("OER artifact exceeds parser byte cap.")

    class Parser(Pressbook):
        def handle_starttag(self, tag, attrs):
            super().handle_starttag(tag, attrs)
            if self.root is not None and re.fullmatch("h[1-6]", tag):
                self._heading_open = True

        def handle_endtag(self, tag):
            super().handle_endtag(tag)
            if re.fullmatch("h[1-6]", tag):
                self._heading_open = False

    p = Parser()
    p.feed(raw.decode("utf-8-sig"))
    p.flush()
    if not p.sections:
        raise KnowledgeError("No explicit publisher chapter structure; extraction held.")
    return p.sections, p.locations, p.reasons


def chapter_parts(raw):
    """Return exact chapter HTML slices from an export; never resolve XML entities."""
    source = raw.decode("utf-8-sig")
    lines = [0]
    lines.extend(m.end() for m in re.finditer("\n", source))

    class Splitter(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=False)
            self.depth = 0
            self.start = None
            self.parts = []

        def char_offset(self):
            line, column = self.getpos()
            return lines[line - 1] + column

        def handle_starttag(self, tag, attrs):
            if tag not in {
                "br",
                "img",
                "hr",
                "meta",
                "link",
                "input",
                "source",
                "wbr",
                "area",
                "base",
                "embed",
                "param",
                "track",
                "col",
            }:
                self.depth += 1
            if is_chapter(tag, dict(attrs)) and self.start is None:
                self.start = (
                    self.depth,
                    self.char_offset(),
                    self.getpos()[0],
                    dict(attrs).get("id"),
                )
            if self.depth > 128:
                raise KnowledgeError("Export depth cap exceeded.")

        def handle_endtag(self, tag):
            if self.start and self.depth == self.start[0]:
                _, begin, line, anchor = self.start
                end = source.find(">", self.char_offset()) + 1
                self.parts.append((source[begin:end].encode("utf-8"), line, anchor))
                self.start = None
                if len(self.parts) > 150:
                    raise KnowledgeError("Export chapter cap exceeded.")
            self.depth = max(0, self.depth - 1)

        def handle_startendtag(self, tag, attrs):
            if tag not in {
                "br",
                "img",
                "hr",
                "meta",
                "link",
                "input",
                "source",
                "wbr",
                "area",
                "base",
                "embed",
                "param",
                "track",
                "col",
            }:
                self.handle_starttag(tag, attrs)
                self.handle_endtag(tag)

    p = Splitter()
    p.feed(source)
    if not p.parts:
        raise KnowledgeError("No explicit export chapters; format held.")
    return p.parts
