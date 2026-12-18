"""Reconciled inventory and isolated immutable A2 collections using existing corpus primitives."""

import json
import re
import sqlite3
import time
from collections import Counter
from pathlib import Path

from ..benchmark_chunks import make_chunks
from ..benchmark_corpus import Passage
from ..controlled.network import BatchFetch
from ..corpus import Candidate, Corpus, record
from ..documents import ParsedText, Section, canonical, digest
from ..phase_a_stage import verify as verify_phase_a
from ..quality_rules import assess
from ..registry import PROJECT_ROOT, KnowledgeError
from .acquisition import PIN, decoded, manifest
from .parsers import COLLECTIONS, normalize, privacy_hold
from .retained import reviews


def home(root):
    return root / "corpus/phase-a2-diversification-001"


def inventory(root):
    target = home(root) / "inventory-before.json"
    if target.exists():
        report = json.loads(target.read_text(encoding="utf-8"))
        for name, sha in report["protected_pins"].items():
            if digest((PROJECT_ROOT / name).read_bytes()) != sha:
                raise KnowledgeError(
                    "Historical corpus authority changed; baseline cannot be replaced."
                )
        return report
    verify_phase_a(root)
    with sqlite3.connect(
        (root / "registry/corpus.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        states = [
            dict(source=s, state=state, count=n)
            for s, state, n in db.execute(
                "select source,status,count(*) from items group by source,status"
            )
        ]
        versions = db.execute("select count(*) from versions").fetchone()[0]
        chapters = db.execute("select count(*) from book_chapters").fetchone()[0]
    old = root / "corpus/phase-a-oer-001"
    generation = json.loads((old / "staging-active.json").read_text(encoding="utf-8"))["generation"]
    index = old / "indexes" / generation
    with sqlite3.connect((index / "index.sqlite3").resolve().as_uri() + "?mode=ro", uri=True) as db:
        actual_chunks = db.execute("select count(*) from chunks").fetchone()[0]
        actual_records = db.execute("select count(*) from source_records").fetchone()[0]
        phase_a_states = dict(
            db.execute(
                "select json_extract(packet,'$.quality_state'),count(*) from source_records group by 1"
            )
        )
    recovery = json.loads((old / "recovery.json").read_text(encoding="utf-8"))
    pins = {name: row["sha256"] for name, row in recovery["historical_pins"].items()}
    for file in [
        root / "registry/corpus.sqlite3",
        old / "staging-active.json",
        index / "index.sqlite3",
        index / "integrity.json",
        index / "results.json",
    ]:
        pins[file.relative_to(PROJECT_ROOT).as_posix()] = digest(file.read_bytes())
    report = dict(
        scope="actual_read_only_journal_and_staging_sql; prior full audits reused",
        historical_publications=31998,
        historical_normalized_records=32018,
        canonical_versions=versions,
        separate_historical_chapters=chapters,
        source_states=states,
        phase_a_complete_exports=3,
        phase_a_actual_normalized_records=actual_records,
        phase_a_actual_chunks=actual_chunks,
        phase_a_states=phase_a_states,
        protected_pins=pins,
        publication_target=50000,
        clinical_use_enabled=False,
    )
    fetch = BatchFetch(root, manifest(), allow_network=False)
    fetch.write_report(target, canonical(report))
    return report


def retained(root, batch="001"):
    if batch == "001":
        m = manifest()
    else:
        from .continuation import manifest as continuation_manifest

        m = continuation_manifest()
    fetch = BatchFetch(root, m, allow_network=False)
    rows = {r["url"]: r for r in fetch.receipt["pages"] if r.get("sha256")}
    data = {}
    for url, row in rows.items():
        raw = (fetch.home / row["file"]).read_bytes()
        if digest(raw) != row["sha256"]:
            raise KnowledgeError("Retained publisher wire hash mismatch.")
        data[url] = raw
    return m, fetch, rows, data


def stage(root):
    baseline = inventory(root)
    m, fetch, rows, sources = retained(root)
    reuse, retained_holds = reviews(root, m["pages"])
    if (root / "corpus/phase-a2-diversification-002/network.json").exists():
        _, _, extra_rows, extra_sources = retained(root, "002")
        rows.update(extra_rows)
        sources.update(extra_sources)
    for url, value in reuse.items():
        rows[url] = value["row"]
        sources[url] = value["raw"]
    code_pins = {
        p.relative_to(PROJECT_ROOT).as_posix(): digest(p.read_bytes())
        for p in Path(__file__).parent.glob("*.py")
    }
    generation = digest(
        canonical(
            {"permit": PIN, "raw": {u: digest(b) for u, b in sources.items()}, "code": code_pins}
        )
    )
    folder = fetch.home / "indexes" / generation
    if (folder / "integrity.json").exists():
        verify(root, generation)
        return json.loads((folder / "results.json").read_text(encoding="utf-8"))
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / "index.sqlite3").exists():
        raise KnowledgeError(
            "Unfinished generation retained; recover explicitly, never overwrite it."
        )
    counts, by_collection, reports, packets, seen = (
        Counter(),
        {c: Counter() for c in COLLECTIONS},
        [],
        [],
        {},
    )
    reports.extend(retained_holds)
    counts["retained_body_held"] = len(retained_holds)
    output = fetch.home / "staging-data"
    chemical_release = next(
        (json.loads(decoded(b)) for u, b in sources.items() if u.endswith("/status.json")), None
    )
    with sqlite3.connect(
        (root / "registry/corpus.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
    ) as old:
        historical = {r[0] for r in old.execute("select content_hash from versions")}
        historical_ids = {
            str(r[0]).casefold()
            for r in old.execute("select key from items where status='normalized'")
        }
    deadline = time.monotonic() + 240
    index_path = folder / "index.sqlite3"
    with fetch.canonical_write(index_path.relative_to(root).as_posix(), 8 * 1024**2):
        with (
            sqlite3.connect(index_path) as db,
            Corpus(output, m["limits"]["storage_bytes"]) as corpus,
        ):
            db.execute(
                "create virtual table chunks using fts5(text, collection UNINDEXED, packet UNINDEXED)"
            )
            db.execute("create table duplicates(hash text primary key, provenance text)")
            corpus.artifact_guard = lambda relative, size: fetch.canonical_write(
                output.relative_to(root).as_posix() + "/" + relative, size
            )
            for page in m["pages"]:
                if page["kind"] in {"robots", "policy", "chembl_status"}:
                    continue
                collection = page["collection"]
                raw = sources.get(page["url"])
                if raw is None:
                    by_collection[collection]["unavailable_routes"] += 1
                    continue
                counts[
                    "reused_content_envelopes"
                    if page["url"] in reuse
                    else "downloaded_content_envelopes"
                ] += 1
                if page["kind"] in {"research", "book"} and page["url"] not in reuse:
                    counts["complete_publication_downloads"] += 1
                if (
                    page["kind"] == "research"
                    and page["identity"].casefold() in historical_ids
                    and page["url"] not in reuse
                ):
                    counts["historical_identity_duplicates"] += 1
                    continue
                parent = sources.get("https://wtcs.pressbooks.pub/" + page.get("book", "") + "/")
                try:
                    items = (
                        reuse[page["url"]]["values"]
                        if page["url"] in reuse
                        else normalize(page, raw, parent=parent, chemical_release=chemical_release)
                    )
                except (KnowledgeError, ValueError, TypeError, KeyError) as exc:
                    counts["held_content_envelopes"] += 1
                    reports.append(
                        dict(
                            source_url=page["url"],
                            collection=collection,
                            state="source_parse_rights_or_privacy_held",
                            reason=str(exc)[:180],
                            raw_sha256=digest(raw),
                        )
                    )
                    continue
                for value in items:
                    if (
                        time.monotonic() >= deadline
                        or counts["record_candidates"] >= m["limits"]["max_records"]
                    ):
                        raise KnowledgeError(
                            "Bounded staging processing exhausted; generation remains inactive."
                        )
                    counts["record_candidates"] += 1
                    by_collection[collection][
                        "reused_records" if page["url"] in reuse else "acquired_records"
                    ] += 1
                    sections = tuple(Section.model_validate(s) for s in value.pop("sections"))
                    if value["state"] == "rights_held" or any(
                        privacy_hold(s.text) for s in sections
                    ):
                        state = (
                            "rights_held"
                            if value["state"] == "rights_held"
                            else "privacy_quarantined"
                        )
                        counts[state] += 1
                        by_collection[collection][state] += 1
                        reports.append(
                            {k: value[k] for k in ("identity", "source_url", "license_id")}
                            | dict(
                                collection=collection,
                                state=state,
                                raw_sha256=digest(raw),
                                normalized_prose_retained=False,
                            )
                        )
                        continue
                    candidate = Candidate(
                        source="phase_a2",
                        category=collection,
                        directory="collections/" + collection,
                        key=digest((page["url"] + value["identity"]).encode())[:24],
                        url=value["source_url"],
                        domain=page.get("domain"),
                        identifiers=value.get("identifiers", {}),
                    )
                    doc = record(
                        candidate,
                        ParsedText(title=value["title"][:500], sections=sections, language="en"),
                        publisher=value["publisher"],
                        jurisdiction="international",
                        license_id=value["license_id"],
                        license_url=value.get(
                            "license_url", "https://creativecommons.org/licenses/by/4.0/"
                        ),
                        redistribution=value["permissions"]["redistribution"],
                        attribution=value.get(
                            "attribution",
                            value.get("author", value["publisher"]) + ". " + value["source_url"],
                        ),
                        publication_type=collection,
                        audience="private research",
                        source_metadata={
                            "logical_collection": collection,
                            "acquisition_manifest": rows[page["url"]]["manifest_sha256"],
                            "raw_sha256": digest(raw),
                            "clinical_authority": "false",
                        },
                    )
                    if doc.content_sha256 in historical:
                        counts["historical_content_duplicates"] += 1
                        continue
                    analysis = {
                        "format": "retained_html",
                        "source_availability": True,
                        "source_headings": [s.heading for s in sections],
                    }
                    quality = (
                        assess(doc.model_dump(mode="json"), analysis)
                        if collection in {"research_publications", "medical_textbooks"}
                        and page["url"] not in reuse
                        else None
                    )
                    state = value["state"]
                    section_holds = value.get("section_holds", {})
                    if quality:
                        for hold in quality["section_holds"]:
                            section_holds.setdefault(str(hold["section"]), []).extend(
                                hold["reasons"]
                            )
                        if quality["eligibility"] not in {
                            "offline_synthetic_evaluation",
                            "restricted_sections",
                        }:
                            state = quality["eligibility"]
                    if state in {"privacy_review_required", "untrusted_content_review"}:
                        counts["privacy_quarantined"] += 1
                        by_collection[collection]["privacy_quarantined"] += 1
                        reports.append(
                            dict(
                                identity=value["identity"],
                                source_url=value["source_url"],
                                collection=collection,
                                state=state,
                                raw_sha256=digest(raw),
                                normalized_prose_retained=False,
                            )
                        )
                        continue
                    corpus.discover([candidate], downloaded=True)
                    raw_path = corpus.artifact(candidate.directory, "raw", "bin", raw)
                    corpus.accept(corpus.item(candidate), doc, raw_path, candidate.directory)
                    v = corpus.db.execute(
                        "select * from versions where item=? order by acquired desc limit 1",
                        (corpus.item(candidate)["id"],),
                    ).fetchone()
                    if v is None:
                        counts["same_batch_duplicate_records"] += 1
                        continue
                    value.pop("record", None)
                    record_path = output / v["record_path"]
                    packet = dict(
                        collection=collection,
                        document_id=doc.document_id,
                        version=v["hash"],
                        source_url=doc.source_url,
                        license_id=doc.license_id,
                        license_url=doc.license_url,
                        attribution=doc.attribution,
                        raw_path=(output / raw_path).relative_to(root).as_posix(),
                        raw_sha256=digest(raw),
                        record_path=record_path.relative_to(root).as_posix(),
                        record_sha256=digest(record_path.read_bytes()),
                        retrieved_at=rows[page["url"]]["started_epoch"],
                        state=state,
                        section_holds=section_holds,
                        metadata=value,
                        training_execution_authorized=False,
                    )
                    packets.append(packet)
                    counts["normalized_records"] += 1
                    by_collection[collection]["normalized_records"] += 1
                    by_collection[collection][state] += 1
                    if state not in {"candidate", "chemical_reference_only"}:
                        continue
                    counts["eligible_records"] += 1
                    by_collection[collection]["eligible_records"] += 1
                    for number, section in enumerate(sections, 1):
                        if (
                            str(number) in section_holds
                            or not section.text.strip()
                            or re.search(
                                r"references|bibliography|credits|case (?:study|studies)",
                                section.heading or "",
                                re.I,
                            )
                        ):
                            continue
                        signature = digest(canonical([collection, section.heading, section.text]))
                        provenance = {
                            "source_url": doc.source_url,
                            "document_id": doc.document_id,
                            "section": number,
                        }
                        if signature in seen:
                            seen[signature].append(provenance)
                            counts["duplicate_sections"] += 1
                            continue
                        seen[signature] = [provenance]
                        chunks, _ = make_chunks(
                            [
                                Passage(
                                    doc.document_id,
                                    v["hash"],
                                    number,
                                    section.text,
                                    "body",
                                    section.heading or "",
                                    doc.title,
                                    collection,
                                    "phase_a2_private",
                                )
                            ],
                            strategy="parent_child",
                            size=384,
                            overlap=10,
                            parent=1000,
                        )
                        for chunk in chunks:
                            if counts["chunks"] >= m["limits"]["max_chunks"]:
                                raise KnowledgeError("Chunk budget exhausted; no activation.")
                            p = {
                                k: packet[k]
                                for k in (
                                    "collection",
                                    "document_id",
                                    "version",
                                    "source_url",
                                    "license_id",
                                    "license_url",
                                    "attribution",
                                    "raw_path",
                                    "raw_sha256",
                                    "record_path",
                                    "record_sha256",
                                    "state",
                                )
                            }
                            p.update(
                                section=number,
                                start=chunk.start,
                                end=chunk.end,
                                text_sha256=digest(chunk.text.encode()),
                                section_signature=signature,
                            )
                            if value.get("source_sections"):
                                p.update(
                                    original_document_id=value["original_document_id"],
                                    original_source_version=value["original_source_version"],
                                    original_section=value["source_sections"][number - 1],
                                    source_quality_sha256=value["quality_payload_sha256"],
                                )
                            db.execute(
                                "insert into chunks values(?,?,?)",
                                (chunk.text, collection, canonical(p).decode()),
                            )
                            counts["chunks"] += 1
                            by_collection[collection]["chunks"] += 1
                    if (
                        db.execute("pragma page_count").fetchone()[0]
                        * db.execute("pragma page_size").fetchone()[0]
                        > 8 * 1024**2
                    ):
                        raise KnowledgeError("Index reservation exceeded; no activation.")
            db.executemany(
                "insert into duplicates values(?,?)",
                [(key, canonical(p).decode()) for key, p in seen.items()],
            )
    result = dict(
        generation=generation,
        manifest_sha256=PIN,
        counts=dict(counts),
        collections={c: dict(n) for c, n in by_collection.items()},
        held=reports,
        records=packets,
        code_pins=code_pins,
        historical_publications=baseline["historical_publications"],
        embeddings=0,
        training_started=False,
        clinical_use_enabled=False,
        application_activation=False,
    )
    fetch.write_report(folder / "results.json", canonical(result))
    foundations = [
        {
            "document_id": p["document_id"],
            "version": p["version"],
            "operations": p["metadata"]["permissions"],
            "quality_state": p["state"],
            "collection": p["collection"],
            "license": p["license_id"],
            "license_url": p["license_url"],
            "attribution": p["attribution"],
            "raw_sha256": p["raw_sha256"],
            "record_sha256": p["record_sha256"],
            "training_split_group": str(
                p["metadata"].get(
                    "edition_group", p["metadata"].get("parent_question", p["source_url"])
                )
            ),
            "training_execution_authorized": False,
        }
        for p in packets
    ]
    fetch.write_report(
        folder / "training-foundations.jsonl", b"\n".join(canonical(p) for p in foundations) + b"\n"
    )
    fetch.write_report(
        folder / "integrity.json",
        canonical(
            {
                p.name: digest(p.read_bytes())
                for p in (
                    index_path,
                    folder / "results.json",
                    folder / "training-foundations.jsonl",
                )
            }
        ),
    )
    fetch.write_report(
        fetch.home / "staging-active.json",
        canonical({"generation": generation, "not_application_active": True}),
    )
    verify(root, generation)
    return result


def verify(root, generation=None):
    manifest()
    if (root / "corpus/phase-a2-diversification-002/network.json").exists():
        from .continuation import manifest as continuation_manifest

        continuation_manifest()
    baseline = inventory(root)
    if generation is None:
        generation = json.loads((home(root) / "staging-active.json").read_text(encoding="utf-8"))[
            "generation"
        ]
    if not re.fullmatch("[a-f0-9]{64}", generation):
        raise KnowledgeError("Invalid isolated index identity.")
    folder = home(root) / "indexes" / generation
    for name, sha in json.loads((folder / "integrity.json").read_text(encoding="utf-8")).items():
        if digest((folder / name).read_bytes()) != sha:
            raise KnowledgeError("A2 generation integrity changed.")
    result = json.loads((folder / "results.json").read_text(encoding="utf-8"))
    for name, sha in result["code_pins"].items():
        if digest((PROJECT_ROOT / name).read_bytes()) != sha:
            raise KnowledgeError("A2 code changed; retain and rebuild a separate generation.")
    for packet in result["records"]:
        metadata = packet["metadata"]
        if metadata.get("quality_index_sha256"):
            if (
                digest((root / "corpus/manifests/quality.sqlite3").read_bytes())
                != metadata["quality_index_sha256"]
            ):
                raise KnowledgeError("Retained source quality authority changed.")
            for kind in ("record", "raw"):
                if (
                    digest((root / metadata["original_" + kind + "_path"]).read_bytes())
                    != metadata["original_" + kind + "_sha256"]
                ):
                    raise KnowledgeError("Original retained source changed.")
        for kind in ("raw", "record"):
            if digest((root / packet[kind + "_path"]).read_bytes()) != packet[kind + "_sha256"]:
                raise KnowledgeError("A2 source revision changed.")
    return dict(
        generation=generation,
        integrity="passed",
        protected_pins_unchanged=len(baseline["protected_pins"]),
        clinical_use_enabled=False,
    )


def query(root, text, collection):
    if collection not in COLLECTIONS or not 1 <= len(text) <= 400:
        raise KnowledgeError("Explicit valid collection and bounded query required.")
    checked = verify(root)
    folder = home(root) / "indexes" / checked["generation"]
    terms = re.findall(r"[^\W_]+", text)[:12]
    if not terms:
        raise KnowledgeError("No lexical query terms.")
    with sqlite3.connect(
        (folder / "index.sqlite3").resolve().as_uri() + "?mode=ro", uri=True
    ) as db:
        rows = db.execute(
            "select text,packet from chunks where chunks match ? and collection=? order by bm25(chunks) limit 3",
            (" OR ".join('"' + t + '"' for t in terms), collection),
        ).fetchall()
        hits = []
        for excerpt, encoded in rows:
            packet = json.loads(encoded)
            doc = json.loads((root / packet["record_path"]).read_text(encoding="utf-8"))
            source = doc["sections"][packet["section"] - 1]["text"]
            if (
                source[packet["start"] : packet["end"]] != excerpt
                or digest(excerpt.encode()) != packet["text_sha256"]
            ):
                raise KnowledgeError("Retrieved source span changed.")
            hits.append(
                dict(
                    excerpt=excerpt[:600],
                    provenance=packet,
                    alternate_provenance=json.loads(
                        db.execute(
                            "select provenance from duplicates where hash=?",
                            (packet["section_signature"],),
                        ).fetchone()[0]
                    ),
                )
            )
    return dict(
        generation=checked["generation"],
        collection=collection,
        hits=hits,
        clinical_use_enabled=False,
        generated_answer=None,
        mode="private_lexical_only",
    )
