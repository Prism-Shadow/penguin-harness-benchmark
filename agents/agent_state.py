"""Content identity shared by the experiment runner and native Target adapters."""

import hashlib
from pathlib import Path


def state_digest(root: Path | None) -> str:
    digest = hashlib.sha256()
    if root is None:
        return digest.hexdigest()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("State must be a directory")
    for path in sorted(root.rglob("*"), key=lambda p: p.relative_to(root).as_posix()):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise ValueError(f"Unsupported entry in State: {path.relative_to(root)}")
        if path.is_file():
            digest.update(path.relative_to(root).as_posix().encode())
            digest.update(b"\0")
            digest.update(b"x" if path.stat().st_mode & 0o111 else b"-")
            with path.open("rb") as stream:
                digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()
