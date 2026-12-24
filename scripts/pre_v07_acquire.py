"""Run only the newly approved official bulk acquisition; never renew old receipts."""

import argparse
import asyncio
import time

from ezcare_core.pre_v07.acquisition import harvest, off_peak
from ezcare_core.pre_v07.permit import Permit

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorization", required=True)
    parser.add_argument("--record-approval", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dataset-continuation", action="store_true")
    mode.add_argument("--dataset-recovery", action="store_true")
    mode.add_argument("--dataset-checkpoint", action="store_true")
    parser.add_argument("--wait-for-off-peak", action="store_true")
    args = parser.parse_args()
    if args.dataset_checkpoint:
        from ezcare_core.pre_v07.checkpoint import CheckpointPermit

        permit = CheckpointPermit(args.authorization, approve=args.record_approval)
    elif args.dataset_recovery:
        from ezcare_core.pre_v07.data_recovery import PmcRecovery

        permit = PmcRecovery(args.authorization, approve=args.record_approval)
    elif args.dataset_continuation:
        from ezcare_core.pre_v07.continuation import DataContinuation

        permit = DataContinuation(args.authorization, approve=args.record_approval)
    else:
        permit = Permit(args.authorization, approve=args.record_approval)
    if args.wait_for_off_peak:
        print(
            "Waiting for the approved PMC off-peak window before opening the component lease.",
            flush=True,
        )
        while not off_peak():
            permit.check()
            time.sleep(30)
    asyncio.run(harvest(permit))
