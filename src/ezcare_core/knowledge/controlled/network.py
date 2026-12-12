"""Exact-destination HTTPS transport for the owner-approved E1 batch."""

import http.client
import json
import socket
import ssl
import time
from urllib.parse import urlsplit

from filelock import FileLock

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import KnowledgeError, safe_path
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
    def __init__(self, root, manifest, *, cancelled=lambda: False, allow_network=False):
        self.root, self.manifest, self.cancelled = root, manifest, cancelled
        self.allow_network = allow_network
        self.home = safe_path(
            root, "corpus", manifest.get("receipt_directory", "e1-government-batch")
        )
        self.home.mkdir(parents=True, exist_ok=True)
        self.path = safe_path(self.home, "network.json")
        self.receipt = (
            json.loads(self.path.read_text())
            if self.path.exists()
            else {
                "batch": manifest["id"],
                "requests": 0,
                "transferred": 0,
                "pages": [],
            }
        )
        if self.receipt["batch"] != manifest["id"]:
            raise KnowledgeError("The acquisition receipt belongs to a different batch.")
        self.allowed = {row["url"] for row in manifest["pages"]}
        self.limits = manifest["limits"]
        self.lock = FileLock(safe_path(self.home, "network.lock"), timeout=0)
        self.last_request = 0.0

    def get(self, url):
        if url not in self.allowed:
            raise KnowledgeError(
                "The exact destination is absent from the approved batch manifest."
            )
        with self.lock:
            if self.path.exists():
                self.receipt = json.loads(self.path.read_text())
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
            if self.receipt["requests"] >= self.limits["requests"] or (
                self.receipt["transferred"] >= self.limits["transfer_bytes"]
            ):
                raise KnowledgeError("The authorized request or transfer budget is exhausted.")
            self.receipt["requests"] += 1
            row = {
                "url": url,
                "state": "request_started",
                "manifest_sha256": digest(canonical(self.manifest)),
                "started_epoch": time.time(),
            }
            self.receipt["pages"].append(row)
            _write(self.path, canonical(self.receipt))
            body, conn = bytearray(), None
            try:
                previous = max(
                    (r.get("started_epoch", 0) for r in self.receipt["pages"][:-1]), default=0
                )
                delay = max(
                    0,
                    previous + self.limits["interval_seconds"] - time.time(),
                    self.last_request + self.limits["interval_seconds"] - time.monotonic(),
                )
                until = time.monotonic() + delay
                while delay > 0:
                    if self.cancelled():
                        raise InterruptedError
                    time.sleep(min(delay, 0.1))
                    delay = max(0, until - time.monotonic())
                self.last_request = time.monotonic()
                host = urlsplit(url).hostname
                addresses = sorted(
                    {
                        answer[4][0]
                        for answer in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                    }
                )
                if not addresses:
                    raise KnowledgeError("The publisher hostname did not resolve.")
                validate_destination(url, url, addresses=addresses, peer=addresses[0])
                conn = PinnedHTTPS(host, addresses[0], addresses, url, timeout=20)
                parts = urlsplit(url)
                conn.request(
                    "GET",
                    parts.path + ("?" + parts.query if parts.query else ""),
                    headers={
                        "User-Agent": "EzCare-Research/0.1 (bounded patient-education acquisition)",
                        "Accept": "text/html,application/xhtml+xml,text/plain,application/pdf",
                        "Accept-Encoding": "identity",
                    },
                )
                response = conn.getresponse()
                row.update(
                    status=response.status,
                    peer=conn.verified_peer,
                    content_type=response.getheader("Content-Type", ""),
                )
                if response.status != 200:
                    row["state"] = (
                        "redirect_held" if 300 <= response.status < 400 else "publisher_access_held"
                    )
                    row["location"] = response.getheader("Location")
                    row["retry_after"] = response.getheader("Retry-After")
                    return row, None
                if response.getheader("Content-Encoding", "identity").lower() != "identity":
                    raise KnowledgeError("Unexpected HTTP compression is held.")
                page = next(page for page in self.manifest["pages"] if page["url"] == url)
                media = row["content_type"].split(";")[0].lower()
                expected = (
                    {"application/pdf"}
                    if page["role"] == "pdf"
                    else {"text/plain"}
                    if page["role"] == "robots"
                    else {"text/html", "application/xhtml+xml"}
                )
                if media not in expected:
                    raise KnowledgeError("Publisher response is outside the approved media scope.")
                length = response.getheader("Content-Length")
                if length and (
                    not length.isdecimal() or int(length) > self.limits["response_bytes"]
                ):
                    raise KnowledgeError("The HTML response exceeds its authorized size limit.")
                deadline = time.monotonic() + 30
                while True:
                    if self.cancelled():
                        raise InterruptedError
                    if time.monotonic() >= deadline:
                        raise TimeoutError
                    remaining = min(
                        self.limits["response_bytes"] - len(body),
                        self.limits["transfer_bytes"] - self.receipt["transferred"],
                    )
                    if remaining <= 0:
                        if length and len(body) == int(length):
                            break
                        raise KnowledgeError("The response reached the authorized transfer limit.")
                    data = response.read(min(65536, remaining))
                    if not data:
                        break
                    self.receipt["transferred"] += len(data)
                    body.extend(data)
                    if len(data) > remaining:
                        raise KnowledgeError("The response reached the authorized transfer limit.")
                extension = (
                    ".pdf"
                    if media == "application/pdf"
                    else ".txt"
                    if media == "text/plain"
                    else ".html"
                )
                filename = digest(bytes(body)) + extension
                if (
                    sum(path.stat().st_size for path in self.home.iterdir() if path.is_file())
                    + len(body)
                    > self.limits["storage_bytes"]
                ):
                    raise KnowledgeError("The batch storage budget is exhausted.")
                _write(safe_path(self.home, filename), bytes(body))
                row.update(
                    state="downloaded_untrusted",
                    file=filename,
                    sha256=digest(bytes(body)),
                    bytes=len(body),
                )
                return row, bytes(body)
            except (KnowledgeError, OSError, http.client.HTTPException) as error:
                row.update(
                    state="network_or_integrity_held",
                    reason=str(error)
                    if isinstance(error, KnowledgeError)
                    else type(error).__name__,
                )
                return row, None
            finally:
                row["observed_bytes"] = len(body)
                if conn:
                    conn.close()
                _write(self.path, canonical(self.receipt))

    def bind_canonical(self, url, path):
        """Retain a single medical raw object after canonical journal acceptance."""
        with self.lock:
            self.receipt = json.loads(self.path.read_text())
            row = next(row for row in self.receipt["pages"] if row["url"] == url)
            target = safe_path(self.root, *path.split("/"))
            if digest(target.read_bytes()) != row["sha256"]:
                raise KnowledgeError("Canonical publisher bytes differ from the download receipt.")
            staged = safe_path(self.home, row["file"])
            row["canonical_path"] = path
            _write(self.path, canonical(self.receipt))
            if staged.exists():
                staged.unlink()
