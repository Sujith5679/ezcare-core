"""Owner-operated B2 pilot indexing and independent retrieval."""

import json
import re
import statistics
import time

from filelock import FileLock

from . import benchmark, quality
from . import pilot_db as db
from . import pilot_plan as plan
from .benchmark_dense import DenseEncoder
from .registry import KnowledgeError, safe_path

FILTERS = ("collection", "specialty", "evidence", "source", "jurisdiction", "version")
QUERIES = ("blood pressure", "chronic kidney disease", "clinical guideline", "asthma in children")
CODE = re.compile(r"\b(?:ORPHA:[1-9][0-9]{0,8}|MeSH:\s*[DC][0-9]{6,9})\b")


def _one(operation, **payload):
    return db.call(operation, [payload])[0]


def _layout_options(args):
    return plan.LAYOUT | {
        "child": args.child_size,
        "parent": args.parent_cap,
        "overlap": args.overlap,
    }


def _terminology(root):
    terms, edges = [], []
    with quality._source(root) as src:
        for release in quality._check_terms(root, src):
            path = release["reference"]["record_path"]
            sha = src.execute("SELECT hash FROM artifacts WHERE path=?", (path,)).fetchone()[0]
            for line in quality._file(root, path, sha).splitlines():
                x = json.loads(line)
                if x["kind"] == "term":
                    terms.append(
                        {
                            "code": x["orpha_code"],
                            "source": "orphadata",
                            "label": x["name"],
                            "aliases": sorted({a.lower() for a in x["synonyms"]}),
                            "release": sha,
                            "license": "cc_by_4_0",
                        }
                    )
                else:
                    edges.append({**x, "release": sha})
    if len(terms) != 11645 or len(edges) != 529:
        raise KnowledgeError("The verified terminology release counts differ from the B2 baseline.")
    return terms, edges


def _upload(root, args):
    db.initialize(plan.cohort())
    denied = _one("read", action="stats")["denied"]
    stats, observations, docs, matrix = plan.prepare(
        root, minutes=args.minutes, excluded=denied, layout_options=_layout_options(args)
    )
    if plan.authority(root) != stats["authority"]:
        raise KnowledgeError("A4 eligibility changed while staging the pilot.")
    models = plan.configs()
    for model in models:
        if model["id"] == plan.MODEL:
            model["contract"]["runtime_identity"] = stats["model_runtime"]
    term_rows, edges = _terminology(root)
    terms_start = time.perf_counter()
    codes = {row["code"] for row in term_rows}
    observed_mesh = {}
    for doc in docs.values():
        for section in doc["sections"]:
            present = []
            for match in CODE.finditer(section["body"]):
                token = match.group()
                if token.startswith("ORPHA:"):
                    if token in codes:
                        present.append(token)
                else:
                    identifier = token.split(":", 1)[1].strip()
                    observed_mesh.setdefault(
                        identifier,
                        {
                            "code": identifier,
                            "source": "source_identifiers",
                            "label": identifier,
                            "aliases": [],
                            "release": stats["authority"],
                            "license": doc["license"],
                        },
                    )
                    present.append(identifier)
            section["codes"] = sorted(set(present))
    term_rows.extend(observed_mesh.values())
    for offset in range(0, len(term_rows), 1000):
        _one("control", action="terms", terms=term_rows[offset : offset + 1000], relationships=[])
    _one("control", action="terms", terms=[], relationships=edges)
    stats["terminology_seconds"] = time.perf_counter() - terms_start

    _one("control", action="sync", authority=stats["authority"], observations=observations)
    _one(
        "control",
        action="begin",
        authority=stats["authority"],
        index=stats["index"],
        layout=stats["layout"],
        config=plan.MODEL,
        configs=models,
        contract=stats["layout_contract"],
        targets=[
            {key: d[key] for key in ("doc", "id", "version", "finding")}
            | {
                "sections": len(d["sections"]),
                "children": sum(len(s["children"]) for s in d["sections"]),
            }
            for d in docs.values()
        ],
    )
    start = time.perf_counter()
    batch, receipts = [], []
    for doc in docs.values():
        for section in doc["sections"]:
            for child in section["children"]:
                child["vector"] = matrix[child.pop("offset")].tolist()
                child["input_sha"] = plan.identity(plan.MODEL, stats["encoder"], child["sha"])
        batch.append({"index": stats["index"], "authority": stats["authority"], "document": doc})
        if len(batch) == 10:
            receipts.extend(db.call("stage", batch))
            batch.clear()
    if batch:
        receipts.extend(db.call("stage", batch))
    stats["database_insert_seconds"] = time.perf_counter() - start
    stats["database_inserted_documents"] = sum("loaded_document" in r for r in receipts)
    stats["database_reused_documents"] = sum("reused_document" in r for r in receipts)
    stats["database_inserted_chunks"] = sum(r.get("children", 0) for r in receipts)
    if plan.authority(root) != stats["authority"]:
        raise KnowledgeError("A4 eligibility changed before publication. The pilot remains staged.")
    stats["activation"] = _one(
        "control", action="activate", index=stats["index"], authority=stats["authority"]
    )
    stats["database"] = _one("read", action="stats")
    benchmark._write_json(plan.home(root), ("indexing.json",), stats)
    return stats


def _queries(root, texts):
    if any(not 1 <= len(text.strip()) <= 400 for text in texts):
        raise KnowledgeError("Queries must contain 1 to 400 characters.")
    encoder = DenseEncoder(root, "bge_small", plan.RUNTIME["threads"])
    models = {row["id"]: row for row in _one("read", action="models")}
    if models.get(plan.MODEL, {}).get("contract", {}).get("runtime_identity") != encoder.identity:
        raise KnowledgeError("Query encoding does not match the registered pilot runtime.")
    try:
        return encoder.encode([(text, "") for text in texts], "query")
    finally:
        encoder.release()


def _benchmark(root, authority, args):
    report, _, documents, matrix = plan.prepare(
        root,
        minutes=10,
        excluded=_one("read", action="stats")["denied"],
        layout_options=_layout_options(args),
    )
    if report["authority"] != authority:
        raise KnowledgeError("The benchmark vector cache no longer matches source authority.")
    if not any(item["idx"] == report["index"] for item in _one("read", action="stats")["active"]):
        raise KnowledgeError("The benchmark requires the matching active pilot.")
    timings_build = {}
    if args.measure_index_build:
        for index in ("knowledge_bge_small_hnsw", "knowledge_children_fts"):
            start = time.perf_counter()
            db.sql(f"reindex index knowledge_private.{index};\n")
            timings_build[index] = time.perf_counter() - start
    qvectors = _queries(root, QUERIES)
    payloads = [
        {
            "action": action,
            "authority": authority,
            "config": plan.MODEL,
            "k": 10,
            "query": text,
            "vector": vector.tolist(),
            **({"collection": "clinical_guidelines"} if filtered else {}),
        }
        for repeat in range(3)
        for text, vector in zip(QUERIES, qvectors, strict=True)
        for filtered in (False, True)
        for action in ("exact", "approx", "lexical")
    ]
    readings = db.call("read", payloads, timed=True)
    timings = {}
    agreements = []
    flat = [
        (child["id"], child["offset"], "clinical_guidelines" in doc["collections"])
        for doc in documents.values()
        for section in doc["sections"]
        for child in section["children"]
    ]
    comparisons = []
    for i in range(0, len(payloads), 3):
        exact, approximate, lexical = readings[i : i + 3]
        filtered = "collection" in payloads[i]
        for action, value in zip(
            ("exact", "approx", "lexical"), (exact, approximate, lexical), strict=True
        ):
            timings.setdefault(action + ("_filtered" if filtered else ""), []).append(
                float(value["ms"])
            )
        baseline = {r["id"] for r in exact["result"]}
        if baseline:
            recall = len(baseline & {r["id"] for r in approximate["result"]}) / len(baseline)
            agreements.append({"filtered": filtered, "recall_at_10": recall})
        if i < len(QUERIES) * 6:
            vector = qvectors[i // 6]
            scores = matrix @ vector
            wanted = sorted(
                ((key, offset) for key, offset, guidelines in flat if not filtered or guidelines),
                key=lambda item: (-scores[item[1]], item[0]),
            )[:10]
            expected = {key for key, _ in wanted}
            offsets = dict(wanted)
            deltas = [
                abs(float(hit["distance"]) - (1 - float(scores[offsets[hit["id"]]])))
                for hit in exact["result"]
                if hit["id"] in offsets
            ]
            comparisons.append(
                {
                    "filtered": filtered,
                    "agreement_at_10": len(baseline & expected) / len(expected),
                    "max_cosine_delta": max(deltas, default=None),
                }
            )
    stats = {
        "rounds": 3,
        "query_count": len(QUERIES),
        "median_server_ms": {kind: statistics.median(samples) for kind, samples in timings.items()},
        "approximate_recall": agreements,
        "same_layout_offline_exact": comparisons,
        "index_rebuild_seconds_including_client": timings_build,
    }
    benchmark._write_json(plan.home(root), ("retrieval.json",), stats)
    return stats


def add_command(commands):
    from .agentic import cli as agentic_cli
    from .retrieval import cli as retrieval_cli

    pilot = commands.add_parser("pilot", help="Run the isolated offline knowledge database pilot.")
    actions = pilot.add_subparsers(dest="action", required=True)
    agentic_cli.add_commands(actions)
    retrieval_cli.add_commands(actions)
    for name in (
        "init",
        "plan",
        "encode",
        "index",
        "resume",
        "inventory",
        "models",
        "stats",
        "inspect",
        "exact",
        "approx",
        "lexical",
        "terminology",
        "validate",
        "benchmark",
        "invalidate",
        "deny",
        "rollback",
    ):
        op = actions.add_parser(name)
        if name in {"encode", "index", "resume"}:
            op.add_argument("--minutes", type=int, choices=range(1, 121), default=45)
        if name in {"plan", "encode", "index", "resume", "benchmark"}:
            op.add_argument("--child-size", type=int, choices=(256, 384, 512), default=384)
            op.add_argument("--parent-cap", type=int, choices=(800, 1000), default=800)
            op.add_argument("--overlap", type=int, choices=(0, 10, 20), default=10)
        if name in {"exact", "approx", "lexical", "terminology"}:
            op.add_argument("query")
        if name in {"inspect", "exact", "approx", "lexical"}:
            op.add_argument("--k", type=int, choices=range(1, 51), default=10)
            for field in FILTERS:
                op.add_argument("--" + field)
        if name == "inspect":
            identifiers = op.add_mutually_exclusive_group(required=True)
            identifiers.add_argument("--doc")
            identifiers.add_argument("--chunk")
        if name == "benchmark":
            op.add_argument("--measure-index-build", action="store_true")
        if name in {"invalidate", "rollback"}:
            op.add_argument("index")
        if name == "deny":
            op.add_argument("doc")
            op.add_argument("--reason", required=True)


def run(args):
    from .agentic import cli as agentic_cli
    from .retrieval import cli as retrieval_cli

    if args.action in agentic_cli.COMMANDS:
        return agentic_cli.run(args)
    if args.action in retrieval_cli.COMMANDS:
        return retrieval_cli.run(args)
    root = args.data_root.resolve()
    action = args.action
    if action in {"plan", "encode", "index", "resume"}:
        with FileLock(safe_path(plan.home(root), "pilot.lock"), timeout=0):
            if action in {"index", "resume"}:
                return _upload(root, args)
            stats, _, _, _ = plan.prepare(
                root,
                minutes=args.minutes if action == "encode" else None,
                layout_options=_layout_options(args),
            )
            benchmark._write_json(
                plan.home(root), ("encoding.json" if action == "encode" else "plan.json",), stats
            )
            return stats
    if action == "init":
        return db.initialize(plan.cohort())
    db.verify_container()
    if action == "inventory":
        return {"collections": _one("read", action=action)}
    if action == "models":
        return {"configurations": _one("read", action=action)}
    if action == "stats":
        return _one("read", action=action)
    if action in {"invalidate", "deny"}:
        return _one(
            "control",
            action=action,
            **(
                {"doc": args.doc, "reason": args.reason}
                if action == "deny"
                else {"index": args.index}
            ),
        )
    stamp = plan.authority(root)
    if action == "rollback":
        return _one("control", action=action, index=args.index, authority=stamp)
    if action == "validate":
        report = json.loads(safe_path(plan.home(root), "indexing.json").read_text(encoding="utf-8"))
        result = _one("read", action="stats")
        if (
            report["authority"] != stamp
            or not any(a["idx"] == report["index"] for a in result["active"])
            or any(
                report[src] != result[dst]
                for src, dst in (
                    ("pilot_documents", "documents"),
                    ("represented_sections", "sections"),
                    ("parents", "parents"),
                    ("chunks", "children"),
                )
            )
        ):
            raise KnowledgeError("The active index differs from its validated pilot receipt.")
        return {"validated": True, "index": report["index"], "integrity": result}
    if action == "terminology":
        result = _one("read", action=action, query=args.query, authority=stamp)
    elif action == "benchmark":
        result = _benchmark(root, stamp, args)
    else:
        query = getattr(args, "query", None)
        if query is not None and not 1 <= len(query.strip()) <= 400:
            raise KnowledgeError("Queries must contain 1 to 400 characters.")
        payload = {
            "action": action,
            "authority": stamp,
            "config": plan.MODEL,
            "k": args.k,
            "query": query,
            **{key: getattr(args, key) for key in FILTERS},
        }
        if action in {"exact", "approx"}:
            payload["vector"] = _queries(root, [query])[0].tolist()
        if action == "inspect":
            payload.update(doc=args.doc, chunk=args.chunk)
        result = {"results": _one("read", **payload)}
    if plan.authority(root) != stamp:
        raise KnowledgeError("Source eligibility changed during the pilot operation.")
    return result
