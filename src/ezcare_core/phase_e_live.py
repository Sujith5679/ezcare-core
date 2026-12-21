"""New Phase E scope; reuse the existing bounded runtime, never an earlier lease."""

import json
import time

from ezcare_gateway import ErrorCode, ProviderFailure
from filelock import FileLock

from .knowledge.documents import canonical, digest
from .knowledge.registry import PROJECT_ROOT
from .phase_c.runtime import LiveRuntime

PIN = "5a53184571c88d6b6c2314fbd39f2d591beb2908477b4f9fa384b77a0cb849d8"


def manifest():
    value = json.loads((PROJECT_ROOT / "docs/phase-e-live-001.json").read_text(encoding="utf-8"))
    if digest(canonical(value)) != PIN:
        raise ValueError("Changed Phase E scope requires separate owner authorization.")
    return value


class PhaseERuntime(LiveRuntime):
    pin = PIN
    load_policy = staticmethod(manifest)
    default_home = PROJECT_ROOT / "local-data/phase-e-live-001"

    def check(self):
        value = super().check()
        if value.get("execution_closed"):
            raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
        return value

    @classmethod
    def close_execution(cls):
        """Voluntarily end the completed batch without resetting any counter/expiry."""
        cls.load_policy()
        path = cls.default_home / "receipt.json"
        with FileLock(cls.default_home / "receipt.lock", timeout=0):
            value = json.loads(path.read_text(encoding="utf-8"))
            if value["manifest_sha256"] != cls.pin:
                raise ValueError("Unexpected execution receipt")
            value.update(execution_closed=True, closed_epoch=time.time())
            temporary = path.with_suffix(".closed.tmp")
            temporary.write_bytes(canonical(value))
            temporary.replace(path)

    async def catalog(self):
        raise ProviderFailure(ErrorCode.POLICY_BLOCKED)
