"""Read verified institutional facts from the separately approved regional snapshot."""

import json
import re
import time

from ..knowledge.documents import canonical, digest
from ..knowledge.integrated_policy import HOME, PIN, policy
from ..knowledge.product_index import write_atomic
from .contracts import Listing

SNAPSHOT = HOME / "regional-directory.json"
CITIES = frozenset({"bengaluru", "chennai", "vellore"})


def verified(data):
    scope = policy()["discovery"]
    if set(data) != CITIES or sum(map(len, data.values())) > scope["max_new_hospitals"]:
        raise ValueError("Regional directory exceeds the approved cities or size.")
    result = {city: [Listing.model_validate(row) for row in rows] for city, rows in data.items()}
    rows = [row for listings in result.values() for row in listings]
    if len({row.id for row in rows}) != len(rows) or any(
        row.kind != "hospital"
        or not row.address
        or row.latitude is not None
        or row.longitude is not None
        or row.consultation_fee_inr is not None
        or row.wheelchair is not None
        or bool(row.specialties or row.languages)
        or any(s.origin != "official" or s.url not in scope["pages"] for s in row.sources)
        for row in rows
    ):
        raise ValueError("Regional directory includes facts outside the reviewed scope.")
    return result


def install(authorization, data):
    if authorization != PIN:
        raise PermissionError("The regional directory needs exact owner approval.")
    verified(data)
    HOME.mkdir(parents=True, exist_ok=True)
    write_atomic(SNAPSHOT, {"authorization": PIN, "facts": data, "sha256": digest(canonical(data))})


def lookup(preferences):
    if preferences.place not in CITIES or "hospital" not in preferences.kinds:
        return None
    try:
        if SNAPSHOT.stat().st_size > 65536:
            return None
        value = json.loads(SNAPSHOT.read_bytes())
        data = value["facts"]
        if value["authorization"] != PIN or value["sha256"] != digest(canonical(data)):
            return None
        rows = verified(data)[preferences.place]
    except (OSError, KeyError, ValueError, TypeError):
        return None
    terms = re.findall(r"\w+", (preferences.directory_query or "").casefold())
    now = time.time()
    return [
        row
        for row in rows
        if all(0 <= now - item.retrieved_at < 180 * 86400 for item in row.sources)
        and all(
            term in " ".join((row.name, row.address, *row.aliases)).casefold() for term in terms
        )
    ]
