"""Build or resume the separately approved local product reference index."""

import argparse
import json
import os
import site
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--activate", action="store_true")
    generation = parser.add_mutually_exclusive_group()
    generation.add_argument(
        "--expanded",
        action="store_true",
        help="Build the separately approved audited reference cohort",
    )
    generation.add_argument(
        "--integrated",
        action="store_true",
        help="Index the approved broader acquired reference cohort",
    )
    generation.add_argument(
        "--completion",
        action="store_true",
        help="Stage the separately approved additional reference cohort",
    )
    generation.add_argument(
        "--pretraining", action="store_true", help="Stage the approved paragraph repair cohort"
    )
    args = parser.parse_args()
    sys.path.append(str(ROOT / "src"))
    site.addsitedir(str(ROOT / ".venv/Lib/site-packages"))
    native = ROOT / "local-data/b1-native-runtime"
    handle = os.add_dll_directory(str(native)) if os.name == "nt" and native.is_dir() else None
    if handle:
        os.environ["EZCARE_B1_DLL_DIRECTORY"] = str(native)
    sys.addaudithook(deny_network)
    try:
        if args.pretraining:
            if args.activate:
                parser.error("The pre-training cohort is approved for staging only.")
            from ezcare_core.knowledge.integrated_index import stage_pretraining

            print(json.dumps(stage_pretraining(args.authorization)), flush=True)
            return
        if args.completion:
            from ezcare_core.knowledge.integrated_index import prepare_completion as prepare
        elif args.integrated:
            from ezcare_core.knowledge.integrated_index import prepare
        elif args.expanded:
            from ezcare_core.knowledge.workspace_index import prepare
        else:
            from ezcare_core.knowledge.product_index import prepare

        print(json.dumps(prepare(args.authorization, activate=args.activate)), flush=True)
    finally:
        if handle:
            handle.close()


def deny_network(event, _args):
    if event.startswith("socket."):
        raise PermissionError("Knowledge preparation is offline.")


if __name__ == "__main__":
    main()
