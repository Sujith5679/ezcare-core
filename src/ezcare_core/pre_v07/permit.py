"""Fresh grouped execution ledger; old permits are never reopened."""

import json
import time
from pathlib import Path

from filelock import FileLock

from ..knowledge.documents import canonical, digest
from ..knowledge.pipeline import _write
from ..knowledge.registry import PROJECT_ROOT

PIN = "4ab291a456672f9290d7aaaa96cfe6b8e70c7c596d6cdf804665280182917303"
HOME = PROJECT_ROOT / "local-data/pre-v07-execution-001"


def manifest():
    value = json.loads((PROJECT_ROOT / "docs/pre-v07-execution-001.json").read_bytes())
    if digest(canonical(value)) != PIN:
        raise PermissionError("Changed preparation scope requires fresh approval")
    return value


class Permit:
    pin = PIN
    load_policy = staticmethod(manifest)
    default_home = HOME

    def __init__(self, authorization, *, home=None, approve=False):
        if authorization != self.pin:
            raise PermissionError("Exact current approval required")
        self.policy = self.load_policy()
        self.home = Path(home or self.default_home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.file = self.home / "receipt.json"
        self.lock = FileLock(self.home / "receipt.lock", timeout=5)
        if approve:
            with self.lock:
                if self.file.exists():
                    raise PermissionError("Existing approval receipt cannot be replaced")
                self.save(
                    {
                        "pin": self.pin,
                        "approved": time.time(),
                        "expires": time.time() + self.policy["authorization_window_seconds"],
                        "free_only_confirmed": True,
                        "components": {},
                        "public_bytes": 0,
                        "requests": [],
                    }
                )
        self.check()

    def read(self):
        return json.loads(self.file.read_bytes())

    def save(self, value):
        # Windows can briefly deny an atomic replace while another process
        # reads the receipt. Retry that local write only, while holding the lock.
        payload = canonical(value)
        for delay in (0.05, 0.1, 0.2, 0.4, None):
            try:
                _write(self.file, payload)
                return
            except PermissionError as error:
                if delay is None or getattr(error, "winerror", None) not in {5, 32, 33}:
                    raise
                time.sleep(delay)

    def check(self, component=None):
        self.load_policy()
        value = self.read()
        if value["pin"] != self.pin or time.time() >= value["expires"]:
            raise PermissionError("Preparation approval expired")
        if component:
            part = value["components"][component]
            if part["status"] != "running" or time.time() >= part["deadline"]:
                raise PermissionError("Component is closed or expired")
        return value

    def start(self, component):
        with self.lock:
            value = self.check()
            if component in value["components"]:
                raise PermissionError("Component cannot start twice")
            value["components"][component] = {
                "started": time.time(),
                "deadline": time.time() + self.policy["components"][component]["duration_seconds"],
                "status": "running",
                "bytes": 0,
                "requests": 0,
            }
            self.save(value)

    def request(self, component, url):
        with self.lock:
            value = self.check(component)
            part = value["components"][component]
            limit = self.policy["components"][component].get(
                "requests", self.policy["components"][component].get("max_requests", 0)
            )
            if part["requests"] >= limit or any(r["url"] == url for r in value["requests"]):
                raise PermissionError("Unapproved repeat or exhausted request count")
            part["requests"] += 1
            value["requests"].append(
                {"component": component, "url": url, "started": time.time(), "status": "executing"}
            )
            self.save(value)

    def charge(self, component, size):
        with self.lock:
            value = self.check(component)
            value["public_bytes"] += size
            value["components"][component]["bytes"] += size
            self.save(value)
            if (
                value["public_bytes"] > self.policy["aggregate_public_transfer_bytes"]
                or value["components"][component]["bytes"]
                > self.policy["components"][component]["max_transfer_bytes"]
            ):
                raise PermissionError("Transfer budget exhausted")

    def outcome(self, url, status, **metadata):
        with self.lock:
            value = self.read()
            next(r for r in value["requests"] if r["url"] == url).update(status=status, **metadata)
            self.save(value)

    def close(self, component, status="closed"):
        with self.lock:
            value = self.read()
            value["components"][component].update(status=status, closed=time.time())
            self.save(value)
