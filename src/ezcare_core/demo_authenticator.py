"""Opt-in authenticator assistance for the pre-provisioned local demo doctor."""

import base64
import hmac
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID

EMAIL = "doctor@ezcare.test"


def totp(secret: str) -> str:
    key = base64.b32decode(secret + "=" * (-len(secret) % 8), casefold=True)
    value = hmac.digest(key, (int(time.time()) // 30).to_bytes(8, "big"), "sha1")
    offset = value[-1] & 15
    return str((int.from_bytes(value[offset : offset + 4], "big") & 0x7FFFFFFF) % 1000000).zfill(6)


@dataclass(frozen=True)
class DemoAuthenticator:
    account: str
    factor: str
    secret: str = field(repr=False)

    @classmethod
    def from_environment(cls, profile: str, method: str, directory: Path):
        if profile != "test" or method != "password":
            return None
        if os.getenv("EZCARE_TEST_DOCTOR_SKIP_CODE") != "1":
            return None
        try:
            doctor = json.loads((directory / "demo-accounts.json").read_text(encoding="utf-8"))[
                "doctor"
            ]
            secret = doctor["totp_secret"]
            if not isinstance(secret, str) or not secret:
                raise ValueError
            totp(secret)
            return cls(str(UUID(doctor["account"])), str(UUID(doctor["factor_id"])), secret)
        except (OSError, ValueError, TypeError, KeyError):
            raise RuntimeError(
                "Set up the isolated demo doctor before enabling code assistance."
            ) from None
