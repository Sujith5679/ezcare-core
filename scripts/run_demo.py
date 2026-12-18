"""Launch the existing offline synthetic API and optional frontend; no installation or live providers."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--feature",
        choices=("offline", "memory", "care", "appointments", "monitoring", "family"),
        default="offline",
    )
    p.add_argument("--frontend", action="store_true")
    p.add_argument(
        "--check",
        action="store_true",
        help="Import the existing offline app without starting services",
    )
    p.add_argument("--llm-mode", choices=("offline", "live"), default="offline")
    p.add_argument("--authorization-sha256")
    p.add_argument("--free-tier-confirmed", action="store_true")
    p.add_argument("--phase-d", action="store_true")
    p.add_argument("--share-source-evidence", action="store_true")
    args = p.parse_args()
    if args.check:
        from ezcare_core.private_chat_demo import SimulatedStaff, demo_app

        app = demo_app(SimulatedStaff())
        assert app is not None
        print(
            "Offline synthetic app imports; live providers/training/clinical delivery remain gated."
        )
        return
    if args.frontend and not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
        p.error(
            "Existing frontend installation required; this launcher never installs dependencies."
        )
    frontend = None
    try:
        if args.frontend:
            node = shutil.which("node")
            if not node:
                p.error("Installed Node required.")
            frontend = subprocess.Popen(
                [node, str(ROOT / "frontend/node_modules/vite/bin/vite.js"), "--host", "127.0.0.1"],
                cwd=ROOT / "frontend",
                env={**os.environ, "VITE_API_BASE_URL": "http://127.0.0.1:8000"},
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        command = [sys.executable, "-m", "ezcare_core.private_chat_demo"]
        command += ["--llm-mode", args.llm_mode]
        if args.phase_d:
            command.append("--phase-d")
        if args.share_source_evidence:
            command.append("--share-source-evidence")
        if args.authorization_sha256:
            command += ["--authorization-sha256", args.authorization_sha256]
        if args.free_tier_confirmed:
            command.append("--free-tier-confirmed")
        if args.feature != "offline":
            command.append("--" + args.feature)
        subprocess.run(command, cwd=ROOT, check=True)
    except KeyboardInterrupt:
        pass
    finally:
        if frontend is not None and frontend.poll() is None:
            frontend.terminate()
            frontend.wait(timeout=10)


if __name__ == "__main__":
    main()
