"""Create a separate 13-file committed corpus without altering the demo repositories."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DESTINATION = ROOT / ".local" / "eval" / "repos"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def verify_existing(target: Path, template: Path, extra: Path) -> None:
    expected = {path.relative_to(template).as_posix(): path.read_bytes()
                for path in template.rglob("*") if path.is_file()}
    if extra.exists():
        expected.update({path.relative_to(extra).as_posix(): path.read_bytes()
                         for path in extra.rglob("*") if path.is_file()})
    tracked = subprocess.run(["git", "-C", str(target), "ls-files", "-z"],
                             check=True, capture_output=True).stdout
    actual_paths = {value.decode("utf-8") for value in tracked.split(b"\0") if value}
    if actual_paths != set(expected) or any((target / name).read_bytes() != content
                                             for name, content in expected.items()):
        raise RuntimeError(f"Evaluation corpus differs from templates: {target}; inspect before rebuilding")
    dirty = subprocess.run(["git", "-C", str(target), "status", "--porcelain"],
                           check=True, capture_output=True).stdout
    if dirty:
        raise RuntimeError(f"Evaluation corpus has local changes: {target}")


def main() -> None:
    DESTINATION.mkdir(parents=True, exist_ok=True)
    for template in sorted((ROOT / "fixtures" / "templates").iterdir()):
        if not template.is_dir():
            continue
        target = DESTINATION / template.name
        extra = ROOT / "fixtures" / "evaluation_extra" / template.name
        if target.exists():
            if not (target / ".git").is_dir():
                raise RuntimeError(f"Refusing to overwrite non-Git directory: {target}")
            verify_existing(target, template, extra)
            continue
        shutil.copytree(template, target)
        if extra.exists():
            shutil.copytree(extra, target, dirs_exist_ok=True)
        git(target, "init", "-b", "main")
        git(target, "add", ".")
        git(target, "-c", "user.name=GraphGuard Eval", "-c", "user.email=eval@graphguard.invalid",
            "commit", "-m", "Pinned expanded evaluation corpus")
    config = {
        "name": "GraphGuard expanded extraction evaluation",
        "allowed_roots": ["repos"],
        "repositories": [{"slug": name, "path": f"repos/{name}", "service": name}
                         for name in ("checkout-web", "checkout-api", "pricing-service")],
        "service_destinations": {"checkout-api.local": "checkout-api",
                                 "pricing-service.local": "pricing-service"},
        "database_namespaces": {"checkout-api": "checkout", "pricing-service": "pricing"},
        "verification_commands": [],
    }
    path = DESTINATION.parent / "workspace.json"
    path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
