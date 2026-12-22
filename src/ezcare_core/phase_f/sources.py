"""Permitted public batch and separate lexical staging using existing normalizers."""

import json
import re
import sqlite3
import time
from collections import Counter
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from ..discovery.adapters import UA, OverpassAdapter, PublicQuery
from ..discovery.official_html import official_html_records
from ..knowledge.benchmark_chunks import make_chunks
from ..knowledge.benchmark_corpus import Passage
from ..knowledge.diversification.parsers import export_parts, normalize, privacy_hold
from ..knowledge.documents import canonical, digest
from ..knowledge.oer import rights
from ..knowledge.selection.execution_resources import directory_bytes
from ..phase_d.public import PublicSources


def stage_book(permit, page, raw, parent):
    policy = permit.policy["staging"]
    base = permit.home / "staging"
    base.mkdir(exist_ok=True)
    generation = digest(canonical([page["url"], digest(raw), digest(parent)]))
    folder = base / generation
    folder.mkdir(exist_ok=True)
    dbpath = folder / "index.sqlite3"
    if dbpath.exists():
        raise ValueError("Existing staged generation is immutable")
    records, normalized_records, chunks, seen = [], [], [], set()
    previous = [json.loads(p.read_text(encoding="utf-8")) for p in base.glob("*/results.json")]
    prior_records = sum(p["normalized_chapter_records"] for p in previous)
    # Reuse exact chapter slicing and conservative item-level rights/privacy
    # normalizers; do not relax the existing 8-MiB per-envelope parser bound.
    for part, line, anchor in export_parts(raw):
        if len(records) >= policy["max_new_records"] - prior_records:
            break
        for record in normalize({**page, "kind": "book"}, part, parent=parent):
            held = record.get("state") != "candidate"
            doc_id = "phase_f:" + digest(canonical([page["url"], anchor]))[:24]
            version = digest(canonical(record))
            normalized_records.append(
                {"document_id": doc_id, "version": version, "source_line": line, "record": record}
            )
            section_holds = record.get("section_holds", {})
            for section, item in enumerate(record["sections"], 1):
                text = item["text"]
                if (
                    held
                    or str(section) in section_holds
                    or privacy_hold(text)
                    or re.search(
                        r"references|bibliography|attributions|credits",
                        item.get("heading") or "",
                        re.I,
                    )
                ):
                    continue
                signature = digest(canonical([item.get("heading"), text]))
                if signature in seen:
                    continue
                seen.add(signature)
                passage = Passage(
                    doc_id,
                    version,
                    section,
                    text,
                    "body",
                    item.get("heading") or "",
                    record["title"],
                    "nursing_textbook",
                    "phase_f_staging",
                )
                made, _ = make_chunks(
                    [passage], strategy="parent_child", size=384, overlap=10, parent=1000
                )
                for chunk in made:
                    if len(chunks) >= policy["max_new_chunks"]:
                        break
                    chunks.append(
                        {
                            "text": chunk.text,
                            "document_id": doc_id,
                            "version": version,
                            "source_url": record["source_url"],
                            "section": section,
                            "start": chunk.start,
                            "end": chunk.end,
                            "text_sha256": digest(chunk.text.encode()),
                            "raw_sha256": digest(raw),
                            "source_line": line,
                            "clinical_review": "pending",
                            "license": record["license_id"],
                        }
                    )
            records.append(
                {
                    "document_id": doc_id,
                    "version": version,
                    "training_split_group": "openrn:" + page["book"],
                    "license": record["license_id"],
                    "source_url": record["source_url"],
                    "raw_sha256": digest(raw),
                    "operations": {
                        **record["permissions"],
                        "external_provider_sharing": "held_new_source_not_in_provider_scope",
                    },
                    "record_sha256": version,
                    "training_execution_authorized": False,
                    "clinical_review": "pending",
                    "currency": "unreviewed",
                    "quality_state": record["state"],
                    "source_line": line,
                }
            )
    # Apply the whole-batch cap across all newly staged books.
    prior = sum(
        json.loads(p.read_text(encoding="utf-8"))["chunks"] for p in base.glob("*/results.json")
    )
    chunks = chunks[: max(0, policy["max_new_chunks"] - prior)]
    normalized_bytes = b"".join(canonical(r) + b"\n" for r in normalized_records)
    foundation_bytes = b"".join(canonical(r) + b"\n" for r in records)
    reserve = len(normalized_bytes) + len(foundation_bytes) + 3 * len(canonical(chunks)) + 65536
    if directory_bytes(permit.home) + reserve > permit.policy["public_network"]["storage_bytes"]:
        raise ValueError("Whole-batch staging storage bound")
    with sqlite3.connect(dbpath) as db:
        db.execute("create virtual table chunks using fts5(text,packet UNINDEXED)")
        db.executemany(
            "insert into chunks values(?,?)", [(c["text"], canonical(c).decode()) for c in chunks]
        )
    (folder / "training-foundations.jsonl").write_bytes(foundation_bytes)
    (folder / "normalized-records.jsonl").write_bytes(normalized_bytes)
    result = {
        "generation": generation,
        "book": page["book"],
        "normalized_chapter_records": len(records),
        "chunks": len(chunks),
        "source_url": page["url"],
        "source_sha256": digest(raw),
        "index_sha256": digest(dbpath.read_bytes()),
        "qualified_complete_publications": 0,
        "rights": "First-party permitted text only; clinical/currency and full-publication qualification pending",
        "training": False,
        "application_activation": False,
    }
    (folder / "results.json").write_bytes(canonical(result))
    return result


async def acquire(permit):
    sources = PublicSources(permit)
    robots, parents, stopped, books, listings, summaries = {}, {}, set(), [], [], []
    query = PublicQuery(28.6315, 77.2167, 3, ("hospital",))
    for index, page in enumerate(permit.policy["public_network"]["requests"]):
        host = urlsplit(page["url"]).hostname
        kind = page["kind"]
        if host in stopped:
            summaries.append({"kind": kind, "state": "host_held"})
            continue
        if kind in {"book", "book_rights", "official_discovery"} and (
            host not in robots or not robots[host].can_fetch(UA, page["url"])
        ):
            summaries.append({"kind": kind, "state": "robots_held"})
            continue
        if kind == "book" and page["book"] not in parents:
            summaries.append({"kind": kind, "state": "rights_held"})
            continue
        try:
            if kind == "discovery":
                rows = await OverpassAdapter(sources, endpoint=page["url"]).search(query)
                listings.extend(rows)
                summaries.append({"kind": kind, "state": "source_backed", "listings": len(rows)})
                continue
            raw = await sources.fetch(
                page["url"],
                limit=permit.policy["staging"]["max_export_bytes_per_book"]
                if kind == "book"
                else 2 * 1024**2,
                accept="application/json,application/xhtml+xml,application/xml,text/xml,text/html,text/plain",
            )
            permit.check()
            metadata = sources.retain(f"public-{index}.bin", raw, url=page["url"])
            if kind == "robots":
                rule = RobotFileParser(page["url"])
                rule.parse(raw.decode("utf-8-sig").splitlines())
                if not raw:
                    rule.allow_all = True
                robots[host] = rule
            elif kind == "book_rights":
                decision = rights(raw)
                if decision["rights_state"] == "permitted_text_scope_with_conditions":
                    parents[page["book"]] = raw
            elif kind == "book":
                books.append(stage_book(permit, page, raw, parents[page["book"]]))
            elif kind == "official_discovery":
                listings.extend(official_html_records(raw, int(time.time())))
            elif kind == "runtime_metadata_only":
                value = json.loads(raw)
                wheels = [
                    {k: f.get(k) for k in ("filename", "size", "digests", "url")}
                    for f in value.get("urls", [])
                    if f["filename"].endswith("cp313-cp313-win_amd64.whl")
                    or f["filename"].endswith("py3-none-any.whl")
                ]
                summaries.append(
                    {
                        "kind": kind,
                        "package": value["info"]["name"],
                        "version": value["info"]["version"],
                        "candidate_wheels": wheels,
                        "license": value["info"].get("license_expression")
                        or value["info"].get("license"),
                        "binary_downloaded": False,
                    }
                )
            summaries.append({"kind": kind, "state": "retained", "bytes": metadata["bytes"]})
        except Exception as error:
            # Finite exception class only; provider bodies/keys are never logged.
            summaries.append({"kind": kind, "state": "held", "error_class": type(error).__name__})
            row = next((r for r in permit.read()["public_requests"] if r["url"] == page["url"]), {})
            if row.get("http_status") in {401, 403, 429}:
                stopped.add(host)
    result = {
        "requests": permit.read()["public_requests"],
        "summary": summaries,
        "books": books,
        "listings": [r.model_dump(mode="json") for r in listings],
        "cost_inr": 0,
        "new_chapter_records": sum(b["normalized_chapter_records"] for b in books),
        "new_chunks": sum(b["chunks"] for b in books),
        "qualified_new_publications": 0,
        "states": dict(Counter(r.get("state", "metadata") for r in summaries)),
    }
    (permit.home / "public-results.json").write_bytes(canonical(result))
    return result
