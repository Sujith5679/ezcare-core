"""Run the exact owner-approved supplementary acquisition scope."""

import argparse

from ezcare_core.pre_v07.expansion import acquire

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--record-approval", action="store_true")
    args = parser.parse_args()
    acquire(args.authorization, approve=args.record_approval)
