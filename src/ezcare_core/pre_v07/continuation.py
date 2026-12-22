"""Separately approved data-only continuation; original failed receipt is immutable."""

import json

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from .permit import Permit

PIN = "05bfb89a52a5b2caeb567f21384d3e0e178589eaa0a5ca0331061f216184c5b5"


def policy():
    value = json.loads((PROJECT_ROOT / "docs/pre-v07-data-continuation-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed continuation requires fresh approval")
    return value


class DataContinuation(Permit):
    pin = PIN
    load_policy = staticmethod(policy)
    default_home = PROJECT_ROOT / "local-data/pre-v07-data-continuation-001"
