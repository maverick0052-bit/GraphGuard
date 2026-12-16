import shutil
import subprocess
from pathlib import Path

from graphguard.config import RepositoryConfig
from graphguard.ingestion.git import is_dirty, revision
from graphguard.ingestion.snapshot import scan_repository, source_lines, stable_id


def test_source_lines_unicode_and_mixed_newlines():
    assert source_lines("α\r\nβ\nγ\rδ".encode()) == ["α", "β", "γ", "δ"]


def test_stable_id_scopes_identity():
    assert stable_id("repo1", "a.py") != stable_id("repo2", "a.py")


def test_fixture_scan_uses_committed_source(tmp_path: Path):
    root = Path(__file__).resolve().parents[1]
    path = tmp_path / "checkout-web"
    shutil.copytree(root / "fixtures" / "templates" / "checkout-web", path)
    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True)
    git("init", "-b", "main")
    git("add", ".")
    git("-c", "user.name=GraphGuard Test", "-c", "user.email=test@graphguard.invalid",
        "commit", "-m", "Fixture")
    repo = RepositoryConfig(slug="checkout-web", path=path, service="checkout-web")
    result = scan_repository(repo, revision(path))
    assert any(item.path == "src/checkout.ts" for item in result.files)
    assert all(".git" not in item.path for item in result.files)


def test_committed_snapshot_excludes_worktree_and_secrets(tmp_path: Path):
    def git(*args: str):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init")
    (tmp_path / "main.py").write_text("amount = 1\n", encoding="utf-8")
    (tmp_path / "secret.pem").write_text("private", encoding="utf-8")
    (tmp_path / ".graphguardignore").write_text("ignored.py\n", encoding="utf-8")
    (tmp_path / "ignored.py").write_text("ignored = True\n", encoding="utf-8")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-m", "fixture")
    commit = revision(tmp_path)
    (tmp_path / "main.py").write_text("amount = 2\n", encoding="utf-8")
    repo = RepositoryConfig(slug="fixture", path=tmp_path, service="fixture")
    result = scan_repository(repo, commit)
    assert is_dirty(tmp_path)
    assert [file.path for file in result.files] == ["main.py"]
    assert result.files[0].content == b"amount = 1\n"
    assert result.skipped["mandatory_exclusion"] == 1
    assert result.skipped["ignore_rule"] == 1
