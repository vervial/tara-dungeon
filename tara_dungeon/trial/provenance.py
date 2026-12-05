"""Provenance recorded in every bundle manifest.

A reader must be able to say which code, interpreter, and contract produced a
bundle. Unknown values are recorded as null rather than guessed.
"""

import hashlib
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCK = ROOT / "uv.lock"


def git_commit() -> str | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def git_dirty() -> bool | None:
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return bool(result.stdout.strip())


def lock_sha256() -> str | None:
    try:
        return hashlib.sha256(LOCK.read_bytes()).hexdigest()
    except OSError:
        return None


def source_hashes() -> dict[str, str]:
    """Identify runtime Python sources even during an uncommitted development run."""
    return {
        str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((ROOT / "tara_dungeon").rglob("*.py"))
        if not any(part.startswith(".") for part in path.relative_to(ROOT).parts)
    }


def provenance() -> dict:
    """Collect the identifiers that make a bundle interpretable."""
    import pydantic

    from tara_dungeon.game.rules import MECHANICS_VERSION
    from tara_dungeon.sandbox.store import SCHEMA

    return {
        "commit": git_commit(),
        "source_sha256": source_hashes(),
        "dirty_worktree": git_dirty(),
        "python": platform.python_version(),
        "python_implementation": sys.implementation.name,
        "lock_sha256": lock_sha256(),
        "mechanics_version": MECHANICS_VERSION,
        "schema_version": SCHEMA,
        "rng_contract": "python-random-v1",
        "pydantic": pydantic.__version__,
    }
