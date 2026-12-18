"""Reuse exact requested local reviews through existing A4/B1 source and body gates."""

import sqlite3

from .. import quality
from ..benchmark_corpus import _passages, allowed_sections
from ..documents import Section, canonical, digest
from ..registry import KnowledgeError
from .parsers import item


def already_retained(root, pmcid):
    with sqlite3.connect(
        (root / "registry/corpus.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        return (
            db.execute(
                "select 1 from items where lower(key)=? and status='normalized' limit 1",
                (pmcid.casefold(),),
            ).fetchone()
            is not None
        )


def reviews(root, pages):
    selected = [
        p for p in pages if p["kind"] == "research" and already_retained(root, p["identity"])
    ]
    if not selected:
        return {}, []
    index_path = root / "corpus/manifests/quality.sqlite3"
    output, held = {}, []
    with (
        quality._source(root) as src,
        sqlite3.connect(index_path.resolve().as_uri() + "?mode=ro", uri=True) as db,
    ):
        db.row_factory = sqlite3.Row
        for page in selected:
            identity = "pubmed_central:" + page["identity"].lower()
            result = quality.document_quality(db, identity)
            allowed = allowed_sections(result)
            if not allowed or result["evidence"].get("license") not in {"cc_by_4_0", "cc0_1_0"}:
                held.append(
                    dict(
                        source_url=page["url"],
                        document_id=identity,
                        state="retained_secondary_rights_or_quality_held",
                        normalized_prose_retained=False,
                    )
                )
                continue
            ref = src.execute(
                "select * from (" + quality.SOURCE_QUERY + ") where document_id=?",
                (None,) * 4 + (identity,),
            ).fetchone()
            if ref is None or dict(ref) != result["reference"]:
                raise KnowledgeError("Requested retained review has stale source authority.")
            parts = list(_passages(root, dict(ref), result, allowed))
            if not parts:
                held.append(
                    dict(
                        source_url=page["url"],
                        document_id=identity,
                        state="retained_privacy_narrative_or_body_held",
                        normalized_prose_retained=False,
                    )
                )
                continue
            doc = quality._get_record(root, ref, {})
            raw = quality._file(root, ref["raw_path"], ref["raw_hash"])
            value = item(
                page["identity"],
                doc["title"],
                [Section(heading=p.heading or None, text=p.text) for p in parts],
                doc["source_url"],
                doc["license_id"],
                doc["publisher"],
                license_url=doc["license_url"],
                attribution=doc["attribution"],
                domain=page["domain"],
                original_document_id=identity,
                original_source_version=ref["source_version"],
                original_record_sha256=ref["normalized_hash"],
                original_record_path=ref["normalized_path"],
                original_raw_path=ref["raw_path"],
                original_raw_sha256=ref["raw_hash"],
                quality_index_sha256=digest(index_path.read_bytes()),
                quality_payload_sha256=digest(canonical(result)),
                source_sections=[p.section for p in parts],
                source_transformations="existing A4 exact-section edits and B1 eligibility/body exclusions",
                source_freshness="retained snapshot; no fresh clinical/retraction verification",
            )
            acquired = src.execute(
                "select acquired from versions where hash=? limit 1", (ref["source_version"],)
            ).fetchone()
            output[page["url"]] = dict(
                raw=raw,
                values=[value],
                row=dict(
                    sha256=ref["raw_hash"],
                    manifest_sha256="retained_exact_source_under_phase_a2",
                    started_epoch=acquired[0] if acquired else None,
                ),
            )
    return output, held
