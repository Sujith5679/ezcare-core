"""Socket-only development transport reusing the existing pinned Supabase image.

This trusted-host adapter has no network listener or request-role database login.
Only verified Core identity enters the restricted RLS role. Not a production adapter.
"""

import asyncio
import base64
import json
import subprocess
from contextlib import suppress
from pathlib import Path

from ..api.errors import Failure, ServiceError

ROOT = Path(__file__).resolve().parents[3]
CONTAINER = "ezcare-clinical-memory-v032"
DATABASE = "ezcare_clinical_synthetic"
LABEL = "clinical-memory-v032"
DOCKER = ("docker", "--context", "desktop-linux")
PSQL = (
    *DOCKER,
    "exec",
    "-i",
    "--user",
    "postgres",
    CONTAINER,
    "psql",
    "-XqwAt",
    "-v",
    "ON_ERROR_STOP=1",
    "-P",
    "pager=off",
    "-U",
    "postgres",
    "-d",
    DATABASE,
    "-f",
    "-",
)


def verify_container():
    try:
        result = subprocess.run(
            (*DOCKER, "inspect", "--type", "container", CONTAINER),
            capture_output=True,
            timeout=5,
            check=True,
        )
        item = json.loads(result.stdout)[0]
        image = json.loads((ROOT / "supabase/images.lock.json").read_text())["db"]
        if (
            item["Config"]["Image"] != image
            or item["Config"]["Labels"].get("org.ezcare.scope") != LABEL
            or item["HostConfig"]["NetworkMode"] != "none"
            or item["HostConfig"]["PortBindings"]
            or any(m["Type"] == "bind" for m in item["Mounts"])
            or [(m.get("Name"), m["Destination"]) for m in item["Mounts"] if m["Type"] == "volume"]
            != [(CONTAINER, "/var/lib/postgresql/data")]
        ):
            raise ValueError()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        raise ServiceError(Failure.UNAVAILABLE) from None


class PostgresMemoryStore:
    runtime_role = "ezcare_memory_runtime"
    context_setting = "ezcare.memory_context"
    dispatcher = "memory_private.dispatch"

    def __init__(self):
        verify_container()
        self._slots = asyncio.Semaphore(4)

    async def call(self, identity, profile, action, body=None):
        envelope = {
            "actor": identity.actor,
            "session": identity.session,
            "role": identity.role,
            "aal": identity.assurance,
            "expires": identity.expires_at,
            "profile": str(profile) if profile else None,
        }

        def encode(value):
            return base64.b64encode(json.dumps(value).encode()).decode()

        script = "\n".join(
            (
                "\\set VERBOSITY sqlstate",
                "begin;",
                f"set local role {self.runtime_role};",
                "set local statement_timeout=2000;",
                "set local lock_timeout=1000;",
                "set local idle_in_transaction_session_timeout=3000;",
                f"select set_config('{self.context_setting}',convert_from(decode($1,'base64'),'UTF8'),true) is not null",
                "\\bind " + encode(envelope),
                "\\g",
                f"select {self.dispatcher}(convert_from(decode($1,'base64'),'UTF8')::jsonb)",
                "\\bind "
                + encode({"action": action, "profile_id": envelope["profile"], "body": body or {}}),
                "\\g",
                "commit;",
                "",
            )
        )
        async with self._slots:
            # Windows Proactor pipe setup can stall before communicate's deadline.
            # Use the existing bounded synchronous transport off the event loop.
            task = asyncio.create_task(
                asyncio.to_thread(
                    subprocess.run,
                    PSQL,
                    input=script.encode(),
                    capture_output=True,
                    timeout=5,
                )
            )
            try:
                result = await asyncio.shield(task)
                output, error = result.stdout, result.stderr
                if result.returncode or len(output) > 2_000_000:
                    if b"40001" in error:
                        raise ServiceError(Failure.CONFLICT)
                    if b"42501" in error:
                        raise ServiceError(Failure.DENIED)
                    if b"23514" in error:
                        raise ServiceError(Failure.INVALID)
                    raise ServiceError(Failure.UNAVAILABLE)
                return json.loads(output.splitlines()[-1])
            except asyncio.CancelledError:
                # Retain the slot until the bounded process finishes on cancellation.
                with suppress(Exception):
                    await task
                raise
            except (subprocess.TimeoutExpired, OSError, ValueError):
                raise ServiceError(Failure.UNAVAILABLE) from None
