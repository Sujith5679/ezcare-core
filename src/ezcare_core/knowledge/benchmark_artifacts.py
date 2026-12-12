"""Exact, bounded artifact intake for the approved B1 model repositories."""

import concurrent.futures
import hashlib
import json
import re
import shutil
import threading
import urllib.error
import urllib.parse
import urllib.request

from filelock import FileLock

from .documents import canonical, digest
from .pipeline import _bounded, _write
from .registry import PROJECT_ROOT, KnowledgeError, safe_path

CANDIDATES = {
    "bge_small": ("bge_small",),
    "medcpt": ("medcpt_query", "medcpt_article"),
    "bge_m3": ("bge_m3",),
    "qwen3_embedding": ("qwen3_embedding",),
}
HOSTS = {
    "huggingface.co",
    "cas-bridge.xethub.hf.co",
    "cdn-lfs.huggingface.co",
    "cdn-lfs.hf.co",
    "cdn-lfs-us-1.hf.co",
    "cdn-lfs-eu-1.hf.co",
    "us.aws.cdn.hf.co",
}
CHUNK = 2**20
CAP = 5 * 2**30
RANGE = 32 * 2**20


def reranker_pin():
    return {
        "repo": "cross-encoder/ms-marco-MiniLM-L6-v2",
        "revision": "233902d25c440f23af6f7d6e94d2946bac0bee0a",
        "license": "apache-2.0",
        "files": [
            {"path": name, "size": size, key: checksum}
            for name, size, key, checksum in (
                ("config.json", 794, "git_blob", "88bc4f74b33a2073abc9a66cb532b889448ac3ed"),
                (
                    "model.safetensors",
                    90870598,
                    "sha256",
                    "821d1aa69520101d6e0737f78a042ae25b19e5cb9160701909d10434f4aeb0ae",
                ),
                (
                    "special_tokens_map.json",
                    132,
                    "git_blob",
                    "7520992f25914d962f0e2fd0e0566fc33d19ec59",
                ),
                ("tokenizer.json", 711396, "git_blob", "688882a79f44442ddc1f60d70334a7ff5df0fb47"),
                (
                    "tokenizer_config.json",
                    1330,
                    "git_blob",
                    "a2435fedfac32b9ad70f052d4f84007730cd3109",
                ),
                ("vocab.txt", 231508, "git_blob", "fb140275c155a9c7c5a3b3e0e77a9e839594a938"),
            )
        ],
    }


def pins():
    file = PROJECT_ROOT / "data" / "registry" / "embedding-models.json"
    result = json.loads(_bounded(file, 64_000))["artifacts"]
    expected = {
        "bge_small": "BAAI/bge-small-en-v1.5",
        "medcpt_query": "ncbi/MedCPT-Query-Encoder",
        "medcpt_article": "ncbi/MedCPT-Article-Encoder",
        "bge_m3": "BAAI/bge-m3",
        "qwen3_embedding": "Qwen/Qwen3-Embedding-0.6B",
    }
    if set(result) != set(expected) or any(
        result[name]["repo"] != repo or not re.fullmatch(r"[a-f0-9]{40}", result[name]["revision"])
        for name, repo in expected.items()
    ):
        raise KnowledgeError("The B1 model manifest is invalid.")
    for entry in result.values():
        for file in entry["files"]:
            if (
                not re.fullmatch(r"(?:onnx/)?[A-Za-z0-9_.-]{1,80}", file["path"])
                or not 0 < file["size"] <= CAP
                or not (
                    re.fullmatch(r"[a-f0-9]{64}", file.get("sha256", ""))
                    or re.fullmatch(r"[a-f0-9]{40}", file.get("git_blob", ""))
                )
            ):
                raise KnowledgeError("A pinned model artifact is invalid.")
    return result


def model_directory(root, key, entry):
    return safe_path(root, "models", "embeddings", key, entry["revision"])


def _model_path(root, name):
    parts = name.split("/")
    if parts[-1] not in {"Constant_7_attr__value", "Constant_7_attr__value.partial"}:
        return safe_path(root, *parts)
    parent = safe_path(root, *parts[:-1])
    path = parent / parts[-1]
    if path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
        raise KnowledgeError("The approved ONNX constant path is unsafe.")
    return path


def _check(path, item):
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    if "sha256" in item:
        hasher = hashlib.sha256()
        field = "sha256"
    else:
        hasher = hashlib.sha1(f"blob {item['size']}\0".encode(), usedforsecurity=False)
        field = "git_blob"
    with path.open("rb") as f:
        while block := f.read(CHUNK):
            hasher.update(block)
    return hasher.hexdigest() == item[field]


class ApprovedRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlsplit(newurl)
        if (
            parsed.scheme != "https"
            or parsed.netloc not in HOSTS
            or parsed.username
            or parsed.fragment
        ):
            raise KnowledgeError("An artifact redirect left the approved Hugging Face hosts.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Transfer:
    def __init__(self, cap):
        self.cap = cap
        self.spent = 0
        self.lock = threading.Lock()

    def charge(self, n):
        with self.lock:
            self.spent += n
            if self.spent > self.cap:
                raise KnowledgeError("The approved model transfer cap was reached.")


def _download_one(root, key, entry, item, transfer):
    target = model_directory(root, key, entry)
    path = _model_path(target, item["path"])
    if _check(path, item):
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = _model_path(path.parent, path.name + ".partial")
    url = f"https://huggingface.co/{entry['repo']}/resolve/{entry['revision']}/{item['path']}?download=true"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), ApprovedRedirects())
    replicated = 0
    failures = 0
    while failures < 3:
        offset = temp.stat().st_size if temp.is_file() else 0
        if offset == item["size"] and _check(temp, item):
            temp.replace(path)
            return replicated
        if offset >= item["size"]:
            raise KnowledgeError("A complete model checkpoint failed its pinned checksum.")
        headers = {"User-Agent": "EzCare-Core-B1/0.1", "Accept-Encoding": "identity"}
        last = min(offset + RANGE, item["size"]) - 1
        request_range = offset or item["size"] > RANGE
        if request_range:
            headers["Range"] = f"bytes={offset}-{last}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with opener.open(request, timeout=25) as response:
                if response.status == 206 and request_range:
                    expected = f"bytes {offset}-{last}/{item['size']}"
                    if response.headers.get("Content-Range") != expected:
                        raise KnowledgeError(
                            "An artifact resume returned an unexpected byte range."
                        )
                elif response.status == 200 and not request_range:
                    last = item["size"] - 1
                else:
                    raise KnowledgeError("The artifact publisher returned an unexpected status.")
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise KnowledgeError("Model download did not return the pinned byte encoding.")
                with temp.open("ab" if offset else "wb") as f:
                    written = offset
                    while block := response.read1(CHUNK):
                        transfer.charge(len(block))
                        replicated += len(block)
                        written += len(block)
                        if written > last + 1:
                            raise KnowledgeError("Model download exceeded the pinned object size.")
                        f.write(block)
                failures = 0 if written == last + 1 else failures + 1
        except urllib.error.HTTPError as exc:
            if exc.code not in {408, 429, 500, 502, 503, 504}:
                raise KnowledgeError(f"Model artifact access returned HTTP {exc.code}.") from None
            failures += 1
        except (TimeoutError, urllib.error.URLError, ConnectionError):
            failures += 1
    if not _check(temp, item):
        raise KnowledgeError("The model transfer is incomplete. Resume the pinned download.")
    temp.replace(path)
    return replicated


def acquire(root, models, cap_mib):
    configured = pins()
    names = [key for model in models for key in CANDIDATES[model]]
    return _acquire(root, configured, names, cap_mib * 2**20, CAP, "download.json", models)


def acquire_reranker(root):
    names = ["minilm_reranker"]
    limit = 128 * 2**20
    return _acquire(
        root, {names[0]: reranker_pin()}, names, limit, limit, "reranker-download.json", names
    )


def _acquire(root, configured, names, budget, limit, report_name, models):
    expected = sum(x["size"] for name in names for x in configured[name]["files"])
    if not 0 < budget <= limit or expected > limit:
        raise KnowledgeError("The requested model acquisition exceeds the approved byte bound.")
    home = safe_path(root, "models", "embeddings")
    home.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(home).free < expected + 2**30:
        raise KnowledgeError("Model acquisition lacks the required free disk reserve.")
    transfer = Transfer(budget)
    results = {}
    with (
        FileLock(safe_path(home, "download.lock"), timeout=0),
        concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers,
    ):
        tasks = {
            workers.submit(_download_one, root, name, configured[name], item, transfer): (
                name,
                item["path"],
            )
            for name in names
            for item in configured[name]["files"]
        }
        errors = []
        for job in concurrent.futures.as_completed(tasks):
            name, path = tasks[job]
            try:
                job.result()
                results[f"{name}/{path}"] = "verified"
            except KnowledgeError as exc:
                errors.append({"artifact": f"{name}/{path}", "reason": str(exc)})
        result = {
            "models": list(models),
            "pinned_bytes": expected,
            "transferred_bytes": transfer.spent,
            "verified_files": results,
            "errors": errors,
            "complete": not errors,
            "artifact_manifest_sha256": digest(canonical(configured)),
        }
        _write(safe_path(home, report_name), canonical(result) + b"\n")
    return result


def verify_model(root, key, entry, *, weights=True):
    target = model_directory(root, key, entry)
    for item in entry["files"]:
        if not weights and item["path"].endswith((".safetensors", ".onnx", ".onnx_data", "value")):
            continue
        if not _check(_model_path(target, item["path"]), item):
            raise KnowledgeError(f"Pinned B1 artifacts are unavailable or invalid for {key}.")
    return safe_path(target, "onnx") if key == "bge_m3" else target
