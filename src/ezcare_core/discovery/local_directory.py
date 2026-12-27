"""Local search over a bounded, explicitly reviewed hospital fact snapshot."""

import json
import re
import time
from urllib.parse import urlsplit

from ..knowledge.documents import canonical, digest
from ..knowledge.product_index import write_atomic
from ..knowledge.workspace_index import HOME, PIN, policy
from .contracts import Listing

SNAPSHOT = HOME / "delhi-directory.json"


def verified_rows(rows):
    scope = policy()["discovery"]
    if not 0 < len(rows) <= scope["max_hospitals"]:
        raise PermissionError("The approved hospital snapshot size was exceeded.")
    values = [Listing.model_validate(row) for row in rows]
    if len({row.id for row in values}) != len(values) or any(
        row.kind != "hospital"
        or not row.address
        or row.latitude is not None
        or row.longitude is not None
        or row.consultation_fee_inr is not None
        or row.wheelchair is not None
        or bool(row.specialties or row.languages)
        or any(
            source.origin != "official" or source.url not in scope["urls"] for source in row.sources
        )
        or (
            row.website
            and not urlsplit(row.website).hostname.endswith(".gov.in")
            and not row.website.startswith("https://aiims.edu/")
        )
        for row in values
    ):
        raise PermissionError("The snapshot contains facilities outside its reviewed sources.")
    return values


def install(authorization, rows):
    if authorization != PIN:
        raise PermissionError("Explicit approval for the local public directory is required.")
    payload = [row.model_dump(mode="json") for row in verified_rows(rows)]
    SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
    write_atomic(
        SNAPSHOT, {"authorization": PIN, "rows": payload, "sha256": digest(canonical(payload))}
    )
    return len(payload)


def lookup(preferences):
    if preferences.place not in {"delhi", "connaught_place"} or "hospital" not in preferences.kinds:
        from .regional_directory import lookup as regional_lookup

        return regional_lookup(preferences)
    try:
        if SNAPSHOT.stat().st_size > 65536:
            return None
        value = json.loads(SNAPSHOT.read_bytes())
        if value.get("authorization") != PIN or value.get("sha256") != digest(
            canonical(value["rows"])
        ):
            return None
        items = verified_rows(value["rows"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    terms = re.findall(r"\w+", (preferences.directory_query or "").casefold())
    now = time.time()
    return [
        row
        for row in items
        if all(0 <= now - source.retrieved_at <= 180 * 86400 for source in row.sources)
        and all(
            term in " ".join((row.name, row.address, *row.aliases)).casefold() for term in terms
        )
    ]
