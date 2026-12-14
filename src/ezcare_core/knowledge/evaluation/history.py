"""Historical verification does not execute E3.1 or relax its implementation pins."""

import io
import json
import subprocess
import zipfile

from ..documents import canonical, digest
from ..pipeline import _write
from ..registry import PROJECT_ROOT, KnowledgeError, safe_path
from ..selection.execution_manifest import file_hash

E31 = "d20a45fb612d91dfe1e7726c419028322779109de1849daadb13fec707c3ea96"
IMPLEMENTATION = "e7d9788b306fb3123ee9162a30700d56ec455bec"


def original(root):
    path = safe_path(root, "corpus", "selection-e31", "executable-manifest.json")
    if file_hash(path) != E31:
        raise KnowledgeError("The completed E3.1 executable bytes changed.")
    return json.loads(path.read_bytes())


def preserve(root):
    value = original(root)
    target = safe_path(root, "corpus", "evaluation-e4", "history")
    target.mkdir(parents=True, exist_ok=True)
    blob = io.BytesIO()
    entries = {}
    with zipfile.ZipFile(blob, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, sha in sorted(value["implementation"].items()):
            path = PROJECT_ROOT / name
            if file_hash(path) != sha:
                raise KnowledgeError("An E3.1 implementation file changed before preservation.")
            # Git blob identity is independently inspectable at the exact historical revision.
            raw = path.read_bytes()
            probe = subprocess.run(
                ["git", "rev-parse", IMPLEMENTATION + ":" + name],
                cwd=PROJECT_ROOT,
                capture_output=True,
                check=False,
            )
            oid = probe.stdout.decode().strip() if probe.returncode == 0 else None
            committed = (
                subprocess.check_output(["git", "cat-file", "blob", oid], cwd=PROJECT_ROOT)
                if oid
                else None
            )
            if committed is not None and committed.replace(b"\r\n", b"\n") != raw.replace(
                b"\r\n", b"\n"
            ):
                raise KnowledgeError("Historical Git source differs beyond checkout line endings.")
            entries[name] = {
                "checkout_sha256": sha,
                "git_blob": oid,
                "git_blob_sha256": digest(committed) if committed is not None else None,
                "provenance": "historical_git"
                if oid
                else "ignored_runtime_artifact_pinned_by_original_executable",
            }
            info = zipfile.ZipInfo(name, (2026, 12, 14, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, raw)
    data = blob.getvalue()
    path = target / "e31-implementation.zip"
    if path.exists() and path.read_bytes() != data:
        raise KnowledgeError("Never replace the preserved historical implementation.")
    _write(path, data)
    reference = {
        "contract": "ezcare.historical-implementation.e4.1",
        "implementation_revision": IMPLEMENTATION,
        "accepted_execution_revision": "93c17ad",
        "executable_sha256": E31,
        "archive_sha256": digest(data),
        "archive_path": str(path.relative_to(root).as_posix()),
        "files": entries,
        "execution_authority": False,
        "policy": "E4 additions deliberately invalidate E3.1 current-tree equality. Historical bytes and Git blobs remain independently verifiable; never suppress that failure or replay its expired authority.",
    }
    _write(PROJECT_ROOT / "data/evaluation/e4/e31-reference.json", canonical(reference))
    return reference


def verify(root, reference):
    value = original(root)
    if (
        reference["implementation_revision"] != IMPLEMENTATION
        or reference["executable_sha256"] != E31
    ):
        raise KnowledgeError("Historical reference changed.")
    path = safe_path(root, *reference["archive_path"].split("/"))
    if file_hash(path) != reference["archive_sha256"]:
        raise KnowledgeError("Historical archive changed.")
    with zipfile.ZipFile(path) as archive:
        if set(archive.namelist()) != set(value["implementation"]):
            raise KnowledgeError("Historical archive file set changed.")
        for name, sha in value["implementation"].items():
            if (
                digest(archive.read(name)) != sha
                or reference["files"][name]["checkout_sha256"] != sha
            ):
                raise KnowledgeError("Historical implementation bytes changed.")
    return {
        "files_verified": len(value["implementation"]),
        "executable_sha256": E31,
        "authority_reused": False,
    }


def protected_files(root):
    paths = []
    for name in ("selection-e31", "selection-e3", "structured-e2"):
        paths.extend(
            p
            for p in safe_path(root, "corpus", name).rglob("*")
            if p.is_file() and p.suffix not in {".lock", ".pyc"}
        )
    paths.append(safe_path(root, "evaluation", "selection", "e3-suite.json"))
    paths.append(
        safe_path(
            root,
            "evaluation",
            "retrieval",
            "knowledge_pilot",
            "embeddings",
            "bge_small",
            "vectors.sqlite3",
        )
    )
    return {p.relative_to(root).as_posix(): file_hash(p) for p in sorted(paths)}
