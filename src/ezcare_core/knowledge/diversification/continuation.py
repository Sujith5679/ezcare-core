"""Separately authorized correction of the three consumed XML routes, with no retries."""

import json
import time
from urllib.robotparser import RobotFileParser

from ..controlled.network import BatchFetch
from ..documents import canonical, digest
from ..registry import PROJECT_ROOT, KnowledgeError
from .acquisition import manifest as initial_manifest

PIN = "ec0cd13ac9ed6dd23a4ce7c0e5b41f9b2eadb1c6a40f6546fd82ec27377075be"


def manifest():
    value = json.loads(
        (PROJECT_ROOT / "docs/knowledge/phase-a2-diversification-002.json").read_text(
            encoding="utf-8"
        )
    )
    if digest(canonical(value)) != PIN:
        raise KnowledgeError("Changed continuation requires new authority.")
    return value


def acquire(root, authorization):
    if authorization != PIN:
        raise KnowledgeError("Explicit continuation digest required.")
    m = manifest()
    prior = BatchFetch(root, initial_manifest(), allow_network=False)
    rule = m["prior_robots"]
    row, body = prior.get(rule["url"])
    if not body or digest(body) != rule["sha256"]:
        raise KnowledgeError("Prior robots receipt changed.")
    robots = RobotFileParser()
    robots.parse(body.decode("utf-8-sig").splitlines())
    fetch = BatchFetch(root, m, allow_network=True)
    permit = fetch.home / "authorization.json"
    if not permit.exists():
        fetch.write_report(
            permit,
            canonical(
                {
                    "manifest_sha256": PIN,
                    "authority": "owner_explicit_bounded_continuation_reply",
                    "expires_epoch": time.time() + 180,
                }
            ),
        )
    until = json.loads(permit.read_text(encoding="utf-8"))["expires_epoch"]
    fetch.cancelled = lambda: time.time() >= until
    outcomes = []
    for p in m["pages"]:
        if time.time() >= until or not robots.can_fetch("EzCare-Research", p["url"]):
            break
        from .retained import already_retained

        if already_retained(root, p["identity"]):
            outcomes.append({"url": p["url"], "state": "already_retained_no_network"})
            continue
        row, body = fetch.get(p["url"])
        outcomes.append({k: row[k] for k in ("url", "state", "status", "sha256") if k in row})
        if row.get("status") in {401, 403, 429}:
            break
    result = dict(
        manifest_sha256=PIN,
        requests=fetch.receipt["requests"],
        charged_transfer_bytes=fetch.receipt["transferred"],
        observed_body_bytes=sum(p.get("bytes", 0) for p in fetch.receipt["pages"]),
        outcomes=outcomes,
        cost_inr=0,
    )
    fetch.write_report(fetch.home / "acquisition.json", canonical(result))
    return result
