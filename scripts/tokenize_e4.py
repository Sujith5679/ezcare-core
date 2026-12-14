"""Tokenizer-only dry run; no call to DenseEncoder.encode or model loading."""

import json
import os
import sys
from pathlib import Path


def deny_network(event, _args):
    if event.startswith("socket."):
        raise PermissionError("E4 tokenizer preparation is offline.")


def main():
    sys.stdin.reconfigure(encoding="utf-8", errors="strict")
    sys.stdout.reconfigure(encoding="utf-8", errors="strict")
    sys.addaudithook(deny_network)
    base = Path(__file__).resolve().parents[1]
    sys.path.extend((str(base / "src"), str(base / ".venv/Lib/site-packages")))
    native = base / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    try:
        from ezcare_core.knowledge.benchmark_dense import DenseEncoder

        payload = json.load(sys.stdin)
        output = {}
        for name in payload.get("models", ("bge_small", "bge_m3", "qwen3_embedding")):
            encoder = DenseEncoder(Path(payload["data_root"]), name, 4)
            try:
                output[name] = {
                    "queries": dict(
                        zip(
                            payload["query_ids"],
                            encoder.lengths([(q, "") for q in payload["queries"]], "query"),
                            strict=True,
                        )
                    ),
                    "passages": encoder.lengths([(p, "") for p in payload["passages"]], "passage")
                    if payload["passages"]
                    else [],
                    "model_loaded": encoder.model is not None,
                    "tokenizer_identity": encoder.identity,
                }
                if encoder.model is not None:
                    raise RuntimeError("Tokenizer dry run unexpectedly loaded weights.")
            finally:
                encoder.release()
        print(json.dumps(output))
    finally:
        if handle:
            handle.close()


if __name__ == "__main__":
    main()
