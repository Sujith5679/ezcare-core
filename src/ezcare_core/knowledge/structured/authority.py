"""Request-scoped current-source authority and context resolution; no excerpt cache."""

import re
import time

from .. import quality
from ..benchmark_corpus import _passages, allowed_sections, audited_snapshot
from ..documents import Section, canonical, content_hash, digest
from ..registry import KnowledgeError
from .contracts import Context, Evidence, Range

CUES = {
    "negation": re.compile(r"\b(?:no|not|never|without|except|contraindicat\w*)\b", re.I),
    "uncertainty": re.compile(
        r"\b(?:may|might|uncertain\w*|insufficient|limited evidence|conflicting)\b", re.I
    ),
    "population": re.compile(
        r"\b(?:children|adults?|pregnan\w*|infants?|elderly|paediatric|pediatric)\b", re.I
    ),
}


class Unavailable(KnowledgeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


class Authority:
    """All caches die with this lookup; future E5 optimization must retain equivalent checks."""

    def __init__(self, root, expected):
        self.root, self.expected, self.loaded = root, expected, {}
        self.elapsed_ms = 0.0

    def __enter__(self):
        started = time.perf_counter()
        self.scope = audited_snapshot(self.root)
        self.manifest, self.db, self.current = self.scope.__enter__()
        self.elapsed_ms = (time.perf_counter() - started) * 1000
        if self.manifest != self.expected:
            self.scope.__exit__(None, None, None)
            raise Unavailable("stale_a4_authority")
        return self

    def __exit__(self, *args):
        return self.scope.__exit__(*args)

    def load(self, source, quality_hash):
        ref = source.model_dump() if hasattr(source, "model_dump") else source
        key = ref["document_id"]
        if self.current.get(key) != ref:
            raise Unavailable("withdrawn_superseded_or_stale_source")
        result = quality.document_quality(self.db, key)
        allowed = allowed_sections(result)
        if (
            not allowed
            or result["reference"] != ref
            or digest(canonical(result)) != quality_hash
            or result.get("pipeline_version") != quality.VERSION
        ):
            raise Unavailable("current_eligibility_or_permission_denied")
        if key in self.loaded:
            return self.loaded[key]
        doc = quality._get_record(self.root, ref, {})
        if (
            content_hash(doc["title"], tuple(Section.model_validate(s) for s in doc["sections"]))
            != result["original_content_sha256"]
        ):
            raise Unavailable("normalized_content_integrity_failure")
        quality._file(self.root, ref["raw_path"], ref["raw_hash"])
        parts = list(_passages(self.root, ref, result, allowed))
        if not parts:
            raise Unavailable("body_privacy_or_section_gate")
        safe = {p.section: p.text for p in parts}
        # Only genuinely empty allowed ancestors can be represented without a body passage.
        for index in allowed:
            if not doc["sections"][index - 1]["text"].strip():
                safe[index] = ""
        self.loaded[key] = (doc, result, set(allowed), safe)
        return self.loaded[key]

    @staticmethod
    def ancestors(result, section):
        parents, seen = [], set()
        parent = result["normalized_structure"][section - 1].get("parent")
        while parent is not None:
            if parent in seen or parent < 1 or parent >= section:
                raise Unavailable("invalid_source_hierarchy")
            seen.add(parent)
            parents.append(parent)
            parent = result["normalized_structure"][parent - 1].get("parent")
        return tuple(parents)

    def inspect(self, record, budget, *, include_text=False):
        doc, result, allowed, safe = self.load(record.source, record.quality_hash)
        if (
            record.section not in allowed
            or doc.get("language") != record.language
            or result["evidence"]["license"] != record.license
            or result["evidence"]["publication_type"] != record.source_type
            or record.clinical_review != "pending"
        ):
            raise Unavailable("record_scope_or_permission_mismatch")
        if (
            record.publisher != result["source_publisher"]
            or record.source_url != doc["source_url"]
            or record.license_url != result["evidence"]["license_url"]
            or record.attribution != doc["attribution"]
            or record.jurisdiction != doc["jurisdiction"]
            or record.original_content_hash != result["original_content_sha256"]
            or record.cleaned_content_hash != result["cleaned_content_sha256"]
            or record.published_on != result["evidence"].get("published_on")
            or record.revised_on != result["evidence"].get("revised_on")
        ):
            raise Unavailable("source_metadata_or_content_hash_mismatch")
        parents = self.ancestors(result, record.section)
        required = (record.section, *parents)
        if parents != record.context.ancestors or any(
            i not in allowed or i not in safe for i in required
        ):
            raise Unavailable("required_context_unavailable")
        text = safe[record.section]
        if (
            not 0 <= record.start < record.end <= len(text)
            or digest(text[record.start : record.end].encode()) != record.span_hash
            or digest(text.encode()) != record.section_hash
            or record.context.start != 0
            or record.context.end != len(text)
        ):
            raise Unavailable("source_span_integrity_failure")
        for index in required:
            if record.context.section_hashes.get(str(index)) != digest(safe[index].encode()):
                raise Unavailable("required_context_hash_changed")
        for item in (*record.qualifications, *record.cues):
            if item.end > len(text) or digest(text[item.start : item.end].encode()) != item.sha256:
                raise Unavailable("qualification_integrity_failure")
        needed = sum(len(safe[index]) for index in required)
        if needed > budget:
            return {
                "outcome": "insufficient_context",
                "required_characters": needed,
                "allowed_characters": budget,
                "context": [],
                "clinical_review": "pending",
            }
        spans = []
        for index in required:
            span = {
                "section": index,
                "start": 0,
                "end": len(safe[index]),
                "sha256": digest(safe[index].encode()),
                "role": "evidence_section" if index == record.section else "ancestor",
            }
            if include_text:
                span["text"] = safe[index]
            spans.append(span)
        output = {
            "outcome": "source_context_verified",
            "required_characters": needed,
            "context": spans,
            "clinical_review": "pending",
            "clinical_applicability": "unassessed",
        }
        if include_text:
            output["source_excerpt"] = text[record.start : record.end]
        return output

    def import_record(self, row):
        doc, result, allowed, safe = self.load(row["source"], row["quality_sha256"])
        section = row["section"]
        if section not in safe or section not in allowed:
            raise Unavailable("imported_section_denied")
        text = safe[section]
        parents = self.ancestors(result, section)
        if list(parents) != row["required_source_context"]["ancestor_sections"]:
            raise Unavailable("imported_ancestor_mismatch")
        if (
            row["end"] > len(text)
            or digest(text[row["start"] : row["end"]].encode()) != row["sha256"]
        ):
            raise Unavailable("imported_span_mismatch")
        missing = [i for i in (section, *parents) if i not in safe or i not in allowed]
        # Preserve a pointer even if an ancestor cannot be resolved; lookup reports insufficiency.
        hashes = {
            str(i): digest(safe[i].encode())
            for i in (section, *parents)
            if i in safe and i in allowed
        }
        cues = tuple(
            Range(start=m.start(), end=m.end(), sha256=digest(m.group().encode()), kind=kind)
            for kind, pattern in CUES.items()
            for m in pattern.finditer(text)
        )
        record = Evidence(
            id=row["id"],
            source=row["source"],
            section=section,
            start=row["start"],
            end=row["end"],
            offset_basis=row["offset_basis"],
            span_hash=row["sha256"],
            section_hash=row["section_sha256"],
            original_content_hash=row["original_content_sha256"],
            cleaned_content_hash=row["cleaned_content_sha256"],
            quality_hash=row["quality_sha256"],
            source_type=row["publication_type"],
            collection=row["composition"],
            publisher=row["publisher"],
            source_url=row["source_url"],
            attribution=row["attribution"],
            license=row["license"],
            license_url=row["license_url"],
            operations=("offline_lookup", "source_context_inspection"),
            published_on=row["published_on"],
            revised_on=row["revised_on"],
            language=doc["language"],
            jurisdiction=row["jurisdiction"],
            qualifications=tuple(Range(**q) for q in row["qualifications"]),
            cues=cues,
            context=Context(start=0, end=len(text), ancestors=parents, section_hashes=hashes),
        )
        return record, missing
