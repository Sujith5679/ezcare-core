"""One bounded batch; uses the accepted DenseEncoder, never a provider adapter."""

import hashlib
import math


def run(payload):
    kind = payload.get("kind")
    if kind == "fixture":
        if any(not text.startswith("SYNTHETIC FIXTURE:") for text in payload["texts"]):
            raise ValueError("Fixture content must be explicitly synthetic.")
        rows = []
        for text in payload["texts"]:
            seed = hashlib.sha256(text.encode()).digest()
            values = [(seed[i % 32] + 1) / 256 for i in range(384)]
            norm = math.sqrt(sum(v * v for v in values))
            rows.append([v / norm for v in values])
        return {"vectors": rows, "tokens": payload["tokens"], "fixture": True}
    if kind == "fixture_model":
        from pathlib import Path

        from ..benchmark_dense import DenseEncoder

        fixed = [
            "SYNTHETIC FIXTURE: the blue marker is on the shelf.",
            "SYNTHETIC FIXTURE: the green folder is beside the desk.",
        ]
        if payload["texts"] != fixed:
            raise ValueError("Only fixed nonclinical probe inputs are permitted.")
        encoder = DenseEncoder(Path(payload["data_root"]), "bge_small", 4)
        try:
            pairs = [(text, "") for text in fixed]
            return {
                "vectors": encoder.encode(pairs, "passage").tolist(),
                "tokens": encoder.lengths(pairs, "passage"),
                "fixture": True,
            }
        finally:
            encoder.release()
    if kind not in {"medical_batch", "parent_counts"}:
        raise ValueError("Unsupported bounded worker operation.")
    from pathlib import Path

    from .execution import require_approval
    from .execution_manifest import runtime_identity, validate

    root = Path(payload["data_root"])
    require_approval(
        root, payload["manifest_sha256"], "stage" if kind == "parent_counts" else "embeddings"
    )
    documents = None
    if kind == "medical_batch":
        import json

        from .execution_manifest import home

        proposal = json.loads((home(root) / "executable-manifest.json").read_bytes())
        documents = tuple(
            {c["document_id"] for c in proposal["children"] if c["chunk_id"] in payload["children"]}
        )
    manifest, texts = validate(
        root,
        payload["manifest_sha256"],
        check_runtime=True,
        with_text=True,
        documents=documents,
    )
    if kind == "parent_counts":
        from tokenizers import Tokenizer

        from ..benchmark_artifacts import pins, verify_model
        from ..structured.authority import Authority

        tokenizer = Tokenizer.from_file(
            str(
                verify_model(root, "bge_small", pins()["bge_small"], weights=False)
                / "tokenizer.json"
            )
        )
        tokenizer.no_padding()
        tokenizer.no_truncation()
        sources = {s["source"]["document_id"]: s for s in manifest["sources"]}
        tokens = []
        with Authority(root, manifest["inputs"]["a4"]) as access:
            for child in manifest["children"]:
                source = sources[child["document_id"]]
                _, _, _, safe = access.load(source["source"], source["quality_hash"])
                tokens.append(
                    len(
                        tokenizer.encode(
                            safe[child["section"]][child["parent_start"] : child["parent_end"]]
                        ).ids
                    )
                )
        actual = runtime_identity()
        if actual != manifest["runtime"]:
            raise ValueError("Pinned runtime changed during parent token verification.")
        return {
            "tokens": tokens,
            "manifest_sha256": payload["manifest_sha256"],
            "runtime_identity": actual,
            "runtime_verified_before_after": True,
            "fixture": False,
        }
    approved = {c["chunk_id"]: c for c in manifest["children"]}
    ids = payload["children"]
    if (
        not 1 <= len(ids) <= 16
        or len(set(ids)) != len(ids)
        or payload["texts"] != [texts[key] for key in ids]
        or payload["tokens"] != [approved[key]["tokens"] for key in ids]
    ):
        raise ValueError("Worker input is not an exact approved manifest batch.")
    from ..benchmark_dense import DenseEncoder

    encoder = DenseEncoder(Path(payload["data_root"]), "bge_small", 4)
    try:
        pairs = [(text, "") for text in payload["texts"]]
        lengths = encoder.lengths(pairs, "passage")
        if lengths != payload["tokens"] or max(lengths, default=0) > 384:
            raise ValueError("Exact tokenizer budget differs from the approved batch.")
        vectors = encoder.encode(pairs, "passage").tolist()
        actual = runtime_identity()
        if actual != manifest["runtime"]:
            raise ValueError("Pinned runtime changed during inference; batch discarded.")
        return {
            "vectors": vectors,
            "tokens": lengths,
            "fixture": False,
            "manifest_sha256": payload["manifest_sha256"],
            "runtime_identity": actual,
            "runtime_verified_before_after": True,
        }
    finally:
        encoder.release()
