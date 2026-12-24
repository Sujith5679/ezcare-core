"""Fresh PMC approval after an uncommitted first page."""

import json
import sqlite3
from contextlib import closing

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from .continuation import DataContinuation
from .permit import Permit

PIN = "01f9431a8856cd1900bc3e6f8a5f97656b577bf5ac784e14d21b0e2d05f04dd2"


def policy():
    value = json.loads((PROJECT_ROOT / "docs/pre-v07-data-continuation-002.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed recovery scope requires fresh approval")
    return value


class PmcRecovery(Permit):
    pin = PIN
    load_policy = staticmethod(policy)
    default_home = PROJECT_ROOT / "local-data/pre-v07-data-continuation-002"

    def __init__(self, authorization, *, approve=False):
        if authorization != self.pin:
            raise PermissionError("Exact PMC recovery approval required")
        scope = policy()
        previous = DataContinuation.default_home
        original = (previous / "receipt.json").read_bytes()
        if digest(original) != scope["parent_receipt_sha256"]:
            raise PermissionError("The prior receipt no longer matches the approved scope")
        receipt = json.loads(original)
        if (
            receipt["pin"] != scope["parent_permit_sha256"]
            or receipt["components"]["datasets"]["status"] != "closed"
        ):
            raise PermissionError("The prior acquisition must be closed")
        journal = previous / "data/registry/corpus.sqlite3"
        with closing(
            sqlite3.connect(journal.resolve().as_uri() + "?mode=ro", uri=True)
        ) as database:
            rows = database.execute(
                "SELECT (SELECT count(*) FROM versions), (SELECT count(*) FROM artifacts), (SELECT count(*) FROM discovery)"
            ).fetchone()
        if rows != (0, 0, 0):
            raise PermissionError(
                "The prior journal has committed data. An exact next-page scope is required."
            )
        super().__init__(authorization, approve=approve)
