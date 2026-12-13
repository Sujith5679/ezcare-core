"""Exact-destination HTTPS transport for the owner-approved E1 batch."""

import http.client
import json
import socket
import ssl
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from filelock import FileLock

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import KnowledgeError, safe_path
from .network_worker import bounded_exchange
from .policy import validate_destination


class PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, address, addresses, url, *, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.address, self.addresses, self.url = address, addresses, url

    def connect(self):
        connection = socket.create_connection((self.address, 443), self.timeout)
        try:
            validate_destination(
                self.url, self.url, addresses=self.addresses, peer=connection.getpeername()[0]
            )
            self.sock = self._context.wrap_socket(connection, server_hostname=self.host)
            self.verified_peer = self.sock.getpeername()[0]
            validate_destination(
                self.url, self.url, addresses=self.addresses, peer=self.sock.getpeername()[0]
            )
        except BaseException:
            if self.sock:
                self.sock.close()
            connection.close()
            raise


class BatchFetch:
    """One immutable authorization, cumulative transfer ledger and aggregate disk budget."""

    def __init__(self, root, manifest, *, cancelled=lambda: False, allow_network=False):
        self.root, self.manifest, self.cancelled = root, manifest, cancelled
        self.allow_network = allow_network
        self.home = safe_path(
            root, "corpus", manifest.get("receipt_directory", "e1-government-batch")
        )
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = safe_path(self.home, "network.json")
        self.lock = FileLock(safe_path(self.home, "network.lock"), timeout=0)
        self.allowed = {row["url"] for row in manifest["pages"]}
        for url in self.allowed:
            parts = urlsplit(url)
            if (
                parts.scheme != "https"
                or not parts.hostname
                or parts.netloc != parts.hostname
                or parts.username
                or parts.password
                or parts.fragment
                or "\\" in url
                or any(ch.isspace() or ord(ch) < 32 for ch in url)
            ):
                raise KnowledgeError("The batch contains an unsafe exact destination.")
        self.limits = dict(manifest["limits"])
        self.manifest_hash = digest(canonical(manifest))
        self.receipt = (
            json.loads(self.path.read_text())
            if self.path.exists()
            else {
                "batch": manifest["id"],
                "authorization_manifest_sha256": self.manifest_hash,
                "accounting_version": 2,
                "requests": 0,
                "transferred": 0,
                "pages": [],
                "storage": {
                    "canonical_paths": {},
                    "shared_baselines": {
                        relative: safe_path(root, *relative.split("/")).stat().st_size
                        if safe_path(root, *relative.split("/")).exists()
                        else 0
                        for relative in (
                            "registry/corpus.sqlite3",
                            "corpus/acquisition-e/review.sqlite3",
                        )
                    },
                },
            }
        )
        self._authorization()

    def _authorization(self):
        if digest(canonical(self.manifest)) != self.manifest_hash:
            raise KnowledgeError("The in-memory batch manifest changed after authorization.")
        if self.receipt["batch"] != self.manifest["id"]:
            raise KnowledgeError("The acquisition receipt belongs to a different batch.")
        pin = self.receipt.get("authorization_manifest_sha256")
        if pin is not None and pin != self.manifest_hash:
            raise KnowledgeError(
                "Changed batch manifests require separate authorization and a new receipt."
            )
        if self.allow_network and pin is None:
            raise KnowledgeError(
                "Legacy acquisition receipts are offline-only; new authorization is required."
            )

    def _reload(self):
        if self.path.exists():
            self.receipt = json.loads(self.path.read_text())
        self._authorization()

    def storage_usage(self):
        files = {}
        for path in self.home.rglob("*"):
            if path.is_symlink() or path.is_junction():
                raise KnowledgeError("Redirected storage paths are forbidden.")
            if path.is_file():
                files[str(path.resolve())] = path.stat().st_size
        storage = self.receipt.get("storage", {})
        paths = dict(storage.get("canonical_paths", {}))
        for row in self.receipt["pages"]:
            if row.get("canonical_path"):
                paths.setdefault(row["canonical_path"], 0)
        for relative, reserved in paths.items():
            path = safe_path(self.root, *relative.split("/"))
            files[str(path.resolve())] = max(reserved, path.stat().st_size if path.exists() else 0)
        total = sum(files.values())
        for relative, before in storage.get("shared_baselines", {}).items():
            path = safe_path(self.root, *relative.split("/"))
            total += max(0, (path.stat().st_size if path.exists() else 0) - before)
        return total

    def _space(self, extra=0):
        # Keep ledger/control headroom and count old plus temporary replacement bytes.
        if self.storage_usage() + extra + 4096 > self.limits["storage_bytes"]:
            raise KnowledgeError("The aggregate staging and canonical storage budget is exhausted.")

    def _persist(self):
        data = canonical(self.receipt)
        self._space(len(data))
        _write(self.path, data)

    @contextmanager
    def canonical_write(self, relative, size):
        with self.lock:
            self._reload()
            storage = self.receipt.setdefault(
                "storage", {"canonical_paths": {}, "shared_baselines": {}}
            )
            paths = storage["canonical_paths"]
            previous = paths.get(relative)
            paths[relative] = max(size, previous or 0)
            try:
                self._space()
                self._persist()  # Reservation survives interruption before artifact creation.
            except BaseException:
                if previous is None:
                    paths.pop(relative, None)
                else:
                    paths[relative] = previous
                raise
            yield
            self._persist()

    def write_report(self, path, data):
        with self.lock:
            self._reload()
            if not path.resolve().is_relative_to(self.home.resolve()):
                raise KnowledgeError("A batch report must stay in its approved receipt directory.")
            self._space(len(data))
            _write(path, data)

    def get(self, url):
        if url not in self.allowed:
            raise KnowledgeError(
                "The exact destination is absent from the approved batch manifest."
            )
        with self.lock:
            self._reload()
            known = next((row for row in self.receipt["pages"] if row["url"] == url), None)
            if known:
                if known.get("sha256"):
                    path = (
                        safe_path(self.root, *known["canonical_path"].split("/"))
                        if known.get("canonical_path")
                        else safe_path(self.home, known["file"])
                    )
                    data = path.read_bytes()
                    if digest(data) != known["sha256"]:
                        raise KnowledgeError(
                            "The cached publisher object failed its exact checksum."
                        )
                    return known, data
                return known, None
            if not self.allow_network:
                raise KnowledgeError(
                    "Offline continuation cannot request uncached publisher bytes."
                )
            if any(
                r.get("status") == 429 and urlsplit(r["url"]).hostname == urlsplit(url).hostname
                for r in self.receipt["pages"]
            ):
                raise KnowledgeError("Publisher rate limiting holds this source for owner review.")
            if self.cancelled():
                raise InterruptedError
            remaining = self.limits["transfer_bytes"] - self.receipt["transferred"]
            if self.receipt["requests"] >= self.limits["requests"] or remaining <= 0:
                raise KnowledgeError("The authorized request or transfer budget is exhausted.")
            cap = min(self.limits["response_bytes"], remaining)
            previous = max((r.get("started_epoch", 0) for r in self.receipt["pages"]), default=0)
            until = time.monotonic() + max(
                0, previous + self.limits["interval_seconds"] - time.time()
            )
            while time.monotonic() < until:
                if self.cancelled():
                    raise InterruptedError
                time.sleep(max(0, min(0.1, until - time.monotonic())))
            row = {
                "url": url,
                "state": "request_started",
                "manifest_sha256": self.manifest_hash,
                "started_epoch": time.time(),
                "transfer_reservation": cap,
                "transfer_charged": cap,
                "observed_bytes": 0,
                "observed_bytes_is_lower_bound": True,
            }
            self.receipt["requests"] += 1
            self.receipt["transferred"] += cap  # Persist before DNS, headers or any body read.
            self.receipt["pages"].append(row)
            self._persist()
            try:
                page = next(p for p in self.manifest["pages"] if p["url"] == url)
                result, body = bounded_exchange(url, page["role"], cap, 30.0, self.cancelled)
                row.update(result)
                if body is None:
                    return row, None  # Unknown/unread/partial bytes keep the full charge.
                if len(body) > cap or row.get("state") != "downloaded_untrusted":
                    raise KnowledgeError("The publisher response exceeded its reserved envelope.")
                extension = (
                    ".pdf"
                    if page["role"] == "pdf"
                    else ".txt"
                    if page["role"] == "robots"
                    else ".html"
                )
                filename = digest(body) + extension
                self._space(len(body))
                _write(safe_path(self.home, filename), body)
                row.update(
                    file=filename, sha256=digest(body), bytes=len(body), observed_bytes=len(body)
                )
                row["observed_bytes_is_lower_bound"] = False
                self.receipt["transferred"] -= cap - len(body)
                row["transfer_charged"] = len(body)
                return row, body
            except (KnowledgeError, OSError, http.client.HTTPException) as error:
                row.update(
                    state="network_or_integrity_held",
                    reason=str(error)
                    if isinstance(error, KnowledgeError)
                    else type(error).__name__,
                )
                return row, None
            except BaseException:
                row.update(state="interrupted_conservative_charge_retained")
                raise
            finally:
                self._persist()

    def bind_canonical(self, url, path):
        """Retain one medical raw object after aggregate-budgeted canonical acceptance."""
        with self.lock:
            self._reload()
            row = next(row for row in self.receipt["pages"] if row["url"] == url)
            target = safe_path(self.root, *path.split("/"))
            if digest(target.read_bytes()) != row["sha256"]:
                raise KnowledgeError("Canonical publisher bytes differ from the download receipt.")
            paths = self.receipt.setdefault(
                "storage", {"canonical_paths": {}, "shared_baselines": {}}
            )["canonical_paths"]
            paths[path] = target.stat().st_size
            self._space()
            row["canonical_path"] = path
            self._persist()
            staged = safe_path(self.home, row["file"])
            if staged.exists():
                staged.unlink()
