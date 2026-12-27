"""Prepare the approved local terminology snapshot from existing receipts."""

import argparse
import json

from ezcare_core.knowledge.integrated_terms import prepare

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    args = parser.parse_args()
    print(json.dumps(prepare(args.authorization)))
