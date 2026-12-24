"""Incremental official bulk harvest using the existing journal and JATS gates."""

import asyncio
import json
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.robotparser import RobotFileParser

import httpx2
from pydantic import ValidationError

from ..discovery.adapters import UA
from ..knowledge.corpus import BudgetError, Candidate, Corpus, _aliases
from ..knowledge.diversification.parsers import privacy_hold
from ..knowledge.documents import canonical, digest, safe_xml
from ..knowledge.pipeline import _write
from ..knowledge.registry import PROJECT_ROOT, KnowledgeError
from ..knowledge.research import Ineligible, identifiers, jats_document

BASE = "https://pmc.ncbi.nlm.nih.gov/api/oai/v1/mh/"
CHECKPOINT = "pre-v07:pmc:oai:committed-page"


def off_peak(now=None):
    # Windows need not ship IANA tzdata. Requiring BOTH US Eastern offsets to
    # be off-peak is conservative across DST; it never expands permitted hours.
    now = now or datetime.now(UTC)
    return all(
        local.weekday() >= 5 or not 5 <= local.hour < 21
        for local in (now.astimezone(timezone(timedelta(hours=offset))) for offset in (-4, -5))
    )


def known_identities(root=None):
    path = (root or PROJECT_ROOT / "data") / "registry/corpus.sqlite3"
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        identities = {row[0] for row in db.execute("select alias from aliases")}
        counts = dict(db.execute("select status,count(*) from items group by status"))
        versions = db.execute("select count(*) from versions").fetchone()[0]
    return identities, {"queue_states": counts, "version_rows": versions}


def candidate(article):
    meta = article.find("front/article-meta")
    if meta is None:
        raise Ineligible("missing_front_metadata")
    ids = {}
    for node in meta.findall("article-id"):
        kind, value = node.get("pub-id-type"), "".join(node.itertext()).strip()
        if kind in {"pmc", "pmcid"}:
            ids["pmcid"] = "PMC" + value if value.isdecimal() else value
        elif kind in {"pmid", "doi"}:
            ids[kind] = value.casefold()
    ids = identifiers(ids)
    if "pmcid" not in ids:
        raise Ineligible("missing_pmcid")
    kind = article.get("article-type", "")
    category = (
        "review_articles"
        if kind == "review-article"
        else "guidelines"
        if "guideline" in kind
        else "research_articles"
    )
    return Candidate(
        source="pubmed_central",
        directory="pre-v07-pmc",
        category=category,
        key=ids["pmcid"],
        identifiers=ids,
        url="https://pmc.ncbi.nlm.nih.gov/articles/" + ids["pmcid"] + "/",
    )


async def fetch(permit, url, *, limit=32 * 1024**2):
    if not (url == "https://pmc.ncbi.nlm.nih.gov/robots.txt" or url.startswith(BASE + "?")):
        raise PermissionError("Endpoint outside approved bulk route")
    permit.request("datasets", url)
    size, status, code = 0, "unavailable", None
    failure_details = {}
    try:
        async with (
            asyncio.timeout(30),
            httpx2.AsyncClient(
                trust_env=False,
                follow_redirects=False,
                timeout=20,
                headers={
                    "User-Agent": UA,
                    "Accept": "application/xml,text/xml,text/plain",
                    "Accept-Encoding": "identity",
                },
            ) as client,
        ):
            async with client.stream("GET", url) as response:
                code = response.status_code
                if code == 404 and url.endswith("robots.txt"):
                    status = "robots_not_found"
                    return b""
                if code != 200:
                    status = "source_held"
                    raise PermissionError("Source access/rate/server failure; no retry")
                if response.headers.get("content-encoding", "identity").lower() not in {
                    "identity",
                    "",
                }:
                    raise PermissionError("Unexpected compressed response held")
                output = bytearray()
                async for block in response.aiter_raw(chunk_size=64 * 1024):
                    size += len(block)
                    try:
                        permit.charge("datasets", len(block))
                    except PermissionError as error:
                        failure_details["failure_stage"] = "transfer_receipt"
                        failure_details["winerror"] = getattr(error, "winerror", None)
                        raise
                    if size > limit:
                        raise PermissionError("Bulk page bound exceeded")
                    output.extend(block)
                status = "received"
                return bytes(output)
    finally:
        permit.outcome(url, status, bytes=size, http_status=code, **failure_details)


async def harvest(permit):
    import xml.etree.ElementTree as ET

    permit.start("datasets")
    states, accepted, pages, seen = Counter(), 0, 0, set()
    output = permit.home / "data"
    policy = permit.policy["components"]["datasets"]
    url = getattr(permit, "checkpoint_url", None) or (
        BASE + "?" + urlencode(policy["initial_parameters"])
    )
    prior_pages = getattr(permit, "prior_pages", 0)
    baseline, stop = None, "page_limit_reached"
    try:
        known, baseline = known_identities()
        for root in getattr(permit, "known_roots", ()):
            previous, counts = known_identities(root)
            known.update(previous)
            baseline["previous_staging_version_rows"] = (
                baseline.get("previous_staging_version_rows", 0) + counts["version_rows"]
            )
        _write(permit.home / "corpus-before.json", canonical(baseline))
        print("PMC acquisition started. Checking publisher robots rules.", flush=True)
        robots = await fetch(permit, "https://pmc.ncbi.nlm.nih.gov/robots.txt", limit=1024**2)
        rule = RobotFileParser()
        rule.parse(robots.decode("utf-8-sig").splitlines())
        if robots and (
            "user-agent:" not in robots.decode("utf-8-sig").lower() or not rule.can_fetch(UA, BASE)
        ):
            raise PermissionError("Robots held; no alternate route")
        with Corpus(output, permit.policy.get("storage_bytes", 8 * 1024**3)) as corpus:
            for page in range(policy["pmc_max_pages"]):
                permit.check("datasets")
                if (prior_pages or page >= 98) and not off_peak():
                    stop = "peak_hours_stop"
                    break
                if prior_pages:
                    remaining = (
                        permit.check("datasets")["components"]["datasets"]["deadline"] - time.time()
                    )
                    async with asyncio.timeout(remaining):
                        raw = await fetch(permit, url)
                else:
                    raw = await fetch(permit, url)
                tree = safe_xml(raw)
                payload = tree.find("{*}ListRecords")
                if payload is None:
                    error = tree.find("{*}error")
                    if error is not None and error.get("code") == "noRecordsMatch":
                        stop = "no_records"
                        break
                    if error is not None and error.get("code") in {
                        "badResumptionToken",
                        "badArgument",
                    }:
                        stop = "publisher_rejected_checkpoint"
                        break
                    raise ValueError("Missing OAI ListRecords payload")
                records = payload.findall("{*}record")
                if len(records) > 10:
                    raise ValueError("Unexpected protocol page size")
                token = payload.findtext("{*}resumptionToken") or ""
                if len(token) > 2048:
                    raise ValueError("Invalid continuation token")
                next_url = (
                    BASE + "?" + urlencode({"verb": "ListRecords", "resumptionToken": token})
                    if token
                    else None
                )
                page_states = Counter()
                with corpus.write_batch():
                    for row in records:
                        article = row.find("{*}metadata/{*}article")
                        if article is None:
                            page_states["deleted_or_unavailable"] += 1
                            continue
                        try:
                            # OAI may wrap JATS in a default namespace. Normalize
                            # element names while retaining scoped attributes.
                            for element in article.iter():
                                element.tag = element.tag.split("}", 1)[-1]
                            item = candidate(article)
                            aliases = set(_aliases(item.identifiers, item.url, None))
                            if aliases & known or aliases & seen:
                                page_states["existing_publication"] += 1
                                continue
                            article_bytes = ET.tostring(article, encoding="utf-8")
                            doc = jats_document(
                                item,
                                article_bytes,
                                {"bulk_url": url, "source_record_sha256": digest(article_bytes)},
                            )
                            if any(privacy_hold(section.text) for section in doc.sections):
                                raise Ineligible("patient_narrative_or_untrusted_content")
                            if (
                                doc.published_on is None
                                or doc.published_on.year < 2021
                                or doc.published_on.year > 2026
                            ):
                                raise Ineligible("date_outside_current_window")
                            if not re.search(
                                r"clinical|disease|health|pediatric|paediatric|children|pharmacol|diagnos|India|treatment|patient|symptom|medicine",
                                doc.title,
                                re.I,
                            ):
                                raise Ineligible("clinical_relevance_not_established")
                            aliases = set(
                                _aliases(doc.identifiers, doc.source_url, doc.content_sha256)
                            )
                            if aliases & known or aliases & seen:
                                page_states["existing_publication"] += 1
                                continue
                            corpus.discover([item], downloaded=True)
                            entry = corpus.item(item)
                            source = corpus.artifact(item.directory, "raw", "xml", article_bytes)
                            corpus.accept(entry, doc, source, item.directory)
                            seen.update(aliases)
                            page_states["admitted_publication"] += 1
                        except BudgetError:
                            raise
                        except Ineligible as error:
                            page_states[str(error)] += 1
                        except (KnowledgeError, ValidationError) as error:
                            page_states["record_held_" + type(error).__name__] += 1
                    # A later approved continuation can start at the next page.
                    # Keep the cursor private and commit it alongside the rows.
                    corpus.db.execute(
                        "INSERT OR REPLACE INTO discovery VALUES (?,?)",
                        (
                            CHECKPOINT,
                            canonical(
                                {"page": prior_pages + page + 1, "next_url": next_url}
                            ).decode(),
                        ),
                    )
                pages += 1
                states.update(page_states)
                accepted = states["admitted_publication"]
                progress = {
                    "pages_committed": pages,
                    "last_cumulative_page": prior_pages + pages,
                    "new_unique_publications": accepted,
                    "held_or_duplicate": sum(states.values()) - accepted,
                    "public_bytes": permit.read()["components"]["datasets"]["bytes"],
                    "timestamp": time.time(),
                }
                _write(permit.home / "dataset-progress.json", canonical(progress))
                print(json.dumps(progress), flush=True)
                if next_url is None:
                    stop = "protocol_complete"
                    break
                url = next_url
                await asyncio.sleep(1)
    except (asyncio.CancelledError, KeyboardInterrupt):
        stop = "interrupted"
        raise
    except Exception as error:
        stop = "stopped_" + type(error).__name__
    finally:
        result = {
            "stop_reason": stop,
            "pages": pages,
            "last_cumulative_page": prior_pages + pages,
            "new_unique_publications": accepted,
            "states": dict(states),
            "baseline": baseline,
            "historical_corpus_modified": False,
            "training_executed": False,
            "clinical_review": "pending",
            "timestamp": time.time(),
        }
        try:
            _write(permit.home / "dataset-results.json", canonical(result))
        finally:
            permit.close("datasets")
        print(json.dumps(result), flush=True)
    return result
