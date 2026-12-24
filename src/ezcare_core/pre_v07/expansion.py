"""Pinned pre-training acquisition of separately staged public sources."""

import json
import re
import time
from collections import Counter
from datetime import UTC, datetime
from html import unescape
from urllib.parse import urlencode, urlsplit
from urllib.robotparser import RobotFileParser

import httpx2
from filelock import FileLock

from ..discovery.adapters import UA
from ..knowledge.corpus import _aliases
from ..knowledge.diversification.acquisition import decoded
from ..knowledge.diversification.parsers import normalize, privacy_hold
from ..knowledge.documents import canonical, digest, html_sections
from ..knowledge.pipeline import _write
from ..knowledge.registry import PROJECT_ROOT, KnowledgeError
from .acquisition import known_identities
from .manual import PUBLISHERS, book_records
from .permit import Permit

PIN = "31946d8247fe5863e7f4bea6d225a1bac135af71c90c1bcbf02e3437a49b6b0b"
MIB = 1024**2
STACK = "https://api.stackexchange.com/2.3/"
EUROPE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
CHANNELS = {
    "medicalsciences": "https://medicalsciences.stackexchange.com",
    "biology": "https://biology.stackexchange.com",
    "psychology": "https://psychology.stackexchange.com",
}
SE_LICENSES = {"CC BY-SA 2.5": "2.5", "CC BY-SA 3.0": "3.0", "CC BY-SA 4.0": "4.0"}
SENSITIVE = re.compile(
    r"\b(?:my|our|i am|i was|for me|my friend|my child|my mother|my father)\b.{0,100}"
    r"\b(?:health|doctor|patient|diagnos\w*|symptoms?|pain|medication|disease|disorder|"
    r"illness|condition|treat\w*|suffer\w*|anxiety|depression|prescrib\w*)\b"
    r"|\b\d{1,3}[- ](?:year[- ]old|years old)\b|\b(?:my medical record|patient name|"
    r"suicid\w*|self[- ]harm|phone number|home address|personal medical advice)\b",
    re.I | re.S,
)
REF_HOSTS = {"doi.org", "pubmed.ncbi.nlm.nih.gov", "pmc.ncbi.nlm.nih.gov", "www.who.int"}


def policy():
    value = json.loads((PROJECT_ROOT / "docs/knowledge/data-expansion-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed expansion scope requires explicit approval")
    return value


class SourcePermit(Permit):
    pin = PIN
    load_policy = staticmethod(policy)
    default_home = PROJECT_ROOT / "local-data/data-expansion-001"


class Batch:
    def __init__(self, permit):
        self.permit = permit
        issues_path = permit.home / "issues.json"
        self.issues = json.loads(issues_path.read_bytes()) if issues_path.is_file() else []
        self.collection_counts = Counter(
            path.parent.name for path in (permit.home / "staged").glob("*/*.json")
        )
        self.storage_bytes = sum(
            path.stat().st_size
            for directory in ("raw", "staged")
            for path in (permit.home / directory).rglob("*")
            if path.is_file()
        )
        self.last_request = 0.0
        self.known_ids = known_identities()[0]
        for batch in ("pre-v07-data-continuation-002", "pmc-checkpoint-001"):
            root = PROJECT_ROOT / "local-data" / batch / "data"
            if (root / "registry/corpus.sqlite3").is_file():
                self.known_ids.update(known_identities(root)[0])
        self.content_hashes = set()

    def store(self, path, body):
        if path.exists():
            return
        if self.storage_bytes + len(body) > self.permit.policy["storage_bytes"]:
            raise KnowledgeError("Local staging storage budget exhausted")
        _write(path, body)
        self.storage_bytes += len(body)

    def issue(self, source, reason):
        self.issues.append({"source": source, "reason": reason})
        _write(self.permit.home / "issues.json", canonical(self.issues))
        print(json.dumps(self.issues[-1]), flush=True)

    def fetch(self, url, *, limit=2 * MIB, retain=True):
        if urlsplit(url).scheme != "https":
            raise PermissionError("Only exact configured public HTTPS routes are allowed")
        receipt = self.permit.check("sources")
        previous = next((row for row in receipt["requests"] if row["url"] == url), None)
        if previous is not None:
            if retain and previous["status"] == "received":
                cached = self.permit.home / "raw" / previous["sha256"]
                if cached.is_file() and cached.stat().st_size <= limit:
                    body = cached.read_bytes()
                    if digest(body) == previous["sha256"]:
                        return body
            raise KnowledgeError("Previously attempted request held; no replay authorized")
        time.sleep(max(0, self.last_request + 1 - time.monotonic()))
        self.permit.request("sources", url)
        self.last_request = time.monotonic()
        body, code, status = bytearray(), None, "incomplete"
        try:
            with (
                httpx2.Client(
                    trust_env=False,
                    follow_redirects=False,
                    timeout=15,
                    headers={
                        "User-Agent": UA,
                        "Accept": "application/json,application/xml,text/xml,text/html,text/plain",
                        "Accept-Encoding": "identity",
                    },
                ) as client,
                client.stream("GET", url) as response,
            ):
                code = response.status_code
                if code != 200:
                    status = "publisher_held"
                    raise KnowledgeError(f"HTTP {code}")
                for block in response.iter_raw(chunk_size=64 * 1024):
                    self.permit.charge("sources", len(block))
                    if len(body) + len(block) > limit:
                        raise KnowledgeError("Response exceeds the per-source limit")
                    body.extend(block)
            status = "received"
            if retain:
                self.store(self.permit.home / "raw" / digest(body), body)
            return bytes(body)
        finally:
            self.permit.outcome(
                url,
                status,
                http_status=code,
                bytes=len(body),
                sha256=digest(body) if status == "received" else None,
            )

    def save(self, collection, identity, record):
        target = self.permit.home / "staged" / collection / f"{digest(identity.encode())}.json"
        if target.exists():
            return False
        payload = record | {
            "collection": collection,
            "retrieved_at": datetime.now(UTC).isoformat(),
            "training_execution_authorized": False,
            "clinical_use": "disabled",
        }
        self.store(target, canonical(payload))
        self.collection_counts[collection] += 1
        return True

    def books(self, books):
        robots = {}
        for book in books:
            base, publisher = PUBLISHERS[book["id"]]
            if (book["base"], book["publisher"]) != (base, publisher):
                raise PermissionError("Book differs from configured publisher")
            host = urlsplit(base).netloc
            try:
                if host not in robots:
                    robots[host] = None
                    rule = RobotFileParser()
                    rule.parse(
                        self.fetch(f"https://{host}/robots.txt", limit=256 * 1024)
                        .decode()
                        .splitlines()
                    )
                    robots[host] = rule
                if robots[host] is None or not robots[host].can_fetch(UA, base):
                    raise KnowledgeError("Robots access held")
                catalogue = self.fetch(base)
            except (OSError, httpx2.HTTPError, ValueError, KnowledgeError) as error:
                self.issue(base, str(error))
                continue
            routes = [base + "chapter/" + slug + "/" for slug in book["chapters"]]
            for source in routes or [base + "open/download?type=xhtml"]:
                try:
                    if not robots[host].can_fetch(UA, source):
                        raise KnowledgeError("Robots access held")
                    raw = decoded(self.fetch(source, limit=8 * MIB))
                    rows, held = book_records(
                        book["id"], source, catalogue, raw, datetime.now(UTC).date().isoformat()
                    )
                    if held or not rows:
                        self.issue(source, f"{held} chapter(s) held; {len(rows)} eligible")
                    for row in rows:
                        signature = row["record_sha256"]
                        if signature not in self.content_hashes:
                            self.save(
                                "medical_textbooks",
                                row["document_id"],
                                row | {"specialty": book["specialty"]},
                            )
                            self.content_hashes.add(signature)
                except (OSError, httpx2.HTTPError, ValueError, KnowledgeError) as error:
                    self.issue(source, str(error))

    def research(self, scope):
        raw_results = self.fetch(scope["url"], retain=False)
        data = json.loads(raw_results)
        accepted = set()
        new_requests = 0
        for candidate in data["resultList"]["result"][:20]:
            pmc = candidate.get("pmcid", "")
            ids = {"pmcid": pmc, "doi": candidate.get("doi"), "pmid": candidate.get("pmid")}
            ids = {key: value for key, value in ids.items() if isinstance(value, str) and value}
            aliases = set(_aliases(ids, f"https://pmc.ncbi.nlm.nih.gov/articles/{pmc}/", None))
            if (
                not re.fullmatch(r"PMC[0-9]{4,12}", pmc)
                or pmc in accepted
                or aliases & self.known_ids
            ):
                continue
            if new_requests >= 6:
                break
            accepted.add(pmc)
            new_requests += 1
            source = EUROPE + pmc + "/fullTextXML"
            try:
                wire = self.fetch(source, limit=4 * MIB, retain=False)
                raw = decoded(wire)
                rows = normalize(
                    {
                        "kind": "research",
                        "url": source,
                        "identity": pmc,
                        "domain": "India-related clinical research",
                    },
                    raw,
                )
                for row in rows:
                    if privacy_hold(row["title"]) or any(
                        privacy_hold(s["text"]) for s in row["sections"]
                    ):
                        raise KnowledgeError("Sensitive narrative or untrusted content held")
                    actual = set(
                        _aliases(
                            row["identifiers"],
                            row["record"]["source_url"],
                            row["record"]["content_sha256"],
                        )
                    )
                    if (
                        row["identifiers"].get("pmcid", "").casefold() != pmc.casefold()
                        or actual & self.known_ids
                    ):
                        continue
                    self.store(self.permit.home / "raw" / digest(wire), wire)
                    self.save(
                        "research_publications",
                        pmc,
                        row
                        | {
                            "raw_sha256": digest(raw),
                            "wire_sha256": digest(wire),
                            "search_source_sha256": digest(raw_results),
                            "training_split_group": f"publication:{pmc}",
                            "permissions": row["permissions"]
                            | {"external_provider_sharing": "held"},
                        },
                    )
                    self.known_ids.update(actual)
            except (OSError, httpx2.HTTPError, ValueError, KnowledgeError) as error:
                self.issue(source, str(error))

    def community(self, scope):
        site = scope["site"]
        host = CHANNELS[site]

        def api(path, **query):
            url = STACK + path + "?" + urlencode({"site": site, "filter": "withbody", **query})
            raw = self.fetch(url, retain=False)
            data = json.loads(decoded(raw))
            if "error_id" in data or "backoff" in data or data.get("quota_remaining", 1) <= 0:
                raise KnowledgeError("Stack Exchange requested backoff or held this response")
            return data["items"], digest(raw)

        questions, question_hash = api(
            "questions", tagged=scope["tag"], pagesize=5, sort="votes", order="desc", min=5
        )
        eligible = {
            row["question_id"]: row
            for row in questions[:5]
            if isinstance(row.get("question_id"), int)
            and row.get("answer_count", 0) > 0
            and screened(row.get("body", ""), unescape(row.get("title", "")))
        }
        if not eligible:
            self.issue(site, "No eligible answered questions in the approved page")
            return
        ids = ";".join(map(str, sorted(eligible)))
        responses, answer_hash = api(
            f"questions/{ids}/answers", pagesize=15, sort="votes", order="desc", min=1
        )
        answers = {
            row["answer_id"]: row
            for row in responses[:15]
            if isinstance(row.get("answer_id"), int)
            and row.get("question_id") in eligible
            and screened(row.get("body", ""))
        }
        posts = set(eligible) | set(answers)
        post_ids = ";".join(map(str, sorted(posts)))
        revision_data, revision_hash = api(f"posts/{post_ids}/revisions", pagesize=100)
        comments, comment_hash = api(
            f"posts/{post_ids}/comments", pagesize=30, sort="votes", order="desc"
        )
        history = {}
        for revision in revision_data:
            post = revision.get("post_id")
            guid = revision.get("revision_guid", "")
            if post in posts and re.fullmatch(r"[0-9a-f-]{36}", guid, re.I):
                version = {
                    "revision_id": guid,
                    "date": revision.get("creation_date"),
                    "license": revision.get("content_license"),
                    "type": revision.get("revision_type"),
                }
                history.setdefault(post, []).append(version)
        for question_id, question in eligible.items():
            thread = f"stackexchange:{site}:question:{question_id}"
            messages = []
            linked_answers = {
                ident: row for ident, row in answers.items() if row["question_id"] == question_id
            }
            for ident, row, kind, checksum in (
                (question_id, question, "question", question_hash),
                *((ident, row, "answer", answer_hash) for ident, row in linked_answers.items()),
            ):
                revisions = sorted(
                    history.get(ident, []), key=lambda item: item["date"] or 0, reverse=True
                )
                content_version = next(
                    (
                        revision
                        for revision in revisions
                        if revision["type"] in {"single_user", None}
                    ),
                    None,
                )
                if (
                    not content_version
                    or row.get("content_license") != content_version["license"]
                    or content_version["date"]
                    != (row.get("last_edit_date") or row.get("creation_date"))
                ):
                    self.issue(
                        f"{host}/q/{question_id}",
                        f"{kind} held because exact revision license is unavailable",
                    )
                    continue
                message = community_message(row, host, ident, kind, checksum)
                if message:
                    messages.append(
                        message
                        | {
                            "revision_id": content_version["revision_id"],
                            "revision_history": revisions,
                            "revision_source_sha256": revision_hash,
                        }
                    )
            if {row["kind"] for row in messages} != {"question", "answer"}:
                continue
            kept_posts = {row["id"] for row in messages}
            for row in comments[:30]:
                ident, parent = row.get("comment_id"), row.get("post_id")
                if isinstance(ident, int) and parent in kept_posts:
                    message = community_message(row, host, ident, "comment", comment_hash)
                    if message:
                        messages.append(
                            message
                            | {
                                "parent_post_id": parent,
                                "revision_history": [],
                                "revision_status": "comment revisions unavailable from API",
                            }
                        )
            self.save(
                "community_education",
                thread,
                {
                    "identity": thread,
                    "specialty": scope["specialty"],
                    "title": unescape(question["title"]),
                    "source_url": f"{host}/q/{question_id}",
                    "messages": messages,
                    "training_split_group": thread,
                    "permissions": {
                        name: "held"
                        for name in (
                            "rag",
                            "evaluation",
                            "fine_tuning",
                            "redistribution",
                            "external_provider_sharing",
                        )
                    },
                    "clinical_authority": False,
                },
            )

    def references(self, routes):
        rx_version = None
        for route in routes:
            try:
                kind = route["kind"]
                raw = self.fetch(route["url"], limit=256 * 1024, retain=kind != "loinc")
                data = json.loads(raw)
                if kind == "rxnorm-version":
                    rx_version = data["version"]
                    continue
                if kind == "rxnorm":
                    if not rx_version:
                        raise KnowledgeError("RxNorm version unavailable")
                    rows = [
                        (code, route["id"][3:])
                        for code in data.get("idGroup", {}).get("rxnormId", [])
                        if code.isdecimal()
                    ]
                    release, license_url = (
                        rx_version,
                        "https://www.lhncbc.nlm.nih.gov/RxNav/TermsofService.html",
                    )
                else:
                    # The pinned LOINC request does not return per-item third-party
                    # rights flags. Preserve only the identifier from these results.
                    rows = [
                        (code, label if kind == "icd10cm" else None)
                        for code, label in data[3][:5]
                        if isinstance(code, str)
                        and isinstance(label, str)
                        and (kind != "loinc" or re.fullmatch(r"[0-9]+-[0-9]", code))
                    ]
                    release = "CTSS served snapshot; release not supplied in this response"
                    license_url = (
                        "https://loinc.org/kb/license"
                        if kind == "loinc"
                        else "https://www.cdc.gov/nchs/icd/icd-10-cm/files.html"
                    )
                if not rows:
                    self.issue(route["id"], "No matching terminology records")
                for code, label in rows:
                    self.save(
                        "structured_references",
                        f"{kind}:{code}",
                        {
                            "identity": f"{kind}:{code}",
                            "terminology": kind,
                            "code": code,
                            "label": label,
                            "label_kind": {
                                "rxnorm": "query alias",
                                "loinc": "held pending per-item external rights evidence",
                                "icd10cm": "source display name",
                            }[kind],
                            "release": release,
                            "source_url": route["url"],
                            "source_sha256": digest(raw),
                            "specialty": {
                                "rxnorm": "medication",
                                "loinc": "laboratory investigations",
                                "icd10cm": "disease terminology",
                            }[kind],
                            "license_url": license_url,
                            "scope": "US reference metadata; no India validation",
                            "permissions": {
                                "local_lookup": "reference staging",
                                "rag": "held",
                                "evaluation": "held",
                                "fine_tuning": "held",
                                "redistribution": "held",
                                "external_provider_sharing": "held",
                            },
                        },
                    )
            except (OSError, httpx2.HTTPError, ValueError, KeyError, KnowledgeError) as error:
                self.issue(route["id"], str(error))


def screened(html, title=""):
    if not isinstance(html, str) or not html or len(html) > 24_000:
        return False
    text = title + " " + " ".join(s.text for s in html_sections(html))
    return bool(text.strip()) and not privacy_hold(text) and not SENSITIVE.search(text)


def community_message(row, host, ident, kind, checksum):
    body = row.get("body", "")
    license_id = row.get("content_license")
    if license_id not in SE_LICENSES or not screened(body):
        return None
    owner = row.get("owner") or {}
    attribution = unescape(owner.get("display_name") or "Stack Exchange contributor")
    if privacy_hold(attribution) or SENSITIVE.search(attribution):
        return None
    references = []
    for match in re.finditer(r"""href=['"]([^'"<>]+)['"]""", body, re.I):
        parts = urlsplit(unescape(match[1]))
        if parts.scheme == "https" and parts.netloc in REF_HOSTS:
            references.append(f"https://{parts.netloc}{parts.path}")
    path = {"question": "q", "answer": "a", "comment": "posts/comments"}[kind]
    sections = [s.model_dump() for s in html_sections(body)]
    if not sections:
        return None
    return {
        "id": ident,
        "kind": kind,
        "source_url": f"{host}/{path}/{ident}",
        "author_credit": attribution,
        "license": license_id,
        "license_url": f"https://creativecommons.org/licenses/by-sa/{SE_LICENSES[license_id]}/",
        "creation_date": row.get("creation_date"),
        "last_edit_date": row.get("last_edit_date"),
        "source_sha256": checksum,
        "snapshot_sha256": digest(canonical(sections)),
        "references": sorted(set(references)),
        "sections": sections,
    }


def acquire(pin, *, approve=False):
    permit = SourcePermit(pin, approve=approve)
    with FileLock(permit.home / "worker.lock", timeout=0):
        batch = Batch(permit)
        if "sources" not in permit.read()["components"]:
            permit.start("sources")
        else:
            permit.check("sources")
        status = "completed"
        try:
            batch.books(permit.policy["books"])
            try:
                batch.research(permit.policy["research"])
            except (OSError, httpx2.HTTPError, ValueError, KeyError, KnowledgeError) as error:
                batch.issue("Europe PMC search", str(error))
            for scope in permit.policy["community"]:
                try:
                    batch.community(scope)
                except (OSError, httpx2.HTTPError, ValueError, KeyError, KnowledgeError) as error:
                    batch.issue(scope["site"], str(error))
            batch.references(permit.policy["references"])
        except (Exception, KeyboardInterrupt):
            status = "interrupted"
            raise
        finally:
            permit.close("sources")
            receipt = permit.read()["components"]["sources"]
            result = {
                "status": status,
                "counts": dict(batch.collection_counts),
                "issues": batch.issues,
                "requests": receipt["requests"],
                "bytes": receipt["bytes"],
                "cost_inr": 0,
                "training_cleared": 0,
                "application_activation": False,
            }
            _write(permit.home / "results.json", canonical(result))
            print(json.dumps(result), flush=True)
