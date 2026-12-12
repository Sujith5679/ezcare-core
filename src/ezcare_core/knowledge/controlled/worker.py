"""Read-only worker for exact artifact checks, A4 and fixture chunk planning."""

import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from .. import quality
from ..benchmark_chunks import make_chunks
from ..benchmark_corpus import INDIVIDUAL_NARRATIVE, Passage, allowed_sections, audited_snapshot
from ..corpus import Candidate, Record, record
from ..documents import content_hash, digest, parse_document, safe_xml
from ..quality_formats import source_analysis
from ..quality_rules import assess, signatures
from ..registry import KnowledgeError, load_registry, safe_path
from .contracts import Item
from .fixtures import details
from .policy import EXACT_REPLAY, eligible_license

DENIED_EVENTS = {
    "socket.__new__",
    "socket.getaddrinfo",
    "socket.connect",
    "socket.bind",
    "os.system",
    "subprocess.Popen",
    "os.spawn",
    "os.exec",
    "os.mkdir",
    "os.remove",
    "os.rename",
    "os.unlink",
    "os.rmdir",
    "os.symlink",
    "os.link",
}


def guard(event, args):
    if event in DENIED_EVENTS:
        raise PermissionError("The E parser worker is offline and read only.")
    if (
        event == "open"
        and type(args[2]) is int
        and args[2] & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    ):
        raise PermissionError("The E parser worker cannot write files.")


def synthetic(item):
    expected, raw = details(item.fixture)
    if item != expected or digest(raw) != item.version:
        raise KnowledgeError("The synthetic artifact pin failed.")
    if item.fixture == "timeout":
        time.sleep(3)
    if not raw.lstrip().startswith((b"<document", b"<!DOCTYPE")):
        raise KnowledgeError("The artifact format is outside the supported XML envelope.")
    tree = safe_xml(raw)
    if any(node.tag not in {"document", "title", "section"} for node in tree.iter()):
        raise KnowledgeError("The fixture contains unexpected markup.")
    parsed = parse_document(raw, "xml", language=item.language)
    candidate = Candidate(
        source="fixture",
        directory="fixture",
        category="education",
        key=item.document.split(":")[1],
        url=f"https://fixture.example.test/education/{item.document.split(':')[1]}",
    )
    normalized = record(
        candidate,
        parsed,
        publisher="Synthetic publisher",
        license_id=item.license,
        license_url="https://fixture.example.test/rights",
        jurisdiction=item.jurisdiction,
        redistribution="Synthetic fixture only",
        attribution="Synthetic publisher fixture",
        audience="public",
        publication_type=item.kind,
        correction_status="notice_present" if item.fixture == "correction" else "none",
    )
    doc = normalized.model_dump(mode="json")
    analysis = source_analysis(doc, raw, ".xml") | {"visual_sections": []}
    return normalized, doc, assess(doc, analysis), digest(raw), False


def retained(root, item):
    if item.document not in EXACT_REPLAY or not load_registry().source(item.source).enabled:
        raise KnowledgeError("The publication is outside the reviewed retained-item policy.")
    with audited_snapshot(root) as (_, db, current):
        ref = current.get(item.document)
        if not ref or ref["source_version"] != item.version or ref["source"] != item.source:
            raise KnowledgeError("The retained version is no longer current.")
        original = quality.document_quality(db, item.document)
        if (
            original["reference"] != ref
            or not allowed_sections(original)
            or (original["evidence"]["license"] != item.license)
        ):
            raise KnowledgeError("The retained version has unresolved A4 gates.")
        paths = [
            safe_path(root, *ref[field].split("/")) for field in ("raw_path", "normalized_path")
        ]
        if sum(path.stat().st_size for path in paths) != item.bytes_to_verify:
            raise KnowledgeError("The retained artifact size differs from the current receipt.")
        if paths[0].suffix not in {".xml", ".json"}:
            raise KnowledgeError("The retained artifact type is outside the E replay scope.")
        doc = quality._get_record(root, ref, {})
        normalized = Record.model_validate(doc)
        checked, _, _ = quality._inspect(root, ref, {}, {}, {})
        if checked["cleaned_content_sha256"] != original["cleaned_content_sha256"]:
            raise KnowledgeError("The A4 derived receipt failed reproduction.")
    return normalized, doc, checked, ref["raw_hash"], True


def inspect(root, item, mode="check"):
    if mode == "government-parse":
        from .government import inspect_staged

        return inspect_staged(root, item)
    if not eligible_license(item.license) or item.status in {
        "withdrawn",
        "withdrawn_or_superseded",
    }:
        raise KnowledgeError(
            "Rights and current-source eligibility are required before opening bytes."
        )
    normalized, doc, result, raw_hash, already = (
        synthetic(item) if item.fixture else retained(root, item)
    )
    url = urlsplit(normalized.source_url)
    trusted_hosts = {"fixture.example.test"} if item.fixture else {"www.ncbi.nlm.nih.gov"}
    if (
        normalized.document_id != item.document
        or normalized.source_id != item.source
        or normalized.license_id != item.license
        or normalized.clinical_review != "pending"
        or not normalized.attribution
        or not normalized.license_url
        or content_hash(normalized.title, normalized.sections) != normalized.content_sha256
        or url.scheme != "https"
        or url.hostname not in trusted_hosts
        or url.username
        or url.password
    ):
        raise KnowledgeError("Publisher identity, rights or normalized content integrity failed.")
    allowed = allowed_sections(result) or []
    sections = quality._edited_sections(doc, result)
    reason = list(result["eligibility_reasons"])
    if INDIVIDUAL_NARRATIVE.search(doc["title"]) or any(
        INDIVIDUAL_NARRATIVE.search(sections[index - 1]["text"]) for index in allowed
    ):
        allowed, reason = [], ["privacy_review_required", *reason]
    accepted = bool(allowed)
    bands = signatures(doc, result)[2] if accepted else []
    summary = {
        "raw_sha256": raw_hash,
        "normalized_sha256": normalized.content_sha256,
        "cleaned_sha256": result["cleaned_content_sha256"],
        "quality_pipeline": quality.VERSION,
        "a4_eligible": accepted,
        "a4_state": result["eligibility"],
        "gates": sorted(set(reason)),
        "eligible_sections": len(allowed),
        "held_sections": len(result["section_holds"]),
        "derived_corrections": len(result["section_transformations"])
        + len(result["metadata_transformations"]),
        "fixture_verified": bool(item.fixture),
        "retained_corpus_duplicate": already,
        "signature_bands": [value for kind, value in bands if kind == "shingle_band"],
        "clinical_review": "pending",
    }
    if accepted:
        summary["rights"] = {
            "publisher": normalized.publisher,
            "source_url": normalized.source_url,
            "license_url": normalized.license_url,
            "attribution": normalized.attribution,
            "redistribution": normalized.redistribution,
        }
    if mode == "preview":
        if not accepted:
            raise KnowledgeError("The candidate preview is held.")
        summary["preview"] = sections[allowed[0] - 1]["text"][:800]
    if mode == "plan":
        if not accepted or not item.fixture:
            raise KnowledgeError("Chunk planning is confined to an eligible synthetic fixture.")
        units = [
            Passage(
                item.document,
                item.version,
                index,
                sections[index - 1]["text"],
                "body",
                "",
                "",
                item.kind,
                result["eligibility"],
            )
            for index in allowed
        ]
        chunks, stats = make_chunks(
            units, strategy="parent_child", size=384, overlap=10, parent=800
        )
        summary["layout"] = {
            "synthetic": True,
            "estimator": "proxy_tokens",
            "children": len(chunks),
            "parent_spans": len({(x.section, x.parent_start, x.parent_end) for x in chunks}),
            "approximate_tokens": stats["tokens"],
            "estimated_vector_bytes": len(chunks) * 384 * 4,
            "generated_vectors": 0,
        }
    return summary


def main():
    sys.addaudithook(guard)
    try:
        payload = json.loads(sys.stdin.buffer.read(16_384))
        root = Path(payload["root"]).resolve(strict=True)
        result = inspect(root, Item(**payload["item"]), payload["mode"])
    except (KnowledgeError, OSError, ValueError, KeyError, TypeError, RecursionError):
        return 2
    print(json.dumps(result, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
