"""Launch the existing application with real local Auth and offline inference.

No automatic provisioning, downloads, permit renewal or provider calls.
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--frontend", action="store_true")
    p.add_argument("--environment", choices=("clean", "test", "development"), default="clean")
    p.add_argument("--check", action="store_true")
    p.add_argument("--llm-mode", choices=("offline", "live"), default="offline")
    p.add_argument("--live-authorization")
    p.add_argument("--free-tier-confirmed", action="store_true")
    p.add_argument("--phase-f-authorization")
    args = p.parse_args()
    if args.check:
        from ezcare_core.local_auth import LocalSupabase

        assert LocalSupabase
        print("Application imports. Use prepare_application.py for clean and test setup.")
        return
    environment = dict(os.environ)
    environment.pop("EZCARE_PHASE_F_AUTHORIZATION", None)
    environment["EZCARE_LOCAL_ENVIRONMENT"] = args.environment
    if args.environment != "development" and (
        args.llm_mode != "offline" or args.phase_f_authorization or args.live_authorization
    ):
        p.error("Existing research permits are scoped to the development profile.")
    environment["EZCARE_PHASE_E_MODE"] = args.llm_mode
    if args.phase_f_authorization:
        from ezcare_core.phase_f.permit import PIN as PHASE_F_PIN

        if (
            args.phase_f_authorization != PHASE_F_PIN
            or args.llm_mode == "live"
            and not args.free_tier_confirmed
        ):
            p.error(
                "The current exact Phase F permit and free-only confirmation are required for its live mode."
            )
        environment["EZCARE_PHASE_F_AUTHORIZATION"] = PHASE_F_PIN
        environment["EZCARE_PHASE_E_FREE_ONLY"] = "1" if args.free_tier_confirmed else "0"
    elif args.llm_mode == "live":
        from ezcare_core.phase_e_live import PIN

        if args.live_authorization != PIN or not args.free_tier_confirmed:
            p.error(
                "Live inference requires the new exact Phase E permit and free-only confirmation."
            )
        environment["EZCARE_PHASE_E_AUTHORIZATION"] = PIN
        environment["EZCARE_PHASE_E_FREE_ONLY"] = "1"
    frontend = None
    inbox = None
    try:
        if args.environment == "test" and environment.get("EZCARE_LOCAL_AUTH_MODE", "otp") == "otp":
            inbox = subprocess.Popen(
                [sys.executable, str(ROOT / "scripts/run_auth_inbox.py")],
                cwd=ROOT,
                env=environment,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        if args.frontend:
            node = shutil.which("node")
            if not node or not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
                p.error("Existing Node/frontend installation required; no automatic install.")
            frontend = subprocess.Popen(
                [node, str(ROOT / "frontend/node_modules/vite/bin/vite.js"), "--host", "127.0.0.1"],
                cwd=ROOT / "frontend",
                env={
                    **environment,
                    "VITE_API_BASE_URL": "http://127.0.0.1:8000",
                    "VITE_EZCARE_DEVELOPMENT": "1" if args.environment == "development" else "0",
                },
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "ezcare_core.local_auth:application_from_environment"
                if args.environment == "development"
                else "ezcare_core.local_auth:product_application",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                "8000",
                "--no-access-log",
                "--log-level",
                "warning",
            ],
            cwd=ROOT,
            env=environment,
            check=True,
        )
    except KeyboardInterrupt:
        pass
    finally:
        if frontend:
            frontend.terminate()
            frontend.wait(timeout=10)
        if inbox:
            inbox.terminate()
            inbox.wait(timeout=10)


if __name__ == "__main__":
    main()
