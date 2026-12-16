"""Create separate committed repositories from versioned, inert source templates."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "fixtures" / "templates"
DESTINATION = ROOT / ".demo" / "repos"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def main() -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for template in sorted(TEMPLATES.iterdir()):
        if not template.is_dir():
            continue
        dest = DESTINATION / template.name
        if dest.exists():
            if not (dest / ".git").exists():
                raise RuntimeError(f"Refusing to overwrite non-Git directory: {dest}")
            print(f"Keeping existing repository: {template.name}")
            continue
        shutil.copytree(template, dest)
        git(dest, "init", "-b", "main")
        git(dest, "add", ".")
        git(
            dest,
            "-c",
            "user.name=GraphGuard Fixture",
            "-c",
            "user.email=fixture@graphguard.invalid",
            "commit",
            "-m",
            "Initial demo fixture",
        )
        print(f"Created {template.name}")


if __name__ == "__main__":
    main()
