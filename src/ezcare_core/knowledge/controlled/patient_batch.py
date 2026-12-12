"""Resume the approved E1 batch through the canonical journal and E review ledger."""

import json
from collections import Counter
from urllib.robotparser import RobotFileParser

from ..corpus import Candidate, Corpus, Record
from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import KnowledgeError, safe_path
from .contracts import Gap, Item
from .government import describe, discover
from .network import BatchFetch
from .patient_centric import ASPECTS
from .patient_centric import manifest as patient_manifest
from .store import Store
from .worker_client import run_worker


def load_batch(root, name):
    if name not in {"government", "wayne"}:
        raise KnowledgeError("Unknown approved patient acquisition batch.")
    filename = f"patient-{'government' if name == 'government' else 'wayne'}-batch.json"
    value = json.loads(safe_path(root, "registry", filename).read_text())
    caps = (
        (20, 80, 50 * 1024**2, 100 * 1024**2, 2 * 1024**2)
        if name == "government"
        else (1, 8, 8 * 1024**2, 12 * 1024**2, 8 * 1024**2)
    )
    limits = value["limits"]
    if (
        value["schema_version"] != 1
        or len(value["pages"]) > 80
        or any(
            type(limits[key]) is not int or not 1 <= limits[key] <= cap
            for key, cap in zip(
                ("publications", "requests", "transfer_bytes", "storage_bytes", "response_bytes"),
                caps,
                strict=True,
            )
        )
        or limits["concurrency"] != 1
        or limits["interval_seconds"] < 1
    ):
        raise KnowledgeError("The pinned batch exceeds owner authorization.")
    hosts = (
        {"www.sahealth.sa.gov.au", "www.healthnz.govt.nz"}
        if name == "government"
        else {"digitalcommons.wayne.edu"}
    )
    from urllib.parse import urlsplit

    if any(urlsplit(p["url"]).hostname not in hosts for p in value["pages"]):
        raise KnowledgeError("A batch destination is outside the approved publishers.")
    return value


def access(fetch, source, url):
    rows = [p for p in fetch.manifest["pages"] if p["source"] == source and p["role"] == "robots"]
    if len(rows) != 1:
        return False
    try:
        _, body = fetch.get(rows[0]["url"])
    except KnowledgeError:
        return False
    if not body:
        return False
    rules = RobotFileParser()
    rules.parse(body.decode("utf-8").splitlines())
    return rules.can_fetch("EzCare-Research", url)


def policy_evidence(fetch, source):
    # Exact retained policy bodies were inspected for scope and exceptions. No item override.
    expected = {
        "sa_health": (
            "https://www.sahealth.sa.gov.au/wps/wcm/connect/public+content/sa+health+internet/about+us/website+information/copyright",
            "df9f736296eb582f178573358055bdf2321146b2a5d62d4ba258dccfdfac240e",
        ),
        "health_new_zealand": (
            "https://www.healthnz.govt.nz/copyright",
            "d13d8fca3a4ee374da62bcef33680bba219b6d563ed81158e97c080849c7372e",
        ),
    }
    url, sha = expected[source]
    row, body = fetch.get(url)
    return {
        "url": url,
        "sha256": row.get("sha256"),
        "verified_first_party_cc_by_4_0": bool(body and digest(body) == sha),
        "exceptions": ["third_party_content", "images", "logos", "specific_item_terms"],
        "policy_does_not_override_item_restrictions": True,
    }


def stage(corpus, store, fetch, page, raw, policy):
    _, evidence = describe(raw, page["source"], page["url"], policy)
    if evidence["canonical_url"] != page.get("canonical_url", page["url"]):
        raise KnowledgeError("Pin the exact official canonical alias before candidate staging.")
    directory = page["source"] + "/patient_education"
    candidate = Candidate(
        source=page["source"],
        directory=directory,
        category="patient_education",
        key=digest(evidence["canonical_url"].encode())[:24],
        url=evidence["canonical_url"],
        metadata={"batch": fetch.manifest["id"], "rights": evidence["rights"]},
    )
    corpus.discover([candidate], downloaded=True)
    journal = corpus.item(candidate)
    raw_path = corpus.artifact(directory, "raw", "html", raw)
    fetch.bind_canonical(page["url"], raw_path)
    item = Item(
        f"{candidate.source}:{candidate.key}",
        digest(raw),
        candidate.source,
        "cc_by_4_0"
        if evidence["rights"] == "first_party_scope_checked"
        else "item_rights_unresolved",
        "patient_education",
        "en",
        evidence["jurisdiction"],
        len(raw),
        "current",
    )
    for topic in page.get("topic_ids", []):
        gap = Gap(topic, "patient_education", "patient_education", jurisdiction=item.jurisdiction)
        store.ensure_gap(gap, resume=True)
        row = store.register(gap.id, item)
        store.status(
            gap.id,
            acquisition="staged",
            resolution="rights_review_required" if item.license != "cc_by_4_0" else "open",
        )
    if not page.get("topic_ids"):
        raise KnowledgeError("A verified source-topic association is required before intake.")
    if row["state"] not in {"discovered", "approved_for_acquisition", "acquired", "normalized"}:
        return row
    if item.license != "cc_by_4_0":
        corpus.transition(journal, "rights_review_required", evidence["rights"], downloaded=True)
        return store.advance(
            item.id,
            "rights_review_required",
            evidence["rights"],
            evidence
            | {
                "raw_path": raw_path,
                "a4_eligible": False,
                "a4_state": "not_run_rights_hold",
                "aspects": [],
            },
        )
    stage_receipt = {
        "candidate": candidate.model_dump(mode="json"),
        "raw_path": raw_path,
        "policy": policy,
    }
    corpus.save_cursor("e1-intake:" + item.id, canonical(stage_receipt).decode())
    if row["state"] == "discovered":
        store.advance(item.id, "approved_for_acquisition", "owner_approved_exact_source_batch")
    if store.candidate(item.id)["state"] == "approved_for_acquisition":
        store.advance(item.id, "acquired", "verified_raw_checksum")
    try:
        result = run_worker(corpus.root, item, mode="government-parse", seconds=15)
    except (KnowledgeError, TimeoutError):
        corpus.transition(journal, "quarantined", "isolated_parse_failure", downloaded=True)
        return store.advance(
            item.id, "quarantined", "isolated_parse_failure", {"a4_eligible": False}
        )
    normalized = Record.model_validate(result["record"])
    sensitive = result["quality"]["eligibility"] in {
        "privacy_review_required",
        "untrusted_content_review",
    }
    if sensitive:
        corpus.transition(journal, "quarantined", "a4_privacy_or_untrusted_hold", downloaded=True)
    else:
        corpus.accept(journal, normalized, raw_path, directory)
    if store.candidate(item.id)["state"] == "acquired":
        store.advance(item.id, "normalized", "isolated_a4_checked")
    result.pop("record")  # The ledger stores findings, not a second medical text copy.
    result["normalized_sha256"] = normalized.content_sha256
    result["cleaned_sha256"] = result["quality"]["cleaned_content_sha256"]
    state = "eligible_for_offline_review" if result["a4_eligible"] else "quality_review_required"
    if result["quality"]["eligibility"] == "privacy_review_required":
        state = "privacy_review_required"
        result = {
            "a4_eligible": False,
            "a4_state": "privacy_review_required",
            "normalized_sha256": normalized.content_sha256,
            "cleaned_sha256": result["cleaned_sha256"],
            "clinical_review": "pending",
        }
    if corpus.item(candidate)["status"] == "duplicate":
        state = "duplicate_candidate"
    return store.advance(item.id, state, "a4_candidate_review_only", result)


def run(root, *, fetch_live=False):
    manifest = load_batch(root, "government")
    fetch = BatchFetch(root, manifest, allow_network=fetch_live)
    records, blocked = [], []
    with Corpus(root, 2**63 - 1) as corpus, Store(root) as store:
        baseline = corpus.cursor("e1-government-artifact-baseline")
        if baseline is None:
            baseline = str(corpus.stored_bytes)
            corpus.save_cursor("e1-government-artifact-baseline", baseline)
        corpus.storage_limit = int(baseline) + manifest["limits"]["storage_bytes"] - 2 * 1024**2
        existing = {r["url"]: r for r in fetch.receipt["pages"]}
        for page in manifest["pages"]:
            if page["role"] != "content":
                continue
            source, url = page["source"], page["url"]
            # Permission failures block all subsequent requests for that publisher in this batch.
            if not access(fetch, source, url):
                blocked.append({"url": url, "reason": "robots_disallow_or_unverified"})
                continue
            if url not in existing and (
                not fetch_live
                or any(
                    r["item"]["source"] == source and r["state"] == "rights_review_required"
                    for r in records
                )
            ):
                blocked.append(
                    {"url": url, "reason": "not_requested_source_rights_hold_or_offline"}
                )
                continue
            if len(records) >= manifest["limits"]["publications"]:
                break
            policy = policy_evidence(fetch, source)
            if not policy["verified_first_party_cc_by_4_0"]:
                blocked.append({"url": url, "reason": "source_policy_unverified"})
                continue
            _, raw = fetch.get(url)
            if raw:
                records.append(stage(corpus, store, fetch, page, raw, policy))
        catalogue = []
        for page in manifest["pages"]:
            if page["role"] == "catalogue" and existing.get(page["url"], {}).get("sha256"):
                _, raw = fetch.get(page["url"])
                catalogue.extend(discover(raw, page["source"], page["url"]))
        receipt = {
            "batch": manifest["id"],
            "live_fetch_requested": fetch_live,
            "network": fetch.receipt,
            "records": records,
            "blocked": blocked,
            "counts": dict(Counter(r["state"] for r in records)),
            "canonical_new_artifact_bytes": corpus.stored_bytes - int(baseline),
            "catalogue_exact_condition_urls": sorted(set(catalogue)),
            "clinical_review": "pending",
            "embeddings": 0,
            "new_index_rows": 0,
        }
        corpus.save_cursor(
            "e1-government-batch",
            canonical(
                {"states": receipt["counts"], "requests": fetch.receipt["requests"]}
            ).decode(),
        )
    home = safe_path(root, "corpus", "e1-government-batch")
    _write(safe_path(home, "results.json"), canonical(receipt))
    topics = patient_manifest("medical-topics.json")["topics"]
    coverage = [
        {
            "topic_id": t["id"],
            "language": lang,
            "new_candidates": [
                r["id"]
                for r in records
                if lang == "en"
                and t["id"]
                in next(
                    p["topic_ids"]
                    for p in manifest["pages"]
                    if p["url"]
                    == r["finding"].get("url", r["finding"].get("evidence", {}).get("url"))
                )
            ],
            "independently_reviewed_aspects": [],
            "missing_or_unassessed_aspects": list(ASPECTS),
            "status": "restricted_or_unassessed",
            "clinical_review": "pending",
        }
        for t in topics
        for lang in ("en", "hi", "ta")
    ]
    _write(safe_path(home, "coverage.json"), canonical(coverage))
    expansion = [
        {
            "target": target,
            "status": "not_authorized_not_executed",
            "source_policy_gate": "resolve_item_terms_and_automated_access",
            "exact_pinned_remaining_urls": [
                p["url"]
                for p in manifest["pages"]
                if p["role"] == "content" and p["url"] not in existing
            ],
            "resume": "canonical_url_and_raw_checksum",
            "priority": "missing_topic_before_repeat",
            "maximum_target_is_not_available_eligible_catalogue_size": True,
        }
        for target in (100, 300, 500, 1000)
    ]
    _write(safe_path(home, "expansion-proposals.json"), canonical(expansion))
    return {
        k: v for k, v in receipt.items() if k not in {"records", "catalogue_exact_condition_urls"}
    }
