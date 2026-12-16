"""Verify and extract only PostgreSQL server files from the pinned EDB archive."""
from __future__ import annotations

import hashlib
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / ".local" / "postgresql-17.12-2-windows-x64-binaries.zip"
DESTINATION = (ROOT / ".local" / "pg17").resolve()
EXPECTED_SHA256 = "520c8c6f19abb3b31fa83ec5e486e2f769eedd7593d94e60a7cda8a5bfb4df91"
ALLOWED = ("pgsql/bin/", "pgsql/lib/", "pgsql/share/")


def main() -> None:
    with ARCHIVE.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != EXPECTED_SHA256:
        raise RuntimeError("PostgreSQL archive checksum mismatch")
    with ZipFile(ARCHIVE) as archive:
        members = [item for item in archive.infolist() if item.filename.startswith(ALLOWED)]
        for item in members:
            path = PurePosixPath(item.filename)
            if path.is_absolute() or ".." in path.parts:
                raise RuntimeError("Unsafe archive path")
            target = (DESTINATION / Path(*path.parts)).resolve()
            if not target.is_relative_to(DESTINATION):
                raise RuntimeError("Archive path escapes destination")
        for item in members:
            archive.extract(item, DESTINATION)
    print(f"Extracted {len(members)} verified PostgreSQL server files")


if __name__ == "__main__":
    main()
