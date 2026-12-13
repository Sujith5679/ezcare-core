"""E1.2 acquisition review regressions. Network execution is synthetic only."""

import http.client
import subprocess
import sys
import time
from copy import deepcopy
from unittest.mock import Mock

import pytest

from ezcare_core.knowledge.controlled.government import describe
from ezcare_core.knowledge.controlled.licenses import identify
from ezcare_core.knowledge.controlled.network import BatchFetch
from ezcare_core.knowledge.controlled.network_worker import bounded_exchange, exchange
from ezcare_core.knowledge.corpus import Corpus
from ezcare_core.knowledge.documents import canonical
from ezcare_core.knowledge.registry import KnowledgeError

URL = "https://www.sahealth.sa.gov.au/synthetic"


def manifest():
    return {
        "id": "synthetic-review",
        "pages": [{"url": URL, "role": "content"}],
        "limits": {
            "requests": 2,
            "response_bytes": 512,
            "transfer_bytes": 1024,
            "storage_bytes": 1024**2,
            "interval_seconds": 0,
        },
    }


@pytest.mark.parametrize(
    "declaration",
    [
        "CC BY 4.0",
        "Creative Commons Attribution 4.0 International",
        "https://creativecommons.org/licenses/by/4.0/",
    ],
)
def test_only_exact_known_open_license_aliases(declaration):
    assert identify([declaration]) == ("cc_by_4_0", "exact_item_declaration")


@pytest.mark.parametrize(
    "declaration",
    [
        "CC BY 4.0 is not granted",
        "Not CC BY 4.0",
        "CC BY 4.0-NC",
        "CC BY 4.0 / all rights reserved",
        "Attribution 4.0; contact us for permission",
        "https://creativecommons.org/licenses/by/4.0/evil",
        "custom prefix CC BY 4.0",
        "CC BY 4.0 (research use only)",
    ],
)
def test_embedded_permissive_substrings_do_not_grant_permissions(declaration):
    assert identify([declaration])[0] is None


def test_conflicting_repeated_meta_declarations_cannot_be_overwritten():
    raw = b'<meta name="dcterms.rights" content="CC BY-NC 4.0"><meta name="dcterms.rights" content="CC BY 4.0">'
    _, result = describe(
        raw,
        "sa_health",
        URL,
        {"verified_first_party_cc_by_4_0": True, "sha256": "fixture", "url": URL},
    )
    assert result["rights"] == "item_license_conflict"
    assert result["item_license_identity_state"] == "conflicting_item_declarations"


@pytest.mark.parametrize("change", ["url", "limits", "approval"])
def test_manifest_changes_cannot_inherit_a_receipt(tmp_path, monkeypatch, change):
    first = manifest()
    fetch = BatchFetch(tmp_path, first, allow_network=True)
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.bounded_exchange",
        lambda *args: ({"state": "downloaded_untrusted"}, b"fixture"),
    )
    fetch.get(URL)
    changed = deepcopy(first)
    if change == "url":
        changed["pages"].append({"url": URL + "-other", "role": "content"})
    elif change == "limits":
        changed["limits"]["requests"] += 1
    else:
        changed["approval"] = "a different decision"
    with pytest.raises(KnowledgeError, match="Changed batch"):
        BatchFetch(tmp_path, changed, allow_network=True)


def test_legacy_receipt_is_offline_only(tmp_path):
    fetch = BatchFetch(tmp_path, manifest())
    fetch.path.write_bytes(
        canonical({"batch": "synthetic-review", "requests": 1, "transferred": 0, "pages": []})
    )
    assert BatchFetch(tmp_path, manifest()).receipt["requests"] == 1
    with pytest.raises(KnowledgeError, match="offline-only"):
        BatchFetch(tmp_path, manifest(), allow_network=True)


def test_in_memory_manifest_mutation_also_fails_closed(tmp_path):
    value = manifest()
    fetch = BatchFetch(tmp_path, value, allow_network=True)
    value["limits"]["requests"] = 20
    with pytest.raises(KnowledgeError, match="in-memory"):
        fetch.get(URL)


@pytest.mark.parametrize("failure", [KeyboardInterrupt, InterruptedError, TimeoutError])
def test_full_transfer_reservation_survives_interruption(tmp_path, monkeypatch, failure):
    value = manifest()
    fetch = BatchFetch(tmp_path, value, allow_network=True)
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.bounded_exchange", Mock(side_effect=failure)
    )
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            fetch.get(URL)
    else:
        assert fetch.get(URL)[1] is None
    resumed = BatchFetch(tmp_path, value, allow_network=True)
    assert resumed.receipt["transferred"] == 512
    assert resumed.receipt["requests"] == 1
    assert resumed.get(URL)[1] is None


def test_failed_read_does_not_discard_partial_byte_accounting(tmp_path, monkeypatch):
    response = Mock(status=200)
    response.getheader.side_effect = lambda key, default=None: {"Content-Type": "text/html"}.get(
        key, default
    )
    response.read.side_effect = http.client.IncompleteRead(b"partial sensitive fixture bytes", 50)
    connection = Mock(verified_peer="8.8.8.8")
    connection.getresponse.return_value = response
    monkeypatch.setattr("socket.getaddrinfo", Mock(return_value=[(0, 0, 0, 0, ("8.8.8.8", 443))]))
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.PinnedHTTPS", Mock(return_value=connection)
    )
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.bounded_exchange",
        lambda u, r, c, s, stop: exchange(u, r, c, s),
    )
    fetch = BatchFetch(tmp_path, manifest(), allow_network=True)
    row, body = fetch.get(URL)
    assert body is None and row["observed_bytes"] == len(b"partial sensitive fixture bytes")
    assert fetch.receipt["transferred"] == 512
    assert "sensitive" not in row["reason"]


def test_staging_and_canonical_objects_share_one_cap(tmp_path, monkeypatch):
    value = manifest()
    value["limits"]["storage_bytes"] = 24000
    fetch = BatchFetch(tmp_path, value, allow_network=True)
    monkeypatch.setattr(
        "ezcare_core.knowledge.controlled.network.bounded_exchange",
        lambda *args: ({"state": "downloaded_untrusted"}, b"x" * 512),
    )
    fetch.get(URL)
    # Each object is below the cap; their aggregate plus reserved control space is not.
    with fetch.canonical_write("datasets/synthetic/raw/object.bin", 14000):
        target = tmp_path / "datasets/synthetic/raw/object.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"a" * 14000)
    with pytest.raises(KnowledgeError, match="aggregate"):
        with fetch.canonical_write("datasets/synthetic/processed/object.bin", 7000):
            pytest.fail("The write must be denied before creating another artifact.")
    assert not (tmp_path / "datasets/synthetic/processed/object.bin").exists()


def test_corpus_artifact_writes_use_the_same_budget(tmp_path):
    fetch = BatchFetch(tmp_path, manifest())
    with Corpus(tmp_path, 1024**2) as corpus:
        corpus.artifact_guard = fetch.canonical_write
        first = corpus.artifact("synthetic", "raw", "xml", b"synthetic fixture")
        assert first in fetch.receipt["storage"]["canonical_paths"]
        assert corpus.artifact("synthetic", "raw", "xml", b"synthetic fixture") == first


@pytest.mark.parametrize("cancel", [False, True])
@pytest.mark.parametrize("phase", ["dns", "socket", "headers", "body"])
def test_blocked_network_phase_is_killed_by_parent(tmp_path, monkeypatch, cancel, phase):
    marker = tmp_path / "resolver-entered.txt"
    original = subprocess.Popen
    code = f"""
import socket,time
from pathlib import Path
from ezcare_core.knowledge.controlled.network_worker import main
from ezcare_core.knowledge.controlled import network
marker=Path({str(marker)!r})
phase={phase!r}
def block(*args,**kwargs):
    marker.write_text('entered')
    time.sleep(60)
socket.getaddrinfo=block if phase=='dns' else lambda *a,**k: [(0,0,0,0,('8.8.8.8',443))]
class Response:
    status=200
    def getheader(self,key,default=None):
        return {{'Content-Type':'text/html'}}.get(key,default)
    read=block
class Connection:
    verified_peer='8.8.8.8'
    def __init__(self,*args,**kwargs): pass
    def request(self,*args,**kwargs):
        if phase=='socket': block()
    def getresponse(self):
        if phase=='headers': block()
        return Response()
    def close(self): pass
network.PinnedHTTPS=Connection
main()
"""
    processes = []

    def start(*args, **kwargs):
        child = original((sys.executable, "-c", code), **kwargs)
        processes.append(child)
        return child

    monkeypatch.setattr("subprocess.Popen", start)
    started = time.monotonic()
    with pytest.raises(InterruptedError if cancel else TimeoutError):
        bounded_exchange(URL, "content", 512, 3.0, lambda: cancel and marker.exists())
    assert marker.read_text() == "entered"
    assert time.monotonic() - started < 4.5
    assert processes[0].poll() is not None
