"""Run the approved fixed-area public discovery batch once."""

import argparse
import json

from ezcare_core.discovery.product import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.authorization)), flush=True)
