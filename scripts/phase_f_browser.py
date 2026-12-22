"""Existing genuine-Auth browser journey using only the new Phase F permit."""

import argparse
import asyncio
import shutil

from phase_e_browser import HOME as BROWSER_HOME
from phase_e_browser import main

from ezcare_core.phase_f.application import application
from ezcare_core.phase_f.permit import PIN, IntelligenceRuntime, Permit


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--authorization", required=True)
    p.add_argument("--free-tier-confirmed", action="store_true")
    args = p.parse_args()
    if args.authorization != PIN or not args.free_tier_confirmed:
        p.error("Exact current approval and free-only confirmation required")
    permit = Permit(args.authorization)
    runtime = IntelligenceRuntime(permit=permit, authorization=PIN, free_tier_confirmed=True)
    try:
        main(runtime=runtime, app_factory=lambda r: application(permit, r), phase_f_checks=True)
        shutil.copyfile(BROWSER_HOME / "browser-results.json", permit.home / "browser-results.json")
    finally:
        asyncio.run(runtime.close())
        permit.close_execution()


if __name__ == "__main__":
    run()
