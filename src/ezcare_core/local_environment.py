"""Fixed names for local stores. A startup profile cannot point at another's data."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LocalEnvironment:
    name: str
    prefix: str
    credential_directory: str
    inbox_port: int

    @property
    def home(self):
        return Path(__file__).resolve().parents[2] / "local-data" / self.credential_directory

    def service(self, suffix):
        return f"{self.prefix}-{suffix}"

    @property
    def clinical(self):
        if self.name == "development":
            return "ezcare-clinical-memory-v032"
        return self.service("clinical")


ENVIRONMENTS = {
    "development": LocalEnvironment("development", "ezcare-e", "phase-e", 55324),
    "clean": LocalEnvironment("clean", "ezcare-clean", "clean-application", 55424),
    "test": LocalEnvironment("test", "ezcare-test", "test-application", 55524),
}


def environment():
    try:
        return ENVIRONMENTS[os.getenv("EZCARE_LOCAL_ENVIRONMENT", "development")]
    except KeyError:
        raise ValueError("Unknown local environment") from None


def local_auth_method(profile):
    if profile == "development":
        return "otp"
    mode = os.getenv("EZCARE_LOCAL_AUTH_MODE", "password" if profile == "clean" else "otp")
    if mode not in {"password", "otp"}:
        raise ValueError("Unknown local authentication mode")
    return mode
