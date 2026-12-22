"""Existing E5 IPC/containment with a fresh, separately authorized execution reference."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from run_retrieval_service import main  # noqa: E402


def factory(root):
    from ezcare_core.phase_f.permit import PIN, Permit

    return scoped_backend(root, Permit(PIN))


def scoped_backend(root, permit):
    from ezcare_core.knowledge.documents import canonical, digest
    from ezcare_core.knowledge.realtime.backend import Backend, Models, load_reference

    permit.check()
    bound = json.loads((permit.home / "execution-reference.json").read_text(encoding="utf-8"))
    if bound["permit_sha256"] != permit.pin:
        raise PermissionError("Execution reference scope changed")
    historical = load_reference(root)
    if digest(canonical(historical)) != bound["historical_reference_sha256"]:
        raise PermissionError("Historical retrieval reference changed")

    def check():
        permit.check()
        for name, sha in bound["code_pins"].items():
            if digest((ROOT / name).read_bytes()) != sha:
                raise PermissionError("Phase F execution code changed")

    class BoundedModels(Models):
        def vector(self, query, cache):
            if query not in cache:
                permit.count("query_embeddings")
                permit.count("query_tokens", 512)
            return super().vector(query, cache)

        def rerank(self, query, texts, seconds):
            permit.count("reranker_pairs", len(texts))
            return super().rerank(query, texts, seconds)

    class ScopedBackend(Backend):
        def retrieve(self, request, deadline):
            check()
            # E5 planning has at most three source attempts. Reserve the upper
            # bound, keeping actual model/pair counters separate.
            for _ in range(3):
                permit.consume("local")
            response = super().retrieve(request, deadline)
            check()
            return response

    reference = {**historical, "runtime": bound["runtime"]}
    check()
    return ScopedBackend(root, reference=reference, models=BoundedModels(root, reference))


if __name__ == "__main__":
    try:
        main(factory)
    except BaseException:
        raise SystemExit(1) from None
