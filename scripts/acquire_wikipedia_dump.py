"""Pin, acquire and stage an English Wikipedia medicine supplement at INR 0."""

import argparse
import bz2
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import time
import unicodedata
from contextlib import closing
from datetime import UTC, datetime, timedelta
from http.client import IncompleteRead
from itertools import groupby
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree.ElementTree import TreeBuilder
from xml.parsers import expat

CORE = Path(__file__).resolve().parents[1]
HOME = CORE / "local-data/manual-acquisition/wikipedia"
BASE = "https://dumps.wikimedia.org/enwiki/"
WIKI = "https://en.wikipedia.org"
API = WIKI + "/w/api.php"
EXPORT = WIKI + "/wiki/Special:Export"
TERMS = "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use"
LICENSE = "https://creativecommons.org/licenses/by-sa/4.0/"
SUFFIXES = ("pages-articles-multistream-index.txt.bz2", "pages-articles-multistream.xml.bz2")
IMPORTANCE = ("Top", "High", "Mid", "Low", "Unknown")
QUALITY = ("FA", "FL", "A", "GA", "B", "C", "Start", "Stub", "List", "Unassessed")
CATEGORIES = {
    **{f"{rank}-importance medicine articles": ("importance", rank) for rank in IMPORTANCE},
    **{
        f"{rank}-Class medicine articles": ("quality", rank)
        for rank in QUALITY
        if rank != "Unassessed"
    },
    "Unassessed medicine articles": ("quality", "Unassessed"),
    "Redirect-Class medicine articles": ("quality", "Redirect"),
    "Disambig-Class medicine articles": ("quality", "Disambig"),
}
MIB = 1024**2
CHUNK = MIB
META_LIMIT = 4 * MIB
CATEGORY_LIMIT = 256 * 1024
CATEGORY_REQUESTS = 450
FILE_REQUESTS = 16
ARCHIVE_IDLE_TIMEOUT = 120
DISK_RESERVE = 8 * 1024**3
MANUAL_LIMIT = 2 * 1024**3
MAX_REDIRECTS = 8
SNAPSHOT_PATTERN = re.compile(r"[0-9]{8}")
SHA1_PATTERN = re.compile(r"[0-9a-f]{40}")
RESTRICTED = re.compile(
    r"\{\{\s*(?:copyvio|close paraphrasing|non-free|disambiguation|disambig|dab)\b"
    r"|\bpatient name\s*:|\b(?:my (?:diagnosis|prescription|symptoms)|contact me at)\b",
    re.I,
)
HEADING = re.compile(r"(?m)^={2,6}\s*([^=\n]+?)\s*={2,6}\s*$")


def now():
    return datetime.now(UTC)


def canonical(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def write_json(path, value):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(canonical(value))
    temporary.replace(path)


def report(**value):
    print(json.dumps(value, ensure_ascii=True), flush=True)


def digest_file(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def title_key(title):
    title = unicodedata.normalize("NFC", " ".join(title.replace("_", " ").split()))
    # English Wikipedia title lookup capitalizes the first character only.
    return title[:1].upper() + title[1:]


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Wikimedia:
    def __init__(self):
        self.opener = build_opener(NoRedirects())
        self.last_request = 0.0

    def open(self, url, *, timeout=30, **headers):
        time.sleep(max(0, self.last_request + 1 - time.monotonic()))
        self.last_request = time.monotonic()
        return self.opener.open(
            Request(
                url,
                headers={
                    "User-Agent": (
                        "EzCareWikipediaAcquisition/1.0 (https://github.com/Sujith5679/ezcare-core)"
                    ),
                    "Accept-Encoding": "identity",
                    **headers,
                },
            ),
            timeout=timeout,
        )

    def metadata(self, url, limit=META_LIMIT):
        with self.open(url) as response:
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise ValueError("Unexpected HTTP encoding")
            body = response.read(limit + 1)
        if len(body) > limit:
            raise ValueError("Publisher metadata exceeded the request bound")
        return body


def discover(client):
    latest = client.metadata(BASE + "latest/").decode()
    sizes = {}
    for suffix in SUFFIXES:
        match = re.search(
            rf'href="enwiki-latest-{re.escape(suffix)}"[^\n]*</a>[^\n]*?\s(\d+)\s*$', latest, re.M
        )
        if not match:
            raise ValueError(f"Latest listing has no exact size for {suffix}")
        sizes[suffix] = int(match[1])
    names = client.metadata(BASE).decode()
    dates = sorted(set(re.findall(r'href="([0-9]{8})/"', names)), reverse=True)
    for snapshot in dates[:3]:
        source = f"{BASE}{snapshot}/dumpstatus.json"
        status = json.loads(client.metadata(source))
        files = {
            name: info
            for job in status["jobs"].values()
            if job["status"] == "done"
            for name, info in job.get("files", {}).items()
        }
        plan = {
            "schema_version": 1,
            "snapshot": snapshot,
            "publisher_status": source,
            "cost_inr": 0,
            "file_request_limit": FILE_REQUESTS,
            "assessment_request_limit": CATEGORY_REQUESTS,
            "assessment_response_limit": CATEGORY_LIMIT,
            "approval_days": 7,
            "files": {},
        }
        for suffix, size in sizes.items():
            name = f"enwiki-{snapshot}-{suffix}"
            info = files.get(name, {})
            if (
                info.get("size") != size
                or info.get("url") != f"/enwiki/{snapshot}/{name}"
                or not SHA1_PATTERN.fullmatch(info.get("sha1") or "")
            ):
                break
            plan["files"][suffix] = {"bytes": size, "sha1": info["sha1"]}
        else:
            plan["archive_bytes"] = sum(sizes.values())
            plan["max_transfer_bytes"] = (
                plan["archive_bytes"]
                + CATEGORY_REQUESTS * (CATEGORY_LIMIT + 1)
                + FILE_REQUESTS * CHUNK
            )
            return plan
    raise ValueError("No completed dated snapshot matches both files in the latest listing")


def verify_plan(plan):
    snapshot = plan["snapshot"]
    expected = {
        "schema_version": 1,
        "publisher_status": f"{BASE}{snapshot}/dumpstatus.json",
        "cost_inr": 0,
        "file_request_limit": FILE_REQUESTS,
        "assessment_request_limit": CATEGORY_REQUESTS,
        "assessment_response_limit": CATEGORY_LIMIT,
        "approval_days": 7,
    }
    files = plan["files"]
    if (
        not SNAPSHOT_PATTERN.fullmatch(snapshot)
        or any(plan.get(key) != value for key, value in expected.items())
        or set(files) != set(SUFFIXES)
        or any(
            type(info["bytes"]) is not int
            or info["bytes"] <= 0
            or not SHA1_PATTERN.fullmatch(info["sha1"])
            for info in files.values()
        )
    ):
        raise ValueError("Invalid pinned Wikimedia plan")
    total = sum(info["bytes"] for info in files.values())
    if plan["archive_bytes"] != total or plan["max_transfer_bytes"] != (
        total + CATEGORY_REQUESTS * (CATEGORY_LIMIT + 1) + FILE_REQUESTS * CHUNK
    ):
        raise ValueError("Pinned transfer totals do not match the file sizes")


def preflight(plan, raw, normalized, *, require_space=True):
    if not HOME.resolve().is_relative_to(CORE):
        raise ValueError("The Wikipedia staging directory points outside Core")
    pending = 0
    for suffix, info in plan["files"].items():
        path = raw / f"enwiki-{plan['snapshot']}-{suffix}"
        partial = path.with_suffix(path.suffix + ".part")
        if path.exists() and partial.exists():
            raise ValueError(f"Both finished and partial copies exist for {path.name}")
        present = (
            path.stat().st_size
            if path.exists()
            else (partial.stat().st_size if partial.exists() else 0)
        )
        if present > info["bytes"] or (path.exists() and present != info["bytes"]):
            raise ValueError(f"Unexpected local size for {path.name}")
        pending += info["bytes"] - present
    anchor = next(p for p in (raw, *raw.parents) if p.exists())
    free = shutil.disk_usage(anchor).free
    report(
        stage="preflight",
        archive_bytes=plan["archive_bytes"],
        bytes_remaining=pending,
        free_bytes=free,
        disk_reserve_bytes=DISK_RESERVE,
    )
    if require_space and free < pending + DISK_RESERVE:
        raise ValueError("Insufficient disk space for the pinned archives and staging reserve")
    # This workspace places raw and normalized files on the same local volume.
    for path in (raw, normalized):
        if not path.resolve().is_relative_to(HOME.resolve()):
            raise ValueError("A staging path points outside the Wikipedia directory")


SCHEMA = """
CREATE TABLE IF NOT EXISTS receipt (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS requests (kind TEXT NOT NULL, occurred_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS category_cursor (category TEXT PRIMARY KEY, cursor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS assessments (
    title TEXT NOT NULL, category TEXT NOT NULL, member_id INTEGER NOT NULL,
    captured_at TEXT NOT NULL, response_sha256 TEXT NOT NULL, PRIMARY KEY (title, category)
);
CREATE TABLE IF NOT EXISTS locations (
    title TEXT PRIMARY KEY, page_id INTEGER NOT NULL, start INTEGER NOT NULL, end INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS outcomes (
    title TEXT PRIMARY KEY, state TEXT NOT NULL, target TEXT, page_id INTEGER
);
CREATE TABLE IF NOT EXISTS articles (
    page_id INTEGER PRIMARY KEY, title TEXT UNIQUE NOT NULL, revision_id INTEGER UNIQUE NOT NULL,
    timestamp TEXT NOT NULL, content_sha256 TEXT UNIQUE NOT NULL, origin TEXT NOT NULL,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS manual_scan (sha256 TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS manual_redirects (
    sha256 TEXT NOT NULL, title TEXT NOT NULL, target TEXT NOT NULL, page_id INTEGER NOT NULL,
    PRIMARY KEY (sha256, title, target)
);
CREATE TABLE IF NOT EXISTS manual_progress (
    sha256 TEXT NOT NULL, scope TEXT NOT NULL, completed INTEGER NOT NULL,
    PRIMARY KEY (sha256, scope)
);
CREATE TABLE IF NOT EXISTS origins (
    page_id INTEGER NOT NULL, revision_id INTEGER NOT NULL, archive TEXT NOT NULL,
    PRIMARY KEY (page_id, revision_id, archive)
);
"""


def read_state(db, key):
    row = db.execute("SELECT value FROM receipt WHERE key=?", (key,)).fetchone()
    return row[0] if row else None


def set_state(db, key, value):
    db.execute("INSERT OR REPLACE INTO receipt VALUES (?,?)", (key, value))


def authorize(db, pin):
    with db:
        db.execute("BEGIN IMMEDIATE")
        current = read_state(db, "pin")
        if current and current != pin:
            raise ValueError("Existing staging receipt is pinned to a different plan")
        if not current:
            set_state(db, "pin", pin)
            set_state(db, "expires", (now() + timedelta(days=7)).isoformat())


def reserve_request(db, kind, limit):
    with db:
        if now() >= datetime.fromisoformat(read_state(db, "expires")):
            raise ValueError("The download authorization has expired")
        count = db.execute("SELECT count(*) FROM requests WHERE kind=?", (kind,)).fetchone()[0]
        if count >= limit:
            raise ValueError(f"The approved {kind} request budget is exhausted")
        db.execute("INSERT INTO requests VALUES (?,?)", (kind, now().isoformat()))


def download(db, client, snapshot, suffix, info, directory):
    name = f"enwiki-{snapshot}-{suffix}"
    final = directory / name
    partial = final.with_suffix(final.suffix + ".part")
    size = info["bytes"]
    start = partial.stat().st_size if partial.exists() else 0
    if not final.exists() and start < size:
        reserve_request(db, "archive", FILE_REQUESTS)
        expires = datetime.fromisoformat(read_state(db, "expires"))
        headers = {"Range": f"bytes={start}-"} if start else {}
        with client.open(
            f"{BASE}{snapshot}/{name}", timeout=ARCHIVE_IDLE_TIMEOUT, **headers
        ) as response:
            if (
                response.status != (206 if start else 200)
                or response.headers.get("Content-Encoding", "identity") != "identity"
                or (
                    start
                    and response.headers.get("Content-Range") != f"bytes {start}-{size - 1}/{size}"
                )
                or int(response.headers.get("Content-Length", "-1")) != size - start
            ):
                raise ValueError(
                    f"Publisher response does not match the pinned byte range for {name}"
                )
            report(
                stage="archive_response",
                file=name,
                http_status=response.status,
                bytes_saved=start,
                total_bytes=size,
            )
            with partial.open("ab") as output:
                transferred, last_report = start, 0.0
                while transferred < size:
                    if now() >= expires:
                        raise ValueError("The download authorization has expired")
                    interrupted = False
                    try:
                        block = response.read(min(CHUNK, size - transferred))
                    except IncompleteRead as error:
                        block, interrupted = error.partial, True
                    except TimeoutError as error:
                        raise TimeoutError(
                            f"Archive read timed out after {ARCHIVE_IDLE_TIMEOUT}s of inactivity. "
                            f"{transferred} of {size} bytes saved for {name}. "
                            "Resume with the same approved plan."
                        ) from error
                    if not block:
                        raise OSError(f"Transfer interrupted at {transferred} bytes for {name}")
                    output.write(block)
                    # Persist each bounded read before making another, including across restarts.
                    output.flush()
                    os.fsync(output.fileno())
                    transferred += len(block)
                    if time.monotonic() - last_report >= 5 or transferred == size:
                        report(
                            stage="download", file=name, bytes_saved=transferred, total_bytes=size
                        )
                        last_report = time.monotonic()
                    if interrupted:
                        raise OSError(f"Transfer interrupted at {transferred} bytes for {name}")
    path = final if final.exists() else partial
    report(stage="verify", file=name, bytes=size)
    if path.stat().st_size != size or digest_file(path, "sha1") != info["sha1"]:
        raise ValueError(f"Publisher checksum mismatch for {path.name}; file preserved")
    if path == partial:
        partial.rename(final)
    return final


def assessments(db, client):
    for category in CATEGORIES:
        state = db.execute(
            "SELECT cursor FROM category_cursor WHERE category=?", (category,)
        ).fetchone()
        cursor = json.loads(state[0]) if state else {}
        while cursor is not None:
            reserve_request(db, "assessment", CATEGORY_REQUESTS)
            query = {
                "action": "query",
                "list": "categorymembers",
                "format": "json",
                "formatversion": 2,
                "cmtitle": f"Category:{category}",
                "cmnamespace": "0|1",
                "cmtype": "page",
                "cmprop": "ids|title",
                "cmlimit": "500",
                "maxlag": "5",
                **cursor,
            }
            raw = client.metadata(API + "?" + urlencode(query), CATEGORY_LIMIT)
            payload = json.loads(raw)
            if "error" in payload or "warnings" in payload:
                raise ValueError(
                    f"Wikimedia API held {category}: {payload.get('error', {}).get('code', 'warning')}"
                )
            members = payload["query"]["categorymembers"]
            next_cursor = payload.get("continue")
            if next_cursor is not None and (
                set(next_cursor) != {"continue", "cmcontinue"}
                or any(
                    not isinstance(value, str) or len(value) > 2048
                    for value in next_cursor.values()
                )
                or next_cursor == cursor
            ):
                raise ValueError("Invalid Wikimedia category continuation")
            captured_at = now().isoformat()
            response_hash = hashlib.sha256(raw).hexdigest()
            rows = []
            for member in members:
                namespace, title = member["ns"], member["title"]
                if namespace == 1 and title.startswith("Talk:"):
                    title = title[5:]
                elif namespace != 0:
                    continue
                rows.append(
                    (title_key(title), category, member["pageid"], captured_at, response_hash)
                )
            if len(members) > 500:
                raise ValueError("Too many category members in one response")
            with db:
                db.executemany("INSERT OR IGNORE INTO assessments VALUES (?,?,?,?,?)", rows)
                db.execute(
                    "INSERT OR REPLACE INTO category_cursor VALUES (?,?)",
                    (category, json.dumps(next_cursor)),
                )
            report(
                stage="assessment",
                category=category,
                members=len(rows),
                complete=next_cursor is None,
            )
            cursor = next_cursor


def title_manifest(db, directory):
    assessments_by_title = {}
    for title, name, member_id, captured, response_hash in db.execute(
        "SELECT * FROM assessments ORDER BY title, category"
    ):
        dimension, label = CATEGORIES[name]
        record = assessments_by_title.setdefault(title, {"title": title, "assessment_sources": []})
        record["assessment_sources"].append(
            {
                "category_url": WIKI + "/wiki/Category:" + quote(name.replace(" ", "_")),
                "member_id": member_id,
                "dimension": dimension,
                "label": label,
                "captured_at": captured,
                "response_sha256": response_hash,
            }
        )
    manifest = []
    for record in assessments_by_title.values():
        labels = {
            dimension: {
                row["label"]
                for row in record["assessment_sources"]
                if row["dimension"] == dimension
            }
            for dimension in ("quality", "importance")
        }
        if labels["quality"] == {"Disambig"}:
            continue
        record["importance"] = [rank for rank in IMPORTANCE if rank in labels["importance"]]
        record["quality"] = [
            rank for rank in (*QUALITY, "Redirect", "Disambig") if rank in labels["quality"]
        ]
        record["assessment_conflict"] = any(len(values) > 1 for values in labels.values())
        manifest.append(record)
    manifest.sort(
        key=lambda item: (
            IMPORTANCE.index(item["importance"][0]) if item["importance"] else len(IMPORTANCE),
            item["title"],
        )
    )
    if not manifest:
        raise ValueError("WikiProject Medicine returned no eligible titles")
    write_json(directory / "medicine-titles.json", manifest)
    return {item["title"]: item for item in manifest}


def index_locations(db, index, dump_size, wanted):
    """Read the compressed index sequentially and store offsets for wanted titles."""
    remaining = set(wanted)
    rows = []
    matches = []
    previous = -1
    with bz2.open(index, "rt", encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            offset, page_id, title = line.rstrip("\r\n").split(":", 2)
            offset = int(offset)
            if previous > offset or not 0 <= offset < dump_size:
                raise ValueError("Multistream index contains an invalid offset")
            if offset != previous:
                rows.extend((key, ident, previous, offset) for key, ident in matches)
                previous, matches = offset, []
            # Index titles already use Wikipedia's canonical spelling.
            key = title_key(title) if title in remaining or "_" in title else title
            if key in remaining:
                matches.append((key, int(page_id)))
                remaining.remove(key)
            if line_number % 5_000_000 == 0:
                report(stage="scan_index", rows_read=line_number, titles_remaining=len(remaining))
            if not remaining and not matches:
                break
    rows.extend((key, ident, previous, dump_size) for key, ident in matches)
    rows.extend((key, -1, -1, -1) for key in remaining)
    with db:
        db.executemany("INSERT INTO locations VALUES (?,?,?,?)", rows)


class Segment:
    def __init__(self, source, start, end):
        self.source = source
        self.source.seek(start)
        self.remaining = end - start

    def read(self, size):
        block = self.source.read(min(size, self.remaining))
        self.remaining -= len(block)
        return block


def fragment_chunks(stream):
    first = stream.read(65536)
    # The first stream can contain the XML prologue and the last the root close.
    first = re.sub(
        rb"^\s*(?:\xef\xbb\xbf)?\s*(?:<\?xml[^?]*\?>\s*)?<mediawiki(?:\s[^>]*|)>",
        b"",
        first,
        count=1,
    )
    yield b"<mediawiki>"
    tail = first
    while block := stream.read(65536):
        combined = tail + block
        yield combined[:-64]
        tail = combined[-64:]
    yield re.sub(rb"</mediawiki>\s*$", b"", tail) + b"</mediawiki>"


def stream_documents(chunks):
    """Yield page/siteinfo elements one at a time, with DTDs and entities disabled."""
    parser = expat.ParserCreate(namespace_separator="}")
    pending = []
    depth, chars, builder = 0, 0, None

    def reject(*_args):
        raise ValueError("DTD or external entity is not allowed in Wikipedia XML")

    def start(tag, attributes):
        nonlocal depth, chars, builder
        depth += 1
        tag = tag.rsplit("}", 1)[-1]
        if depth == 1 and tag != "mediawiki":
            raise ValueError("Expected a MediaWiki XML root")
        if depth == 2 and tag in {"page", "siteinfo"}:
            builder, chars = TreeBuilder(), 0
        if depth > 40:
            raise ValueError("MediaWiki XML is nested too deeply")
        if builder is not None:
            builder.start(tag, attributes)

    def end(tag):
        nonlocal depth, builder
        if builder is not None:
            builder.end(tag.rsplit("}", 1)[-1])
            if depth == 2:
                pending.append(builder.close())
                builder = None
        depth -= 1

    def text(value):
        nonlocal chars
        if builder is not None:
            chars += len(value)
            if chars > 32 * MIB:
                raise ValueError("A MediaWiki XML page exceeded the per-page bound")
            builder.data(value)

    parser.StartDoctypeDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = text
    for chunk in chunks:
        parser.Parse(chunk, False)
        yield from pending
        pending.clear()
    parser.Parse(b"", True)


def split_sections(body):
    sections = []
    heading, start = "Lead", 0
    for match in HEADING.finditer(body):
        if text := body[start : match.start()].strip():
            sections.append({"heading": heading, "wikitext": text})
        heading, start = match[1].strip(), match.end()
    if text := body[start:].strip():
        sections.append({"heading": heading, "wikitext": text})
    return sections


def select_revision(page):
    candidates = []
    for revision in page.findall("revision"):
        ident, stamp = revision.findtext("id", ""), revision.findtext("timestamp", "")
        if ident.isdecimal() and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", stamp):
            candidates.append((stamp, int(ident), revision))
    return max(candidates, key=lambda item: item[:2], default=None)


def save_page(db, page, archive, snapshot, manifest, indexed_id=None):
    title = title_key(page.findtext("title", ""))
    raw_id = page.findtext("id", "")
    if page.findtext("ns") != "0" or not title or not raw_id.isdecimal():
        return "excluded_namespace_or_identity", None, None
    page_id = int(raw_id)
    if indexed_id is not None and indexed_id != page_id:
        raise ValueError(f"Index/XML page identity mismatch for {title}")
    redirect = page.find("redirect")
    if redirect is not None:
        target = title_key(redirect.get("title", "").split("#", 1)[0])
        return ("redirect", target, page_id) if target else ("invalid_redirect", None, page_id)
    selected = select_revision(page)
    if selected is None:
        return "missing_revision", None, page_id
    stamp, revision_id, revision = selected
    slot = revision.find("slots/slot[@role='main']")
    if slot is None:
        slot = revision
    xml_text = slot.find("text")
    body = xml_text.text if xml_text is not None else None
    if body is not None and (
        redirect_match := re.match(r"^\s*#redirect\s*\[\[([^]#|]+)", body, re.I)
    ):
        return "redirect", title_key(redirect_match[1]), page_id
    if (
        slot.findtext("model", "wikitext") != "wikitext"
        or slot.findtext("format", "text/x-wiki") != "text/x-wiki"
        or not body
        or RESTRICTED.search(body)
    ):
        return "content_held", None, page_id
    content_sha256 = hashlib.sha256(body.encode()).hexdigest()
    origin = "bulk" if snapshot else "manual"
    # Snapshot identity takes priority. Exact matches retain both origins.
    existing = db.execute(
        """SELECT page_id, revision_id, timestamp, content_sha256, origin FROM articles
           WHERE page_id=? OR title=? OR revision_id=? OR content_sha256=?""",
        (page_id, title, revision_id, content_sha256),
    ).fetchall()
    if existing:
        if len(existing) == 1 and existing[0][:2] == (page_id, revision_id):
            if existing[0][3] != content_sha256:
                return "revision_conflict_held", None, page_id
            db.execute(
                "INSERT OR IGNORE INTO origins VALUES (?,?,?)", (page_id, revision_id, archive)
            )
            return "duplicate", None, page_id
        if not (
            origin == "manual"
            and len(existing) == 1
            and existing[0][0] == page_id
            and existing[0][4] == "manual"
            and (stamp, revision_id) > (existing[0][2], existing[0][1])
        ):
            return "duplicate_or_superseded", None, page_id
        db.execute("DELETE FROM articles WHERE page_id=?", (page_id,))
    encoded_title = quote(title.replace(" ", "_"))
    article_url = f"{WIKI}/wiki/{encoded_title}"
    history_url = (
        f"{WIKI}/w/index.php?{urlencode({'title': title.replace(' ', '_'), 'action': 'history'})}"
    )
    revision_url = f"{WIKI}/w/index.php?oldid={revision_id}"
    record = {
        "title": title,
        "page_id": page_id,
        "revision_id": revision_id,
        "revision_timestamp": stamp,
        "source_url": revision_url,
        "article_url": article_url,
        "history_url": history_url,
        "source": json.loads(archive) if origin == "manual" else {"url": archive},
        "origin": origin,
        "snapshot": snapshot,
        "content_sha256": content_sha256,
        "publisher_revision_sha1": slot.findtext("sha1") or revision.findtext("sha1"),
        "license_id": "CC-BY-SA-4.0",
        "license_url": LICENSE,
        "terms_url": TERMS,
        "attribution": {
            "authors": "Wikipedia contributors",
            "history_url": history_url,
            "revision_url": revision_url,
            "changes": "Split and trimmed wikitext sections",
        },
        "rights": {
            "rag": "held_until_item_review_and_separate_activation",
            "evaluation": "held_until_attribution_and_item_review",
            "fine_tuning": "held_share_alike_review",
            "provider_sharing": "held",
            "redistribution": "held_until_attribution_item_review_and_share_alike",
            "clinical_use": "disabled",
        },
        "clinical_authority": False,
        "collection": "supplementary_wikipedia",
        "assessment": manifest.get(title),
        "sections": split_sections(body),
    }
    db.execute(
        "INSERT INTO articles VALUES (?,?,?,?,?,?,?)",
        (
            page_id,
            title,
            revision_id,
            stamp,
            content_sha256,
            origin,
            json.dumps(record, ensure_ascii=False),
        ),
    )
    db.execute("INSERT OR IGNORE INTO origins VALUES (?,?,?)", (page_id, revision_id, archive))
    return "staged", None, page_id


def prioritized_titles(db, manifest):
    """Return requested titles and unprocessed redirect targets, in priority order."""
    outcomes = {r[0]: (r[1], r[2]) for r in db.execute("SELECT title,state,target FROM outcomes")}
    priorities = {}
    for title, metadata in manifest.items():
        rank = (
            IMPORTANCE.index(metadata["importance"][0])
            if metadata["importance"]
            else len(IMPORTANCE)
        )
        target, seen = title, set()
        for _ in range(MAX_REDIRECTS + 1):
            if target in seen:
                break
            seen.add(target)
            result = outcomes.get(target)
            if result is None:
                priorities[target] = min(priorities.get(target, rank), rank)
                break
            if result[0] != "redirect":
                break
            target = result[1]
    return priorities


def extract(db, dump, index, snapshot, manifest):
    total_size = dump.stat().st_size
    archive = f"{BASE}{snapshot}/{dump.name}"
    with dump.open("rb") as source:
        while wanted := prioritized_titles(db, manifest):
            locations = {
                row[0]: tuple(row[1:])
                for row in db.execute("SELECT * FROM locations")
                if row[0] in wanted
            }
            if missing := wanted.keys() - locations.keys():
                index_locations(db, index, total_size, missing)
                locations.update(
                    {
                        row[0]: tuple(row[1:])
                        for row in db.execute("SELECT * FROM locations")
                        if row[0] in missing
                    }
                )
            streams = {}
            for title, (page_id, start, end) in locations.items():
                streams.setdefault((start, end), {})[title] = page_id
            order = sorted(streams, key=lambda key: (min(wanted[t] for t in streams[key]), key))
            for i, (start, end) in enumerate(order, 1):
                titles = streams[start, end]
                results = {}
                with db:
                    if start >= 0:
                        with bz2.BZ2File(Segment(source, start, end)) as compressed:
                            for element in stream_documents(fragment_chunks(compressed)):
                                title = title_key(element.findtext("title", ""))
                                if element.tag == "page" and title in titles:
                                    results[title] = save_page(
                                        db, element, archive, snapshot, manifest, titles[title]
                                    )
                        if results.keys() != titles.keys():
                            raise ValueError(
                                "Indexed titles were missing from a selected XML stream"
                            )
                    db.executemany(
                        "INSERT INTO outcomes VALUES (?,?,?,?)",
                        (
                            (title, *results.get(title, ("not_in_snapshot", None, None)))
                            for title in titles
                        ),
                    )
                if i % 100 == 0 or i == len(order):
                    report(
                        stage="extract",
                        committed_streams=i,
                        planned_streams=len(order),
                        staged_articles=db.execute("SELECT count(*) FROM articles").fetchone()[0],
                    )


def manual_files():
    folder = HOME / "dumps" / "manual"
    if folder.exists() and not folder.resolve().is_relative_to(HOME.resolve()):
        raise ValueError("Manual input directory points outside the Wikipedia staging directory")
    return sorted(
        {
            path
            for directory in (HOME, folder)
            for path in directory.glob("*")
            if path.is_file() and path.name.lower().endswith((".xml", ".xml.bz2", ".xml.gz"))
        }
    )


def prepare_manual():
    sources = {}
    for path in manual_files():
        if not path.resolve().is_relative_to(HOME.resolve()):
            raise ValueError("Manual input points outside the Wikipedia staging directory")
        if path.stat().st_size > MANUAL_LIMIT:
            raise ValueError("A manual export exceeds the 2 GiB local input limit")
        sources[digest_file(path)] = path
    if sum(path.stat().st_size for path in sources.values()) > MANUAL_LIMIT:
        raise ValueError("Distinct manual exports exceed the 2 GiB local input limit")
    manual = HOME / "dumps" / "manual"
    manual.mkdir(parents=True, exist_ok=True)
    for pin, local in sources.items():
        path = local
        if local.parent != manual:
            filename = pin + "".join(local.suffixes[-2:] if local.suffix != ".xml" else [".xml"])
            path = manual / filename
            if not path.exists():
                temp = path.with_suffix(path.suffix + ".copying")
                shutil.copyfile(local, temp)
                if digest_file(temp) != pin:
                    raise ValueError("Manual export changed during copying")
                temp.rename(path)
            elif digest_file(path) != pin:
                raise ValueError("Manual archive checksum mismatch")
        yield pin, path


def manual_pages(path):
    open_xml = bz2.open if path.suffix == ".bz2" else gzip.open if path.suffix == ".gz" else open
    english = False
    with open_xml(path, "rb") as stream:
        for element in stream_documents(iter(lambda: stream.read(65536), b"")):
            if element.tag == "siteinfo":
                english = element.findtext("base", "").startswith(WIKI + "/wiki/")
            if element.tag == "page":
                if not english:
                    raise ValueError("Manual export must identify English Wikipedia in siteinfo")
                yield element
    if not english:
        raise ValueError("Manual export has no English Wikipedia siteinfo")


def manual_scope(db, manifest, sources):
    for pin, path in sources:
        if db.execute("SELECT 1 FROM manual_scan WHERE sha256=?", (pin,)).fetchone():
            continue
        with db:
            for page in manual_pages(path):
                redirect = page.find("redirect")
                raw_id = page.findtext("id", "")
                if redirect is None or page.findtext("ns") != "0" or not raw_id.isdecimal():
                    continue
                title = title_key(page.findtext("title", ""))
                target = title_key(redirect.get("title", "").split("#", 1)[0])
                if title and target:
                    db.execute(
                        "INSERT OR IGNORE INTO manual_redirects VALUES (?,?,?,?)",
                        (pin, title, target, int(raw_id)),
                    )
            db.execute("INSERT INTO manual_scan VALUES (?)", (pin,))
    manual_links = {
        title: target
        for title, target in db.execute(
            "SELECT title,min(target) FROM manual_redirects GROUP BY title HAVING count(DISTINCT target)=1"
        )
    }
    bulk_states = {
        title: (state, target)
        for title, state, target in db.execute("SELECT title,state,target FROM outcomes")
    }
    wanted = set(manifest)
    for title in manifest:
        target, seen = title, set()
        for _ in range(MAX_REDIRECTS):
            state, snapshot_target = bulk_states.get(target, (None, None))
            next_title = (
                snapshot_target
                if state == "redirect"
                else manual_links.get(target)
                if state in (None, "not_in_snapshot")
                else None
            )
            if not next_title or next_title in seen:
                break
            seen.add(target)
            wanted.add(next_title)
            target = next_title
    return wanted


def import_manual(db, manifest):
    sources = list(prepare_manual())
    if not sources:
        return
    wanted = manual_scope(db, manifest, sources)
    scope = hashlib.sha256(canonical(sorted(wanted))).hexdigest()
    for pin, path in sources:
        row = db.execute(
            "SELECT completed FROM manual_progress WHERE sha256=? AND scope=?", (pin, scope)
        ).fetchone()
        offset = row[0] if row else 0
        if offset == -1:
            continue
        fields = {"url": EXPORT, "local_file": path.name, "file_sha256": pin}
        report(stage="manual_import", file=path.name, completed_pages=offset)
        pages = 0
        for pages, element in enumerate(manual_pages(path), 1):
            if pages <= offset:
                continue
            title = title_key(element.findtext("title", ""))
            with db:
                if title in wanted:
                    state, target, page_id = save_page(
                        db, element, json.dumps(fields, sort_keys=True), None, manifest
                    )
                    if state in {"staged", "redirect"}:
                        db.execute(
                            """INSERT INTO outcomes VALUES (?,?,?,?)
                               ON CONFLICT(title) DO UPDATE SET
                               state=excluded.state, target=excluded.target, page_id=excluded.page_id
                               WHERE outcomes.state='not_in_snapshot'""",
                            (title, state, target, page_id),
                        )
                db.execute(
                    "INSERT OR REPLACE INTO manual_progress VALUES (?,?,?)", (pin, scope, pages)
                )
        with db:
            db.execute("INSERT OR REPLACE INTO manual_progress VALUES (?,?,-1)", (pin, scope))
        report(stage="manual_import_complete", file=path.name, pages=pages)


def publish(db, directory, snapshot):
    counts = dict(db.execute("SELECT origin,count(*) FROM articles GROUP BY origin"))
    states = dict(db.execute("SELECT state,count(*) FROM outcomes GROUP BY state"))
    redirects = {}
    links = dict(db.execute("SELECT title,target FROM outcomes WHERE state='redirect'"))
    articles_by_title = dict(db.execute("SELECT title,page_id FROM articles"))
    for title, target in links.items():
        seen = {title}
        for _ in range(MAX_REDIRECTS):
            if target in seen:
                break
            if target in articles_by_title:
                redirects[title] = {"canonical_title": target, "page_id": articles_by_title[target]}
                break
            seen.add(target)
            if target not in links:
                break
            target = links[target]
    write_json(directory / "redirects.json", redirects)
    temporary = directory / "medical-articles.jsonl.tmp"
    with temporary.open("w", encoding="utf-8", newline="\n") as output:
        origin_rows = db.execute("SELECT * FROM origins ORDER BY page_id,revision_id,archive")
        origins = iter(groupby(origin_rows, key=lambda row: row[0]))
        origin_id, rows = next(origins, (None, ()))
        for page_id, revision, record in db.execute(
            "SELECT page_id,revision_id,record FROM articles ORDER BY page_id"
        ):
            while origin_id is not None and origin_id < page_id:
                origin_id, rows = next(origins, (None, ()))
            item = json.loads(record)
            item["acquisition_sources"] = (
                [
                    json.loads(archive) if archive.startswith("{") else {"url": archive}
                    for _, rev, archive in rows
                    if rev == revision
                ]
                if origin_id == page_id
                else []
            )
            output.write(json.dumps(item, ensure_ascii=False) + "\n")
    temporary.replace(directory / "medical-articles.jsonl")
    result = {
        "status": "completed",
        "timestamp": now().isoformat(),
        "snapshot": snapshot,
        "cost_inr": 0,
        "articles": counts,
        "title_outcomes": states,
        "resolved_redirects": len(redirects),
        "unresolved_redirects": len(links) - len(redirects),
        "requests": dict(db.execute("SELECT kind,count(*) FROM requests GROUP BY kind")),
    }
    write_json(directory / "results.json", result)
    report(**result)


def run(plan, raw, directory, pin, client):
    # A database transaction holds an OS-released lock even after forced termination.
    raw.mkdir(parents=True, exist_ok=True)
    directory.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(directory / "worker-lock.sqlite3", timeout=0)) as lock:
        lock.execute("BEGIN EXCLUSIVE")
        preflight(plan, raw, directory)
        with closing(sqlite3.connect(directory / "journal.sqlite3")) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.executescript(SCHEMA)
            authorize(db, pin)
            snapshot = plan["snapshot"]
            try:
                assessments(db, client)
                manifest = title_manifest(db, directory)
                index, dump = (
                    download(db, client, snapshot, suffix, plan["files"][suffix], raw)
                    for suffix in SUFFIXES
                )
                extract(db, dump, index, snapshot, manifest)
                import_manual(db, manifest)
                publish(db, directory, snapshot)
            except (Exception, KeyboardInterrupt) as error:
                result = {
                    "status": "interrupted",
                    "timestamp": now().isoformat(),
                    "snapshot": snapshot,
                    "reason": type(error).__name__,
                    "detail": str(error),
                    "articles_saved": db.execute("SELECT count(*) FROM articles").fetchone()[0],
                    "cost_inr": 0,
                }
                write_json(directory / "last-interruption.json", result)
                raise


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    preflight_cmd = commands.add_parser(
        "discover", help="Read only Wikimedia listing and status metadata"
    )
    preflight_cmd.add_argument("--plan", type=Path, required=True)
    for name in ("status", "run"):
        command = commands.add_parser(name)
        command.add_argument("--plan", type=Path, required=True)
        if name == "run":
            command.add_argument(
                "--authorization", required=True, help="Owner-approved SHA-256 of the plan"
            )
    args = cli.parse_args()
    client = Wikimedia()
    plan_bytes = None
    if args.command == "discover":
        if args.plan.exists():
            raise ValueError("Refusing to overwrite an existing snapshot plan")
        plan = discover(client)
    else:
        plan_bytes = args.plan.read_bytes()
        plan = json.loads(plan_bytes)
    verify_plan(plan)
    raw = HOME / "dumps" / plan["snapshot"]
    directory = HOME / "normalized" / plan["snapshot"]
    if args.command == "discover":
        preflight(plan, raw, directory)
        args.plan.parent.mkdir(parents=True, exist_ok=True)
        with args.plan.open("xb") as plan_file:
            plan_file.write(canonical(plan))
        report(
            stage="approval_required", plan=str(args.plan), sha256=digest_file(args.plan), **plan
        )
    elif args.command == "status":
        preflight(plan, raw, directory, require_space=False)
        for name in ("results.json", "last-interruption.json"):
            if (path := directory / name).exists():
                report(file=name, **json.loads(path.read_bytes()))
        path = directory / "journal.sqlite3"
        if path.exists():
            with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                report(
                    stage="journal",
                    snapshot=plan["snapshot"],
                    pin=read_state(db, "pin"),
                    approval_expires=read_state(db, "expires"),
                    assessed_titles=db.execute(
                        "SELECT count(DISTINCT title) FROM assessments"
                    ).fetchone()[0],
                    completed_categories=db.execute(
                        "SELECT count(*) FROM category_cursor WHERE cursor='null'"
                    ).fetchone()[0],
                    finished_titles=db.execute("SELECT count(*) FROM outcomes").fetchone()[0],
                    staged_articles=db.execute("SELECT count(*) FROM articles").fetchone()[0],
                    requests=dict(db.execute("SELECT kind,count(*) FROM requests GROUP BY kind")),
                )
    elif hashlib.sha256(plan_bytes).hexdigest() != args.authorization:
        raise ValueError("Authorization must match the exact owner-approved plan file")
    else:
        run(plan, raw, directory, args.authorization, client)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, KeyError, sqlite3.Error, expat.ExpatError) as error:
        print(f"Wikipedia acquisition stopped: {error}", file=sys.stderr)
        sys.exit(1)
