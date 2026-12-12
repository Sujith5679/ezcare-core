"""Explicit, resource-bounded corpus commands."""

import argparse
import asyncio
import json
import re
import sys
import tracemalloc
from collections import Counter
from datetime import UTC, datetime
from time import monotonic
from types import SimpleNamespace
from urllib.parse import urlsplit

import httpx2 as httpx
from pydantic import ValidationError

from .acquisition import (
    EDUCATION,
    GENETICS,
    GENETICS_BULK,
    GENETICS_CATEGORIES,
    GENETICS_INDEX,
    NLM_HOST,
    TEST,
    TESTS,
    TESTS_INDEX,
    Fetcher,
    FetchError,
    genetics_document,
    genetics_records,
    nlm_html,
    nlm_links,
)
from .books import SOURCES as BOOK_SOURCES
from .books import acquire_books
from .corpus import ARTIFACT_LIMIT, MIB, BudgetError, Candidate, Corpus, quarantine, write_report
from .curated import POLICIES, acquire_curated
from .pipeline import Pipeline, _bounded
from .registry import APPROVED_ID, GOVERNMENT_TEXT, KnowledgeError, load_registry, safe_path
from .research import DOMAINS, EUROPE, PMC, acquire_research, discover_research

NETWORK = {"acquire", "acquire-all", "resume", "retry", "update-corpus"}
REPORTS = {"corpus-stats", "coverage", "licensing", "validate-corpus", "checkpoint"}
RESEARCH_COMMANDS = {"discover-research", "continue-research"}
COMMANDS = NETWORK | REPORTS | RESEARCH_COMMANDS | {"plan"}
CHECKPOINTS = (100, 1000, 5000, 10000, 25000, 50000)
RESEARCH = {"pubmed_central", "europe_pmc"}
GENERAL_RESEARCH_PAUSED = True
NLM_DOMAIN_MAP = {
    "Brain and Nerves": "neurology",
    "Digestive System": "gastroenterology",
    "Bones, Joints and Muscles": "orthopaedics",
    "Children and Teenagers": "paediatrics",
    "Cancers": "oncology",
    "Skin, Hair and Nails": "dermatology",
    "Genetics/Birth Defects": "genetics_and_rare_diseases",
    "Immune System": "immunology",
    "Infections": "infectious_diseases",
    "Food and Nutrition": "nutrition",
    "Endocrine System": "endocrinology",
    "Diabetes Mellitus": "endocrinology",
    "Lungs and Breathing": "pulmonology",
    "Older Adults": "geriatrics",
    "Mental Health and Behavior": "mental_health",
    "Substance Use and Disorders": "mental_health",
    "Pregnancy and Reproduction": "obstetrics_and_gynaecology",
    "Female Reproductive System": "obstetrics_and_gynaecology",
    "Ear, Nose and Throat": "ent",
    "Eyes and Vision": "ophthalmology",
    "Diagnostic Tests and Screenings": "diagnostics_and_laboratory_tests",
    "Blood, Heart and Circulation": "blood_heart_and_circulation",
    "Kidneys and Urinary System": "kidney_and_urinary_health",
}


def _integer(low: int, high: int):
    def validate(argument: str) -> int:
        value = int(argument)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"Choose a value between {low} and {high}.")
        return value

    return validate


def add_commands(commands) -> None:
    for name in sorted(COMMANDS):
        command = commands.add_parser(name)
        if name in NETWORK | RESEARCH_COMMANDS or name == "plan":
            if name == "discover-research":
                command.add_argument("source", choices=(PMC, EUROPE))
                command.add_argument("--pages", type=_integer(1, 2_000), default=10)
                command.add_argument("--page-size", type=_integer(10, 250), default=100)
            elif name == "continue-research":
                command.add_argument(
                    "--sources", nargs="+", choices=(PMC, EUROPE), default=(PMC, EUROPE)
                )
                command.add_argument("--target", type=_integer(1, 100_000), default=50_000)
                command.add_argument("--prefetch-pages", type=_integer(0, 12), default=0)
            elif name != "acquire-all":
                command.add_argument("source", nargs="?" if name == "plan" else None)
            command.add_argument("--category")
            command.add_argument("--domain")
            command.add_argument("--limit", type=_integer(1, 50_000), default=100)
            command.add_argument("--batch-size", type=_integer(1, 100), default=20)
            command.add_argument("--max-requests", type=_integer(1, 300_000), default=300)
            command.add_argument("--max-transfer-mib", type=_integer(1, 50_000), default=64)
            command.add_argument("--storage-mib", type=_integer(128, 2_000_000), default=4096)
            command.add_argument("--concurrency", type=_integer(1, 16), default=4)
            command.add_argument("--measure-memory", action="store_true")
            if name in RESEARCH_COMMANDS:
                command.add_argument("--session-minutes", type=_integer(1, 1_440), default=60)
            if name == "retry":
                command.add_argument("--include-quarantine", action="store_true")
                command.add_argument("--legacy-quarantine-only", action="store_true")
        if name == "checkpoint":
            command.add_argument("count", type=int, choices=CHECKPOINTS)


def _versioned_input(corpus, source, url, fetch, refresh):
    async def load():
        key = f"catalog:{url}"
        prior = corpus.cursor(key)
        if prior and not refresh:
            return _bounded(safe_path(corpus.root, *prior.split("/")), ARTIFACT_LIMIT), prior
        path = urlsplit(url).path
        data = await fetch.get(url, NLM_HOST, re.escape(path))
        directory = "medlineplus/genetics" if source == GENETICS else "medlineplus/medical_tests"
        artifact = corpus.artifact(directory, "raw", "html" if source == TESTS else "xml", data)
        corpus.save_cursor(key, artifact)
        return data, artifact

    return load()


async def _nlm_bulk(corpus, fetch, options, limit):
    if options.category and options.category not in {
        entry[0] for entry in GENETICS_CATEGORIES.values()
    }:
        return 0
    if options.domain and options.domain != "genetics_and_rare_diseases":
        return 0
    if options.command == "retry" and not corpus.entries(
        GENETICS, options.category, options.domain, 1, ("failed",)
    ):
        return 0
    data, raw = await _versioned_input(
        corpus, GENETICS, GENETICS_BULK, fetch, options.command == "update-corpus"
    )
    entries = list(genetics_records(data))
    corpus.discover((candidate for candidate, _, _ in entries), downloaded=True)
    cursor = f"parsed:{raw}"
    done = 0
    ready = {
        row["key"]: row
        for row in corpus.entries(
            GENETICS,
            options.category,
            options.domain,
            20_000,
            ("pending",)
            if options.command != "update-corpus"
            else ("pending", "normalized", "withdrawn", "quarantined", "duplicate"),
        )
    }
    for candidate, node, namespace in entries:
        item = ready.get(candidate.key)
        if item is None or (
            options.command == "update-corpus"
            and item["checked"]
            and corpus.cursor(f"{cursor}:{candidate.key}")
        ):
            continue
        if done >= limit:
            break
        try:
            doc = genetics_document(candidate, node, namespace)
        except (KnowledgeError, UnicodeError, ValidationError):
            quarantine(corpus, item, candidate, data, "invalid_genetics_record")
        else:
            corpus.accept(item, doc, raw, candidate.directory)
        corpus.save_cursor(f"{cursor}:{candidate.key}", "done")
        done += 1
    if options.command == "update-corpus" and not options.category and done < limit:
        current_keys = {c.key for c, _, _ in entries}
        for key, item in ready.items():
            if (
                key not in current_keys
                and item["status"] == "normalized"
                and item["category"] != "educational_content"
            ):
                corpus.transition(item, "withdrawn", "absent_from_complete_publisher_bulk")
    return done


async def _nlm_pages(corpus, fetch, options, source, limit):
    category = "educational_content" if source == GENETICS else "medical_tests"
    domain = (
        "genetics_and_rare_diseases" if source == GENETICS else "diagnostics_and_laboratory_tests"
    )
    if (
        limit <= 0
        or options.category not in {None, category}
        or options.domain not in {None, domain}
    ):
        return 0
    index = GENETICS_INDEX if source == GENETICS else TESTS_INDEX
    if options.command != "retry":
        data, _ = await _versioned_input(
            corpus, source, index, fetch, options.command == "update-corpus"
        )
        candidates = nlm_links(source, data)
        if not candidates:
            raise KnowledgeError("The official index has no eligible article links.")
        corpus.discover(candidates)
        if options.command == "update-corpus":
            keys = {c.key for c in candidates}
            for item in corpus.entries(source, category, options.domain, 20_000, ("normalized",)):
                if item["key"] not in keys:
                    corpus.transition(item, "withdrawn", "absent_from_complete_publisher_index")
    statuses = ("failed",) if options.command == "retry" else ("pending",)
    if options.command == "retry" and getattr(options, "include_quarantine", False):
        statuses += ("quarantined",)
    refreshing = options.command == "update-corpus"
    refresh_key = f"refresh:{source}:{category}"
    after = 0
    if refreshing:
        statuses = ("pending", "normalized", "quarantined", "duplicate", "withdrawn")
        after = int(corpus.cursor(refresh_key) or 0)
    rows = corpus.entries(source, category, options.domain, limit, statuses, after=after)
    pattern = EDUCATION if source == GENETICS else TEST

    async def fetch_page(item):
        candidate = Candidate.model_validate_json(item["candidate"])
        try:
            body = await fetch.get(candidate.url, NLM_HOST, pattern, max_body=512 * 1024)
        except FetchError as exc:
            corpus.transition(item, "failed" if exc.retryable else "rejected", str(exc))
            return
        try:
            document = nlm_html(candidate, body)
        except (KnowledgeError, UnicodeError, ValidationError):
            quarantine(corpus, item, candidate, body, "invalid_or_revision_changed_nlm_html")
            return
        raw = corpus.artifact(candidate.directory, "raw", "html", body)
        corpus.accept(item, document, raw, candidate.directory)

    for start in range(0, len(rows), options.batch_size):
        corpus.check_space()
        batch = rows[start : start + options.batch_size]
        await _batch(fetch_page(item) for item in batch)
        if refreshing:
            corpus.save_cursor(refresh_key, str(batch[-1]["id"]))
    if refreshing and len(rows) < limit:
        corpus.save_cursor(refresh_key, "0")
    return len(rows)


async def _batch(coroutines) -> None:
    results = await asyncio.gather(*coroutines, return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result


def _client():
    return httpx.AsyncClient(
        follow_redirects=False,
        trust_env=False,
        timeout=httpx.Timeout(20, connect=8),
        headers={
            "User-Agent": "EzCare-Core-Knowledge/0.2 (bounded corpus acquisition)",
            "Accept-Encoding": "identity",
        },
    )


def _eligible(corpus):
    return corpus.db.execute("SELECT count(*) FROM items WHERE status='normalized'").fetchone()[0]


async def _acquire(corpus, options, sources):
    start = monotonic()
    initial_count = _eligible(corpus)
    attempted = 0
    blocked = None
    corpus.check_space()
    if options.measure_memory:
        tracemalloc.start()
    async with _client() as client:
        fetch = Fetcher(
            client,
            max_bytes=options.max_transfer_mib * MIB,
            max_requests=options.max_requests,
            concurrency=options.concurrency,
        )
        try:
            for source in sources:
                remaining = options.limit - attempted
                if remaining <= 0:
                    break
                if source == GENETICS:
                    count = await _nlm_bulk(corpus, fetch, options, remaining)
                    count += await _nlm_pages(corpus, fetch, options, source, remaining - count)
                elif source == TESTS:
                    count = await _nlm_pages(corpus, fetch, options, source, remaining)
                elif source in POLICIES:
                    count = await acquire_curated(corpus, fetch, options, source, remaining)
                elif source in BOOK_SOURCES:
                    count = await acquire_books(corpus, fetch, options, source, remaining)
                elif source == "orphadata":
                    from .terminology import acquire_terminology

                    count = await acquire_terminology(corpus, fetch, options, remaining)
                else:
                    count = await acquire_research(corpus, fetch, options, source, remaining)
                attempted += count
        except (BudgetError, FetchError) as exc:
            blocked = str(exc)
        finally:
            peak = tracemalloc.get_traced_memory()[1] if options.measure_memory else None
            if options.measure_memory:
                tracemalloc.stop()
    report = corpus.report()
    elapsed = round(monotonic() - start, 3)
    final_count = sum(row["unique_eligible"] for row in report["sources"])
    report["batch"] = {
        "source_order": sources,
        "stop_reason": blocked,
        "completed_item_attempts": attempted if blocked is None else None,
        "network_requests": fetch.requests,
        "transferred_bytes": fetch.transferred,
        "elapsed_seconds": elapsed,
        "python_traced_peak_bytes": peak,
        "net_unique_eligible_change": final_count - initial_count,
        "net_unique_eligible_per_second": round((final_count - initial_count) / elapsed, 3)
        if elapsed
        else None,
    }
    stamp = datetime.now(UTC).strftime("%Y-%m-%dt%H%M%S%f").lower()
    write_report(corpus.root, "acquisition", f"batch-{stamp}", report)
    write_report(corpus.root, "acquisition", "latest", report)
    return report


def _baseline(root, registry) -> dict:
    pipeline = Pipeline(root, registry)
    return next(
        item for item in pipeline.inventory()["datasets"] if item["source_id"] == APPROVED_ID
    )


def _health_topics_coverage(corpus, registry, baseline):
    primary, secondary = Counter(), Counter()
    version = baseline["current_candidate_version"]
    if not version:
        return primary, secondary
    source = registry.source(APPROVED_ID)
    path = Pipeline(corpus.root, registry).path(source, "processed", f"{version}.jsonl")
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            groups = json.loads(line)["source_metadata"]["groups"]
            tags = tuple(
                dict.fromkeys(NLM_DOMAIN_MAP[group] for group in groups if group in NLM_DOMAIN_MAP)
            )
            primary[tags[0] if tags else "unclassified"] += 1
            secondary.update(tags[1:])
    return primary, secondary


def _inventory(report, baseline, registry, corpus) -> None:
    counts = {item["source"]: item for item in report["sources"]}
    report["registry_inventory"] = [
        {
            "source_id": source.id,
            "enabled": source.enabled,
            "directory": f"datasets/{source.directory}",
            "method": source.method,
            "policy_url": source.policy_url,
        }
        | (
            {
                "counts": baseline,
                "storage": {
                    "raw_bytes": baseline["raw_bytes"],
                    "processed_bytes": baseline["processed_bytes"],
                },
            }
            if source.id == APPROVED_ID
            else {
                "counts": counts.get(source.id, {}),
                "storage": corpus.source_storage(source.directory),
            }
        )
        for source in registry.sources
    ]
    baseline_domains, secondary = _health_topics_coverage(corpus, registry, baseline)
    domain_counts = baseline_domains.copy()
    for row in report["secondary_research_topics"]:
        secondary[row["domain"]] += row["documents"]
    publication_types = Counter(patient_education=baseline["document_count"])
    publication_years = Counter(unknown=baseline["document_count"])
    audiences = Counter({"patients and public": baseline["document_count"]})
    for row in report["coverage"]:
        documents = row["documents"]
        domain_counts[row["domain"]] += documents
        publication_types[row["publication_type"]] += documents
        publication_years[row["publication_year"] or "unknown"] += documents
        audiences[row["audience"]] += documents
    unique = baseline["document_count"] + sum(item["unique_eligible"] for item in report["sources"])
    report["summary"] = {
        "total_unique_eligible": unique,
        "total_normalized_document_records": unique
        + sum(row["chapters"] for row in report["book_chapters"]),
        "book_count": sum(
            row["documents"] for row in report["coverage"] if row["source"] in BOOK_SOURCES
        ),
        "book_chapter_count": sum(row["chapters"] for row in report["book_chapters"]),
        "terminology_record_count": sum(row["records"] for row in report["terminology"]),
        "terminology_relationship_count": sum(
            row["relationships"] for row in report["terminology"]
        ),
        "expansion_unique_eligible": unique - baseline["document_count"],
        "target": 50_000,
        "clinical_review_pending": unique,
        "clinically_approved": 0,
        "medical_domain_counts": domain_counts,
        "health_topics_primary_domains": baseline_domains,
        "secondary_topic_counts": secondary,
        "publication_type_counts": publication_types,
        "publication_year_counts": publication_years,
        "audience_counts": audiences,
        "domains_without_classified_records": sorted(set(DOMAINS) - domain_counts.keys()),
        "indian_healthcare_documents": domain_counts.get("indian_healthcare", 0)
        + secondary.get("indian_healthcare", 0)
        + sum(
            row["documents"]
            for row in report["coverage"]
            if row["source"]
            in {"nhm", "mohfw", "ncvbdc", "icmr_treatment_workflows", "icmr_clinical_guidelines"}
            and row["domain"] != "indian_healthcare"
        ),
    }


def _validation_report(corpus, baseline, registry, checkpoint=None, *, incremental=False):
    report = corpus.report()
    report["health_topics"] = baseline
    _inventory(report, baseline, registry, corpus)
    if baseline["processing_status"] == "processed" and not incremental:
        report["health_topics_integrity"] = Pipeline(corpus.root, registry).validate(
            registry.source(APPROVED_ID)
        )
    if checkpoint and report["summary"]["total_unique_eligible"] < checkpoint:
        raise KnowledgeError("The requested checkpoint has not been reached.")
    report.update(corpus.validate(incremental=incremental))
    report["incremental"] = incremental
    name = "incremental-latest" if incremental else "latest"
    if checkpoint:
        name = f"checkpoint-{checkpoint}"
        report["checkpoint"] = checkpoint
        write_report(corpus.root, "acquisition", name, report)
    write_report(corpus.root, "validation", name, report)
    return report


async def _run_research(corpus, options, registry, baseline):
    start = monotonic()
    prior = baseline["document_count"] + _eligible(corpus)
    target = getattr(options, "target", None)
    sources = tuple(dict.fromkeys(options.sources)) if target is not None else (options.source,)
    progress = {
        "initial_count": prior,
        "target": target,
        "batches": 0,
        "discovery": [],
        "source_errors": {},
        "checkpoints": [],
    }
    name = "research-run" if target is not None else f"discovery-{options.source}"
    stamp = datetime.now(UTC).strftime("%Y-%m-%dt%H%M%S%f").lower()
    measured = getattr(options, "measure_memory", False)

    def save(state):
        count = baseline["document_count"] + _eligible(corpus)
        elapsed = max(0.001, monotonic() - start)
        progress.update(
            state=state,
            current_count=count,
            newly_eligible=count - prior,
            elapsed_seconds=round(elapsed, 3),
            requests=fetch.requests,
            transferred_bytes=fetch.transferred,
            eligible_per_second=round((count - prior) / elapsed, 3),
        )
        if measured and tracemalloc.is_tracing():
            progress["python_traced_peak_bytes"] = tracemalloc.get_traced_memory()[1]
        write_report(corpus.root, "acquisition", name, progress)
        write_report(corpus.root, "acquisition", f"{name}-{stamp}", progress)
        return count

    def checkpoint_missing(count):
        for threshold in CHECKPOINTS:
            if 10_000 <= threshold <= count:
                path = safe_path(
                    corpus.root, "reports", "validation", f"checkpoint-{threshold}.json"
                )
                if not path.is_file():
                    _validation_report(corpus, baseline, registry, threshold)
                    progress["checkpoints"].append(threshold)

    async with _client() as client:
        fetch = Fetcher(
            client,
            max_bytes=options.max_transfer_mib * MIB,
            max_requests=options.max_requests,
            concurrency=options.concurrency,
            deadline=start + options.session_minutes * 60,
        )
        round_options = SimpleNamespace(
            command="resume",
            category=options.category,
            domain=options.domain,
            queue_only=True,
            batch_size=options.batch_size,
        )
        if measured:
            tracemalloc.start()
        save("running")
        state = "running"

        async def seed(source, pages, *, page_size=100):
            try:
                found = await discover_research(
                    corpus,
                    fetch,
                    source,
                    pages,
                    options.category,
                    options.domain,
                    page_size=page_size,
                )
                progress["discovery"].append({"source": source, **found})
            except BudgetError:
                raise
            except KnowledgeError as exc:
                progress["source_errors"][source] = str(exc)

        try:
            if target is None:
                progress["discovery"].append(
                    {
                        "source": sources[0],
                        **await discover_research(
                            corpus,
                            fetch,
                            sources[0],
                            options.pages,
                            options.category,
                            options.domain,
                            page_size=options.page_size,
                        ),
                    }
                )
                state = "discovery_finished"
            else:
                count = prior
                checkpoint_missing(count)
                dry_rounds = 0
                order = (PMC, PMC, EUROPE) if set(sources) == RESEARCH else sources
                step = 0
                while count < target:
                    corpus.check_space()
                    source = order[step % len(order)]
                    step += 1
                    limit = min(options.limit, target - count)
                    ready = len(
                        corpus.entries(
                            source, options.category, options.domain, limit, ("pending",)
                        )
                    )
                    if ready < limit:
                        await seed(source, min(6, max(1, (limit - ready + 99) // 100)))
                    prefetch_pages = getattr(options, "prefetch_pages", 0)
                    if prefetch_pages and source == PMC:
                        results = await asyncio.gather(
                            acquire_research(corpus, fetch, round_options, source, limit),
                            seed(source, prefetch_pages, page_size=250),
                            return_exceptions=True,
                        )
                        for result in results:
                            if isinstance(result, BaseException):
                                raise result
                        done = results[0]
                    else:
                        done = await acquire_research(corpus, fetch, round_options, source, limit)
                    progress["batches"] += 1
                    progress["attempts"] = progress.get("attempts", 0) + done
                    previous = count
                    count = save("running")
                    print(
                        f"{source}: {done} decisions, {count}/{target} eligible, {progress['eligible_per_second']:.3f}/s",
                        file=sys.stderr,
                        flush=True,
                    )
                    checkpoint_missing(count)
                    dry_rounds = dry_rounds + 1 if previous == count else 0
                    if dry_rounds >= max(6, len(order) * 3):
                        state = "no_eligible_progress"
                        break
                    await asyncio.sleep(0)
                if count >= target:
                    state = "target_reached"
        except BudgetError as exc:
            progress["stop_reason"] = str(exc)
            state = "budget_exhausted"
        except (FetchError, KnowledgeError) as exc:
            progress["stop_reason"] = str(exc)
            state = "publisher_or_integrity_error"
        except asyncio.CancelledError:
            save("cancelled")
            raise
        except Exception:
            state = "internal_error"
            raise
        finally:
            progress["sources"] = corpus.report()["sources"]
            save(state if not asyncio.current_task().cancelling() else "cancelled")
            if measured:
                tracemalloc.stop()
    if target is not None:
        checkpoint_missing(progress["current_count"])
        result = _validation_report(corpus, baseline, registry, incremental=True)
        progress["validated_artifacts"] = result["artifacts_validated"]
        write_report(corpus.root, "acquisition", name, progress)
        write_report(corpus.root, "acquisition", f"{name}-{stamp}", progress)
    return progress


def run_command(options) -> dict:
    registry = load_registry()
    enabled = {source.id for source in registry.sources if source.enabled} - {APPROVED_ID}
    if options.command in RESEARCH_COMMANDS:
        supplied = getattr(options, "sources", (getattr(options, "source", None),))
        if GENERAL_RESEARCH_PAUSED and set(supplied) & RESEARCH and not options.domain:
            raise KnowledgeError(
                "General research acquisition is paused for A3. Select a specific medical domain for a targeted research run."
            )
        if not set(supplied) <= enabled:
            raise KnowledgeError("Select enabled, registered research sources.")
        baseline = _baseline(options.data_root, registry)
        with Corpus(options.data_root, options.storage_mib * MIB) as corpus:
            return asyncio.run(_run_research(corpus, options, registry, baseline))
    if options.command in NETWORK or options.command == "plan":
        source = getattr(options, "source", None)
        priority = (
            GENETICS,
            TESTS,
            "icmr_treatment_workflows",
            "icmr_clinical_guidelines",
            "mohfw",
            "nhm",
            "ncvbdc",
            "who",
            "cdc",
            *GOVERNMENT_TEXT,
            "ncbi_bookshelf",
            "ahrq",
            "orphadata",
        )
        if source and source not in enabled:
            raise KnowledgeError("Select an enabled expansion source using list-sources.")
        if (
            GENERAL_RESEARCH_PAUSED
            and source in RESEARCH
            and not options.domain
            and options.command != "plan"
        ):
            raise KnowledgeError(
                "General research acquisition is paused for A3. Select a specific medical domain for a targeted research run."
            )
        sources = [source] if source else [entry for entry in priority if entry in enabled]
        if options.command == "plan":
            return {
                "network_requests": 0,
                "source_order": sources,
                "category": options.category,
                "domain": options.domain,
                "limit": options.limit,
                "batch_size": options.batch_size,
                "request_limit": options.max_requests,
                "transfer_mib": options.max_transfer_mib,
                "artifact_storage_mib": options.storage_mib,
                "concurrency": options.concurrency,
                "general_research_paused": GENERAL_RESEARCH_PAUSED,
            }
        with Corpus(options.data_root, options.storage_mib * MIB) as corpus:
            return asyncio.run(_acquire(corpus, options, sources))
    baseline = _baseline(options.data_root, registry)
    with Corpus(options.data_root, 2_000_000 * MIB) as corpus:
        report = corpus.report()
        report["health_topics"] = baseline
        _inventory(report, baseline, registry, corpus)
        if options.command in {"validate-corpus", "checkpoint"}:
            return _validation_report(corpus, baseline, registry, getattr(options, "count", None))
        elif options.command in {"coverage", "licensing"}:
            write_report(corpus.root, options.command, "latest", report)
        else:
            write_report(corpus.root, "acquisition", "inventory", report)
        return report
