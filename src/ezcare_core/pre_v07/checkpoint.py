"""PMC continuation bound to an immutable predecessor and committed cursor."""

import json
import sqlite3
from contextlib import closing
from urllib.parse import parse_qs, urlsplit

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from .acquisition import BASE, CHECKPOINT, off_peak
from .permit import Permit

PIN = "1a95814754b2f1fbb33eea0a98da9ff6c3adde8fd213ef1c5d1a9dc1322219d6"
PARENT = PROJECT_ROOT / "local-data/pre-v07-data-continuation-002"


def policy():
    value = json.loads((PROJECT_ROOT / "docs/knowledge/pmc-checkpoint-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed PMC scope requires new approval")
    return value


class CheckpointPermit(Permit):
    pin = PIN
    load_policy = staticmethod(policy)
    default_home = PROJECT_ROOT / "local-data/pmc-checkpoint-001"

    def __init__(self, authorization, *, approve=False):
        if authorization != PIN:
            raise PermissionError("Exact checkpoint approval required")
        scope = policy()
        raw = (PARENT / "receipt.json").read_bytes()
        if digest(raw) != scope["parent_receipt_sha256"]:
            raise PermissionError("Prior PMC receipt changed")
        receipt = json.loads(raw)
        if receipt["components"]["datasets"]["status"] != "closed":
            raise PermissionError("The prior PMC component must be closed")
        self.known_roots = (PARENT / "data",)
        path = self.known_roots[0] / "registry/corpus.sqlite3"
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT cursor FROM discovery WHERE key=?", (CHECKPOINT,)).fetchone()
            counts = db.execute(
                "SELECT (SELECT count(*) FROM versions), (SELECT count(*) FROM artifacts)"
            ).fetchone()
        if (
            not row
            or digest(row[0].encode()) != scope["parent_checkpoint_sha256"]
            or counts != (scope["prior_committed_publications"], scope["prior_committed_artifacts"])
        ):
            raise PermissionError("The committed checkpoint or staged counts changed")
        saved = json.loads(row[0])
        self.prior_pages = saved["page"]
        self.checkpoint_url = saved["next_url"]
        query = self._parse_checkpoint(self.checkpoint_url)
        attempts = [r for r in receipt["requests"] if r["url"] == self.checkpoint_url]
        if (
            self.prior_pages != scope["prior_committed_pages"]
            or not query
            or len(attempts) != 1
            or attempts[0]["status"] != "unavailable"
        ):
            raise PermissionError("The checkpoint is not the approved uncommitted request")
        self.previously_requested = {r["url"] for r in receipt["requests"]}
        super().__init__(authorization, approve=approve)

    @staticmethod
    def _parse_checkpoint(url):
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        return (
            url.startswith(BASE + "?")
            and not parts.fragment
            and set(query) == {"verb", "resumptionToken"}
            and query["verb"] == ["ListRecords"]
            and len(query["resumptionToken"]) == 1
        )

    def request(self, component, url):
        if not off_peak():
            raise PermissionError("PMC continuation is approved only off peak")
        if url != self.policy["components"]["datasets"]["additional_routes"][0]:
            if not self._parse_checkpoint(url) or (
                url != self.checkpoint_url and url in self.previously_requested
            ):
                raise PermissionError("URL is outside the approved new-page sequence")
        super().request(component, url)
