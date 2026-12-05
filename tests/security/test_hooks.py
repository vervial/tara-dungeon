"""Prove the configured checks reject synthetic secrets without changing files."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
# Public scanner test data, assembled so the source is not itself a credential fixture.
SYNTHETIC_KEY = "AKIA" + "LALEMEL33243OLIA"


@pytest.fixture
def repository(tmp_path):
    for name in ("hk.pkl", ".gitleaks.toml"):
        shutil.copyfile(ROOT / name, tmp_path / name)
    (tmp_path / "scripts").mkdir()
    shutil.copyfile(ROOT / "scripts/scan_worktree.py", tmp_path / "scripts/scan_worktree.py")
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    return tmp_path


def scan(repository, step="gitleaks", staged=False, path=None):
    environment = {
        **os.environ,
        "HK_FILE": str(repository / "hk.pkl"),
        "HK_CONFIG_DIR": str(repository / "user-config"),
        "HK_PKL_OFFLINE": "1",
        "HK_PKL_EMBEDDED": "1",
        "HK_MISE": "0",
    }
    if path is not None:
        environment["PATH"] = str(path)
    hk = shutil.which("hk")
    assert hk, "Run this suite through mise so the pinned hk is available"
    command = [hk, "run", "pre-commit"] if staged else [hk, "check", "--all"]
    command += ["--check", "--safe", "--no-stage", "--step", step]
    if staged:
        command.append("--staged")
    result = subprocess.run(
        command, cwd=repository, env=environment, capture_output=True, text=True
    )
    assert SYNTHETIC_KEY not in result.stdout + result.stderr, "Scanner must redact findings"
    return result


def test_secret_scan_rejects_synthetic_token_and_preserves_file(repository):
    fixture = repository / "fixture.txt"
    fixture.write_text("message = safe\n")
    assert scan(repository).returncode == 0
    content = f"awsToken = {SYNTHETIC_KEY}\n"
    fixture.write_text(content)
    assert scan(repository).returncode != 0
    assert fixture.read_text() == content


def test_staged_secret_is_detected_when_worktree_is_clean(repository):
    fixture = repository / "fixture.txt"
    fixture.write_text(f"awsToken = {SYNTHETIC_KEY}\n")
    subprocess.run(["git", "add", "fixture.txt"], cwd=repository, check=True)
    fixture.write_text("message = safe\n")
    assert scan(repository, staged=True).returncode != 0
    assert fixture.read_text() == "message = safe\n"


def test_private_key_marker_is_rejected(repository):
    fixture = repository / "fixture.txt"
    fixture.write_text("-----BEGIN " + "RSA PRIVATE KEY-----\nnot a real private key\n")
    assert scan(repository, step="private-key").returncode != 0


def test_missing_scanner_fails_closed(repository):
    (repository / "fixture.txt").write_text("message = safe\n")
    binaries = repository / "bin"
    binaries.mkdir()
    git = shutil.which("git")
    assert git
    (binaries / "git").symlink_to(git)
    assert scan(repository, path=binaries).returncode != 0


def test_ignored_local_secret_is_skipped_until_force_added(repository):
    (repository / ".gitignore").write_text(".env\n")
    secret = repository / ".env"
    secret.write_text(f"awsToken = {SYNTHETIC_KEY}\n")
    assert scan(repository).returncode == 0
    subprocess.run(["git", "add", "--force", ".env"], cwd=repository, check=True)
    assert scan(repository).returncode != 0
    assert scan(repository, staged=True).returncode != 0


@pytest.mark.parametrize("name", ["with spaces.txt", "with\nnewline.txt"])
def test_unusual_filenames_are_scanned(repository, name):
    fixture = repository / name
    fixture.write_text(f"awsToken = {SYNTHETIC_KEY}\n")
    assert scan(repository).returncode != 0
    assert fixture.exists()


def test_deleted_tracked_file_does_not_break_worktree_scan(repository):
    fixture = repository / "deleted.txt"
    fixture.write_text("safe\n")
    subprocess.run(["git", "add", "deleted.txt"], cwd=repository, check=True)
    fixture.unlink()
    assert scan(repository).returncode == 0


def test_snapshot_copy_failure_is_not_silently_skipped(repository, tmp_path, monkeypatch):
    from scripts.scan_worktree import snapshot

    (repository / "safe.txt").write_text("safe")

    def fail(*args, **kwargs):
        raise PermissionError("simulated unreadable file")

    monkeypatch.setattr(shutil, "copy2", fail)
    with pytest.raises(PermissionError):
        snapshot(repository, tmp_path / "snapshot")
