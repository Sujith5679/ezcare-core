"""Existing E5 pipeline scoped to the separately approved Pre-V0.7 window."""

import json

from ..knowledge.documents import canonical, digest
from ..knowledge.registry import PROJECT_ROOT
from ..phase_f.permit import PIN as HISTORICAL_POLICY_PIN
from .permit import PIN, Permit

COMPONENT = "retrieval_and_groq"


class RetrievalPermit:
    pin = PIN
    root = PROJECT_ROOT / "data"

    def __init__(self):
        self.permit = Permit(PIN)
        self.home = self.permit.home / "retrieval"
        self.home.mkdir(exist_ok=True)
        previous = json.loads((PROJECT_ROOT / "docs/phase-f-evaluation-001.json").read_bytes())
        if digest(canonical(previous)) != HISTORICAL_POLICY_PIN:
            raise PermissionError("Existing source pins changed")
        current = self.permit.policy["components"][COMPONENT]
        self.limits = {
            "local": current["max_local_queries"],
            "query_embeddings": current["max_query_embeddings"],
            "query_tokens": current["max_query_embeddings"] * 512,
            "reranker_pairs": current["max_reranker_pairs"],
        }
        self.policy = {
            "local_retrieval": previous["local_retrieval"] | {"max_queries": self.limits["local"]}
        }

    def check(self):
        value = self.permit.check(COMPONENT)
        return {"expires": value["components"][COMPONENT]["deadline"]}

    def count(self, operation, amount=1):
        with self.permit.lock:
            value = self.permit.check(COMPONENT)
            part = value["components"][COMPONENT]
            if (
                type(amount) is not int
                or amount < 1
                or part.get(operation, 0) + amount > self.limits[operation]
            ):
                raise PermissionError("Local retrieval operation budget consumed")
            part[operation] = part.get(operation, 0) + amount
            self.permit.save(value)

    def consume(self, operation):
        if operation != "local":
            raise PermissionError("Not a local retrieval operation")
        self.count(operation)


def worker(root):
    from ..knowledge.realtime.service import Worker
    from ..knowledge.selection.execution_manifest import python

    return Worker(
        root,
        command=[
            str(python()),
            "-u",
            "-I",
            "-B",
            str(PROJECT_ROOT / "scripts/pre_v07_retrieval_worker.py"),
        ],
    )


def application():
    from ..local_auth import application as local_app
    from ..phase_f.application import combined_knowledge

    permit = RetrievalPermit()
    permit.check()
    return local_app(
        intelligence={
            "knowledge_factory": lambda owner: combined_knowledge(
                owner, permit, worker_factory=worker, lexical_only=True
            )
        }
    )
