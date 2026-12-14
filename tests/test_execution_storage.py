"""Storage accounting must tolerate deleted journals and reject unsafe/unreadable paths."""

import stat
from pathlib import Path
from types import SimpleNamespace

import pytest

from ezcare_core.knowledge.registry import KnowledgeError
from ezcare_core.knowledge.selection.execution_resources import directory_bytes


def test_deleted_sqlite_journal_does_not_abort_storage_monitor(tmp_path, monkeypatch):
    (tmp_path / "results.sqlite3").write_bytes(b"fixed")
    journal = tmp_path / "results.sqlite3-journal"
    journal.write_bytes(b"transient")
    original = Path.lstat

    def race(path, *args, **kwargs):
        if path == journal:
            journal.unlink(missing_ok=True)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "lstat", race)
    assert directory_bytes(tmp_path) == 5


@pytest.mark.parametrize("kind", ["symlink", "junction", "permission"])
def test_storage_monitor_still_fails_closed_on_links_and_permission_errors(
    tmp_path, monkeypatch, kind
):
    blocked = tmp_path / "blocked"
    blocked.write_bytes(b"unsafe")
    original = Path.lstat

    def inspect(path, *args, **kwargs):
        if path != blocked:
            return original(path, *args, **kwargs)
        if kind == "permission":
            raise PermissionError("Synthetic denied path")
        return SimpleNamespace(
            st_mode=stat.S_IFLNK if kind == "symlink" else stat.S_IFDIR,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT if kind == "junction" else 0,
        )

    monkeypatch.setattr(Path, "lstat", inspect)
    with pytest.raises(PermissionError if kind == "permission" else KnowledgeError):
        directory_bytes(tmp_path)
