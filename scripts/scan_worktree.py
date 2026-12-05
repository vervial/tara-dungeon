"""Scan Git-selected working files on macOS and Linux without relying on GNU tar."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def snapshot(root: Path, destination: Path) -> None:
    selected = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--deduplicate"],
        cwd=root,
        check=True,
        capture_output=True,
    ).stdout
    for raw in selected.split(b"\0"):
        if not raw:
            continue
        relative = Path(os.fsdecode(raw))
        if relative.is_absolute() or ".." in relative.parts:
            raise ValueError("Git returned a path outside the repository")
        source = root / relative
        # Deleted tracked files have no working-tree content. The staged scanner
        # still checks their index version. Never suppress permission/copy errors.
        if not source.exists() and not source.is_symlink():
            continue
        if source.is_dir():
            raise ValueError(f"Cannot snapshot directory/submodule: {relative}")
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target, follow_symlinks=False)


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tara-secret-scan-") as temporary:
        destination = Path(temporary)
        snapshot(Path.cwd(), destination)
        return subprocess.run(
            ["gitleaks", "dir", "--redact", "--verbose", "--no-banner", "."],
            cwd=destination,
            check=False,
        ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
