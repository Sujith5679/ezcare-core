"""One bounded publisher exchange; parent supervision also bounds DNS and cancellation."""

import http.client
import json
import os
import socket
import subprocess
import sys
import time
from urllib.parse import urlsplit

from ..registry import KnowledgeError
from .policy import validate_destination

HOSTS = {
    "www.sahealth.sa.gov.au",
    "www.healthnz.govt.nz",
    "digitalcommons.wayne.edu",
    "opentextbc.ca",
    "pressbooks.library.torontomu.ca",
    "wtcs.pressbooks.pub",
    "www.ebi.ac.uk",
    "en.wikipedia.org",
    "api.stackexchange.com",
}

API_HOSTS = {"www.ebi.ac.uk", "en.wikipedia.org", "api.stackexchange.com"}


def exchange(url, role, cap, seconds):
    from .network import PinnedHTTPS

    parts = urlsplit(url)
    if parts.hostname not in HOSTS or not 0 < cap <= 8 * 1024**2:
        raise KnowledgeError("The publisher exchange is outside its reviewed scope.")
    addresses = sorted(
        {a[4][0] for a in socket.getaddrinfo(parts.hostname, 443, type=socket.SOCK_STREAM)}
    )
    validate_destination(url, url, addresses=addresses, peer=addresses[0] if addresses else "")
    conn = PinnedHTTPS(parts.hostname, addresses[0], addresses, url, timeout=min(20, seconds))
    body, row = bytearray(), {}
    try:
        conn.request(
            "GET",
            parts.path + ("?" + parts.query if parts.query else ""),
            headers={
                "User-Agent": "EzCare-Research/0.1 (bounded patient-education acquisition)",
                "Accept": "application/xml,text/xml"
                if role == "diversification_xml"
                else "text/html,application/xhtml+xml,text/plain,application/pdf",
                "Accept-Encoding": "identity",
            },
        )
        response = conn.getresponse()
        row.update(
            status=response.status,
            peer=conn.verified_peer,
            content_type=response.getheader("Content-Type", "")[:256],
        )
        if response.status != 200:
            row.update(
                state="redirect_held" if 300 <= response.status < 400 else "publisher_access_held",
                location=(response.getheader("Location") or "")[:2048],
                retry_after=(response.getheader("Retry-After") or "")[:256],
            )
            return row, None
        expected = (
            {"application/json", "text/javascript"}
            if role == "diversification_api" and parts.hostname in API_HOSTS
            else {"application/xml", "text/xml"}
            if role == "diversification_xml" and parts.hostname == "www.ebi.ac.uk"
            else {"application/xhtml+xml", "text/html", "text/xml", "application/xml"}
            if role == "diversification_export" and parts.hostname == "wtcs.pressbooks.pub"
            else {"application/xhtml+xml", "text/html", "text/xml", "application/xml"}
            if role == "oer_export"
            and parts.hostname in {"opentextbc.ca", "pressbooks.library.torontomu.ca"}
            else {"application/pdf"}
            if role == "pdf"
            else {"text/plain"}
            if role == "robots"
            else {"text/html", "application/xhtml+xml"}
        )
        if row["content_type"].split(";")[0].lower() not in expected or response.getheader(
            "Content-Encoding", "identity"
        ).lower() not in (
            {"identity", "gzip"}
            if role == "diversification_api" and parts.hostname in API_HOSTS
            else {"identity"}
        ):
            raise KnowledgeError("Publisher media or compression is outside the approved scope.")
        length = response.getheader("Content-Length")
        if length and (not length.isdecimal() or int(length) > cap):
            raise KnowledgeError("The response exceeds its authorized size limit.")
        deadline = time.monotonic() + seconds
        while True:
            if time.monotonic() >= deadline:
                raise TimeoutError
            remaining = cap - len(body)
            if not remaining:
                if length and len(body) == int(length):
                    break
                raise KnowledgeError("The response reached its authorized transfer limit.")
            try:
                data = response.read(min(65536, remaining))
            except http.client.IncompleteRead as error:
                body.extend(error.partial[:remaining])
                raise
            if not data:
                if length and len(body) != int(length):
                    raise KnowledgeError("The response length was incomplete.")
                break
            body.extend(data)
        row.update(state="downloaded_untrusted", observed_bytes=len(body))
        return row, bytes(body)
    except (KnowledgeError, OSError, http.client.HTTPException) as error:
        row.update(
            state="network_or_integrity_held",
            observed_bytes=len(body),
            reason=str(error) if isinstance(error, KnowledgeError) else type(error).__name__,
        )
        return row, None
    finally:
        conn.close()


def bounded_exchange(url, role, cap, seconds, cancelled):
    """Kill the request process on cancellation/deadline, including blocked resolver calls."""
    started = time.monotonic()
    env = {
        key: os.environ[key]
        for key in ("PATH", "SystemRoot", "WINDIR", "TEMP", "TMP")
        if key in os.environ
    }
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    request = json.dumps({"url": url, "role": role, "cap": cap, "seconds": seconds}).encode()
    with subprocess.Popen(
        (sys.executable, "-m", "ezcare_core.knowledge.controlled.network_worker"),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    ) as child:
        sent = False
        try:
            while True:
                if cancelled():
                    raise InterruptedError
                remaining = seconds - (time.monotonic() - started)
                if remaining <= 0:
                    raise TimeoutError
                try:
                    output, _ = child.communicate(
                        None if sent else request, timeout=min(0.1, remaining)
                    )
                    break
                except subprocess.TimeoutExpired:
                    sent = True
        finally:
            if child.poll() is None:
                child.kill()
                child.communicate(timeout=0.75)
        if child.returncode or len(output) > cap + 32768:
            raise KnowledgeError("The publisher worker returned an invalid bounded receipt.")
    try:
        header, body = output.split(b"\n", 1)
        row = json.loads(header)
        return row, body if row.get("state") == "downloaded_untrusted" else None
    except (ValueError, TypeError):
        raise KnowledgeError("The publisher worker receipt was invalid.") from None


def main():
    try:
        request = json.loads(sys.stdin.buffer.read(16384))
        row, body = exchange(**request)
    except (KnowledgeError, OSError, ValueError, KeyError, TypeError):
        row, body = (
            {"state": "network_or_integrity_held", "reason": "publisher_exchange_failed"},
            None,
        )
    sys.stdout.buffer.write(json.dumps(row, separators=(",", ":")).encode() + b"\n" + (body or b""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
