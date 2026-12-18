"""Immutable Phase A2 permit using the existing bounded HTTPS ledger."""

import json
import time
import zlib
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from ..controlled.network import BatchFetch
from ..documents import canonical, digest
from ..oer import rights
from ..registry import PROJECT_ROOT, KnowledgeError

PIN = "f847325a20e4884950d20d7a523c1757d03f8694c9f23fb1d205b55eb74785c0"
PATH = PROJECT_ROOT / "docs/knowledge/phase-a2-diversification-001.json"


def manifest():
    value = json.loads(PATH.read_text(encoding="utf-8"))
    if digest(canonical(value)) != PIN:
        raise KnowledgeError("Changed diversification scope requires new authorization.")
    return value


def decoded(raw):
    """Keep the wire hash/transfer count; bound gzip expansion independently."""
    if raw.startswith(b"\x1f\x8b"):
        decoder = zlib.decompressobj(16 + zlib.MAX_WBITS)
        raw = decoder.decompress(raw, 8 * 1024**2 + 1)
        if len(raw) > 8 * 1024**2 or not decoder.eof or decoder.unused_data:
            raise KnowledgeError("Compressed API envelope exceeds its single-body bound.")
    return raw


def acquire(root, authorization):
    if authorization != PIN:
        raise KnowledgeError("The exact explicitly approved A2 digest is required.")
    m = manifest()
    fetch = BatchFetch(root, m, allow_network=True)
    permit = fetch.home / "authorization.json"
    if not permit.exists():
        fetch.write_report(
            permit,
            canonical(
                {
                    "manifest_sha256": PIN,
                    "authority": "owner_explicit_bounded_batch_reply",
                    "expires_epoch": time.time() + m["limits"]["deadline_seconds"],
                }
            ),
        )
    until = json.loads(permit.read_text(encoding="utf-8"))["expires_epoch"]
    fetch.cancelled = lambda: time.time() >= until
    robots, permitted_books, stopped, outcomes = {}, {}, set(), []
    api_kinds = {
        "research",
        "wikipedia",
        "questions",
        "answers",
        "comments",
        "chemical",
        "chembl_status",
    }
    for page in m["pages"]:
        host = urlsplit(page["url"]).hostname
        if time.time() >= until:
            outcomes.append({"url": page["url"], "state": "authorization_expired"})
            break
        if host in stopped:
            outcomes.append({"url": page["url"], "state": "publisher_held"})
            continue
        if page["kind"] == "research":
            from .retained import already_retained

            if already_retained(root, page["identity"]):
                outcomes.append({"url": page["url"], "state": "already_retained_no_network"})
                continue
        rule = robots.get(host)
        if page["kind"] != "robots" and (
            (rule is not None and not rule.can_fetch("EzCare-Research", page["url"]))
            or (rule is None and page["kind"] not in api_kinds)
        ):
            outcomes.append({"url": page["url"], "state": "robots_held"})
            continue
        if page["kind"] == "book" and not permitted_books.get(page["book"]):
            outcomes.append({"url": page["url"], "state": "rights_held"})
            continue
        row, raw = fetch.get(page["url"])
        outcomes.append({k: row[k] for k in ("url", "state", "status", "sha256") if k in row})
        if row.get("status") in {401, 403, 429}:
            stopped.add(host)
        if raw and page["kind"] == "robots":
            rule = RobotFileParser()
            rule.parse(raw.decode("utf-8-sig").splitlines())
            robots[host] = rule
        elif raw and page["kind"] == "policy":
            permitted_books[page["book"]] = (
                rights(raw)["rights_state"] == "permitted_text_scope_with_conditions"
            )
        elif raw and page["role"] == "diversification_api":
            try:
                value = json.loads(decoded(raw))
                if (
                    value.get("backoff")
                    or value.get("error_id")
                    or value.get("quota_remaining") == 0
                ):
                    stopped.add(host)
            except (ValueError, TypeError, AttributeError, zlib.error, KnowledgeError):
                stopped.add(host)
    result = {
        "manifest_sha256": PIN,
        "requests": fetch.receipt["requests"],
        "charged_transfer_bytes": fetch.receipt["transferred"],
        "observed_body_bytes": sum(p.get("bytes", 0) for p in fetch.receipt["pages"]),
        "outcomes": outcomes,
        "cost_inr": 0,
        "model_calls": 0,
    }
    fetch.write_report(fetch.home / "acquisition.json", canonical(result))
    return result
