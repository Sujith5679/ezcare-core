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
from ..local_environment import environment

ROOT = Path(__file__).resolve().parents[3]
CONTAINER = environment().clinical
DATABASE = "ezcare_clinical_synthetic"
LABEL = "clinical-memory-v032" if environment().name == "development" else CONTAINER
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

    def __init__(self, *, defer_validation=False):
        self._verified = False
        self._validation = asyncio.Lock()
        if not defer_validation:
            verify_container()
            self._verified = True
        self._slots = asyncio.Semaphore(4)

    async def call(self, identity, profile, action, body=None):
        envelope = {
            "actor": identity.actor,
            "session": identity.session,
            "role": identity.role,
            "aal": identity.assurance,
            "expires": identity.expires_at,
            "profile": str(profile) if profile else None,
            "scope_revision": identity.consent_revision,
        }

        def encode(value):
            return base64.b64encode(json.dumps(value).encode()).decode()

        family_setup = []
        family_profile = getattr(identity, "family_profile", None)
        if family_profile is not None:
            envelope.update(
                family_profile=str(family_profile), family_revision=identity.family_revision
            )
            family = envelope | {"profile": str(family_profile)}
            family_setup = [
                "select set_config('ezcare.family_context',convert_from(decode($1,'base64'),'UTF8'),true) is not null",
                "\\bind " + encode(family),
                "\\g",
                "select family_private.lock_memory_scope();",
            ]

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
                *family_setup,
                f"select {self.dispatcher}(convert_from(decode($1,'base64'),'UTF8')::jsonb)",
                "\\bind "
                + encode({"action": action, "profile_id": envelope["profile"], "body": body or {}}),
                "\\g",
                "commit;",
                "",
            )
        )
        async with self._slots:
            if not self._verified:
                async with self._validation:
                    if not self._verified:
                        await asyncio.to_thread(verify_container)
                        self._verified = True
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
                value = json.loads(output.splitlines()[-1])
                if self.runtime_role == "ezcare_memory_runtime" and isinstance(value, dict):
                    # Keep the original profile/source wire shape. The parent
                    # association is a private authorization constraint.
                    value.pop("family_profile", None)
                    for profile in value.get("profiles", []):
                        profile.pop("family_profile", None)
                return value
            except asyncio.CancelledError:
                # Retain the slot until the bounded process finishes on cancellation.
                with suppress(Exception):
                    await task
                raise
            except (subprocess.TimeoutExpired, OSError, ValueError):
                raise ServiceError(Failure.UNAVAILABLE) from None
