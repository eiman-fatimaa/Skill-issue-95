from __future__ import annotations

import json
import shutil
import threading
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path

from .config import BACKUP_PATH, SANDBOX_PATH


class SandboxError(ValueError):
    pass


@dataclass(frozen=True)
class Action:
    kind: str
    args: dict[str, str]
    inverse: dict[str, str]


class ActionLog:
    def __init__(self) -> None:
        self.actions: list[Action] = []

    def append(self, action: Action) -> None:
        self.actions.append(action)

    def pop(self) -> Action | None:
        return self.actions.pop() if self.actions else None

    def clear(self) -> None:
        self.actions.clear()


class FileSandbox:
    """The sole owner of game file I/O; operations are confined to its root."""

    def __init__(self, root: Path = SANDBOX_PATH, backup: Path = BACKUP_PATH) -> None:
        raw_root, raw_backup = Path(root).absolute(), Path(backup).absolute()
        if self._is_link(raw_root) or self._is_link(raw_backup):
            raise SandboxError("Sandbox and backup paths must not be symbolic links.")
        self.root = raw_root.resolve()
        self.backup = raw_backup.resolve()
        if (self.root == self.backup or self.root in self.backup.parents
                or self.backup in self.root.parents):
            raise SandboxError("Sandbox and backup must be separate, non-nested folders.")
        self.log = ActionLog()
        self._lock = threading.RLock()
        self._ensure_sandbox()

    def _ensure_sandbox(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not any(self.root.iterdir()):
            if self.backup.exists():
                self._validate_tree(self.backup)
                shutil.copytree(self.backup, self.root, dirs_exist_ok=True)
            else:
                self._seed()
                self._create_backup()
        elif not self.backup.exists():
            raise SandboxError(
                "Sandbox files exist without a trusted backup; move them before first launch."
            )

    @staticmethod
    def _is_link(path: Path) -> bool:
        is_junction = getattr(path, "is_junction", None)
        return path.is_symlink() or (callable(is_junction) and is_junction())

    @staticmethod
    def _validate_tree(directory: Path) -> None:
        if FileSandbox._is_link(directory) or not directory.is_dir():
            raise SandboxError("Sandbox backups cannot contain symbolic links.")
        for item in directory.rglob("*"):
            if FileSandbox._is_link(item):
                raise SandboxError("Sandbox backups cannot contain symbolic links.")
            if item.is_file() and item.lstat().st_nlink > 1:
                raise SandboxError("Sandbox backups cannot contain external hard links.")

    def _lost_dir(self, create: bool = False) -> Path:
        lost = self.root / ".lost_and_found"
        if self._is_link(lost):
            raise SandboxError("The hidden-file folder cannot be a symbolic link.")
        if create:
            lost.mkdir(exist_ok=True)
        if lost.exists() and not lost.is_dir():
            raise SandboxError("The hidden-file folder is not a directory.")
        if lost.exists() and lost.resolve().parent != self.root:
            raise SandboxError("The hidden-file folder escapes the game sandbox.")
        return lost

    def _seed(self) -> None:
        samples = {
            "taxes_2026.xlsx": b"Dummy spreadsheet. No real tax data lives here.\n",
            "important_notes.txt": b"Remember to be nice to the files.\n",
            "vacation_photo.png": b"Dummy image placeholder.\n",
            "meeting_minutes.pdf": b"Dummy meeting minutes. Generated for this game.\n",
            "project_readme.md": b"# A very important project\n\nPlease do not annoy the files.\n",
            "backup_archive.zip": b"Dummy archive placeholder.\n",
        }
        for name, contents in samples.items():
            (self.root / name).write_bytes(contents)

    def _create_backup(self) -> None:
        self._validate_tree(self.root)
        self.backup.parent.mkdir(parents=True, exist_ok=True)
        if self.backup.exists():
            raise SandboxError("Refusing to overwrite an existing sandbox backup.")
        shutil.copytree(self.root, self.backup)

    @staticmethod
    def _validate_name(name: str) -> str:
        if not isinstance(name, str) or not name or len(name) > 60:
            raise SandboxError("Filename must contain 1 to 60 characters.")
        if name.startswith(".") or name in {".", ".."}:
            raise SandboxError("Hidden and dot-prefixed names are not allowed.")
        if any(unicodedata.category(char) == "Cc" for char in name):
            raise SandboxError("Control characters are not allowed in filenames.")
        if any(char in name for char in '/\\<>:"|?*'):
            raise SandboxError("Paths and reserved filename characters are not allowed.")
        if name.endswith((".", " ")):
            raise SandboxError("Filenames cannot end in a dot or space.")
        device_name = name.split(".", 1)[0].upper()
        if device_name in {"CON", "PRN", "AUX", "NUL"} or (
            len(device_name) == 4 and device_name[:3] in {"COM", "LPT"}
            and device_name[3] in "123456789"
        ):
            raise SandboxError("That name is reserved by the operating system.")
        return name

    def _resolve(self, name: str, *, hidden: bool = False) -> Path:
        if hidden:
            if not isinstance(name, str) or Path(name).name != name or name in {"", ".", ".."}:
                raise SandboxError("Invalid internal filename.")
        else:
            self._validate_name(name)
        candidate = self.root / name
        if self._is_link(candidate):
            raise SandboxError("Symbolic links are not allowed in the game sandbox.")
        path = candidate.resolve()
        if self.root not in path.parents:
            raise SandboxError("Path escapes the game sandbox.")
        if path.exists() and path.is_file() and path.lstat().st_nlink > 1:
            raise SandboxError("Hard-linked files are not allowed in the game sandbox.")
        return path

    def list(self) -> list[str]:
        with self._lock:
            return sorted(
                item.name for item in self.root.iterdir()
                if item.is_file() and not item.is_symlink() and not item.name.startswith(".")
            )

    def read_text(self, name: str) -> str:
        with self._lock:
            path = self._resolve(name)
            if path.suffix.lower() not in {".txt", ".md"}:
                raise SandboxError("Only text notes can be opened.")
            if not path.is_file():
                raise SandboxError("File does not exist.")
            return path.read_text(encoding="utf-8", errors="replace")

    def rename(self, src: str, dst: str) -> Action:
        with self._lock:
            src_path = self._resolve(src)
            if not src_path.is_file():
                raise SandboxError("Source file does not exist.")
            desired = self._validate_name(dst)
            if Path(desired).suffix.lower() != src_path.suffix.lower():
                desired = Path(desired).stem + src_path.suffix
            dst_path = self._resolve(desired)
            if dst_path.exists():
                raise SandboxError("That filename is already taken.")
            src_path.rename(dst_path)
            action = Action("rename", {"src": src, "dst": desired},
                            {"src": desired, "dst": src})
            self.log.append(action)
            return action

    def hide(self, name: str) -> Action:
        with self._lock:
            source = self._resolve(name)
            if not source.is_file():
                raise SandboxError("File does not exist.")
            lost = self._lost_dir(create=True)
            target = lost / name
            if target.exists():
                raise SandboxError("A hidden file with that name already exists.")
            source.rename(target)
            action = Action("hide", {"name": name}, {"name": name})
            self.log.append(action)
            return action

    def restore(self, name: str) -> Action:
        with self._lock:
            target = self._resolve(name)
            hidden = self._lost_dir() / self._resolve(name, hidden=True).name
            if target.exists():
                raise SandboxError("That filename is already in use.")
            if not hidden.is_file():
                raise SandboxError("No matching hidden file was found.")
            hidden.rename(target)
            action = Action("restore", {"name": name}, {"name": name})
            self.log.append(action)
            return action

    def swap(self, a: str, b: str) -> Action:
        with self._lock:
            first, second = self._resolve(a), self._resolve(b)
            if not first.is_file() or not second.is_file():
                raise SandboxError("Both files must exist to swap them.")
            temp = self.root / f".swap-{threading.get_ident()}"
            if temp.exists():
                raise SandboxError("A swap is already in progress.")
            first.rename(temp)
            try:
                second.rename(first)
                temp.rename(second)
            except OSError:
                if temp.exists():
                    temp.rename(first)
                raise
            action = Action("swap", {"a": a, "b": b}, {"a": a, "b": b})
            self.log.append(action)
            return action

    def rewrite_note(self, name: str, text: str) -> Action:
        with self._lock:
            path = self._resolve(name)
            if path.suffix.lower() not in {".txt", ".md"} or not path.is_file():
                raise SandboxError("Only existing .txt or .md files can receive notes.")
            if not isinstance(text, str) or len(text) > 2000:
                raise SandboxError("Note must be text no longer than 2000 characters.")
            before = path.read_text(encoding="utf-8", errors="replace")
            path.write_text(text, encoding="utf-8")
            action = Action("rewrite", {"name": name, "text": text},
                            {"name": name, "text": before})
            self.log.append(action)
            return action

    def _apply_inverse(self, action: Action) -> None:
        inverse = action.inverse
        if action.kind == "rename":
            source, target = self._resolve(inverse["src"]), self._resolve(inverse["dst"])
            if source.exists() and not target.exists():
                source.rename(target)
        elif action.kind == "hide":
            hidden = self._lost_dir() / inverse["name"]
            target = self._resolve(inverse["name"])
            if hidden.exists() and not target.exists():
                hidden.rename(target)
        elif action.kind == "restore":
            source = self._resolve(inverse["name"])
            target = self._lost_dir(create=True) / inverse["name"]
            if source.exists() and not target.exists():
                source.rename(target)
        elif action.kind == "swap":
            a, b = self._resolve(inverse["a"]), self._resolve(inverse["b"])
            temp = self.root / f".undo-swap-{threading.get_ident()}"
            a.rename(temp)
            b.rename(a)
            temp.rename(b)
        elif action.kind == "rewrite":
            self._resolve(inverse["name"]).write_text(inverse["text"], encoding="utf-8")

    def undo_last(self) -> Action | None:
        with self._lock:
            action = self.log.pop()
            if action is None:
                return None
            self._apply_inverse(action)
            return action

    def reset(self) -> None:
        with self._lock:
            if not self.backup.exists():
                raise SandboxError("Sandbox backup is missing; refusing an unsafe reset.")
            self._validate_tree(self.backup)
            if self.root.exists():
                shutil.rmtree(self.root)
            shutil.copytree(self.backup, self.root)
            self.log.clear()

    def export_log(self) -> str:
        return json.dumps([asdict(action) for action in self.log.actions])
