"""Read-only local runtime diagnostics; never prints Docker logs, secrets or records."""

import json
import os
import re
import subprocess
from pathlib import Path


def main():
    from ezcare_core.clinical_memory.postgres import CONTAINER, DOCKER

    result = {"docker": "unavailable", "fixture": "unknown"}
    try:
        process = subprocess.run(
            (*DOCKER, "info", "--format", "{{.ServerVersion}}"), capture_output=True, timeout=8
        )
        if process.returncode == 0:
            result["docker"] = "available"
            status = subprocess.run(
                (*DOCKER, "inspect", "--format", "{{.State.Status}}", CONTAINER),
                capture_output=True,
                timeout=5,
            )
            result["fixture"] = (
                status.stdout.decode().strip() if status.returncode == 0 else "unavailable"
            )
    except (OSError, subprocess.TimeoutExpired):
        pass
    if os.name == "nt":
        settings = Path(os.environ["APPDATA"]) / "Docker/settings-store.json"
        if settings.exists():
            values = json.loads(settings.read_text(encoding="utf-8-sig"))
            result["docker_auto_start"] = values.get("AutoStart", "unknown")
        folder = Path(os.environ["LOCALAPPDATA"]) / "Docker/log/host"
        logs = sorted(
            folder.glob("com.docker.backend.exe.log*"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:2]
        patterns = {
            "shutdown_mentions": r"shutdown|shutting down",
            "termination_mentions": r"exit code|exiting|terminated|killed",
            "wsl_error_mentions": r"wsl.{0,80}(?:error|fail)",
            "idle_mentions": r"resource saver|idle|auto.pause",
        }
        result["log_event_counts"] = {name: 0 for name in patterns}
        for path in logs:
            # Last 512 KiB only; report finite event counts, never the raw lines.
            with path.open("rb") as file:
                file.seek(max(0, path.stat().st_size - 512 * 1024))
                text = file.read().decode("utf-8", errors="replace")
            for name, pattern in patterns.items():
                result["log_event_counts"][name] += len(re.findall(pattern, text, re.I))
        result["diagnostic_limit"] = (
            "Event counts do not establish why an earlier process stopped. AutoStart=false requires an owner launch after sign-in/restart. Start Docker independently of task-scoped shells for persistent availability; no settings were changed."
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
