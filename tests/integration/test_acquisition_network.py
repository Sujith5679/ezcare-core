"""Transport-level tests: connect to checked IPs, verify TLS and actual peers."""

from unittest.mock import Mock

import pytest

from ezcare_core.knowledge.controlled.network import BatchFetch, PinnedHTTPS
from ezcare_core.knowledge.controlled.network_worker import exchange
from ezcare_core.knowledge.registry import KnowledgeError


def test_exact_manifest_required(tmp_path):
    manifest = {"id": "test", "pages": [], "limits": {}}
    with pytest.raises(KnowledgeError):
        BatchFetch(tmp_path, manifest).get("https://unapproved.example.org/")


@pytest.mark.parametrize("peer", ["127.0.0.1", "10.0.0.1", "1.1.1.1"])
def test_actual_connection_peer_rejected(monkeypatch, peer):
    connection = Mock()
    connection.getpeername.return_value = (peer, 443)
    create = Mock(return_value=connection)
    monkeypatch.setattr("socket.create_connection", create)
    conn = PinnedHTTPS(
        "www.example.org", "8.8.8.8", ["8.8.8.8"], "https://www.example.org/", timeout=2
    )
    conn._context = Mock()
    with pytest.raises(KnowledgeError):
        conn.connect()
    create.assert_called_once_with(("8.8.8.8", 443), 2)
    conn._context.wrap_socket.assert_not_called()
    connection.close.assert_called_once()


def test_tls_uses_publisher_hostname_and_checks_wrapped_peer(monkeypatch):
    connection, wrapped = Mock(), Mock()
    connection.getpeername.return_value = ("8.8.8.8", 443)
    wrapped.getpeername.return_value = ("8.8.8.8", 443)
    monkeypatch.setattr("socket.create_connection", Mock(return_value=connection))
    conn = PinnedHTTPS(
        "www.example.org", "8.8.8.8", ["8.8.8.8"], "https://www.example.org/", timeout=2
    )
    conn._context = Mock()
    conn._context.wrap_socket.return_value = wrapped
    conn.connect()
    conn._context.wrap_socket.assert_called_once_with(connection, server_hostname="www.example.org")
    assert conn.verified_peer == "8.8.8.8"


@pytest.fixture
def fetch_setup(tmp_path, monkeypatch):
    url = "https://www.sahealth.sa.gov.au/article"
    manifest = {
        "id": "fixture",
        "pages": [{"url": url, "role": "content"}],
        "limits": {
            "requests": 2,
            "transfer_bytes": 1024,
            "response_bytes": 512,
            "storage_bytes": 16384,
            "interval_seconds": 0,
        },
    }
    response = Mock(status=200)
    response.getheader.side_effect = lambda key, default=None: {
        "Content-Type": "text/html",
        "Content-Length": "4",
    }.get(key, default)
    response.read.side_effect = [b"test", b""]
    conn = Mock(verified_peer="8.8.8.8")
    conn.getresponse.return_value = response
    factory = Mock(return_value=conn)
    monkeypatch.setattr("ezcare_core.knowledge.controlled.network.PinnedHTTPS", factory)
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.bounded_exchange",
        lambda url, role, cap, seconds, cancelled: exchange(url, role, cap, seconds),
    )
    monkeypatch.setattr(
        "socket.getaddrinfo", Mock(return_value=[(None, None, None, None, ("8.8.8.8", 443))])
    )
    return BatchFetch(tmp_path, manifest, allow_network=True), response, factory


def test_resume_reuses_checked_artifact_without_a_second_request(fetch_setup):
    fetch, _, factory = fetch_setup
    row, body = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert body == b"test" and row["sha256"]
    assert fetch.get(row["url"])[1] == body
    assert factory.call_count == 1 and fetch.receipt["requests"] == 1


def test_cached_artifact_corruption_fails_closed(fetch_setup):
    fetch, _, _ = fetch_setup
    row, _ = fetch.get("https://www.sahealth.sa.gov.au/article")
    (fetch.home / row["file"]).write_bytes(b"changed")
    with pytest.raises(KnowledgeError):
        fetch.get(row["url"])


def test_redirect_is_held_without_requesting_location(fetch_setup):
    fetch, response, factory = fetch_setup
    response.status = 302
    response.getheader.side_effect = lambda key, default=None: {
        "Location": "https://evil.example/"
    }.get(key, default)
    row, body = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert row["state"] == "redirect_held" and body is None
    response.read.assert_not_called()
    assert factory.call_count == 1


def test_dns_private_address_rejected_before_connection(fetch_setup, monkeypatch):
    fetch, _, factory = fetch_setup
    monkeypatch.setattr(
        "socket.getaddrinfo", Mock(return_value=[(None, None, None, None, ("127.0.0.1", 443))])
    )
    row, body = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert row["state"] == "network_or_integrity_held" and body is None
    factory.assert_not_called()


def test_oversized_response_rejected_before_body_read(fetch_setup):
    fetch, response, _ = fetch_setup
    fetch.limits["response_bytes"] = 3
    row, body = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert body is None and row["state"] == "network_or_integrity_held"
    response.read.assert_not_called()
    assert fetch.receipt["transferred"] == 3  # Header/unknown body keeps its reserved cap.


def test_request_budget_is_cumulative_and_cannot_reset(fetch_setup):
    fetch, _, factory = fetch_setup
    fetch.receipt["requests"] = 2
    with pytest.raises(KnowledgeError):
        fetch.get("https://www.sahealth.sa.gov.au/article")
    factory.assert_not_called()


def test_cancelled_before_dns_has_zero_attempts(fetch_setup):
    fetch, _, factory = fetch_setup
    fetch.cancelled = lambda: True
    with pytest.raises(InterruptedError):
        fetch.get("https://www.sahealth.sa.gov.au/article")
    assert fetch.receipt["requests"] == 0
    factory.assert_not_called()


def test_timeout_sanitized_and_not_automatically_retried(fetch_setup):
    fetch, _, factory = fetch_setup
    factory.side_effect = TimeoutError("sensitive transport implementation text")
    row, body = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert row["reason"] == "TimeoutError" and body is None
    assert fetch.get(row["url"])[1] is None and factory.call_count == 1


def test_rate_limiting_stops_source_without_retry(fetch_setup):
    fetch, response, factory = fetch_setup
    response.status = 429
    response.getheader.side_effect = lambda key, default=None: {"Retry-After": "120"}.get(
        key, default
    )
    row, _ = fetch.get("https://www.sahealth.sa.gov.au/article")
    assert row["retry_after"] == "120"
    fetch.allowed.add("https://www.sahealth.sa.gov.au/other")
    with pytest.raises(KnowledgeError):
        fetch.get("https://www.sahealth.sa.gov.au/other")
    assert factory.call_count == 1


def test_offline_mode_never_resolves_an_uncached_url(fetch_setup):
    fetch, _, factory = fetch_setup
    fetch.allow_network = False
    with pytest.raises(KnowledgeError):
        fetch.get("https://www.sahealth.sa.gov.au/article")
    factory.assert_not_called()
