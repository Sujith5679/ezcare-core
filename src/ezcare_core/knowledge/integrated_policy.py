"""Separate owner-approved local education, directory and Gateway execution scope."""

import json

from .documents import canonical, digest
from .registry import PROJECT_ROOT

PIN = "d42fc36250668eafc1bb51867d2907e7b2f920986b95063ba7d242f495d24d9a"
HOME = PROJECT_ROOT / "local-data/integrated-execution-001"


def policy():
    value = json.loads((PROJECT_ROOT / "docs/integrated-execution-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("The integrated execution scope changed.")
    return value


def authorized_local():
    try:
        return json.loads((HOME / "local-activation.json").read_bytes()) == {
            "authorization": PIN,
            "local_educational_reference": True,
        } and bool(policy()["knowledge"]["extend_existing_education_to_guests"])
    except (OSError, ValueError):
        return False
