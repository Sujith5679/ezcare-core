"""Source-span chunking with protected medical text boundaries."""

import re
from bisect import bisect_left
from collections import Counter
from dataclasses import dataclass
from math import sqrt

from .documents import canonical, digest
from .registry import KnowledgeError

TOKEN = re.compile(r"\d+(?:[.,]\d+)*|[^\W\d_]+|[^\s]", re.UNICODE)
WORD = re.compile(r"[^\W_]+(?:[./-]\d+)?", re.UNICODE)
SENTENCE_END = re.compile(r"[.!?](?:[\"')\]]+)?(?=\s+[A-Z0-9])")
ABBREVIATION = re.compile(r"(?:\bet al|\bvs|\bfig|\bdr|\bmr|\bno|\be\.g|\bi\.e|\bapprox)\.$", re.I)
QUALIFIER = re.compile(
    r"\s*(?:however|unless|except|contraindicated|caution|warning|otherwise)\b", re.I
)
TABLE_LINE = re.compile(r"\S\s+\|\s+\S")
STRATEGIES = {"fixed", "recursive", "semantic", "structure", "parent_child", "adaptive"}


@dataclass(frozen=True, slots=True)
class Chunk:
    document: str
    version: str
    section: int
    start: int
    end: int
    parent_start: int
    parent_end: int
    tokens: int
    text: str
    title: str = ""

    @property
    def identity(self):
        return digest(canonical((self.document, self.version, self.section, self.start, self.end)))[
            :24
        ]

    def locator(self):
        return {
            "chunk_id": self.identity,
            "document_id": self.document,
            "source_version": self.version,
            "section": self.section,
            "start": self.start,
            "end": self.end,
            "parent_start": self.parent_start,
            "parent_end": self.parent_end,
            "tokens": self.tokens,
            "text_sha256": digest(self.text.encode()),
        }


def proxy_tokens(text, title=""):
    return len(TOKEN.findall(text)) + len(TOKEN.findall(title)) + 2


def _span_counter(text, title, count):
    if count is not proxy_tokens:
        return lambda start, end, with_title=True: count(
            text[start:end], title if with_title else ""
        )

    tokens = list(TOKEN.finditer(text))
    starts = [token.start() for token in tokens]
    ends = [token.end() for token in tokens]
    title_count = proxy_tokens("", title) - 2

    def measure(start, end, with_title=True):
        first = bisect_left(starts, start)
        last = bisect_left(starts, end)
        if (first and ends[first - 1] > start) or (last and ends[last - 1] > end):
            return proxy_tokens(text[start:end], title if with_title else "")
        return last - first + 2 + (title_count if with_title else 0)

    return measure


def _sentence_units(text, left, right):
    marks = [left]
    for match in SENTENCE_END.finditer(text, left, right):
        offset = match.end()
        if ABBREVIATION.search(text[max(left, offset - 20) : offset]) or QUALIFIER.match(
            text, offset, right
        ):
            continue
        marks.append(offset)
    marks.append(right)
    return [(a, b) for a, b in zip(marks, marks[1:], strict=False) if text[a:b].strip()]


def _units(text):
    """Native table runs remain atomic, with the nearest preceding caption or header line."""
    paragraphs = list(re.finditer(r"\S(?:.*?\S)?(?=(?:\n\s*\n|\s*\Z))", text, re.S))
    for para_id, para in enumerate(paragraphs):
        left, right = para.span()
        lines = list(re.finditer(r"[^\n]+", para.group()))
        table_positions = [i for i, line in enumerate(lines) if TABLE_LINE.search(line.group())]
        if not table_positions:
            for start, end in _sentence_units(text, left, right):
                yield start, end, para_id, False
            continue
        # A normalized table row is never embedded without its local header/caption.
        start = max(0, min(table_positions) - 1)
        end = min(len(lines) - 1, max(table_positions) + 1)
        table_left = left + lines[start].start()
        table_right = left + lines[end].end()
        for a, b in _sentence_units(text, left, table_left):
            yield a, b, para_id, False
        yield table_left, table_right, para_id, True
        for a, b in _sentence_units(text, table_right, right):
            yield a, b, para_id, False


def _semantic_edge(a, b):
    # Fixed local bag-of-words cosine over adjacent source units. No candidate model sets boundaries.
    left, right = (Counter(WORD.findall(s.casefold())[:256]) for s in (a, b))
    common = sum(v * right.get(k, 0) for k, v in left.items())
    denom = sqrt(sum(x * x for x in left.values()) * sum(x * x for x in right.values()))
    return bool(denom and common / denom < 0.14)


def _limits(strategy, target, parent, passage):
    if strategy == "adaptive":
        if passage.evidence_type == "nursing_textbook":
            return "structure", target, 0
        if passage.evidence_type in {"guidelines", "clinical_practice_guideline"}:
            return "parent_child", target, parent
        if passage.evidence_type == "patient_education":
            return "recursive", target, 0
        return "parent_child", target, parent
    return strategy, target, parent if strategy == "parent_child" else 0


def make_chunks(passages, *, strategy, size, overlap=0, parent=1000, count=proxy_tokens):
    if (
        strategy not in STRATEGIES
        or size not in {128, 256, 384, 512, 768, 1024}
        or overlap not in {0, 10, 20}
    ):
        raise KnowledgeError("Choose a registered chunk strategy, size and overlap.")
    if parent not in {800, 1000, 1200}:
        raise KnowledgeError("Choose an 800, 1,000 or 1,200 token parent budget.")
    stats = Counter()
    chunks = []
    for p in passages:
        kind, target, parent_budget = _limits(strategy, size, parent, p)
        text = p.text
        units = list(_units(text))
        if not units:
            continue
        measure = _span_counter(text, p.title, count)
        costs = [measure(a, b) for a, b, _, _ in units]
        spans = []
        left = 0
        while left < len(units):
            if costs[left] > target:
                stats["held_oversize_table" if units[left][3] else "held_oversize_atomic_unit"] += 1
                left += 1
                continue
            right = left + 1
            measured = costs[left]
            while right < len(units):
                if costs[right] > target:
                    break
                if (
                    kind in {"structure", "parent_child"}
                    and units[right][2] != units[left][2]
                    and measured >= target * 0.40
                ):
                    break
                if (
                    kind == "recursive"
                    and units[right][2] != units[right - 1][2]
                    and measured >= target * 0.67
                ):
                    break
                if (
                    kind == "semantic"
                    and measured >= target * 0.50
                    and _semantic_edge(
                        text[units[right - 1][0] : units[right - 1][1]],
                        text[units[right][0] : units[right][1]],
                    )
                ):
                    stats["semantic_boundaries"] += 1
                    break
                proposed = measure(units[left][0], units[right][1])
                if proposed > target:
                    break
                measured = proposed
                right += 1
            a, b = units[left][0], units[right - 1][1]
            spans.append((left, right, a, b, measured))
            if not overlap:
                left = right
                continue
            next_left = right
            while (
                next_left > left + 1
                and measure(units[next_left - 1][0], b) <= target * overlap / 100
            ):
                next_left -= 1
            left = next_left

        prior = None
        for left, right, a, b, measured in spans:
            first, last = left, right
            if parent_budget:
                while (
                    first > 0
                    and costs[first - 1] <= target
                    and measure(units[first - 1][0], units[last - 1][1], False) <= parent_budget
                ):
                    first -= 1
                while (
                    last < len(units)
                    and costs[last] <= target
                    and measure(units[first][0], units[last][1], False) <= parent_budget
                ):
                    last += 1
            chunks.append(
                Chunk(
                    p.document,
                    p.version,
                    p.section,
                    a,
                    b,
                    units[first][0],
                    units[last - 1][1],
                    measured,
                    text[a:b],
                    p.title,
                )
            )
            if prior is not None:
                stats["overlap_characters"] += max(0, prior - a)
            prior = b
            stats["table_chunks"] += any(unit[3] for unit in units[left:right])
    stats["chunks"] = len(chunks)
    stats["characters"] = sum(len(chunk.text) for chunk in chunks)
    stats["tokens"] = sum(chunk.tokens for chunk in chunks)
    stats["max_tokens"] = max((chunk.tokens for chunk in chunks), default=0)
    return chunks, dict(stats)
