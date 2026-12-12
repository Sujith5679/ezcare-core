"""Pinned offline CPU model inference and transactional float32 vector caching."""

import gc
import importlib.metadata
import math
import os
import sqlite3
import time
from contextlib import closing

from .benchmark_artifacts import CANDIDATES, pins, verify_model
from .documents import canonical, digest
from .registry import KnowledgeError, safe_path

PROFILES = {
    "bge_small": {
        "dimension": 384,
        "pool": "cls",
        "normalize": True,
        "scoring": "cosine",
        "query_limit": 512,
        "passage_limit": 512,
        "prefix": "Represent this sentence for searching relevant passages: ",
        "runtime": "torch",
    },
    "medcpt": {
        "dimension": 768,
        "pool": "cls",
        "normalize": False,
        "scoring": "inner",
        "query_limit": 64,
        "passage_limit": 512,
        "prefix": "",
        "runtime": "torch",
    },
    "bge_m3": {
        "dimension": 1024,
        "pool": "cls",
        "normalize": True,
        "scoring": "cosine",
        "query_limit": 8192,
        "passage_limit": 8192,
        "prefix": "",
        "runtime": "onnxruntime",
    },
    "qwen3_embedding": {
        "dimension": 1024,
        "pool": "last",
        "normalize": True,
        "scoring": "cosine",
        "query_limit": 32768,
        "passage_limit": 32768,
        "prefix": "Instruct: Given a medical information query, retrieve relevant evidence passages\nQuery:",
        "runtime": "torch",
    },
}
QWEN_DIMS = (256, 384, 512, 768, 1024)
OPENVINO_EXECUTIONS = {"openvino_cpu", "openvino_gpu"}


def _offline():
    for name in (
        "HF_HUB_OFFLINE",
        "TRANSFORMERS_OFFLINE",
        "HF_DATASETS_OFFLINE",
        "HF_HUB_DISABLE_TELEMETRY",
    ):
        os.environ[name] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"


def _requirements():
    _offline()
    try:
        import numpy as np
        from transformers import AutoModel, AutoTokenizer
    except (ImportError, RuntimeError, OSError):
        raise KnowledgeError(
            "Use the isolated locked B1 CPU environment for dense models."
        ) from None
    return np, AutoModel, AutoTokenizer


def _runtime_versions():
    versions = {
        package: importlib.metadata.version(package)
        for package in (
            "numpy",
            "onnxruntime",
            "torch",
            "transformers",
            "safetensors",
            "tokenizers",
        )
    }
    if signature := os.environ.get("EZCARE_B1_NATIVE_FINGERPRINT"):
        versions["msvc_local_sha256"] = signature
    return versions


class DenseEncoder:
    def __init__(self, root, name, threads=4, *, execution="reference"):
        self.root, self.name, self.threads = root, name, threads
        self.profile = PROFILES[name]
        if (
            execution not in {"reference", "ort_extended", "torch_int8", *OPENVINO_EXECUTIONS}
            or (
                execution in {"ort_extended", *OPENVINO_EXECUTIONS}
                and self.profile["runtime"] != "onnxruntime"
            )
            or (execution == "torch_int8" and self.profile["runtime"] != "torch")
        ):
            raise KnowledgeError("This execution profile does not support the selected encoder.")
        self.execution = execution
        self.pins = pins()
        self.runtime_versions = _runtime_versions()
        self.quantization_engine = None
        if execution == "torch_int8":
            import torch

            supported = torch.backends.quantized.supported_engines
            self.quantization_engine = next((e for e in ("x86", "onednn") if e in supported), None)
            if self.quantization_engine is None:
                raise KnowledgeError("Dynamic INT8 requires the PyTorch x86 or oneDNN backend.")
            self.runtime_versions["torch_quantization_engine"] = self.quantization_engine
        if execution in OPENVINO_EXECUTIONS:
            if os.environ.get("EZCARE_B11_OPENVINO") != "1":
                raise KnowledgeError("OpenVINO is an optional B1.1 benchmark runtime.")
            self.runtime_versions["openvino"] = importlib.metadata.version("openvino")
        self.identity = digest(
            canonical(
                {
                    "profiles": self.profile,
                    "pins": [self.pins[k] for k in CANDIDATES[name]],
                    "runtime_versions": self.runtime_versions,
                    "precision": "float32",
                    "tokenizer": "fast",
                    "pipeline": "b1.1",
                    "threads": threads,
                    "medcpt_passage_format": "approved_title_plus_chunk_pair",
                    **({"execution": execution} if execution != "reference" else {}),
                }
            )
        )
        self.np, self.auto, self.auto_tokenizer = _requirements()
        self.tokenizers = {}
        self.model = None
        self.role = None
        self.model_load_times = {}
        self.token_max = {"query": 0, "passage": 0}

    def _key(self, role):
        key = CANDIDATES[self.name]
        return key[role == "passage"] if self.name == "medcpt" else key[0]

    def _tokenizer(self, role):
        key = self._key(role)
        if key not in self.tokenizers:
            path = verify_model(self.root, key, self.pins[key], weights=False)
            self.tokenizers[key] = self.auto_tokenizer.from_pretrained(
                str(path),
                use_fast=True,
                local_files_only=True,
                trust_remote_code=False,
            )
        return self.tokenizers[key]

    def _prepare(self, pairs, role, *, padding=False, return_tensors=None):
        tokenizer = self._tokenizer(role)
        if self.name == "medcpt" and role == "passage":
            args = ([title for _, title in pairs], [text for text, _ in pairs])
        elif role == "query":
            args = ([self.profile["prefix"] + text for text, _ in pairs],)
        else:
            args = ([text for text, _ in pairs],)
        return tokenizer(
            *args,
            add_special_tokens=True,
            padding=padding,
            pad_to_multiple_of=32 if padding and self.execution == "openvino_gpu" else None,
            truncation=False,
            return_attention_mask=True,
            return_tensors=return_tensors,
            verbose=False,
        )

    def lengths(self, pairs, role):
        entries = self._prepare(pairs, role)["input_ids"]
        return [len(row) for row in entries]

    def _load(self, role):
        if self.model is not None and (self.role == role or self.name != "medcpt"):
            return
        self.release()
        start = time.perf_counter()
        key = self._key(role)
        path = verify_model(self.root, key, self.pins[key])
        if self.execution in OPENVINO_EXECUTIONS:
            import openvino as ov

            core = ov.Core()
            device = "GPU" if self.execution == "openvino_gpu" else "CPU"
            if not any(
                name == device or name.startswith(device + ".") for name in core.available_devices
            ):
                raise KnowledgeError(f"OpenVINO did not expose the requested {device} device.")
            config = {
                "PERFORMANCE_HINT": "LATENCY",
                "INFERENCE_PRECISION_HINT": "f16" if device == "GPU" else "f32",
            }
            if device == "CPU":
                config["INFERENCE_NUM_THREADS"] = self.threads
            try:
                self.model = core.compile_model(str(path / "model.onnx"), device, config)
            except RuntimeError:
                raise KnowledgeError(
                    f"The pinned BGE-M3 graph could not compile in OpenVINO on {device}."
                ) from None
        elif self.profile["runtime"] == "onnxruntime":
            import onnxruntime as ort

            options = ort.SessionOptions()
            options.intra_op_num_threads = self.threads
            options.inter_op_num_threads = 1
            options.graph_optimization_level = (
                ort.GraphOptimizationLevel.ORT_ENABLE_EXTENDED
                if self.execution == "ort_extended"
                else ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
            )
            self.model = ort.InferenceSession(
                str(path / "model.onnx"), sess_options=options, providers=["CPUExecutionProvider"]
            )
        else:
            import torch

            torch.set_num_threads(self.threads)
            self.model = self.auto.from_pretrained(
                str(path),
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
                dtype=torch.float32,
                low_cpu_mem_usage=True,
            ).eval()
            if self.execution == "torch_int8":
                torch.backends.quantized.engine = self.quantization_engine
                try:
                    self.model = torch.ao.quantization.quantize_dynamic(
                        self.model, {torch.nn.Linear}, dtype=torch.qint8, inplace=True
                    )
                except (NotImplementedError, RuntimeError):
                    raise KnowledgeError(
                        "The local INT8 backend could not quantize this encoder."
                    ) from None
        self.role = role
        elapsed = time.perf_counter() - start
        self.model_load_times[role] = elapsed

    def encode(self, pairs, role):
        lengths = self.lengths(pairs, role)
        if not lengths or max(lengths) > self.profile[f"{role}_limit"]:
            raise KnowledgeError(f"{self.name} input exceeds its explicit {role} token limit.")
        self.token_max[role] = max(self.token_max[role], max(lengths))
        self._load(role)
        if self.profile["runtime"] == "onnxruntime":
            encoded = self._prepare(pairs, role, padding=True, return_tensors="np")
            if self.execution in OPENVINO_EXECUTIONS:
                names = [item.get_any_name() for item in self.model.inputs]
                outputs = list(
                    self.model({name: encoded[name].astype("int64") for name in names}).values()
                )
            else:
                inputs = {
                    item.name: encoded[item.name].astype("int64")
                    for item in self.model.get_inputs()
                }
                outputs = self.model.run(None, inputs)
            result = next(
                (
                    x[:, 0, :]
                    for x in outputs
                    if x.ndim == 3 and x.shape[-1] == self.profile["dimension"]
                ),
                None,
            )
            if result is None:
                result = next(
                    (
                        x
                        for x in outputs
                        if x.ndim == 2 and x.shape[-1] == self.profile["dimension"]
                    ),
                    None,
                )
            if result is None:
                raise KnowledgeError("The pinned BGE-M3 ONNX export did not expose dense vectors.")
        else:
            import torch

            encoded = self._prepare(pairs, role, padding=True, return_tensors="pt")
            with torch.inference_mode():
                hidden = self.model(**encoded).last_hidden_state
                if self.profile["pool"] == "last":
                    positions = torch.arange(hidden.shape[1]).expand(hidden.shape[:2])
                    index = positions.masked_fill(encoded["attention_mask"] == 0, -1).max(1).values
                    result = hidden[torch.arange(len(pairs)), index].numpy()
                else:
                    result = hidden[:, 0, :].numpy()
        output = self.np.asarray(result, dtype="float32")
        if (
            output.shape != (len(pairs), self.profile["dimension"])
            or not self.np.isfinite(output).all()
        ):
            raise KnowledgeError("Dense inference returned invalid dimensions or numerical values.")
        return normalize(output, self.np) if self.profile["normalize"] else output.copy()

    def release(self):
        self.model = None
        self.role = None
        gc.collect()


def normalize(vectors, np):
    values = np.linalg.norm(vectors, axis=1, keepdims=True)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise KnowledgeError("A dense vector cannot be safely normalized.")
    return vectors / values


def reduce_qwen(vectors, dimension, np):
    if dimension not in QWEN_DIMS or vectors.shape[-1] != 1024:
        raise KnowledgeError("Qwen dimension reduction requires a supported native-width vector.")
    return normalize(vectors[:, :dimension], np)


def exact_rank(queries, passages, scoring, np, k=20):
    if scoring == "cosine":
        queries, passages = normalize(queries, np), normalize(passages, np)
    product = queries @ passages.T
    if scoring == "euclidean":
        product = (
            2 * product
            - (queries * queries).sum(axis=1)[:, None]
            - (passages * passages).sum(axis=1)
        )
    elif scoring not in {"cosine", "inner"}:
        raise KnowledgeError("Unsupported dense similarity metric.")
    return [
        [(int(i), float(row[i])) for i in np.argsort(-row, kind="stable")[:k]] for row in product
    ]


def _cached(db, encoder, role, pair):
    key = digest(canonical((encoder.identity, role, pair)))
    row = db.execute("SELECT vector,sha256 FROM vectors WHERE key=?", (key,)).fetchone()
    if not row:
        return key, None
    raw = row[0]
    value = encoder.np.frombuffer(raw, dtype="<f4")
    if (
        digest(raw) != row[1]
        or value.shape != (encoder.profile["dimension"],)
        or not encoder.np.isfinite(value).all()
    ):
        raise KnowledgeError(
            "A cached vector failed its complete configuration or integrity check."
        )
    return key, value


def vectorize(home, encoder, pairs, role, *, batch, deadline, max_cache_mib):
    path = safe_path(home, "embeddings", encoder.name, "vectors.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    values = []
    counts = {"cache_hits": 0, "computed": 0}
    work_start = time.perf_counter()
    budget = max_cache_mib * 2**20
    with closing(sqlite3.connect(path)) as db:
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        pages = budget // page_size
        if not pages or db.execute(f"PRAGMA max_page_count={pages}").fetchone()[0] > pages:
            raise KnowledgeError("Dense vector cache reached its configured byte budget.")
        db.execute(
            "CREATE TABLE IF NOT EXISTS vectors(key TEXT PRIMARY KEY,vector BLOB NOT NULL,sha256 TEXT NOT NULL)"
        )
        for offset in range(0, len(pairs), batch):
            if time.monotonic() >= deadline:
                raise KnowledgeError("Dense time budget reached. Committed vectors can be resumed.")
            part = pairs[offset : offset + batch]
            checked = [_cached(db, encoder, role, pair) for pair in part]
            missing = {
                key: pair for pair, (key, value) in zip(part, checked, strict=True) if value is None
            }
            if missing:
                if (
                    path.stat().st_size + len(missing) * (encoder.profile["dimension"] * 4 + 256)
                    > budget
                ):
                    raise KnowledgeError("Dense vector cache reached its configured byte budget.")
                current = encoder.encode(list(missing.values()), role)
                fresh = dict(zip(missing, current, strict=True))
                try:
                    with db:
                        db.executemany(
                            "INSERT OR IGNORE INTO vectors VALUES (?,?,?)",
                            [
                                (key, raw, digest(raw))
                                for key, array in fresh.items()
                                if (raw := array.astype("<f4", copy=False).tobytes())
                            ],
                        )
                except sqlite3.OperationalError as exc:
                    if exc.sqlite_errorcode != sqlite3.SQLITE_FULL:
                        raise
                    raise KnowledgeError(
                        "Dense vector cache reached its configured byte budget."
                    ) from None
            else:
                fresh = {}
            values.extend(value if value is not None else fresh[key] for key, value in checked)
            counts["computed"] += len(missing)
            counts["cache_hits"] += sum(value is not None for _, value in checked)
            if (
                role == "passage"
                and counts["computed"]
                and (offset == 0 or (offset // batch) % 16 == 0)
            ):
                import sys

                print(
                    f"{encoder.name} committed {min(offset + batch, len(pairs))}/{len(pairs)} passage vectors.",
                    file=sys.stderr,
                    flush=True,
                )
    counts["seconds"] = time.perf_counter() - work_start
    counts["cache_bytes"] = path.stat().st_size
    return encoder.np.stack(values), counts


def smoke(root, model, threads):
    encoder = DenseEncoder(root, model, threads)
    stages = {}
    fixture = ("A fictional blue tile on a shelf.", "Fixture")
    scenarios = {"query": ("query", fixture), "passage": ("passage", fixture)}
    if model in {"bge_m3", "qwen3_embedding"}:
        long_text = " ".join(["A fictional shelf holds blue tiles and small painted boxes."] * 72)
        scenarios["long_passage"] = ("passage", (long_text, "Fixture"))
    try:
        for scenario, (role, pair) in scenarios.items():
            pairs = [pair]
            start = time.perf_counter()
            one = encoder.encode(pairs, role)
            replay = encoder.encode(pairs, role)
            error = float(abs(one - replay).max())
            if error > 1e-5 or not math.isfinite(error):
                raise KnowledgeError("The repeated CPU model fixture exceeded numerical tolerance.")
            stages[scenario] = {
                "shape": list(one.shape),
                "tokens": encoder.token_max[role],
                "normalized_l2": float(encoder.np.linalg.norm(one)),
                "repeat_max_abs_error": error,
                "wall_seconds": time.perf_counter() - start,
            }
        return {
            "model": model,
            "identity": encoder.identity,
            "profile": encoder.profile,
            "phases": stages,
            "model_load_seconds": encoder.model_load_times,
            "runtime_versions": encoder.runtime_versions,
        }
    finally:
        encoder.release()
