"""D commands for the owner-operated knowledge pilot."""

from dataclasses import asdict
from threading import Event

from .. import pilot_db
from ..registry import KnowledgeError
from ..retrieval.cli import PilotEmbedding
from ..retrieval.contracts import COLLECTIONS, FILTERS, Request
from ..retrieval.reranker import MiniLM
from ..retrieval.service import RetrievalService
from .contracts import PROFILES, Limits
from .workflow import run_workflow

COMMANDS = {
    "adaptive",
    "corrective",
    "explain-graph",
    "evaluate-graph",
    "benchmark-graph",
    "lexical-study",
    "graph-gateway-fixture",
}


def add_commands(actions):
    for command in sorted(COMMANDS):
        parser = actions.add_parser(command)
        if command in {"graph-gateway-fixture", "lexical-study"}:
            continue
        if command == "evaluate-graph":
            parser.add_argument("--split", choices=("development", "fixed"), required=True)
            parser.add_argument("--profiles", choices=PROFILES, nargs="+", default=PROFILES)
            continue
        if command == "benchmark-graph":
            parser.add_argument("--rounds", type=int, choices=range(1, 6), default=2)
            continue
        parser.add_argument("query")
        parser.add_argument("--collection", choices=COLLECTIONS, action="append", default=[])
        for field in FILTERS:
            parser.add_argument(f"--{field}")
        parser.add_argument("--rounds", type=int, default=3)
        parser.add_argument("--invocations", type=int, default=8)
        parser.add_argument("--formulations", type=int, default=4)
        parser.add_argument("--candidate-cap", type=int, default=100)
        parser.add_argument("--parent-budget", type=int, default=4000)
        parser.add_argument("--deadline", type=float, default=15.0)
        parser.add_argument("--k", type=int, default=10)
        parser.add_argument("--rerank", type=int, choices=(0, 20, 50), default=0)
        parser.add_argument("--use-hints", action="store_true")
        parser.add_argument("--hnsw", action="store_true")


def run(args):
    if args.action == "graph-gateway-fixture":
        from . import gateway_fixture

        actions = ("search_independent_requirement", "switch_to_weighted_hybrid")
        selected = gateway_fixture.fixture_advisor("corrective_action", actions)
        refused = gateway_fixture.fixture_advisor("corrective_action", ("unauthorized_fixture",))
        return {
            "mode": "simulated_gateway_contract_0.1",
            "selected": selected,
            "unregistered_action_refused": refused is None,
        }
    root = args.data_root.resolve()
    pilot_db.verify_container()
    encoder = PilotEmbedding(root)
    scorer = MiniLM(root)
    service = RetrievalService(root, embedding=encoder, scorer=scorer)
    cancelled = Event()
    try:
        if args.action in {"evaluate-graph", "benchmark-graph", "lexical-study"}:
            from . import evaluation

            if args.action == "evaluate-graph":
                return evaluation.evaluate(service, args.split, args.profiles)
            if args.action == "benchmark-graph":
                return evaluation.benchmark(service, args.rounds)
            return evaluation.lexical(service)
        profile = {"adaptive": "adaptive", "corrective": "full", "explain-graph": "full"}[
            args.action
        ]
        limits = Limits(
            args.rounds,
            args.formulations,
            args.invocations,
            args.candidate_cap,
            min(1, args.rerank),
            args.rerank or 50,
            args.deadline,
            args.parent_budget,
            args.k,
        )
        request = Request(
            args.query,
            tuple(args.collection),
            {key: getattr(args, key) for key in FILTERS if getattr(args, key)},
            use_hints=args.use_hints,
        )
        return asdict(
            run_workflow(
                service,
                request,
                limits,
                profile=profile,
                approximate=args.hnsw,
                explain=args.action == "explain-graph",
                cancelled=cancelled.is_set,
            )
        )
    except KeyboardInterrupt:
        cancelled.set()
        raise
    except ImportError:
        raise KnowledgeError(
            "Use the locked offline benchmark runtime for dense evaluation."
        ) from None
    finally:
        scorer.close()
        encoder.close()
