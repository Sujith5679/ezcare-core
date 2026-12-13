"""Metadata-only India acquisition proposals; this module has no network capability."""

import json
import re
from collections import Counter

from .. import quality
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, load_registry, safe_path


def prepare(root):
    registry = load_registry()
    endpoints = {
        "icmr": ["https://stw.icmr.org.in/", "https://www.icmr.gov.in/copyright-policy"],
        "clinical_establishments": [
            "https://clinicalestablishments.mohfw.gov.in/en/standard-treatment-guidelines"
        ],
        "nhm": [registry.source("nhm").official_url, registry.source("nhm").policy_url],
        "ncvbdc": [registry.source("ncvbdc").official_url, registry.source("ncvbdc").policy_url],
        "ncdc": ["https://www.ncdc.mohfw.gov.in/includes/Footer/Copyright_Policy.php"],
    }
    curated = json.loads(
        (PROJECT_ROOT / "data/registry/curated-items.json").read_text(encoding="utf-8")
    )["items"]
    retained = [
        {
            key: row.get(key)
            for key in ("source", "key", "title", "url", "download_url", "rights_url", "license_id")
        }
        for row in curated
        if row.get("jurisdiction") == "IN"
    ]
    language_counts, potential = Counter(), []
    with quality._source(root) as source:
        for row in source.execute(
            "SELECT source,key,status,candidate FROM items ORDER BY source,key"
        ):
            metadata = json.loads(row["candidate"])
            fields = metadata.get("metadata", {})
            language_counts[str(fields.get("language", "not_declared_in_candidate_metadata"))] += 1
            text = (
                " ".join(
                    str(fields.get(key, ""))
                    for key in ("title", "language", "lang", "publication_language", "download_url")
                )
                + " "
                + metadata.get("url", "")
            )
            if re.search(r"\b(?:hindi|tamil)\b|हिंदी|हिन्दी|தமிழ்", text, re.I):
                potential.append(
                    {
                        "document": row["source"] + ":" + row["key"],
                        "journal_status": row["status"],
                        "status": "metadata_signal_only_translation_and_rights_unverified",
                    }
                )
    proposals = [
        {
            "source": name,
            "status": "requires_separate_owner_authorization",
            "exact_metadata_endpoints": urls,
            "metadata_phase_limits": {
                "requests": 6,
                "response_bytes": 2 * 1024**2,
                "transfer_bytes": 4 * 1024**2,
                "aggregate_storage_bytes": 8 * 1024**2,
                "concurrency": 1,
                "deadline_seconds": 45,
            },
            "publication_requests_authorized": 0,
            "next_phase": "resolve_exact_publication_and_item_rights_then_request_exact_download_authorization",
            "retained_artifacts": [r for r in retained if r["source"] == name],
            "preserve_existing_rights_holds": True,
            "reuse_existing_artifacts_before_redownload": True,
            "network_requests_executed": 0,
            "selection_priorities": [
                "missing_focused_topic",
                "warning_and_precaution_context",
                "India_guideline_jurisdiction",
                "official_Hindi_Tamil_provenance",
            ],
        }
        for name, urls in endpoints.items()
    ]
    result = {
        "schema_version": 1,
        "mode": "metadata_only_proposals_not_authorizations",
        "proposals": proposals,
        "metadata_language_counts": dict(language_counts),
        "hindi_tamil_metadata_signals": potential,
        "verified_hindi_tamil_publications": 0,
        "translation_provenance": "not_verified",
        "source_status_live_checked": False,
        "publisher_requests": 0,
        "clinical_review": "pending",
    }
    home = safe_path(root, "corpus", "recovery-e1.2")
    home.mkdir(parents=True, exist_ok=True)
    _write(safe_path(home, "india-source-proposals.json"), canonical(result))
    return {
        "sources": len(proposals),
        "hindi_tamil_metadata_signals": len(potential),
        "publisher_requests": 0,
        "sha256": digest(canonical(result)),
        "status": "owner_review_required",
    }
