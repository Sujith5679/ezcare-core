"""Versioned Phase A lexical staging using existing Corpus, A4 and protected chunking."""

import json
import re
import sqlite3
import time
from collections import Counter
from datetime import UTC, datetime

from .benchmark_chunks import make_chunks
from .benchmark_corpus import INDIVIDUAL_NARRATIVE, Passage
from .controlled.network import BatchFetch
from .corpus import Candidate, Corpus, record
from .documents import ParsedText, canonical, digest
from .oer import chapter_parts, parse, rights
from .phase_a import APPROVED, manifest
from .quality_rules import assess
from .registry import PROJECT_ROOT, KnowledgeError
from .retrieval.ranking import fuse, rerank


def home(root):
    return root / "corpus/phase-a-oer-001"


def artifact(fetch, row):
    if not row.get("sha256"):
        return None
    data = (fetch.home / row["file"]).read_bytes()
    if len(data) > fetch.limits["response_bytes"] or digest(data) != row["sha256"]:
        raise KnowledgeError("Publisher raw artifact no longer matches its pinned receipt.")
    return data


def stage(root):
    deadline = time.monotonic() + 120
    m = manifest()
    fetch = BatchFetch(root, m, allow_network=False)
    rows = {p["url"]: p for p in fetch.receipt["pages"]}
    source_bytes = {u: artifact(fetch, p) for u, p in rows.items() if p.get("sha256")}
    extra_home = root / "corpus/phase-a-oer-002"
    if (extra_home / "network.json").exists():
        extra = BatchFetch(root, manifest("002"), allow_network=False)
        for row in extra.receipt["pages"]:
            if row.get("sha256"):
                rows[row["url"]] = row
                source_bytes[row["url"]] = artifact(extra, row)
    code_pins = {
        name: digest((PROJECT_ROOT / name).read_bytes())
        for name in (
            "src/ezcare_core/knowledge/phase_a.py",
            "src/ezcare_core/knowledge/phase_a_stage.py",
            "src/ezcare_core/knowledge/oer.py",
            "src/ezcare_core/knowledge/benchmark_chunks.py",
            "src/ezcare_core/knowledge/quality_rules.py",
            "src/ezcare_core/knowledge/corpus.py",
        )
    }
    generation = digest(
        canonical(
            {
                "policy": "phase-a-text-v1",
                "authorization": APPROVED,
                "code_pins": code_pins,
                "raw": {u: digest(b) for u, b in source_bytes.items()},
            }
        )
    )
    folder = fetch.home / "indexes" / generation
    if (folder / "results.json").exists():
        verify(root, generation)
        return json.loads((folder / "results.json").read_text(encoding="utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "index.sqlite3")
    db.execute("create virtual table chunks using fts5(text, title, packet UNINDEXED)")
    db.execute("create table source_records(id text primary key,packet text not null)")
    db.execute("create table qualified_duplicates(hash text primary key, provenance text not null)")
    counts = Counter()
    reports = []
    seen = {}
    old = sqlite3.connect(
        (root / "registry/corpus.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
    )
    existing = {v[0] for v in old.execute("select content_hash from versions")}
    old.close()
    output = root / "corpus/phase-a-oer-001/staging-data"
    training_foundations = []
    with Corpus(output, m["limits"]["storage_bytes"]) as corpus:
        corpus.artifact_guard = lambda relative, size: fetch.canonical_write(
            output.relative_to(root).as_posix() + "/" + relative, size
        )
        for book in m["books"]:
            parent_raw = source_bytes.get(book["url"])
            permission = (
                rights(parent_raw)
                if parent_raw
                else {
                    "rights_state": "unavailable",
                    "operations": {
                        k: "held" for k in ("rag", "fine_tuning", "evaluation", "redistribution")
                    },
                }
            )
            book_report = {
                "book_id": book["id"],
                "title": book["title"],
                "publisher": book["publisher"],
                "source_url": book["url"],
                "rights": permission,
                "currency": book["currency"],
                "chapters": [],
                "complete_book_acquired": False,
            }
            reports.append(book_report)
            full_url = book["url"] + "open/download?type=xhtml"
            full = source_bytes.get(full_url)
            if full:
                book_report["complete_book_acquired"] = True
                counts["complete_book_downloads"] += 1
                if rights(full)["no_ai_clause"]:
                    book_report["rights"] = rights(full)
                    counts["rights_held_books"] += 1
                    continue
            if permission["rights_state"] != "permitted_text_scope_with_conditions":
                counts["rights_held_books"] += 1
                continue
            pages = []
            for page in m["pages"]:
                if (
                    page.get("book") != book["id"]
                    or page["role"] != "content"
                    or page["url"] not in source_bytes
                ):
                    continue
                if page.get("format") == "xhtml":
                    try:
                        for part, line, anchor in chapter_parts(source_bytes[page["url"]]):
                            if not anchor:
                                counts["export_chapters_missing_source_anchor"] += 1
                                continue
                            url = page["url"] + "#" + anchor
                            source_bytes[url] = source_bytes[page["url"]]
                            rows[url] = rows[page["url"]]
                            pages.append(
                                page
                                | {
                                    "url": url,
                                    "parse_bytes": part,
                                    "start_line": line,
                                    "inherit": True,
                                }
                            )
                    except (KnowledgeError, UnicodeError):
                        counts["parse_held_exports"] += 1
                else:
                    pages.append(page)
            for p in pages:
                if time.monotonic() >= deadline:
                    raise KnowledgeError(
                        "Staging processing deadline reached; no index activation."
                    )
                if (
                    p.get("book") != book["id"]
                    or p["role"] != "content"
                    or p["url"] not in source_bytes
                ):
                    continue
                raw = source_bytes[p["url"]]
                parse_bytes = p.get("parse_bytes", raw)
                item_rights = rights(parse_bytes, permission if p.get("inherit") else None)
                if (
                    item_rights["no_ai_clause"]
                    or item_rights["rights_state"] != "permitted_text_scope_with_conditions"
                ):
                    counts["rights_held_objects"] += 1
                    book_report["chapters"].append(
                        {"url": p["url"], "state": "rights_held", "rights": item_rights}
                    )
                    continue
                try:
                    sections, locations, section_reasons = parse(parse_bytes)
                    for location in locations:
                        location["line"] += p.get("start_line", 1) - 1
                except (KnowledgeError, UnicodeError, ValueError) as error:
                    counts["parse_held_objects"] += 1
                    book_report["chapters"].append(
                        {"url": p["url"], "state": "parse_held", "reason": str(error)}
                    )
                    continue
                key = book["id"] + ":" + digest(p["url"].encode())[:20]
                c = Candidate(
                    source="phase_a_oer",
                    directory="oer/textbooks",
                    category="textbooks",
                    key=key,
                    url=p["url"],
                    domain=book["domains"][0],
                )
                title = next((s.heading for s in sections if s.heading), book["title"])
                doc = record(
                    c,
                    ParsedText(title=title, language="en", sections=tuple(sections)),
                    publisher=book["publisher"],
                    jurisdiction="CA",
                    license_id=permission["license_id"],
                    license_url="https://creativecommons.org/licenses/by/4.0/",
                    redistribution="Conditional first-party text only; preserve attribution, third-party exclusions and changes.",
                    attribution=f"{'; '.join(permission.get('authors', [])) or book['publisher']}. {book['title']}. {book['url']}",
                    audience="health sciences learners",
                    publication_type="nursing_textbook",
                    authors=tuple(permission.get("authors", [])),
                    source_metadata={
                        "parent_document_id": book["id"],
                        "edition": book["title"],
                        "declared_year": (book.get("published") or "")[:4],
                        "date_precision": book["date_precision"],
                        "raw_sha256": digest(raw),
                        "rights_manifest": APPROVED,
                        "normalization": "HTML entities and layout only; no paraphrasing",
                        "case_material": "excluded unless separately verified synthetic",
                    },
                )
                analysis = {
                    "format": "retained_html",
                    "source_availability": True,
                    "source_headings": [s.heading for s in sections if s.heading],
                    "visual_sections": [
                        i
                        for i, reason in enumerate(section_reasons, 1)
                        if "media_context_requires_review" in reason
                    ],
                }
                quality = assess(doc.model_dump(mode="json"), analysis)
                holds = {r["section"]: r["reasons"] for r in quality["section_holds"]}
                for i, reason in enumerate(section_reasons, 1):
                    if reason:
                        holds.setdefault(i, []).extend(reason)
                    if INDIVIDUAL_NARRATIVE.search(sections[i - 1].text):
                        holds.setdefault(i, []).append("individual_narrative_review")
                state = quality["eligibility"]
                if book["currency"] != "unassessed":
                    state = "requires_source_currency_review"
                if any(
                    "privacy" in r or "identif" in r or "narrative" in r
                    for reason in holds.values()
                    for r in reason
                ):
                    state = "privacy_review_required"
                corpus.discover([c], downloaded=True)
                if state == "privacy_review_required":
                    corpus.transition(
                        corpus.item(c),
                        "quarantined",
                        "privacy_or_individual_narrative_review",
                        downloaded=True,
                    )
                    counts["privacy_quarantined_objects"] += 1
                    book_report["chapters"].append(
                        {
                            "url": p["url"],
                            "state": state,
                            "raw_sha256": digest(raw),
                            "normalized_prose_retained": False,
                        }
                    )
                    continue
                raw_path = corpus.artifact(c.directory, "raw", "html", raw)
                corpus.accept(corpus.item(c), doc, raw_path, c.directory)
                version = corpus.db.execute(
                    "select * from versions where item=? order by acquired desc limit 1",
                    (corpus.item(c)["id"],),
                ).fetchone()
                if version is None:
                    counts["duplicate_source_records"] += 1
                    book_report["chapters"].append(
                        {"url": p["url"], "state": "duplicate_source_record"}
                    )
                    continue
                packet = {
                    "document_id": doc.document_id,
                    "version": version["hash"],
                    "book_id": book["id"],
                    "url": p["url"],
                    "publisher": book["publisher"],
                    "title": title,
                    "attribution": doc.attribution,
                    "license": permission["license_id"],
                    "license_url": doc.license_url,
                    "operations": permission["operations"],
                    "clinical_review": "pending",
                    "currency": book["currency"],
                    "quality_state": state,
                    "section_holds": holds,
                    "locations": locations,
                    "raw_path": (output.relative_to(root) / raw_path).as_posix(),
                    "raw_sha256": digest(raw),
                    "record_path": (output.relative_to(root) / version["record_path"]).as_posix(),
                    "record_sha256": digest((output / version["record_path"]).read_bytes()),
                    "source_retrieved_at": datetime.fromtimestamp(
                        rows[p["url"]]["started_epoch"], UTC
                    ).isoformat(),
                    "training_execution_authorized": False,
                    "training_split_group": book["id"],
                    "source_precision": book["date_precision"],
                    "metadata_missing": [
                        k
                        for k, v in {
                            "published_on": doc.published_on,
                            "authors": doc.authors,
                        }.items()
                        if not v
                    ],
                }
                db.execute(
                    "insert into source_records values(?,?)",
                    (doc.document_id, canonical(packet).decode()),
                )
                training_foundations.append(
                    {
                        k: packet[k]
                        for k in (
                            "document_id",
                            "version",
                            "book_id",
                            "operations",
                            "license",
                            "license_url",
                            "attribution",
                            "quality_state",
                            "training_split_group",
                            "training_execution_authorized",
                            "raw_sha256",
                            "record_sha256",
                            "source_retrieved_at",
                        )
                    }
                )
                counts["normalized_records"] += 1
                counts["exact_historical_duplicate_candidates"] += doc.content_sha256 in existing
                entry = {
                    "url": p["url"],
                    "document_id": doc.document_id,
                    "state": state,
                    "sections": len(sections),
                    "held_sections": len(holds),
                }
                book_report["chapters"].append(entry)
                if state not in {"offline_synthetic_evaluation", "restricted_sections"}:
                    counts["held_records"] += 1
                    continue
                for index, s in enumerate(sections, 1):
                    if (
                        index in holds
                        or not s.text.strip()
                        or re.search(
                            r"references|bibliography|attribution|credits", s.heading or "", re.I
                        )
                    ):
                        continue
                    qualified = digest(canonical([s.heading, s.text]))
                    if qualified in seen:
                        seen[qualified].append({"document": doc.document_id, "section": index})
                        counts["duplicate_qualified_sections"] += 1
                        continue
                    seen[qualified] = [{"document": doc.document_id, "section": index}]
                    passage = Passage(
                        doc.document_id,
                        version["hash"],
                        index,
                        s.text,
                        "body",
                        s.heading or "",
                        s.heading or title,
                        "nursing_textbook",
                        "phase_a_staging",
                    )
                    chunks, _ = make_chunks(
                        [passage], strategy="parent_child", size=384, overlap=10, parent=1000
                    )
                    for chunk in chunks:
                        if counts["chunks"] >= m["limits"]["max_chunks"]:
                            raise KnowledgeError("Phase A chunk cap reached.")
                        data = packet | {
                            "section": index,
                            "start": chunk.start,
                            "end": chunk.end,
                            "parent_start": chunk.parent_start,
                            "parent_end": chunk.parent_end,
                            "text_sha256": digest(chunk.text.encode()),
                            "qualified_section": qualified,
                            "source_location": locations[index - 1],
                        }
                        db.execute(
                            "insert into chunks(text,title,packet) values(?,?,?)",
                            (chunk.text, chunk.title, canonical(data).decode()),
                        )
                        counts["chunks"] += 1
            counts["books_with_normalized_excerpts"] += any(
                "document_id" in c for c in book_report["chapters"]
            )
        for key, provenance in seen.items():
            db.execute(
                "insert into qualified_duplicates values(?,?)",
                (key, canonical(provenance).decode()),
            )
    db.commit()
    db.close()
    summary = {
        "generation": generation,
        "authorization": APPROVED,
        "counts": dict(counts),
        "books": reports,
        "complete_book_downloads": counts.get("complete_book_downloads", 0),
        "code_pins": code_pins,
        "clinical_use_enabled": False,
        "embeddings_created": 0,
        "historical_vectors_modified": False,
        "model_training_started": False,
        "mode": "bounded_private_lexical_staging",
        "remaining_target": "Do not count excerpt/chapter rows as new complete publications.",
    }
    fetch.write_report(folder / "results.json", canonical(summary))
    fetch.write_report(
        folder / "training-foundations.jsonl",
        b"\n".join(canonical(p) for p in training_foundations) + b"\n",
    )
    checks = {
        p.relative_to(fetch.home).as_posix(): digest(p.read_bytes())
        for p in [
            folder / "index.sqlite3",
            folder / "results.json",
            folder / "training-foundations.jsonl",
        ]
    }
    fetch.write_report(folder / "integrity.json", canonical(checks))
    fetch.write_report(
        fetch.home / "staging-active.json",
        canonical({"generation": generation, "not_application_active": True}),
    )
    verify(root, generation)
    return summary


def active(root):
    name = json.loads((home(root) / "staging-active.json").read_text(encoding="utf-8"))[
        "generation"
    ]
    if not re.fullmatch("[0-9a-f]{64}", name):
        raise KnowledgeError("Invalid staging generation.")
    return name


def verify(root, generation=None):
    generation = generation or active(root)
    folder = home(root) / "indexes" / generation
    pins = json.loads((folder / "integrity.json").read_text(encoding="utf-8"))
    result = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    for relative, sha in result.get("code_pins", {}).items():
        if digest((PROJECT_ROOT / relative).read_bytes()) != sha:
            raise KnowledgeError("Staging policy/code changed; rebuild a separate generation.")
    for relative, sha in pins.items():
        if digest((home(root) / relative).read_bytes()) != sha:
            raise KnowledgeError("Staging index integrity changed.")
    prior = json.loads((home(root) / "recovery.json").read_text(encoding="utf-8"))
    for relative, row in prior["historical_pins"].items():
        if digest((PROJECT_ROOT / relative).read_bytes()) != row["sha256"]:
            raise KnowledgeError("Historical authority artifact changed.")
    return {
        "generation": generation,
        "staging_integrity": "passed",
        "historical_pins_unchanged": len(prior["historical_pins"]),
        "clinical_use_enabled": False,
    }


def query(root, text, limit=5, *, allowed_books=None, offline_reranker=None):
    if not 1 <= len(text) <= 512 or not 1 <= limit <= 5:
        raise KnowledgeError("Bounded non-identifying query required.")
    verify(root)
    name = active(root)
    path = home(root) / "indexes" / name / "index.sqlite3"
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    terms = re.findall(r"[^\W_]+", text)[:16]
    if not terms:
        raise KnowledgeError("No lexical terms.")
    statement = " OR ".join('"' + term + '"' for term in terms)
    books = (
        tuple(b["id"] for b in manifest()["books"])
        if allowed_books is None
        else tuple(allowed_books)
    )
    if not books or set(books) - {b["id"] for b in manifest()["books"]}:
        raise KnowledgeError("Explicit permitted staging-book scope required.")
    scope = ",".join("?" for _ in books)
    rows = db.execute(
        f"select text,title,packet,bm25(chunks) from chunks where chunks match ? and json_extract(packet,'$.book_id') in ({scope}) order by bm25(chunks) limit ?",
        (statement, *books, limit),
    ).fetchall()
    by_id = {
        digest(raw.encode()): (excerpt, title, raw, score) for excerpt, title, raw, score in rows
    }
    ranking = fuse(
        {"lexical": [{"id": key, "body": row[0], "score": row[3]} for key, row in by_id.items()]}
    )
    if offline_reranker is not None:
        ranking = rerank(ranking, text, offline_reranker, 20, 2.0)
    rows = [by_id[item.id] for item in ranking]
    results = []
    for excerpt, title, raw, score in rows:
        packet = json.loads(raw)
        for kind in ("raw", "record"):
            data = (root / packet[kind + "_path"]).read_bytes()
            if digest(data) != packet[kind + "_sha256"]:
                raise KnowledgeError("A retrieved source no longer matches its exact version.")
        if packet["operations"][
            "rag"
        ] != "permitted_with_attribution_and_item_exclusions" or packet["quality_state"] not in {
            "offline_synthetic_evaluation",
            "restricted_sections",
        }:
            raise KnowledgeError("Rights/source eligibility changed.")
        document = json.loads((root / packet["record_path"]).read_text(encoding="utf-8"))
        section = document["sections"][packet["section"] - 1]["text"]
        if (
            section[packet["start"] : packet["end"]] != excerpt
            or digest(excerpt.encode()) != packet["text_sha256"]
        ):
            raise KnowledgeError("Source span mismatch.")
        results.append(
            {
                "title": title,
                "excerpt": excerpt[:600],
                "excerpt_truncated": len(excerpt) > 600,
                "provenance": packet,
                "score": score,
                "clinical_review": "pending",
                "alternate_provenance": json.loads(
                    db.execute(
                        "select provenance from qualified_duplicates where hash=?",
                        (packet["qualified_section"],),
                    ).fetchone()[0]
                ),
            }
        )
    db.close()
    return {
        "generation": name,
        "mode": "real_publisher_text_private_lexical_probe",
        "hits": results,
        "generated_answer": None,
        "clinical_use_enabled": False,
    }


def evidence(root, request, *, offline_reranker=None):
    """E5 evidence contract handoff for the existing RAG architecture; not registered in Chat."""
    from .evaluation.contracts import Span
    from .realtime.contracts import Citation, Context, Evidence, Response

    if request.method != "lexical" or (request.rerank and offline_reranker is None):
        return Response(
            outcome="unsupported_scope",
            warnings=(
                "This staging adapter supports lexical retrieval and explicitly supplied offline reranking only.",
            ),
        )
    result = query(
        root,
        request.query,
        min(request.limit, 5),
        allowed_books=request.allowed_sources,
        offline_reranker=offline_reranker if request.rerank else None,
    )
    contexts = {}
    items = []
    remaining = request.context_characters
    for hit in result["hits"]:
        p = hit["provenance"]
        doc = json.loads((root / p["record_path"]).read_text(encoding="utf-8"))
        text = doc["sections"][p["section"] - 1]["text"]
        whole = Span(
            document=p["document_id"],
            version=p["version"],
            section=p["section"],
            start=0,
            end=len(text),
            sha256=digest(text.encode()),
        )
        key = digest(canonical(whole.model_dump()))
        if key not in contexts:
            if len(text) > remaining:
                continue
            contexts[key] = Context(id=key, span=whole, text=text)
            remaining -= len(text)
        span = Span(
            document=p["document_id"],
            version=p["version"],
            section=p["section"],
            start=p["start"],
            end=p["end"],
            sha256=p["text_sha256"],
        )
        citation = Citation(
            span=span,
            url=p["url"],
            publisher=p["publisher"],
            license=p["license"],
            license_url=p["license_url"],
            attribution=p["attribution"],
            jurisdiction="CA",
        )
        items.append(
            Evidence(
                id=digest(canonical(span.model_dump())),
                citation=citation,
                matched_spans=(span,),
                context_ids=(key,),
            )
        )
    return Response(
        outcome="candidate_evidence" if items else "missing_evidence",
        evidence=tuple(items),
        context=tuple(contexts.values()),
        generation=result["generation"],
        index="phase-a-private-lexical",
        warnings=(
            "Unvalidated educational reference candidates; no clinical answering or training authorized.",
        ),
        source_reference="phase_a_staging",
    )
