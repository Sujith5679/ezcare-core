"""Explicit PMC status checks. Publisher responses remain advisory."""

import json
import re
from datetime import UTC, datetime

from .acquisition import Fetcher, FetchError
from .corpus import BudgetError, Candidate
from .corpus_cli import _client
from .quality import _file
from .registry import KnowledgeError
from .research import _cloud_metadata


async def _status(candidate, fetch, previous):
    try:
        _, version, meta_path, _, metadata = await _cloud_metadata(candidate, fetch)
    except (FetchError, KnowledgeError) as exc:
        if isinstance(exc, BudgetError):
            raise
        return {
            "document_id": f"{candidate.source}:{candidate.key}",
            "state": "unknown_or_unavailable",
        }
    if metadata["is_retracted"] is True:
        state = "retraction_reported"
    elif metadata.get("is_withdrawn") is True:
        state = "withdrawal_reported"
    elif metadata.get("is_corrected") is True:
        state = "correction_reported"
    elif metadata["is_retracted"] is not False:
        state = "unknown_or_unavailable"
    elif previous and version != previous:
        state = "different_publisher_version_requires_review"
    else:
        state = "no_retraction_flag_in_checked_metadata"
    return {
        "document_id": f"{candidate.source}:{candidate.key}",
        "state": state,
        "publisher_version": version,
        "previous_publisher_version": previous or None,
        "metadata_path": meta_path,
    }


async def check_status(root, source, documents):
    selected = []
    for identity in documents:
        key = identity.split(":", 1)[1].casefold()
        row = source.execute(
            """SELECT i.candidate,v.record_path,a.hash FROM items i
               JOIN versions v ON v.item=i.id AND v.hash=i.current_hash
               JOIN artifacts a ON a.path=v.record_path
               WHERE i.source='pubmed_central' AND i.key=? AND i.status='normalized'""",
            (key,),
        ).fetchone()
        if row is None:
            raise KnowledgeError("The PMC identifier is not present in the accepted local corpus.")
        candidate = Candidate.model_validate_json(row["candidate"])
        if not re.fullmatch(r"PMC[1-9][0-9]{0,15}", candidate.identifiers.get("pmcid", "")):
            raise KnowledgeError("An accepted PMC identity is required.")
        doc = json.loads(_file(root, row["record_path"], row["hash"]))
        previous = doc.get("source_metadata", {}).get("publisher_version") or ""
        selected.append((candidate, int(previous) if str(previous).isdigit() else 0))
    async with _client() as client:
        fetch = Fetcher(
            client, max_bytes=16 * 1024**2, max_requests=4 * len(documents), concurrency=1
        )
        results = [await _status(candidate, fetch, previous) for candidate, previous in selected]
        return {
            "checked_at": datetime.now(UTC).isoformat(),
            "reports": results,
            "requests": fetch.requests,
            "transferred_bytes": fetch.transferred,
        }
