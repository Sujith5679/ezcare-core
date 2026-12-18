"""Local owner CLI; no live execution unless the pinned acquire action is explicit."""

import argparse
import json

from ..registry import PROJECT_ROOT
from .acquisition import acquire


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("inventory", "acquire", "stage", "verify", "query"))
    p.add_argument("--authorization-sha256")
    p.add_argument("--batch", choices=("001", "002"), default="001")
    p.add_argument("--collection", default="medical_textbooks")
    p.add_argument("--query", default="anatomy")
    args = p.parse_args()
    root = PROJECT_ROOT / "data"
    if args.action == "acquire":
        if args.batch == "002":
            from .continuation import acquire as continuation

            result = continuation(root, args.authorization_sha256)
        else:
            result = acquire(root, args.authorization_sha256)
    else:
        from .store import inventory, query, stage, verify

        result = (
            inventory(root)
            if args.action == "inventory"
            else stage(root)
            if args.action == "stage"
            else verify(root)
            if args.action == "verify"
            else query(root, args.query, args.collection)
        )
    print(json.dumps(result, indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
