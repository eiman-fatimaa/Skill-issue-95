from pathlib import Path
import shutil

import pytest

from skillissue95.sandbox import FileSandbox, SandboxError


@pytest.fixture
def sandbox(tmp_path: Path) -> FileSandbox:
    root = tmp_path / "sandbox_files"
    backup = tmp_path / "sandbox_backup"
    root.mkdir()
    (root / "note.txt").write_text("original", encoding="utf-8")
    (root / "other.md").write_text("# other", encoding="utf-8")
    shutil.copytree(root, backup)
    return FileSandbox(root, backup)


@pytest.mark.parametrize("name", ["../outside.txt", "..", ".secret", "a/b.txt", "a\\b.txt",
                                  "x" * 61, "C:\\outside.txt", "file.txt:secret", "CON.txt"])
def test_sandbox_rejects_unsafe_names(sandbox: FileSandbox, name: str) -> None:
    with pytest.raises(SandboxError):
        sandbox.read_text(name)


def test_rename_and_undo_restore_original_contents(sandbox: FileSandbox) -> None:
    action = sandbox.rename("note.txt", "renamed.md")
    assert action.args["dst"] == "renamed.txt"
    assert sandbox.read_text("renamed.txt") == "original"
    sandbox.undo_last()
    assert sandbox.read_text("note.txt") == "original"


def test_swap_and_undo_restore_file_positions(sandbox: FileSandbox) -> None:
    sandbox.swap("note.txt", "other.md")
    assert sandbox.read_text("note.txt") == "# other"
    assert sandbox.read_text("other.md") == "original"
    sandbox.undo_last()
    assert sandbox.read_text("note.txt") == "original"
    assert sandbox.read_text("other.md") == "# other"


def test_hide_undo_and_reset_restore_pristine_backup(sandbox: FileSandbox) -> None:
    sandbox.hide("note.txt")
    assert "note.txt" not in sandbox.list()
    sandbox.undo_last()
    assert "note.txt" in sandbox.list()
    sandbox.rewrite_note("note.txt", "changed")
    sandbox.reset()
    assert (sandbox.root / "note.txt").read_text(encoding="utf-8") == "original"
    assert (sandbox.root / "other.md").read_text(encoding="utf-8") == "# other"
    assert not sandbox.log.actions


def test_sandbox_rejects_non_text_rewrites(sandbox: FileSandbox) -> None:
    (sandbox.root / "image.png").write_bytes(b"placeholder")
    with pytest.raises(SandboxError):
        sandbox.rewrite_note("image.png", "not allowed")


def test_first_run_refuses_existing_untrusted_files(tmp_path: Path) -> None:
    root = tmp_path / "sandbox_files"
    root.mkdir()
    existing = root / "personal.txt"
    existing.write_text("must remain untouched", encoding="utf-8")
    with pytest.raises(SandboxError, match="without a trusted backup"):
        FileSandbox(root, tmp_path / "sandbox_backup")
    assert existing.read_text(encoding="utf-8") == "must remain untouched"


def test_reset_does_not_delete_files_when_backup_is_missing(sandbox: FileSandbox) -> None:
    sandbox.backup.rename(sandbox.backup.with_name("backup-moved"))
    with pytest.raises(SandboxError, match="backup is missing"):
        sandbox.reset()
    assert (sandbox.root / "note.txt").exists()
