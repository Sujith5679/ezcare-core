"""C commands under the existing owner-operated knowledge pilot CLI."""

from dataclasses import asdict

from .. import pilot_db, pilot_plan
from ..benchmark_dense import DenseEncoder
from ..registry import KnowledgeError
from .contracts import COLLECTIONS, FILTERS, Config, Request
from .reranker import MiniLM
from .service import RetrievalService

COMMANDS = {"hybrid", "explain", "evaluate-hybrid", "benchmark-hybrid"}


class PilotEmbedding:
    """Bind one lazy offline encoder to the configured database model space."""

    def __init__(self, root):
        self.root = root
        self.encoder = None

    def __call__(self, query, space):
        if space != pilot_plan.MODEL:
            raise KnowledgeError(
                "The selected embedding space has no approved local pilot encoder."
            )
        if self.encoder is None:
            model = DenseEncoder(self.root, "bge_small", pilot_plan.RUNTIME["threads"])
            configured = pilot_db.call("read", [{"action": "models"}])[0]
            active = next((item for item in configured if item["id"] == space), {})
            if active.get("contract", {}).get("runtime_identity") != model.identity:
                model.release()
                raise KnowledgeError("The current encoder differs from the registered pilot model.")
            self.encoder = model
        return self.encoder.encode([(query, "")], "query")[0].tolist()

    def close(self):
        if self.encoder:
            self.encoder.release()
            self.encoder = None


def add_commands(actions):
    for name in sorted(COMMANDS):
        op = actions.add_parser(name)
        if name == "evaluate-hybrid":
            op.add_argument("--split", choices=("development", "fixed"), required=True)
            op.add_argument("--with-reranking", action="store_true")
            continue
        if name == "benchmark-hybrid":
            op.add_argument("--rounds", choices=range(1, 6), type=int, default=2)
            continue
        op.add_argument("query")
        op.add_argument("--collection", choices=COLLECTIONS, action="append", default=[])
        for field in FILTERS:
            op.add_argument("--" + field)
        op.add_argument("--dense", choices=("exact", "ann", "off"), default="ann")
        op.add_argument(
            "--lexical",
            choices=("plain", "weighted", "phrase", "prefix", "off"),
            default="weighted",
        )
        op.add_argument("--dense-depth", type=int, default=100)
        op.add_argument("--lexical-depth", type=int, default=100)
        op.add_argument("--rank-constant", type=int, default=60)
        op.add_argument("--dense-weight", type=float, default=1.0)
        op.add_argument("--lexical-weight", type=float, default=1.0)
        op.add_argument("--k", type=int, default=10)
        op.add_argument("--parent-budget", type=int, default=4000)
        op.add_argument("--rerank", choices=(0, 20, 50, 100), type=int, default=0)
        op.add_argument("--rerank-seconds", type=float, default=20.0)
        op.add_argument("--expand-terms", action="store_true")
        op.add_argument("--without-exact-fallback", action="store_true")
        op.add_argument("--use-hints", action="store_true")
        op.add_argument("--concurrent", action="store_true")


def run(args):
    root = args.data_root.resolve()
    pilot_db.verify_container()
    encoder = PilotEmbedding(root)
    scorer = MiniLM(root)
    service = RetrievalService(root, embedding=encoder, scorer=scorer)
    try:
        if args.action in {"evaluate-hybrid", "benchmark-hybrid"}:
            from . import evaluation

            if args.action == "evaluate-hybrid":
                return evaluation.run(service, args.split, with_reranking=args.with_reranking)
            return evaluation.benchmark(service, args.rounds)
        config = Config(
            dense=args.dense,
            lexical=args.lexical,
            dense_depth=args.dense_depth,
            lexical_depth=args.lexical_depth,
            rank_constant=args.rank_constant,
            dense_weight=args.dense_weight,
            lexical_weight=args.lexical_weight,
            top_k=args.k,
            parent_budget=args.parent_budget,
            rerank_depth=args.rerank,
            rerank_seconds=args.rerank_seconds,
            expand_terms=args.expand_terms,
            exact_fallback=not args.without_exact_fallback,
            concurrent=args.concurrent,
        )
        request = Request(
            args.query,
            tuple(args.collection),
            {name: getattr(args, name) for name in FILTERS if getattr(args, name) is not None},
            explain=args.action == "explain",
            use_hints=args.use_hints,
        )
        return asdict(service.run(request, config))
    finally:
        scorer.close()
        encoder.close()
