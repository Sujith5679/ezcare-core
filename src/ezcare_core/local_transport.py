"""Bounded HTTP over Docker exec to fixed services on the internal-only network.

No network policy change, database listener, shell interpolation or credentials
in command arguments. Request bytes travel on stdin and are never logged.
"""

import asyncio
import http.client
import io
import json
import subprocess
import threading
import time
from pathlib import Path

import httpx2

from .local_environment import environment

HOSTS = {
    55325: ("ezcare-e-auth", 9999),
    55326: ("ezcare-e-rest", 3000),
    55324: ("ezcare-e-mail", 8025),
}
DOCKER = ("docker", "--context", "desktop-linux")


class _Socket:
    def __init__(self, data):
        self.data = data

    def makefile(self, *_args):
        return io.BytesIO(self.data) if isinstance(self.data, bytes) else _Reader(self.data)


class _Reader:
    def __init__(self, stream):
        self.stream = stream

    def read(self, count=-1):
        return self.stream.read(count)

    def readline(self, count=-1):
        return self.stream.readline(count)

    def close(self):
        pass

    def flush(self):
        # HTTPResponse owns this read-only facade, not the persistent pipe.
        pass


class DockerLocalTransport(httpx2.AsyncBaseTransport):
    def __init__(self):
        self.environment = environment()
        self.hosts = {
            port: (self.environment.service(host.removeprefix("ezcare-e-")), target)
            for port, (host, target) in HOSTS.items()
        }
        self.slots = asyncio.Semaphore(4)
        self.verified = False
        self.verify_lock = threading.Lock()
        self.connections = {}
        self.connection_locks = {port: threading.Lock() for port in HOSTS}
        self.image = json.loads(
            (Path(__file__).resolve().parents[2] / "supabase/images.lock.json").read_text()
        )["auth"]

    async def handle_async_request(self, request):
        if (
            request.url.host != "127.0.0.1"
            or request.url.scheme != "http"
            or request.url.port not in HOSTS
            or request.method not in {"GET", "POST", "PUT", "DELETE"}
        ):
            raise httpx2.ConnectError("Local service denied", request=request)
        data = await request.aread()
        if len(data) > 65536:
            raise httpx2.RequestError("Local request too large", request=request)
        host, port = self.hosts[request.url.port]
        auth = self.environment.service("auth")
        network_name = self.environment.service("local")
        path = request.url.raw_path.decode("ascii")
        headers = {
            k: v
            for k, v in request.headers.items()
            if k.lower()
            in {
                "authorization",
                "apikey",
                "content-profile",
                "accept-profile",
                "content-type",
                "accept",
            }
        }
        headers.update(
            {
                "Host": host,
                "Content-Length": str(len(data)),
                "Connection": "keep-alive",
                "Accept-Encoding": "identity",
            }
        )
        wire = (
            request.method
            + " "
            + path
            + " HTTP/1.1\r\n"
            + "".join(k + ": " + v + "\r\n" for k, v in headers.items())
            + "\r\n"
        ).encode() + data

        def exchange(deadline):
            # Same trusted-host boundary as the existing socket-only stores.
            # Verify the pinned container and internal network for this client.
            with self.verify_lock:
                if not self.verified:
                    check = subprocess.run(
                        (*DOCKER, "inspect", "--type", "container", auth),
                        capture_output=True,
                        timeout=8,
                        check=True,
                    )
                    item = json.loads(check.stdout)[0]
                    network = subprocess.run(
                        (*DOCKER, "network", "inspect", network_name),
                        capture_output=True,
                        timeout=8,
                        check=True,
                    )
                    if (
                        item["Config"]["Labels"].get("org.ezcare.phase")
                        != self.environment.prefix.removeprefix("ezcare-")
                        or item["Config"]["Image"] != self.image
                        or item["HostConfig"]["NetworkMode"] != network_name
                        or not json.loads(network.stdout)[0]["Internal"]
                    ):
                        raise ValueError()
                    self.verified = True
            key = request.url.port
            process, last = self.connections.get(key, (None, 0))
            if process is not None and (process.poll() is not None or time.monotonic() - last > 5):
                self.drop(key)
                process = None
            if process is None:
                process = subprocess.Popen(
                    (*DOCKER, "exec", "-i", auth, "nc", "-w", "60", host, str(port)),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            timer = threading.Timer(max(0.01, deadline - time.monotonic()), process.kill)
            timer.daemon = True
            timer.start()
            try:
                # Keep stdin open until a complete HTTP response is read. Closing
                # it with communicate(input=...) prematurely half-closes netcat
                # and cancels GoTrue's request-scoped database transaction.
                process.stdin.write(wire)
                process.stdin.flush()
                response = http.client.HTTPResponse(_Socket(process.stdout))
                response.begin()
                if (
                    response.length is None
                    and not response.chunked
                    and response.status not in {204, 304}
                ):
                    raise ValueError()
                if response.length is not None and response.length > 4 * 1024 * 1024:
                    raise ValueError()
                body = response.read(4 * 1024 * 1024 + 1)
                if len(body) > 4 * 1024 * 1024:
                    raise ValueError()
                result = httpx2.Response(
                    response.status,
                    headers=[
                        (k, v)
                        for k, v in response.getheaders()
                        if k.lower() not in {"transfer-encoding", "connection", "content-length"}
                    ],
                    content=body,
                )
                self.connections[key] = process, time.monotonic()
                if response.will_close:
                    self.drop(key)
                return result
            except BaseException:
                self.connections[key] = process, 0
                self.drop(key)
                raise
            finally:
                timer.cancel()

        async with self.slots:

            def serial_exchange():
                with self.connection_locks[request.url.port]:
                    deadline = time.monotonic() + 12
                    try:
                        return exchange(deadline)
                    except (BrokenPipeError, ConnectionResetError, http.client.RemoteDisconnected):
                        # A local read can safely reconnect once after an empty
                        # connection failure. Never replay POST/PUT/DELETE or a
                        # malformed response; retain one shared wire deadline.
                        if request.method != "GET" or time.monotonic() >= deadline:
                            raise
                        return exchange(deadline)

            task = asyncio.create_task(asyncio.to_thread(serial_exchange))
            try:
                return await asyncio.shield(task)
            except asyncio.CancelledError:
                await asyncio.gather(task, return_exceptions=True)
                raise
            except (OSError, ValueError, http.client.HTTPException, subprocess.SubprocessError):
                raise httpx2.ConnectError("Local service unavailable", request=request) from None

    def drop(self, key):
        item = self.connections.pop(key, None)
        if item is None:
            return
        process = item[0]
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
        for stream in (process.stdout, process.stderr):
            if stream and not stream.closed:
                stream.close()

    async def aclose(self):
        for key in tuple(self.connections):
            await asyncio.to_thread(self.drop, key)
