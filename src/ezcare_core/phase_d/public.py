"""Pinned public acquisition/discovery, safe diagnostic enums and no raw provider errors."""

import asyncio
import json
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx2 as httpx

from ..discovery.adapters import UA
from ..knowledge.documents import digest
from .permit import Permit


class PublicSources:
    def __init__(self, permit: Permit, *, transport=None):
        self.authorization, self.transport = permit, transport
        self.lock = asyncio.Lock()

    def execution_permitted(self, query):
        try:
            self.authorization.check()
            bound = next(
                r["scope"]
                for r in self.authorization.policy["public_network"]["requests"]
                if "scope" in r
            )
            return (query.latitude, query.longitude, query.radius_km, tuple(query.kinds)) == (
                bound["latitude"],
                bound["longitude"],
                bound["radius_km"],
                tuple(bound["kinds"]),
            )
        except PermissionError:
            return False

    @property
    def diagnostics(self):
        return tuple(
            {k: r[k] for k in ("url", "status", "http_status", "latency_ms", "bytes") if k in r}
            for r in self.authorization.read()["public_requests"]
            if "rxnav" not in r["url"]
        )

    async def fetch(self, url, query=None, *, form=None, limit=1024**2, accept=None):
        async with self.lock:
            policy = self.authorization.policy["public_network"]
            row = next((r for r in policy["requests"] if r["url"] == url), None)
            if row is None or row["method"] != ("POST" if form is not None else "GET"):
                raise ValueError("Endpoint/method outside approved scope")
            if row.get("only_if_robots_permits"):
                robots = next(
                    (
                        r
                        for r in self.authorization.read()["public_requests"]
                        if r["url"].endswith("/robots.txt")
                        and urlsplit(r["url"]).hostname == urlsplit(url).hostname
                    ),
                    {},
                )
                if robots.get("status") not in {"robots_allowed", "robots_not_found"}:
                    raise PermissionError("Official source requires successful robots permission.")
            if "scope" in row and (
                query is None
                or any(
                    getattr(query, k) != tuple(v) if isinstance(v, list) else getattr(query, k) != v
                    for k, v in row["scope"].items()
                )
            ):
                raise ValueError("Public location scope changed")
            self.authorization.consume("public", url)
            started, size = time.monotonic(), 0
            status = "unknown"
            http_status = None
            try:
                async with (
                    asyncio.timeout(policy.get("timeout_seconds", 15)),
                    httpx.AsyncClient(
                        transport=self.transport,
                        follow_redirects=False,
                        trust_env=False,
                        timeout=httpx.Timeout(15, connect=5),
                        headers={
                            "User-Agent": UA,
                            "Accept": accept or "application/json,application/pdf,text/plain",
                            "Accept-Encoding": "identity",
                        },
                    ) as client,
                ):
                    async with client.stream(row["method"], url, data=form) as response:
                        http_status = response.status_code
                        if response.status_code == 404 and url.endswith("robots.txt"):
                            status = "robots_not_found"
                            return b""
                        if response.status_code != 200:
                            status = (
                                "rate_limited"
                                if response.status_code == 429
                                else "redirect_blocked"
                                if 300 <= response.status_code < 400
                                else "http_error"
                            )
                            raise ValueError("Public provider returned " + status)
                        if response.headers.get("content-encoding", "identity").lower() not in {
                            "identity",
                            "",
                        }:
                            status = "encoded_response_held"
                            raise ValueError("Unexpected encoded public response")
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            size += len(chunk)
                            self.authorization.charge(len(chunk))
                            if size > limit:
                                status = "size_bound"
                                raise ValueError("Public source size bound")
                            body.extend(chunk)
                        status = "downloaded"
                        if url.endswith("/robots.txt"):
                            if body and not any(
                                line.lower().lstrip().startswith((b"user-agent:", b"sitemap:"))
                                for line in body.splitlines()
                            ):
                                status = "robots_unrecognized"
                                raise ValueError("Unrecognized robots content")
                            robots = RobotFileParser(url)
                            robots.parse(bytes(body).decode("utf-8").splitlines())
                            targets = [
                                r["url"]
                                for r in policy["requests"]
                                if urlsplit(r["url"]).hostname == urlsplit(url).hostname
                                and (
                                    r.get("only_if_robots_permits")
                                    or r.get("require_current_robots")
                                    or r.get("require_current_robots_and_rights")
                                )
                            ]
                            if body and any(not robots.can_fetch(UA, target) for target in targets):
                                status = "robots_denied"
                                raise ValueError("Robots disallows official document")
                            status = "robots_allowed"
                        return bytes(body)
            except (httpx.TimeoutException, TimeoutError):
                status = "timeout"
                raise ValueError("Public provider timeout") from None
            except httpx.HTTPError as error:
                # A finite class only, never a URL/body/header/certificate dump.
                status = (
                    "tls_error"
                    if "ssl" in str(type(error.__cause__)).lower()
                    else "connection_error"
                )
                raise ValueError("Public provider " + status) from None
            finally:
                self.authorization.public_result(
                    url,
                    status,
                    size,
                    http_status=http_status,
                    latency_ms=round((time.monotonic() - started) * 1000, 2),
                )

    def retain(self, name, raw, *, url):
        folder = self.authorization.home / "public"
        folder.mkdir(exist_ok=True)
        if not name.replace("-", "").replace(".", "").isalnum():
            raise ValueError("Unsupported retained name")
        existing = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
        if (
            existing + len(raw) + 1024
            > self.authorization.policy["public_network"]["storage_bytes"]
        ):
            raise ValueError("Public storage budget exhausted")
        path = folder / name
        if path.exists():
            raise ValueError("Public source receipt already exists; no overwrite")
        path.write_bytes(raw)
        metadata = dict(url=url, sha256=digest(raw), retrieved_at=int(time.time()), bytes=len(raw))
        path.with_suffix(path.suffix + ".metadata.json").write_text(
            json.dumps(metadata, indent=2), encoding="utf-8"
        )
        self.authorization.public_result(
            url, "retained", len(raw), sha256=metadata["sha256"], file=name
        )
        return metadata
