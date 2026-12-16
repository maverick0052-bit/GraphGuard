from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


class GitError(RuntimeError):
    pass


def git(repo: Path, *args: str, timeout: int = 15) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(f"Git command failed: {args[0]}") from exc
    if result.returncode:
        # Git output may contain paths or source text. Keep errors metadata-only.
        raise GitError(f"Git command {args[0]} exited {result.returncode}")
    return result.stdout


@dataclass(frozen=True)
class TreeEntry:
    mode: str
    kind: str
    object_id: str
    path: str


def revision(repo: Path, requested: str = "HEAD") -> str:
    if requested != "HEAD" and not all(c in "0123456789abcdefABCDEF" for c in requested):
        raise ValueError("Revision must be HEAD or a commit hex ID")
    return git(repo, "rev-parse", "--verify", f"{requested}^{{commit}}").decode("ascii").strip()


def is_dirty(repo: Path) -> bool:
    return bool(git(repo, "status", "--porcelain=v1", "--untracked-files=normal"))


def tree(repo: Path, commit: str) -> list[TreeEntry]:
    entries: list[TreeEntry] = []
    for item in git(repo, "ls-tree", "-rz", "--full-tree", commit).split(b"\0"):
        if not item:
            continue
        header, path_bytes = item.split(b"\t", 1)
        mode, kind, object_id = header.decode("ascii").split(" ")
        path = path_bytes.decode("utf-8", errors="surrogateescape").replace("\\", "/")
        entries.append(TreeEntry(mode, kind, object_id, path))
    return entries


def blob(repo: Path, object_id: str, *, max_bytes: int = 256_000) -> bytes | None:
    if len(object_id) not in (40, 64) or any(c not in "0123456789abcdef" for c in object_id):
        raise ValueError("Invalid Git object ID")
    size = int(git(repo, "cat-file", "-s", object_id).decode("ascii"))
    if size > max_bytes:
        return None
    content = git(repo, "cat-file", "blob", object_id)
    if len(content) != size:
        raise GitError("Git object size changed during read")
    return content
